import math
from dataclasses import dataclass
from datetime import datetime

from .config import FOLGA_JANELA_MIN, JANELA_INICIAL_MIN, STATUS_TESTE
from .historico import HistoricoDeCiclos
from .revisoes import Revisoes


@dataclass(frozen=True)
class Pendente:
    chave: str
    data_transicao: str


@dataclass(frozen=True)
class Recorte:
    """Quais chamados o serviço vigia; `software` é o valor do campo Software do Jira."""

    projeto: str
    software: str
    so_chaves: tuple[str, ...] = ()


def minutos_da_janela(ultimo_ok: datetime | None, agora: datetime) -> int:
    if ultimo_ok is None:
        return JANELA_INICIAL_MIN
    return max(math.ceil((agora - ultimo_ok).total_seconds() / 60) + FOLGA_JANELA_MIN, FOLGA_JANELA_MIN)


def jql(recorte: Recorte, minutos: int) -> str:
    filtro = f" AND key in ({', '.join(recorte.so_chaves)})" if recorte.so_chaves else ""
    return (f'project = {recorte.projeto} AND "Software" = "{recorte.software}" '
            f'AND status changed to "{STATUS_TESTE}" after "-{minutos}m" '
            f'AND status = "{STATUS_TESTE}"{filtro} ORDER BY updated ASC')


def _data(texto: str) -> datetime:
    return datetime.fromisoformat(texto)


def ultima_transicao(historico: list[dict], status: str) -> str | None:
    datas = [entrada["created"] for entrada in historico for item in entrada.get("items", [])
             if item.get("field") == "status" and (item.get("toString") or "").casefold() == status.casefold()]
    return max(datas, key=_data) if datas else None


def _com_transicao(jira, chave: str) -> Pendente | None:
    data = ultima_transicao(jira.changelog(chave), STATUS_TESTE)
    return None if data is None else Pendente(chave, data)


def pendentes(jira, historico: HistoricoDeCiclos, revisoes: Revisoes, agora: datetime,
              recorte: Recorte) -> list[Pendente]:
    minutos = minutos_da_janela(historico.inicio_da_janela(), agora)
    chamados = jira.buscar(jql(recorte, minutos), ["summary"])
    candidatos = (_com_transicao(jira, chamado["key"]) for chamado in chamados)
    return [candidato for candidato in candidatos
            if candidato and not revisoes.ja_feita(candidato.chave, candidato.data_transicao)]
