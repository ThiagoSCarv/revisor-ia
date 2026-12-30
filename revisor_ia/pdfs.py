"""PDFs do cliente gravados: um por ida do chamado para produção."""
import json
import sqlite3
from dataclasses import dataclass

from .modelos import SEM_METRICAS, Metricas
from .texto_do_cliente import TextoDoCliente
from .util import agora_iso

JA_FEITA = "SELECT 1 FROM pdfs WHERE chave = ? AND data_transicao = ?"
INSERIR = ("INSERT INTO pdfs (chave, data_transicao, commit_descrito, resultado, texto_json, custo_usd, criado_em) "
           "VALUES (?, ?, ?, ?, ?, ?, ?)")


@dataclass(frozen=True)
class RegistroPdf:
    """A `branch` só serve ao comentário: a tabela não a guarda."""

    chave: str
    data_transicao: str
    resultado: str
    commit: str | None = None
    texto: TextoDoCliente | None = None
    metricas: Metricas = SEM_METRICAS
    branch: str = ""


def _json_do_texto(texto: TextoDoCliente | None) -> str | None:
    return None if texto is None else json.dumps(texto.para_dict(), ensure_ascii=False)


class Pdfs:
    def __init__(self, conexao: sqlite3.Connection):
        self._conexao = conexao

    def ja_feita(self, chave: str, data_transicao: str) -> bool:
        return self._conexao.execute(JA_FEITA, (chave, data_transicao)).fetchone() is not None

    def registrar(self, registro: RegistroPdf) -> None:
        colunas = (registro.chave, registro.data_transicao, registro.commit, registro.resultado,
                   _json_do_texto(registro.texto), registro.metricas.custo_usd, agora_iso())
        with self._conexao:
            self._conexao.execute(INSERIR, colunas)
