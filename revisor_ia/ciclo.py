"""Ciclo do serviço: se está liberado, limpa o que sobrou, atende os chamados e registra como terminou."""
from collections.abc import Callable
from datetime import datetime, timezone

from .bloqueio import Bloqueio
from .historico import HistoricoDeCiclos

Etapa = Callable[[], None]


def agora_utc() -> datetime:
    return datetime.now(timezone.utc)


class DiarioDeCiclos:
    """Registra cada ciclo; o que falhou não avança a janela da próxima busca."""

    def __init__(self, historico: HistoricoDeCiclos, agora: Callable[[], datetime]):
        self._historico = historico
        self._agora = agora

    def acompanhar(self, trabalho: Etapa) -> None:
        inicio = self._agora()
        try:
            trabalho()
        except Exception:
            self._historico.registrar(inicio, self._agora(), False)
            raise
        self._historico.registrar(inicio, self._agora(), True)


class Liberacao:
    """O serviço só roda ligado na configuração e sem o arquivo de bloqueio."""

    def __init__(self, ativo: bool, bloqueio: Bloqueio):
        self._ativo = ativo
        self._bloqueio = bloqueio

    def vale(self) -> bool:
        return self._ativo and not self._bloqueio.existe()


class Ciclo:
    def __init__(self, liberacao: Liberacao, etapas: tuple[Etapa, ...]):
        self._liberacao = liberacao
        self._etapas = etapas

    def executar(self) -> None:
        if not self._liberacao.vale():
            return
        for etapa in self._etapas:
            etapa()
