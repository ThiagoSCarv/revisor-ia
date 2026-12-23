"""De onde vêm as revisões. Só este módulo conhece o banco, e só `fonte_de` escolhe qual é."""
import importlib
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Protocol, Sequence

from .configuracao import ConexaoPostgres, Configuracao

LIMITE_S = 5
CONSULTA = ("SELECT id, chave, branch, modo, resultado, saida_json, custo_usd, duracao_ms, criado_em "
            "FROM revisoes ORDER BY id")
OPCOES_POSTGRES = f"-c default_transaction_read_only=on -c statement_timeout={LIMITE_S * 1000}"


class FonteIndisponivel(Exception):
    """A mensagem vai para o log: leva o tipo do erro, nunca o texto, que pode ter host, usuário ou senha."""


@dataclass(frozen=True)
class RevisaoGravada:
    id: int
    chave: str
    branch: str | None
    modo: str | None
    resultado: str
    saida_json: str | None
    custo_usd: float | None
    duracao_ms: int | None
    criado_em: str

    @classmethod
    def de_linha(cls, linha: Sequence[Any]) -> "RevisaoGravada":
        """O PostgreSQL pode devolver JSON, decimal e data já convertidos; o SQLite devolve texto e número."""
        identificador, chave, branch, modo, resultado, saida, custo, duracao, criado_em = linha
        return cls(identificador, chave, branch, modo, resultado, _texto_json(saida),
                   None if custo is None else float(custo), duracao, str(criado_em))


def _texto_json(saida: Any) -> str | None:
    return saida if saida is None or isinstance(saida, str) else json.dumps(saida)


class Fonte(Protocol):
    def revisoes(self) -> list[RevisaoGravada]: ...


class FonteSqlite:
    def __init__(self, caminho: str):
        self._caminho = caminho

    def revisoes(self) -> list[RevisaoGravada]:
        try:
            return _lidas(conexao_somente_leitura(self._caminho))
        except sqlite3.Error as erro:
            raise FonteIndisponivel(f"SQLite: {type(erro).__name__}") from None


def conexao_somente_leitura(caminho: str) -> sqlite3.Connection:
    endereco = Path(caminho).absolute().as_uri()
    return sqlite3.connect(f"{endereco}?mode=ro", uri=True, timeout=LIMITE_S)


class FontePostgres:
    def __init__(self, conexao: ConexaoPostgres, conector: Callable[..., Any] | None = None):
        self._conexao = conexao
        self._conector = conector or _conectar_com_psycopg

    def revisoes(self) -> list[RevisaoGravada]:
        try:
            return _lidas(self._aberta())
        except Exception as erro:
            raise FonteIndisponivel(f"PostgreSQL: {type(erro).__name__}") from None

    def _aberta(self) -> Any:
        dados = self._conexao
        return self._conector(host=dados.host, port=dados.porta, dbname=dados.banco, user=dados.usuario,
                              password=dados.senha, connect_timeout=LIMITE_S, options=OPCOES_POSTGRES)


def _conectar_com_psycopg(**opcoes: Any) -> Any:
    return importlib.import_module("psycopg").connect(**opcoes)


def _lidas(conexao: Any) -> list[RevisaoGravada]:
    with closing(conexao):
        return [RevisaoGravada.de_linha(linha) for linha in conexao.execute(CONSULTA).fetchall()]


def fonte_de(configuracao: Configuracao) -> Fonte:
    banco = configuracao.banco
    if isinstance(banco, ConexaoPostgres):
        return FontePostgres(banco)
    return FonteSqlite(banco)
