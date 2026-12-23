"""Abre o arquivo do SQLite e aplica as migrações que faltam.

Para mudar uma tabela, acrescente uma migração no fim de `MIGRACOES`: um grupo de comandos SQL, cada comando em um
texto. A posição na lista é a versão do banco, guardada em `PRAGMA user_version`. Nunca altere, remova ou mude de lugar
uma migração já publicada: os bancos que já a aplicaram não a rodam de novo.
"""
import sqlite3
from itertools import chain

# O `IF NOT EXISTS` só é necessário aqui: os bancos criados antes das migrações têm as tabelas, mas estão na versão 0.
ESQUEMA_INICIAL = (
    """
CREATE TABLE IF NOT EXISTS ciclos (
    id INTEGER PRIMARY KEY,
    inicio TEXT NOT NULL,
    fim TEXT NOT NULL,
    ok INTEGER NOT NULL
)""",
    """
CREATE TABLE IF NOT EXISTS revisoes (
    id INTEGER PRIMARY KEY,
    chave TEXT NOT NULL,
    data_transicao TEXT NOT NULL,
    branch TEXT,
    commit_revisado TEXT,
    merge_base TEXT,
    modo TEXT,
    resultado TEXT NOT NULL,
    saida_json TEXT,
    custo_usd REAL,
    tokens_entrada INTEGER,
    tokens_saida INTEGER,
    tokens_cache_leitura INTEGER,
    tokens_cache_gravacao INTEGER,
    passos INTEGER,
    duracao_ms INTEGER,
    criado_em TEXT NOT NULL,
    UNIQUE (chave, data_transicao)
)""",
    """
CREATE TABLE IF NOT EXISTS limites (
    id INTEGER PRIMARY KEY,
    chave TEXT NOT NULL,
    quando TEXT NOT NULL,
    mensagem TEXT
)""",
    """
CREATE TABLE IF NOT EXISTS tentativas (
    chave TEXT NOT NULL,
    data_transicao TEXT NOT NULL,
    quantidade INTEGER NOT NULL,
    ultimo_erro TEXT,
    PRIMARY KEY (chave, data_transicao)
)""",
    """
CREATE TABLE IF NOT EXISTS avaliacoes (
    revisao_id INTEGER NOT NULL,
    indice INTEGER NOT NULL,
    certo INTEGER NOT NULL,
    PRIMARY KEY (revisao_id, indice)
)""",
)
TABELA_PDFS = (
    """
CREATE TABLE pdfs (
    chave TEXT NOT NULL,
    data_transicao TEXT NOT NULL,
    commit_descrito TEXT,
    resultado TEXT NOT NULL,
    texto_json TEXT,
    custo_usd REAL,
    criado_em TEXT NOT NULL,
    PRIMARY KEY (chave, data_transicao)
)""",
)
MIGRACOES: tuple[tuple[str, ...], ...] = (ESQUEMA_INICIAL, TABELA_PDFS)


def abrir(caminho: str) -> sqlite3.Connection:
    conexao = sqlite3.connect(caminho)
    conexao.row_factory = sqlite3.Row
    migrar(conexao, MIGRACOES)
    return conexao


def migrar(conexao: sqlite3.Connection, migracoes: tuple[tuple[str, ...], ...]) -> None:
    """Aplica o que falta numa transação só: se um comando falha, o banco fica como estava."""
    if _versao(conexao) >= len(migracoes):
        return
    with conexao:
        conexao.execute("BEGIN IMMEDIATE")
        _aplicar_pendentes(conexao, migracoes)


def _aplicar_pendentes(conexao: sqlite3.Connection, migracoes: tuple[tuple[str, ...], ...]) -> None:
    # A versão é lida de novo com o banco travado: outro processo pode ter migrado durante a espera.
    for comando in chain.from_iterable(migracoes[_versao(conexao):]):
        conexao.execute(comando)
    conexao.execute(f"PRAGMA user_version = {len(migracoes)}")


def _versao(conexao: sqlite3.Connection) -> int:
    return int(conexao.execute("PRAGMA user_version").fetchone()[0])
