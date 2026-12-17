"""A etapa de teste de usuário da rodada: roda a bancada, publica, grava e arquiva a pasta.

Nunca transiciona: quem decide a devolução é `decisao.fechar`. O veredito vem do resultado publicado, como na
revisão: com a publicação descartada (`CREDENCIAL`), a etapa não reprova nem completa. `Infra` sobe sem publicar nem
gravar (o ciclo conta a tentativa), mas o aviso de banco não devolvido sai antes, porque o banco de dev é
compartilhado.
"""

import logging
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from . import preparador, publicador
from .bancada import Bancada, TesteDaRodada, recursos_padrao
from .banco import Banco
from .config import Configuracao, locais
from .constantes import Etapa, ResultadoTeste
from .decisao import aviso_de_devolucao
from .erp_qa import Infra
from .log_do_erp import credenciais_do_teste
from .modelos import Metricas, RegistroTeste
from .publicador_teste import evidencias_publicaveis, publicar_teste_usuario
from .relatorio_qa import montar_comentario_qa, montar_relatorio
from .rodada import Rodada, Veredito
from .sessoes_qa import saida_da_revisao
from .vigia import Pendente

log = logging.getLogger("revisor_ia")

COMPLETOS = (ResultadoTeste.TESTE_OK, ResultadoTeste.TESTE_REPROVADO)
MSG_INFRA = ("Teste de usuário não terminou: falha de infraestrutura ao subir o ERP da branch. Ele roda de novo no "
             "próximo ciclo.")
PASTA_DOS_TESTES = "tests"  # onde o tester escreve os .spec.ts (`tester/playwright.config.ts`)
PASTA_DA_SUITE = "suite"
PASTA_DAS_RODADAS = "qa"


def veredito_do_teste(resultado: ResultadoTeste) -> Veredito:
    return Veredito(Etapa.TESTE_USUARIO, resultado, reprova=resultado == ResultadoTeste.TESTE_REPROVADO,
                    completo=resultado in COMPLETOS)


@dataclass(frozen=True)
class Destino:
    """Onde o teste vai parar: o chamado no Jira e o SQLite do serviço."""
    jira: Any
    banco: Banco


def custo_total(teste: TesteDaRodada) -> Metricas:
    """O planejador e a idempotência (`teste.metricas`) mais cada sessão de tester."""
    total = Metricas()
    total.somar(teste.metricas)
    for execucao in teste.execucoes:
        total.somar(execucao.metricas)
    return total


def arquivar(pasta: Path, pendente: Pendente) -> None:
    """A suíte vai para `<dados>/suite/<CHAVE>/` (a da rodada nova substitui a anterior), e a pasta da rodada, com
    as evidências, para `<dados>/qa/<rodada>/`. A rodada já foi publicada: um erro aqui só vai para o log, e o
    `erp_qa.limpar_sobras` do ciclo seguinte apaga o que ficou em `<trabalho>/qa/`."""
    dados = Path(locais().dir_dados)
    _guardar_a_suite(pasta / PASTA_DOS_TESTES, dados / PASTA_DA_SUITE / pendente.chave, pendente)
    _guardar(pasta, dados / PASTA_DAS_RODADAS / pasta.parent.name, shutil.move, pendente)


def _guardar_a_suite(suite: Path, destino: Path, pendente: Pendente) -> None:
    """Sem plano ou sem ERP não há suíte: a anterior fica. A suíte é do tester: link dentro dela continua link, e
    a própria pasta trocada por um link não é copiada."""
    if suite.is_symlink():
        log.warning("a suíte de %s era um link e não foi arquivada: %s", pendente.chave, suite)
        return
    if suite.is_dir():
        _guardar(suite, destino, partial(shutil.copytree, symlinks=True), pendente)


def _guardar(origem: Path, destino: Path, levar: Callable[[str, str], object], pendente: Pendente) -> None:
    try:
        _substituir(origem, destino, levar)
    except OSError as erro:
        log.warning("a pasta do teste de %s não foi arquivada: %s", pendente.chave, erro)


def _substituir(origem: Path, destino: Path, levar: Callable[[str, str], object]) -> None:
    """`levar(origem, destino)` depois de apagar o destino; sem a origem, levanta `FileNotFoundError`."""
    if not origem.is_dir():
        raise FileNotFoundError(origem)
    shutil.rmtree(destino, ignore_errors=True)
    destino.parent.mkdir(parents=True, exist_ok=True)
    levar(str(origem), str(destino))


def contexto_do_teste(config: Configuracao, rodada: Rodada, teste: TesteDaRodada) -> publicador.Contexto:
    preparo = rodada.preparo
    return publicador.Contexto(chave=rodada.pendente.chave, sombra=config.sombra, commit=preparo.head,
                               branch=preparo.branch, metricas=teste.metricas)


def documentos_do_teste(config: Configuracao, rodada: Rodada, teste: TesteDaRodada, recusadas: list[str],
                        contexto: publicador.Contexto) -> tuple[str, dict]:
    """O relatório (anexo) e o comentário (ADF) do teste."""
    relatorio = montar_relatorio(contexto.chave, teste.preparo_banco, saida_da_revisao(rodada),
                                 list(teste.execucoes), recusadas, contexto, perguntas=teste.perguntas)
    comentario = montar_comentario_qa(contexto.chave, config.sombra, list(teste.execucoes),
                                      aviso_devolucao=aviso_de_devolucao(config, rodada.decide_agora),
                                      preparo_banco=teste.preparo_banco)
    return relatorio, comentario


class PublicacaoDoTeste:
    def __init__(self, config: Configuracao, destino: Destino):
        self.config = config
        self.destino = destino

    def gravado(self, pendente: Pendente) -> Veredito | None:
        banco = self.destino.banco
        resultado = banco.teste_da_rodada(pendente.chave, pendente.data_transicao)
        if resultado is None:
            return None
        return veredito_do_teste(ResultadoTeste(resultado))

    def publicar(self, rodada: Rodada, teste: TesteDaRodada) -> Veredito:
        resultado = self._publicar(rodada, teste)
        self._gravar(rodada, teste, resultado)
        return veredito_do_teste(resultado)

    def avisar_infra(self, chave: str, aviso_banco: str | None) -> None:
        """Só com banco não devolvido: o resto da `Infra` é do log do serviço."""
        if aviso_banco is None:
            return
        try:
            publicador.comentar(self.destino.jira, chave,
                                publicador.comentario_aviso(self.config.sombra, MSG_INFRA, aviso_banco))
        except publicador.FalhaComentario as erro:
            log.warning("aviso de banco não devolvido de %s não saiu: %s", chave, erro)

    def _publicar(self, rodada: Rodada, teste: TesteDaRodada) -> ResultadoTeste:
        publicaveis, recusadas = evidencias_publicaveis(teste.execucoes.evidencias(teste.pasta),
                                                        credenciais_do_teste(self.config) or {},
                                                        self.config.credenciais_teste(), pasta=teste.pasta)
        contexto = contexto_do_teste(self.config, rodada, teste)
        relatorio, comentario = documentos_do_teste(self.config, rodada, teste, recusadas, contexto)
        return publicar_teste_usuario(self.destino.jira, self.config, contexto, relatorio, comentario, publicaveis,
                                      teste.execucoes.reprova(), completo=teste.execucoes.completo(),
                                      aviso_banco=teste.preparo_banco.falha_ao_devolver, pasta=teste.pasta)

    def _gravar(self, rodada: Rodada, teste: TesteDaRodada, resultado: ResultadoTeste) -> None:
        pendente = rodada.pendente
        registro = RegistroTeste(pendente.chave, pendente.data_transicao, rodada.preparo.head, resultado,
                                 custo_total(teste))
        self.destino.banco.registrar_teste_usuario(registro)
        log.info("%s: teste de usuário %s", pendente.chave, resultado)


class EtapaTesteUsuario:
    """O `rodada.ExecutorDeEtapa` do teste de usuário."""

    def __init__(self, bancada: Bancada, publicacao: PublicacaoDoTeste):
        self.bancada = bancada
        self.publicacao = publicacao

    def gravado(self, pendente: Pendente) -> Veredito | None:
        return self.publicacao.gravado(pendente)

    def __call__(self, rodada: Rodada) -> Veredito:
        gravado = self.gravado(rodada.pendente)
        if gravado:  # rodada retomada: o teste já foi publicado
            return gravado
        teste = self._testar(rodada)
        veredito = self.publicacao.publicar(rodada, teste)
        arquivar(teste.pasta, rodada.pendente)
        return veredito

    def _testar(self, rodada: Rodada) -> TesteDaRodada:
        """`Infra` sobe para o ciclo contar a tentativa; antes, o aviso de banco não devolvido, se houver."""
        try:
            return self.bancada.testar(rodada)
        except Infra as erro:
            self.publicacao.avisar_infra(rodada.pendente.chave, erro.aviso_banco)
            raise


def montar_etapa(config: Configuracao, banco: Banco, jira, git: preparador.Git) -> EtapaTesteUsuario:
    """A etapa com os recursos de verdade: Docker, MySQL do ERP, janelas (se ligadas) e o SQLite do serviço."""
    bancada = Bancada(config, recursos_padrao(config, git, banco))
    return EtapaTesteUsuario(bancada, PublicacaoDoTeste(config, Destino(jira, banco)))
