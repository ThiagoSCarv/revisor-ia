"""A bancada do teste de usuário: prepara o banco, planeja, sobe o ERP da branch e roda os dois testers.

Não publica nem grava: devolve o `TesteDaRodada`, que a etapa publica. A ordem, cada passo dentro do anterior:
1. a worktree do agente (sem a config nem os segredos da branch) e a análise da migração;
2. `banco_preparado`, que reseta as versões e as devolve no fim, também com erro;
3. o planejador, antes do ERP: sem plano o ERP nem sobe, e o planejador não vê a worktree do ERP, que traz a
   árvore inteira da branch;
4. `erp_no_ar`, `conferir_versao`, o tester admin e, se ele terminou, o tester permissões.
`ErpNaoSubiu` vira achado bloqueante. `Infra` sobe depois de o banco ser devolvido, com o aviso da devolução.
"""

import os
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from . import erp_qa, migracao, preparador
from .banco import Banco
from .banco_erp import BancoErp, conectar_pymysql
from .config import Configuracao, locais
from .constantes import GravidadeTeste, PapelDoTester
from .devolucao_pendente import PendenciaDaRodada
from .erp_qa import ErpNaoSubiu, Infra, NomeDaRodada, UrlsDoErp
from .log_do_erp import log_publicavel
from .modelos import Metricas
from .preparar_banco import SEM_PENDENCIA, Pendencia, PreparoBanco, banco_preparado, conferir_versao
from .relatorio_qa import ExecucaoDoTester, ExecucoesDoTeste
from .rodada import Rodada
from .sessoes_qa import AlvoDoTeste, Executores, Plano, SessoesDoTeste, executores_padrao, nao_rodou
from .vigia import Pendente

MODO_DA_PASTA = 0o777  # o tester (uid 10001) grava numa pasta criada pelo usuário do host
MSG_SEM_PLANO = "não rodou: o planejador não devolveu o plano ({motivo})"
PAPEL_DO_ERP = "ERP"
ACHADO_DO_ERP = {"caso": PAPEL_DO_ERP, "gravidade": GravidadeTeste.BLOQUEANTE, "titulo": "O ERP da branch não subiu",
                 "cenario": "Subir o ERP da branch para o teste de usuário",
                 "esperado": "O ERP compila, sobe e responde em /wicket", "arquivo": "", "linha": 0,
                 "evidencias": []}


def sem_pendencia(pendente: Pendente) -> Pendencia:
    """Sem anotar a devolução: os testes que não olham o marcador."""
    return SEM_PENDENCIA


@dataclass(frozen=True)
class Recursos:
    """O que a bancada usa de fora; os testes trocam cada um por um falso."""
    git: preparador.Git
    banco_erp: BancoErp
    executores: Executores
    subir_erp: Callable[..., AbstractContextManager[UrlsDoErp]] = erp_qa.erp_no_ar
    pendencia: Callable[[Pendente], Pendencia] = sem_pendencia


@dataclass(frozen=True)
class TesteDaRodada:
    """O que a etapa publica: o banco, as sessões, as perguntas sem gabarito, a pasta das evidências e o custo do
    planejador e da idempotência (o dos testers está em cada execução)."""
    preparo_banco: PreparoBanco
    execucoes: ExecucoesDoTeste
    perguntas: tuple[str, ...]
    pasta: Path
    metricas: Metricas


def recursos_padrao(config: Configuracao, git: preparador.Git, banco: Banco) -> Recursos:
    """Os de verdade: o MySQL do ERP com o usuário de escrita (só DELETE em CF_VERSAO_ERP), o Docker, as janelas e
    a devolução anotada no SQLite do serviço."""
    return Recursos(git, BancoErp(conectar_pymysql(config)), executores_padrao(config),
                    pendencia=partial(PendenciaDaRodada, banco))


def criar_pasta(nome: NomeDaRodada) -> Path:
    pasta = Path(nome.pasta_do_teste(locais().dir_trabalho))
    pasta.mkdir(parents=True, exist_ok=True)
    os.chmod(pasta, MODO_DA_PASTA)
    return pasta


def sem_plano(motivo: str | None) -> ExecucoesDoTeste:
    texto = MSG_SEM_PLANO.format(motivo=motivo)
    return ExecucoesDoTeste([nao_rodou(papel, texto) for papel in PapelDoTester])


def erp_que_nao_subiu(obtido: str) -> ExecucoesDoTeste:
    """Um achado bloqueante, no formato do schema_tester.json: o relatório e o veredito o tratam como os outros."""
    saida = {"incompleto": False, "resumo": {"passaram": 0, "falharam": 0, "bloqueados": 0}, "casos": [],
             "achados": [{**ACHADO_DO_ERP, "obtido": obtido}], "dados_nao_limpos": []}
    return ExecucoesDoTeste([ExecucaoDoTester(PAPEL_DO_ERP, saida, None, Metricas())])


def conferir(preparo: PreparoBanco, banco_erp: BancoErp) -> None:
    """Com o ERP no ar: as migrações novas chegaram ao banco? A divergência entra nos achados do banco."""
    divergencia = conferir_versao(preparo, banco_erp)
    if divergencia:
        preparo.achados.append(divergencia)


def concluir(alvo: AlvoDoTeste, preparo: PreparoBanco, plano: Plano, desfecho: ExecucoesDoTeste | Infra,
             metricas: Metricas) -> TesteDaRodada:
    """`Infra` só sobe aqui, com o banco já devolvido: leva o aviso da devolução para a etapa."""
    if isinstance(desfecho, Infra):
        desfecho.aviso_banco = preparo.falha_ao_devolver
        raise desfecho
    metricas.somar(plano.metricas)
    perguntas = tuple((plano.saida or {}).get("perguntas") or ())
    return TesteDaRodada(preparo, desfecho, perguntas, alvo.pasta, metricas)


class Bancada:
    def __init__(self, config: Configuracao, recursos: Recursos):
        self.config = config
        self.recursos = recursos

    def testar(self, rodada: Rodada) -> TesteDaRodada:
        nome = NomeDaRodada.da_pendente(rodada.pendente)
        alvo = AlvoDoTeste(rodada, nome, criar_pasta(nome), rodada.preparo.head)
        pendencia = self.recursos.pendencia(rodada.pendente)
        git = self.recursos.git
        with preparador.worktree(git, alvo.head, locais().dir_worktree, self.config.arquivos_segredo):
            analise = migracao.analisar(git, alvo.head)
            idempotencia, metricas = self._sessoes().idempotencia(analise, nome)
            preparo, plano, desfecho = self._no_banco(alvo, analise, idempotencia, pendencia)
        return concluir(alvo, preparo, plano, desfecho, metricas)

    def _sessoes(self) -> SessoesDoTeste:
        return SessoesDoTeste(self.config, self.recursos.executores)

    def _no_banco(self, alvo: AlvoDoTeste, analise: migracao.AnaliseMigracao,
                  idempotencia: dict | None,
                  pendencia: Pendencia) -> tuple[PreparoBanco, Plano, ExecucoesDoTeste | Infra]:
        with banco_preparado(analise, self.recursos.banco_erp, idempotencia, pendencia) as preparo:
            plano = self._sessoes().planejar(alvo, preparo)
            desfecho = self._com_plano(alvo, preparo, plano)
        return preparo, plano, desfecho

    def _com_plano(self, alvo: AlvoDoTeste, preparo: PreparoBanco, plano: Plano) -> ExecucoesDoTeste | Infra:
        """`Infra` volta como valor, para subir só depois de o banco ser devolvido (`concluir`)."""
        if plano.saida is None:
            return sem_plano(plano.falha)
        try:
            return self._no_ar(alvo, preparo)
        except ErpNaoSubiu as erro:
            return erp_que_nao_subiu(log_publicavel(erro.log, self.config))
        except Infra as erro:
            return erro

    def _no_ar(self, alvo: AlvoDoTeste, preparo: PreparoBanco) -> ExecucoesDoTeste:
        with self.recursos.subir_erp(self.config, self.recursos.git, alvo.head, alvo.nome) as urls:
            conferir(preparo, self.recursos.banco_erp)
            return self._sessoes().rodar_testers(alvo, urls.interna)
