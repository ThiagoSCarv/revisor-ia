import sqlite3
from threading import Timer

import pytest

from revisor_ia import esquema

CRIAR = ("CREATE TABLE itens (id INTEGER PRIMARY KEY)",)
ACRESCENTAR_NOME = ("ALTER TABLE itens ADD COLUMN nome TEXT",)


def _versao(conexao: sqlite3.Connection) -> int:
    return conexao.execute("PRAGMA user_version").fetchone()[0]


def _colunas(conexao: sqlite3.Connection) -> list[str]:
    return [coluna[1] for coluna in conexao.execute("PRAGMA table_info(itens)")]


def test_aplica_so_as_migracoes_que_faltam_e_mantem_os_dados():
    conexao = sqlite3.connect(":memory:")
    esquema.migrar(conexao, (CRIAR,))
    with conexao:
        conexao.execute("INSERT INTO itens (id) VALUES (7)")
    esquema.migrar(conexao, (CRIAR, ACRESCENTAR_NOME))
    assert _versao(conexao) == 2 and _colunas(conexao) == ["id", "nome"]
    assert conexao.execute("SELECT id, nome FROM itens").fetchall() == [(7, None)]


def test_abrir_cria_o_banco_novo_na_versao_atual():
    assert _versao(esquema.abrir(":memory:")) == len(esquema.MIGRACOES)


def test_abrir_adota_o_banco_anterior_as_migracoes_sem_perder_dados(tmp_path):
    caminho = str(tmp_path / "revisor.sqlite")
    antigo = sqlite3.connect(caminho)
    esquema.migrar(antigo, (esquema.ESQUEMA_INICIAL,))
    with antigo:
        antigo.execute("INSERT INTO limites (chave, quando) VALUES ('PROJ-1', '2026-12-14')")
        antigo.execute("PRAGMA user_version = 0")
    antigo.close()
    reaberto = esquema.abrir(caminho)
    assert _versao(reaberto) == len(esquema.MIGRACOES)
    assert reaberto.execute("SELECT chave FROM limites").fetchone()["chave"] == "PROJ-1"


def test_migracao_que_falha_deixa_o_banco_como_estava():
    conexao = sqlite3.connect(":memory:")
    esquema.migrar(conexao, (CRIAR,))
    with pytest.raises(sqlite3.OperationalError):
        esquema.migrar(conexao, (CRIAR, (*ACRESCENTAR_NOME, "ALTER TABLE inexistente ADD COLUMN nome TEXT")))
    assert _versao(conexao) == 1 and _colunas(conexao) == ["id"]
    assert not conexao.in_transaction


def test_banco_migrado_por_outro_processo_durante_a_espera_nao_migra_de_novo(tmp_path):
    caminho = str(tmp_path / "revisor.sqlite")
    outro = sqlite3.connect(caminho, isolation_level=None, check_same_thread=False)
    outro.execute("BEGIN IMMEDIATE")
    outro.execute(CRIAR[0])
    outro.execute("PRAGMA user_version = 1")
    conexao = sqlite3.connect(caminho)
    libera = Timer(0.2, outro.execute, ("COMMIT",))
    libera.start()
    esquema.migrar(conexao, (CRIAR,))
    libera.join()
    assert _versao(conexao) == 1 and _colunas(conexao) == ["id"]
