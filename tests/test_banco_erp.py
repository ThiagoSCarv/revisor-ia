import sqlite3
import ssl

import pytest

from conftest import config_teste
from revisor_ia import banco_erp
from revisor_ia.banco_erp import (BancoErp, ExclusaoDivergente, LinhaVersao, SemLinhaDaMaster, VersaoAlheia,
                                  conectar_pymysql)


class _Cursor:
    def __init__(self, cursor, conexao):
        self._cursor = cursor
        self._conexao = conexao

    def execute(self, sql, parametros=()):
        e_delete = sql.lstrip().upper().startswith("DELETE")
        if e_delete:
            self._conexao.sqls_delete.append(sql)
            if self._conexao.antes_do_delete:
                self._conexao.antes_do_delete()
        resultado = self._cursor.execute(sql, parametros)
        if e_delete and self._conexao.falhar_no_delete:
            raise sqlite3.OperationalError("falha simulada no DELETE")
        return resultado

    def __getattr__(self, nome):
        return getattr(self._cursor, nome)


class _ConexaoCompartilhada:
    """Uma conexão sqlite em memória que sobrevive ao close() do BancoErp."""

    def __init__(self, con, falhar_no_delete=False, antes_do_delete=None):
        self._con = con
        self.falhar_no_delete = falhar_no_delete
        self.antes_do_delete = antes_do_delete
        self.sqls_delete = []
        self.rollbacks = 0
        self.commits = 0
        self.fechamentos = 0

    def cursor(self):
        return _Cursor(self._con.cursor(), self)

    def commit(self):
        self.commits += 1
        self._con.commit()

    def rollback(self):
        self.rollbacks += 1
        self._con.rollback()

    def close(self):
        self.fechamentos += 1


def _banco(*linhas, falhar_no_delete=False):
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE CF_VERSAO_ERP (ID_VERSAO_ERP INTEGER PRIMARY KEY, VERSAO TEXT, DATA_ATUALIZACAO TEXT)")
    for id_versao, versao in linhas:
        _inserir(con, id_versao, versao)
    con.commit()
    conexao = _ConexaoCompartilhada(con, falhar_no_delete)
    return BancoErp(lambda: conexao, marcador="?"), con, conexao


def _inserir(con, id_versao, versao):
    con.execute("INSERT INTO CF_VERSAO_ERP VALUES (?, ?, ?)", (id_versao, versao, f"2026-12-{id_versao:02d} 10:00:00"))


def _ids(con):
    return [linha[0] for linha in con.execute("SELECT ID_VERSAO_ERP FROM CF_VERSAO_ERP ORDER BY ID_VERSAO_ERP")]


def test_excluir_acima_da_master_apaga_as_linhas_da_branch():
    banco, con, conexao = _banco((10, "206.1"), (11, "206.2"), (12, "207.0"))

    excluidas = banco.excluir_acima_de("206.1")

    assert [linha.id for linha in excluidas] == [11, 12]
    assert excluidas[0] == LinhaVersao(11, "206.2", "2026-12-11 10:00:00")
    assert banco.versao_atual() == "206.1"
    assert _ids(con) == [10]
    assert conexao.commits == 1
    (sql_delete,) = conexao.sqls_delete
    assert "SELECT" not in sql_delete.upper()


def test_versao_atual_e_a_da_linha_de_maior_id_e_nao_a_maior_string():
    banco, _, _ = _banco((1, "99.9"), (2, "100.0"))
    assert banco.versao_atual() == "100.0"


def test_versao_atual_com_tabela_vazia_devolve_vazio():
    banco, _, _ = _banco()
    assert banco.versao_atual() == ""


def test_versao_repetida_usa_a_maior_linha_dela():
    banco, con, _ = _banco((5, "206.1"), (9, "206.1"), (10, "207.0"))

    excluidas = banco.excluir_acima_de("206.1")

    assert [linha.id for linha in excluidas] == [10]
    assert _ids(con) == [5, 9]


def test_linhas_acima_de_so_lista_sem_apagar():
    banco, con, conexao = _banco((5, "206.1"), (9, "206.1"), (10, "207.0"), (11, "207.1"))

    assert [linha.id for linha in banco.linhas_acima_de("206.1")] == [10, 11]
    assert _ids(con) == [5, 9, 10, 11]
    assert conexao.commits == 0


def test_nada_acima_da_master_nao_apaga_nada():
    banco, con, conexao = _banco((10, "206.1"))
    assert banco.excluir_acima_de("206.1") == []
    assert _ids(con) == [10]
    assert conexao.sqls_delete == []


def test_sem_linha_da_master_levanta_e_nao_apaga():
    banco, con, conexao = _banco((10, "206.2"), (11, "207.0"))

    with pytest.raises(SemLinhaDaMaster):
        banco.excluir_acima_de("206.1")
    with pytest.raises(SemLinhaDaMaster):
        banco.linhas_acima_de("206.1")

    assert _ids(con) == [10, 11]
    assert conexao.commits == 0
    assert conexao.sqls_delete == []


def test_erro_no_delete_faz_rollback_e_propaga():
    banco, con, conexao = _banco((10, "206.1"), (11, "206.2"), (12, "207.0"), falhar_no_delete=True)

    with pytest.raises(sqlite3.OperationalError, match="falha simulada"):
        banco.excluir_acima_de("206.1")

    assert conexao.rollbacks == 1
    assert conexao.commits == 0
    assert _ids(con) == [10, 11, 12]
    assert conexao.fechamentos >= 1


def test_rollback_que_falha_nao_esconde_o_erro_original():
    banco, _, conexao = _banco((10, "206.1"), (11, "206.2"), falhar_no_delete=True)

    def rollback_quebrado():
        conexao.rollbacks += 1
        raise sqlite3.OperationalError("conexão perdida no rollback")

    conexao.rollback = rollback_quebrado

    with pytest.raises(sqlite3.OperationalError, match="falha simulada no DELETE"):
        banco.excluir_acima_de("206.1")

    assert conexao.rollbacks == 1
    assert conexao.commits == 0
    assert conexao.fechamentos == 1


def test_delete_que_apagaria_linha_nao_listada_desfaz():
    banco, con, conexao = _banco((10, "206.1"), (11, "206.2"))
    conexao.antes_do_delete = lambda: _inserir(con, 12, "207.0")  # outro ERP gravou entre a lista e o DELETE

    with pytest.raises(ExclusaoDivergente):
        banco.excluir_acima_de("206.1")

    assert conexao.rollbacks == 1
    assert conexao.commits == 0
    assert _ids(con) == [10, 11]


def test_excluir_com_permitidas_apaga_quando_todas_sao_da_branch():
    banco, con, conexao = _banco((10, "206.1"), (11, "206.2"), (12, "206.3"))

    excluidas = banco.excluir_acima_de("206.1", permitidas={"206.2", "206.3"})

    assert [linha.versao for linha in excluidas] == ["206.2", "206.3"]
    assert _ids(con) == [10]
    assert conexao.commits == 1


def test_excluir_com_versao_alheia_nao_apaga_nada_e_desfaz():
    banco, con, conexao = _banco((10, "206.1"), (11, "206.2"), (12, "207.3"), (13, "207.4"), (14, "207.3"))

    with pytest.raises(VersaoAlheia) as erro:
        banco.excluir_acima_de("206.1", permitidas={"206.2", "206.3"})

    assert erro.value.versoes == ["207.3", "207.4"]  # na ordem das linhas, sem repetir
    assert "207.3" in str(erro.value)
    assert _ids(con) == [10, 11, 12, 13, 14]
    assert conexao.sqls_delete == []
    assert conexao.rollbacks == 1 and conexao.commits == 0
    assert conexao.fechamentos == 1  # uma conexão só, fechada mesmo com o erro


def test_com_permitidas_linha_gravada_depois_da_lista_fica():
    banco, con, conexao = _banco((10, "206.1"), (11, "206.2"))
    conexao.antes_do_delete = lambda: _inserir(con, 12, "207.3")  # outro ERP gravou entre a lista e o DELETE

    excluidas = banco.excluir_acima_de("206.1", permitidas={"206.2"})

    assert [linha.id for linha in excluidas] == [11]
    assert _ids(con) == [10, 12]
    assert conexao.commits == 1


def test_com_permitidas_linha_trocada_entre_a_lista_e_o_delete_desfaz():
    banco, con, conexao = _banco((10, "206.1"), (11, "206.2"), (12, "206.3"))

    def trocar():
        con.execute("DELETE FROM CF_VERSAO_ERP WHERE ID_VERSAO_ERP = 12")
        _inserir(con, 13, "207.3")

    conexao.antes_do_delete = trocar

    with pytest.raises(ExclusaoDivergente):
        banco.excluir_acima_de("206.1", permitidas={"206.2", "206.3"})

    assert conexao.rollbacks == 1 and conexao.commits == 0
    assert "ID_VERSAO_ERP <=" in conexao.sqls_delete[0]  # o DELETE ficou no intervalo listado
    assert _ids(con) == [10, 11, 12]  # o rollback também desfaz a troca feita na mesma conexão sqlite


def test_conexao_e_fechada_depois_de_cada_operacao():
    banco, _, conexao = _banco((10, "206.1"), (11, "206.2"))
    banco.versao_atual()
    banco.linhas_acima_de("206.1")
    banco.excluir_acima_de("206.1")
    assert conexao.fechamentos == 3


CONFIG_BANCO = config_teste(
    banco_host="banco.teste", banco_porta=3307, banco_schema="erp",
    banco_usuario="escrita", banco_senha="senha-escrita-1",
    banco_leitura_usuario="leitura", banco_leitura_senha="senha-leitura-2",
)


def _capturar_connect(monkeypatch):
    chamadas = []
    monkeypatch.setattr(banco_erp.pymysql, "connect", lambda **kwargs: chamadas.append(kwargs) or "conexao")
    return chamadas


def test_conectar_pymysql_usa_o_usuario_de_escrita_com_tls_obrigatorio(monkeypatch):
    chamadas = _capturar_connect(monkeypatch)

    conectar = conectar_pymysql(CONFIG_BANCO)
    assert chamadas == []
    assert conectar() == "conexao"

    (kwargs,) = chamadas
    assert kwargs["host"] == "banco.teste"
    assert kwargs["port"] == 3307
    assert kwargs["database"] == "erp"
    assert kwargs["user"] == "escrita"
    assert kwargs["password"] == "senha-escrita-1"
    assert kwargs["autocommit"] is False
    assert kwargs["read_timeout"] == 60
    assert kwargs["write_timeout"] == 60
    assert "ssl_disabled" not in kwargs
    contexto = kwargs["ssl"]
    assert isinstance(contexto, ssl.SSLContext)
    assert contexto.verify_mode == ssl.CERT_NONE
    assert contexto.check_hostname is False


def test_conectar_pymysql_de_leitura_usa_o_usuario_de_leitura(monkeypatch):
    chamadas = _capturar_connect(monkeypatch)

    conectar_pymysql(CONFIG_BANCO, leitura=True)()

    (kwargs,) = chamadas
    assert kwargs["user"] == "leitura"
    assert kwargs["password"] == "senha-leitura-2"
    assert isinstance(kwargs["ssl"], ssl.SSLContext)
