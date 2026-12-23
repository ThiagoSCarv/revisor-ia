import math
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from .config import (FOLGA_JANELA_MIN, JANELA_INICIAL_MIN, STATUS_ANTES_DA_PRODUCAO, STATUS_PRODUCAO,
                     STATUS_TESTE)
from .historico import HistoricoDeCiclos


class Registro(Protocol):
    """Quem sabe se a passagem do chamado pelo status já foi atendida."""

    def ja_feita(self, chave: str, data_transicao: str) -> bool: ...


@dataclass(frozen=True)
class Pendente:
    chave: str
    data_transicao: str


@dataclass(frozen=True)
class Gatilho:
    """A mudança de status que se procura; sem `origens`, vale a chegada de qualquer status."""

    destino: str
    origens: tuple[str, ...] = ()


IDA_PARA_TESTE = Gatilho(STATUS_TESTE)
IDA_PARA_PRODUCAO = Gatilho(STATUS_PRODUCAO, STATUS_ANTES_DA_PRODUCAO)


@dataclass(frozen=True)
class Recorte:
    """Quais chamados o serviço vigia; `software` é o valor do campo Software do Jira."""

    projeto: str
    software: str
    so_chaves: tuple[str, ...] = ()
    gatilho: Gatilho = IDA_PARA_TESTE


def minutos_da_janela(ultimo_ok: datetime | None, agora: datetime) -> int:
    if ultimo_ok is None:
        return JANELA_INICIAL_MIN
    return max(math.ceil((agora - ultimo_ok).total_seconds() / 60) + FOLGA_JANELA_MIN, FOLGA_JANELA_MIN)


def jql(recorte: Recorte, minutos: int) -> str:
    filtro = f" AND key in ({', '.join(recorte.so_chaves)})" if recorte.so_chaves else ""
    status = recorte.gatilho.destino
    return (f'project = {recorte.projeto} AND "Software" = "{recorte.software}" '
            f'AND status changed to "{status}" after "-{minutos}m" '
            f'AND status = "{status}"{filtro} ORDER BY updated ASC')


def _data(texto: str) -> datetime:
    return datetime.fromisoformat(texto)


def _mesmo_status(nome: str | None, status: str) -> bool:
    return (nome or "").casefold() == status.casefold()


def ultima_transicao(historico: list[dict], status: str, origens: tuple[str, ...] = ()) -> str | None:
    """Data da última chegada ao status, ou `None` quando ela não partiu de uma das origens pedidas."""
    chegadas = [(entrada["created"], item.get("fromString")) for entrada in historico
                for item in entrada.get("items", [])
                if item.get("field") == "status" and _mesmo_status(item.get("toString"), status)]
    if not chegadas:
        return None
    data, partida = max(chegadas, key=lambda chegada: _data(chegada[0]))
    aceita = not origens or any(_mesmo_status(partida, origem) for origem in origens)
    return data if aceita else None


def _com_transicao(jira, chave: str, gatilho: Gatilho) -> Pendente | None:
    data = ultima_transicao(jira.changelog(chave), gatilho.destino, gatilho.origens)
    return None if data is None else Pendente(chave, data)


def pendentes(jira, historico: HistoricoDeCiclos, registro: Registro, agora: datetime,
              recorte: Recorte) -> list[Pendente]:
    minutos = minutos_da_janela(historico.inicio_da_janela(), agora)
    chamados = jira.buscar(jql(recorte, minutos), ["summary"])
    candidatos = (_com_transicao(jira, chamado["key"], recorte.gatilho) for chamado in chamados)
    return [candidato for candidato in candidatos
            if candidato and not registro.ja_feita(candidato.chave, candidato.data_transicao)]
