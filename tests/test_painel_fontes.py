import ast
import datetime as dt
import json
import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest

from painel.configuracao import ConexaoPostgres, Configuracao, ConfiguracaoInvalida
from painel.fontes import (
    CONSULTA,
    FonteIndisponivel,
    FontePostgres,
    FonteSqlite,
    RevisaoGravada,
    conexao_somente_leitura,
    fonte_de,
)
from revisor_ia.esquema import ESQUEMA

RAIZ = Path(__file__).resolve().parent.parent
SENHA = "senha-de-teste"
HOST = "banco.exemplo.invalid"
CONEXAO = ConexaoPostgres(HOST, 5432, "revisor", "leitor", SENHA)
AMBIENTE_POSTGRES = {"REVISOR_DB_HOST": HOST, "REVISOR_DB_PORTA": "5432", "REVISOR_DB_BANCO": "revisor",
                     "REVISOR_DB_USUARIO": "leitor", "REVISOR_DB_SENHA": SENHA}
LINHA = (1, "PROJ-1", "feature/x", "completa", "ok", '{"achados": []}', 4.0, 60000, "2026-12-22T10:00:00+00:00")


@pytest.fixture
def arquivo(tmp_path):
    caminho = tmp_path / "revisor #1.sqlite"
    conexao = sqlite3.connect(caminho)
    conexao.executescript(ESQUEMA)
    conexao.execute("INSERT INTO revisoes (id, chave, branch, modo, resultado, saida_json, custo_usd, duracao_ms, "
                    "criado_em, data_transicao) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'ontem')", LINHA)
    conexao.commit()
    conexao.close()
    return caminho


class ConexaoFalsa:
    def __init__(self, linhas=(), erro=None):
        self.linhas, self.erro = linhas, erro
        self.consultas, self.fechada = [], False

    def execute(self, consulta):
        self.consultas.append(consulta)
        if self.erro:
            raise self.erro
        return self

    def fetchall(self):
        return list(self.linhas)

    def close(self):
        self.fechada = True


def test_sqlite_devolve_as_linhas_gravadas(arquivo):
    assert FonteSqlite(str(arquivo)).revisoes() == [RevisaoGravada(*LINHA)]


def test_sqlite_ausente_e_fonte_indisponivel_e_nao_cria_o_arquivo(tmp_path):
    caminho = tmp_path / "nao-existe.sqlite"
    with pytest.raises(FonteIndisponivel):
        FonteSqlite(str(caminho)).revisoes()
    assert not caminho.exists()


def test_sqlite_sem_a_tabela_e_fonte_indisponivel(tmp_path):
    caminho = tmp_path / "vazio.sqlite"
    sqlite3.connect(caminho).close()
    with pytest.raises(FonteIndisponivel):
        FonteSqlite(str(caminho)).revisoes()


def test_sqlite_recusa_escrita(arquivo):
    conexao = conexao_somente_leitura(str(arquivo))
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        conexao.execute("DELETE FROM revisoes")
    conexao.close()


def test_sqlite_libera_o_arquivo_depois_da_leitura(arquivo):
    FonteSqlite(str(arquivo)).revisoes()
    arquivo.unlink()
    assert not arquivo.exists()


def test_postgres_recebe_a_mesma_consulta_e_fecha_a_conexao():
    conexao = ConexaoFalsa([LINHA])
    assert FontePostgres(CONEXAO, lambda **_: conexao).revisoes() == [RevisaoGravada(*LINHA)]
    assert conexao.consultas == [CONSULTA]
    assert conexao.fechada


def test_postgres_abre_somente_leitura_e_com_limite_de_5_segundos():
    recebidos = {}

    def conector(**opcoes):
        recebidos.update(opcoes)
        return ConexaoFalsa()

    FontePostgres(CONEXAO, conector).revisoes()
    assert recebidos == {"host": HOST, "port": 5432, "dbname": "revisor", "user": "leitor", "password": SENHA,
                         "connect_timeout": 5,
                         "options": "-c default_transaction_read_only=on -c statement_timeout=5000"}


def test_postgres_converte_os_tipos_nativos_do_banco():
    quando = dt.datetime(2026, 12, 22, 10, tzinfo=dt.timezone.utc)
    nativa = (1, "PROJ-1", None, None, "ok", {"achados": []}, Decimal("4.0"), None, quando)
    [revisao] = FontePostgres(CONEXAO, lambda **_: ConexaoFalsa([nativa])).revisoes()
    assert dt.datetime.fromisoformat(revisao.criado_em) == quando
    assert json.loads(revisao.saida_json) == {"achados": []}
    assert isinstance(revisao.custo_usd, float)


def test_postgres_com_erro_na_consulta_fecha_a_conexao_e_nao_mostra_credencial():
    conexao = ConexaoFalsa(erro=RuntimeError(f"falha em {HOST} com leitor e {SENHA}"))
    with pytest.raises(FonteIndisponivel) as erro:
        FontePostgres(CONEXAO, lambda **_: conexao).revisoes()
    assert conexao.fechada
    assert not any(dado in str(erro.value) for dado in (HOST, "leitor", SENHA))
    assert erro.value.__suppress_context__


def test_postgres_que_recusa_a_conexao_nao_mostra_credencial():
    def conector(**_):
        raise OSError(f"{HOST} recusou leitor:{SENHA}")

    with pytest.raises(FonteIndisponivel) as erro:
        FontePostgres(CONEXAO, conector).revisoes()
    assert not any(dado in str(erro.value) for dado in (HOST, "leitor", SENHA))


def test_representacao_da_conexao_nao_mostra_dado_do_banco():
    texto = repr(Configuracao.de_ambiente(AMBIENTE_POSTGRES))
    assert not any(dado in texto for dado in (HOST, "leitor", SENHA))


def test_consulta_so_le_a_tabela_de_revisoes():
    assert CONSULTA == ("SELECT id, chave, branch, modo, resultado, saida_json, custo_usd, duracao_ms, criado_em "
                        "FROM revisoes ORDER BY id")


def test_fonte_padrao_e_o_postgres():
    assert isinstance(fonte_de(Configuracao.de_ambiente(AMBIENTE_POSTGRES)), FontePostgres)


def test_so_a_configuracao_troca_para_o_sqlite(arquivo):
    configuracao = Configuracao.de_ambiente({"PAINEL_FONTE": "sqlite", "PAINEL_SQLITE": str(arquivo)})
    assert fonte_de(configuracao).revisoes() == [RevisaoGravada(*LINHA)]


def test_padroes_da_configuracao():
    configuracao = Configuracao.de_ambiente({"PAINEL_FONTE": "sqlite"})
    assert configuracao == Configuracao(
        banco="/dados/revisor.sqlite", porta=8090, dolares_por_ponto=20.0,
        zera_em=dt.datetime(2026, 12, 27, 18, tzinfo=dt.timezone.utc), le_limite=False)


@pytest.mark.parametrize(("valor", "ligada"), [("true", True), ("false", False), ("", False), ("sim", False)])
def test_leitura_do_limite_so_liga_com_true(valor, ligada):
    configuracao = Configuracao.de_ambiente({"PAINEL_FONTE": "sqlite", "PAINEL_LER_LIMITE": valor})
    assert configuracao.le_limite is ligada


@pytest.mark.parametrize("variavel", AMBIENTE_POSTGRES)
def test_variavel_do_postgres_ausente_e_citada_pelo_nome(variavel):
    ambiente = {**AMBIENTE_POSTGRES, variavel: ""}
    with pytest.raises(ConfiguracaoInvalida, match=variavel):
        Configuracao.de_ambiente(ambiente)


@pytest.mark.parametrize(("variavel", "valor"), [
    ("PAINEL_FONTE", "mysql"), ("PAINEL_PORTA", "abc"), ("PAINEL_PORTA", "70000"),
    ("PAINEL_DOLARES_POR_PONTO", "0"), ("PAINEL_DOLARES_POR_PONTO", "nan"), ("PAINEL_DOLARES_POR_PONTO", "inf"),
    ("PAINEL_ZERA_EM", "domingo"),
])
def test_valor_invalido_e_erro_que_cita_a_variavel(variavel, valor):
    with pytest.raises(ConfiguracaoInvalida, match=variavel):
        Configuracao.de_ambiente({"PAINEL_FONTE": "sqlite", variavel: valor})


def test_porta_invalida_do_postgres_cita_a_variavel():
    with pytest.raises(ConfiguracaoInvalida, match="REVISOR_DB_PORTA"):
        Configuracao.de_ambiente({**AMBIENTE_POSTGRES, "REVISOR_DB_PORTA": "x"})


def _importados(arquivo):
    for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
        if isinstance(no, ast.Import):
            yield from (nome.name for nome in no.names)
        if isinstance(no, ast.ImportFrom):
            yield no.module or ""


def test_painel_nao_importa_o_servico():
    modulos = list((RAIZ / "painel").glob("*.py"))
    assert modulos
    assert not [nome for modulo in modulos for nome in _importados(modulo) if nome.startswith("revisor_ia")]
