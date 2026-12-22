"""Calibragem de um chamado já fechado: roda os agentes e grava o laudo, sem publicar nada no Jira."""
from datetime import datetime, timezone

from .analise import AbrirWorktree, Agentes, Mudanca, nome_do_agente
from .branch import EscolhaDeBranch
from .config import FORMATO_CARIMBO
from .constantes import Resultado
from .erros import DesfechoSemRevisao, ErroDocker, LimiteUso
from .git import Git
from .laudo import Amostra, Laudo, LaudosConferidos
from .preparador import Preparador, Preparo
from .revisor import ResultadoRevisao
from .verificador import ResultadoVerificacao

PAPEL = "calibragem"


def carimbo_utc() -> str:
    return datetime.now(timezone.utc).strftime(FORMATO_CARIMBO)


class SelecaoDaBranch:
    """Prepara a branch como o revisor a veria antes do merge."""

    def __init__(self, git: Git, preparador: Preparador):
        self._git = git
        self._preparador = preparador

    def preparar(self, chave: str) -> Preparo:
        escolhida = EscolhaDeBranch(self._git).escolher(chave)
        base = self._preparador.base_mesclada(escolhida.head)
        return self._preparador.preparar(chave, None, base_forcada=base)


class Ensaio:
    """Roda os agentes e guarda a revisão antes da verificação, para uma interrupção não perder o que já foi gasto."""

    def __init__(self, abrir_worktree: AbrirWorktree, agentes: Agentes):
        self._abrir_worktree = abrir_worktree
        self._agentes = agentes

    def ensaiar(self, amostra: Amostra, mudanca: Mudanca, laudos: LaudosConferidos) -> Laudo:
        nome = nome_do_agente(mudanca, PAPEL)
        with self._abrir_worktree(amostra.preparo.head):
            revisado = self._agentes.revisar(mudanca, nome)
            laudos.parcial(amostra, revisado)
            verificado = self._verificado(amostra, mudanca, revisado, nome, laudos)
        return Laudo.de_analise(revisado, verificado)

    def _verificado(self, amostra: Amostra, mudanca: Mudanca, revisado: ResultadoRevisao, nome: str,
                    laudos: LaudosConferidos) -> ResultadoVerificacao:
        try:
            return self._agentes.verificar(mudanca, revisado.saida, nome)
        except (LimiteUso, ErroDocker):
            laudos.interrompido(amostra, revisado.metricas)
            raise


class Banca:
    def __init__(self, jira, ensaio: Ensaio):
        self._jira = jira
        self._ensaio = ensaio

    def julgar(self, amostra: Amostra, laudos: LaudosConferidos) -> Laudo:
        if amostra.preparo.vazio:
            return Laudo(Resultado.DIFF_VAZIO)
        mudanca = Mudanca(self._jira.chamado(amostra.chave), amostra.preparo, None)
        try:
            return self._ensaio.ensaiar(amostra, mudanca, laudos)
        except DesfechoSemRevisao as desfecho:
            return Laudo(desfecho.resultado, desfecho.metricas)


class Calibragem:
    def __init__(self, banca: Banca, laudos: LaudosConferidos):
        self._banca = banca
        self._laudos = laudos

    def calibrar(self, amostra: Amostra) -> Resultado:
        return self._laudos.concluir(amostra, self._banca.julgar(amostra, self._laudos))
