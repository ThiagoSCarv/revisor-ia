"""Issues de um laudo gravado. O texto veio de um agente: fora do formato, o laudo inteiro fica sem contagem."""
import json
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any


class Gravidade(StrEnum):
    GRAVE = "grave"
    MEDIO = "medio"
    BAIXO = "baixo"


@dataclass(frozen=True)
class Issue:
    gravidade: Gravidade
    arquivo: str
    linha: int
    problema: str

    @classmethod
    def de_dict(cls, dados: dict) -> "Issue":
        return cls(Gravidade(dados["gravidade"]), _do_tipo(str, dados["arquivo"]), _do_tipo(int, dados["linha"]),
                   _do_tipo(str, dados["problema"]))

    def para_dict(self) -> dict:
        return asdict(self)


def issues_do_laudo(saida_json: str | None) -> list[Issue] | None:
    if saida_json is None:
        return None
    try:
        achados = _do_tipo(list, json.loads(saida_json)["achados"])
        return [Issue.de_dict(achado) for achado in achados]
    except (ValueError, TypeError, KeyError, RecursionError):
        return None


def _do_tipo(tipo: type, valor: Any) -> Any:
    if not isinstance(valor, tipo):
        raise TypeError(tipo.__name__)
    return valor
