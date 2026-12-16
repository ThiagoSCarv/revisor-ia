"""As sessões do Claude no teste de usuário: a idempotência da migração e o planejador, no container do revisor
(só leitura), e os dois testers, na imagem do tester.

Sessão que falha ou chega ao teto de passos vira valor (`Plano` ou `ExecucaoDoTester` com `falha`): a bancada
segue e o relatório diz o que não rodou. Só os erros globais (`LimiteUso`, `ErroDocker`) sobem.
"""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from . import erp_qa, migracao, novnc_qa
from .agente import FalhaAgente, TetoPassos, carregar_schema, executar_agente, executar_uma_vez
from .config import PREFIXO_AGENTE, Configuracao
from .constantes import Etapa, PapelDoTester
from .erp_qa import NomeDaRodada
from .janela import executor_de, executor_do_tester
from .modelos import Metricas
from .preparar_banco import PreparoBanco
from .prompts_qa import ARQUIVO_DO_PLANO, prompt_planejador, prompt_tester_admin, prompt_tester_permissoes
from .relatorio_qa import ExecucaoDoTester, ExecucoesDoTeste
from .rodada import Rodada
from .tester_qa import VALIDADOR_TESTER, ambiente_do_tester, comando_tester

SCHEMA_PLANEJADOR_COMPACTO, VALIDADOR_PLANEJADOR = carregar_schema("schema_planejador.json")
MSG_ADMIN_NAO_TERMINOU = "não rodou: o tester admin não terminou, e o tester permissões depende da Fase 2 dele"
PROMPTS_DOS_TESTERS = {PapelDoTester.ADMIN: prompt_tester_admin, PapelDoTester.PERMISSOES: prompt_tester_permissoes}


def nada() -> None:
    """O `mostrar` sem janelas: ninguém olha a tela do tester."""


@dataclass(frozen=True)
class Executores:
    """Quem roda o `claude -p`: `executar` no container do revisor, `executar_tester` na imagem do tester (uma
    vez só, com o teto do teste). `mostrar` abre a tela do tester no host antes de cada sessão."""
    executar: Callable[..., tuple[int | None, str, str]]
    executar_tester: Callable[..., tuple[int | None, str, str]]
    mostrar: Callable[[], object] = nada


@dataclass(frozen=True)
class AlvoDoTeste:
    """A rodada em teste, o nome dela no Docker, a pasta que o tester monta em /rodada e o commit da branch."""
    rodada: Rodada
    nome: NomeDaRodada
    pasta: Path
    head: str


@dataclass(frozen=True)
class Plano:
    """A saída do planejador (schema_planejador.json), ou o motivo de não haver plano."""
    saida: dict | None
    falha: str | None
    metricas: Metricas


def nao_rodou(papel: str, motivo: str) -> ExecucaoDoTester:
    return ExecucaoDoTester(papel, None, motivo, Metricas())


def saida_da_revisao(rodada: Rodada) -> dict | None:
    """A revisão de código desta rodada, se rodou: só contexto para o planejador."""
    veredito = rodada.veredito(Etapa.REVISAO)
    if veredito is None:
        return None
    return veredito.saida


def executores_padrao(config: Configuracao) -> Executores:
    """Com janelas, cada sessão abre num console, e a tela do tester abre no navegador do host."""
    mostrar: Callable[[], object] = nada
    if config.janelas:
        mostrar = partial(novnc_qa.mostrar_em_segundo_plano, novnc_qa.url_do_novnc(config), erp_qa.aguardar_pronto)
    return Executores(executor_de(config), executor_do_tester(config), mostrar)


class SessoesDoTeste:
    def __init__(self, config: Configuracao, executores: Executores):
        self.config = config
        self.executores = executores

    def idempotencia(self, analise: migracao.AnaliseMigracao, nome: NomeDaRodada) -> tuple[dict | None, Metricas]:
        """Só com bloco novo no AtualizarErp. Sem resposta, o banco não é resetado (`preparar_banco`)."""
        if not analise.novas:
            return None, Metricas()
        try:
            return migracao.verificar_idempotencia(self.config, analise.diff, f"{PREFIXO_AGENTE}{nome.valor}-migracao",
                                                   self.executores.executar)
        except (FalhaAgente, TetoPassos) as erro:
            return None, erro.metricas

    def planejar(self, alvo: AlvoDoTeste, preparo: PreparoBanco) -> Plano:
        rodada = alvo.rodada
        prompt = prompt_planejador(rodada.chamado, rodada.preparo.diff, preparo, saida_da_revisao(rodada))
        try:
            saida, metricas = executar_agente(self.config, prompt, f"{PREFIXO_AGENTE}{alvo.nome.valor}-planejador",
                                              SCHEMA_PLANEJADOR_COMPACTO, VALIDADOR_PLANEJADOR,
                                              self.executores.executar, catalogos=self.config.dir_catalogos)
        except (FalhaAgente, TetoPassos) as erro:
            return Plano(None, str(erro), erro.metricas)
        (alvo.pasta / ARQUIVO_DO_PLANO).write_text(saida["plano_md"], encoding="utf-8")
        return Plano(saida, None, metricas)

    def rodar_testers(self, alvo: AlvoDoTeste, url_do_erp: str) -> ExecucoesDoTeste:
        """O admin e, se ele terminou, o permissões, que depende do perfil que o admin ajustou."""
        admin = self._testar(alvo, PapelDoTester.ADMIN, url_do_erp)
        if admin.falha:
            return ExecucoesDoTeste([admin, nao_rodou(PapelDoTester.PERMISSOES, MSG_ADMIN_NAO_TERMINOU)])
        return ExecucoesDoTeste([admin, self._testar(alvo, PapelDoTester.PERMISSOES, url_do_erp)])

    def _testar(self, alvo: AlvoDoTeste, papel: PapelDoTester, url_do_erp: str) -> ExecucaoDoTester:
        comando = comando_tester(self.config, alvo.nome, papel, str(alvo.pasta))
        ambiente = ambiente_do_tester(self.config, papel, url_do_erp)
        prompt = PROMPTS_DOS_TESTERS[papel](alvo.rodada.chamado)
        self.executores.mostrar()
        try:
            saida, metricas = executar_uma_vez(self.executores.executar_tester, comando, prompt, ambiente,
                                               VALIDADOR_TESTER)
        except (FalhaAgente, TetoPassos) as erro:
            return ExecucaoDoTester(papel, None, str(erro), erro.metricas)
        return ExecucaoDoTester(papel, saida, None, metricas)
