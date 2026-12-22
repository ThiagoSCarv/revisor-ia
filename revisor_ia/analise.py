"""Análise da mudança pelos agentes: a revisão e a verificação, dentro da worktree da branch."""
import logging
import time
from contextlib import AbstractContextManager
from dataclasses import dataclass, replace
from typing import Callable

from .config import LIMITE_DIFF_CARACTERES
from .dominio import ChaveChamado, SaidaRevisao
from .erros import FalhaRevisao, LimiteUso
from .limites import LimitesDeUso
from .modelos import Chamado, RevisaoAnterior
from .preparador import Preparo
from .prompt import montar_prompt
from .revisor import ResultadoRevisao, Revisor
from .verificador import ResultadoVerificacao, Verificador

log = logging.getLogger("revisor_ia")

AbrirWorktree = Callable[[str], AbstractContextManager[str]]


@dataclass(frozen=True)
class Mudanca:
    chamado: Chamado
    preparo: Preparo
    anterior: RevisaoAnterior | None


def nome_do_agente(mudanca: Mudanca, papel: str = "") -> str:
    chave = ChaveChamado(mudanca.chamado.chave)
    return chave.nome_do_agente(int(time.time()), papel)


class Agentes:
    def __init__(self, revisor: Revisor, verificador: Verificador):
        self._revisor = revisor
        self._verificador = verificador

    def revisar(self, mudanca: Mudanca, nome: str) -> ResultadoRevisao:
        prompt = montar_prompt(mudanca.chamado, mudanca.preparo, mudanca.anterior, LIMITE_DIFF_CARACTERES)
        return self._revisor.revisar(prompt, nome)

    def verificar(self, mudanca: Mudanca, saida: SaidaRevisao, nome: str) -> ResultadoVerificacao:
        return self._verificador.verificar(mudanca.chamado, mudanca.preparo, saida, f"{nome}-verificacao")


class AnaliseNaWorktree:
    """Roda os dois agentes com a worktree aberta e soma o que eles gastaram."""

    def __init__(self, abrir_worktree: AbrirWorktree, agentes: Agentes):
        self._abrir_worktree = abrir_worktree
        self._agentes = agentes

    def analisar(self, mudanca: Mudanca) -> ResultadoVerificacao:
        nome = nome_do_agente(mudanca)
        with self._abrir_worktree(mudanca.preparo.head):
            revisado = self._agentes.revisar(mudanca, nome)
            verificado = self._agentes.verificar(mudanca, revisado.saida, nome)
        return replace(verificado, metricas=revisado.metricas + verificado.metricas)


class AnaliseRegistrada:
    """Deixa rastro do que parou a análise: o limite de uso no banco e a falha do agente no log."""

    def __init__(self, analise: AnaliseNaWorktree, limites: LimitesDeUso):
        self._analise = analise
        self._limites = limites

    def analisar(self, mudanca: Mudanca) -> ResultadoVerificacao:
        chave = mudanca.chamado.chave
        try:
            return self._analise.analisar(mudanca)
        except LimiteUso as erro:
            self._limites.registrar(chave, str(erro))
            raise
        except FalhaRevisao as erro:
            log.warning("revisão de %s falhou: %s", chave, erro)
            raise
