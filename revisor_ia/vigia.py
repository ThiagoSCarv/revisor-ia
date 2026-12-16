import math
from dataclasses import dataclass
from datetime import datetime

from .config import FOLGA_JANELA_MIN, JANELA_INICIAL_MIN, STATUS_TESTE


@dataclass(frozen=True)
class Pendente:
    chave: str
    data_transicao: str


def minutos_da_janela(ultimo_ok: datetime | None, agora: datetime) -> int:
    if ultimo_ok is None:
        return JANELA_INICIAL_MIN
    return max(math.ceil((agora - ultimo_ok).total_seconds() / 60) + FOLGA_JANELA_MIN, FOLGA_JANELA_MIN)


def jql(projeto: str, minutos: int, so_chaves: tuple[str, ...] = ()) -> str:
    filtro = f" AND key in ({', '.join(so_chaves)})" if so_chaves else ""
    return (f'project = {projeto} AND status changed to "{STATUS_TESTE}" after "-{minutos}m" '
            f'AND status = "{STATUS_TESTE}"{filtro} ORDER BY updated ASC')


def _data(texto: str) -> datetime:
    return datetime.fromisoformat(texto)


def ultima_transicao(historico: list[dict], status: str) -> str | None:
    datas = [entrada["created"] for entrada in historico for item in entrada.get("items", [])
             if item.get("field") == "status" and (item.get("toString") or "").casefold() == status.casefold()]
    return max(datas, key=_data) if datas else None


def pendentes(jira, banco, agora: datetime, projeto: str, so_chaves: tuple[str, ...] = ()) -> list[Pendente]:
    minutos = minutos_da_janela(banco.inicio_da_janela(), agora)
    encontrados = []
    for chamado in jira.buscar(jql(projeto, minutos, so_chaves), ["summary"]):
        chave = chamado["key"]
        data = ultima_transicao(jira.changelog(chave), STATUS_TESTE)
        if data is None or banco.rodada_fechada(chave, data):
            continue
        encontrados.append(Pendente(chave, data))
    return encontrados
