"""Abre o arquivo do SQLite e garante as tabelas."""
import sqlite3

ESQUEMA = """
CREATE TABLE IF NOT EXISTS ciclos (
    id INTEGER PRIMARY KEY,
    inicio TEXT NOT NULL,
    fim TEXT NOT NULL,
    ok INTEGER NOT NULL
);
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
);
CREATE TABLE IF NOT EXISTS limites (
    id INTEGER PRIMARY KEY,
    chave TEXT NOT NULL,
    quando TEXT NOT NULL,
    mensagem TEXT
);
CREATE TABLE IF NOT EXISTS tentativas (
    chave TEXT NOT NULL,
    data_transicao TEXT NOT NULL,
    quantidade INTEGER NOT NULL,
    ultimo_erro TEXT,
    PRIMARY KEY (chave, data_transicao)
);
CREATE TABLE IF NOT EXISTS avaliacoes (
    revisao_id INTEGER NOT NULL,
    indice INTEGER NOT NULL,
    certo INTEGER NOT NULL,
    PRIMARY KEY (revisao_id, indice)
);
"""


def abrir(caminho: str) -> sqlite3.Connection:
    conexao = sqlite3.connect(caminho)
    conexao.row_factory = sqlite3.Row
    conexao.executescript(ESQUEMA)
    return conexao
