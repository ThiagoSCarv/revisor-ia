import json
import sqlite3
from datetime import date

import pytest

from revisor_ia.capa import Capa
from revisor_ia.constantes import Modo, Resultado
from revisor_ia.esquema import abrir
from revisor_ia.modelos import Metricas
from revisor_ia.passagem_do_pdf import PassagemDoPdf
from revisor_ia.pdfs import Pdfs, RegistroPdf
from revisor_ia.preparador import Preparo
from revisor_ia.tentativas import TentativasDoChamado
from revisor_ia.texto_do_cliente import TextoDoCliente
from revisor_ia.vigia import Pendente

TEXTO = TextoDoCliente("Título", ("mudou",), "Vendas", ())
PREPARO = Preparo("feature/PROJ-1", [], "h" * 40, "m" * 40, Modo.COMPLETA, None, "diff", ["a"], [], [], "mapa")


@pytest.fixture
def conexao():
    return abrir(":memory:")


def gravados(conexao):
    return [tuple(linha) for linha in
            conexao.execute("SELECT chave, data_transicao, commit_descrito, resultado, texto_json, custo_usd FROM pdfs")]


def test_registra_o_pdf_e_reconhece_so_a_mesma_passagem(conexao):
    pdfs = Pdfs(conexao)
    pdfs.registrar(RegistroPdf("PROJ-1", "d1", "ok", "abc", TEXTO, Metricas(custo_usd=0.4)))
    assert gravados(conexao) == [
        ("PROJ-1", "d1", "abc", "ok", json.dumps(TEXTO.para_dict(), ensure_ascii=False), 0.4)]
    assert (pdfs.ja_feita("PROJ-1", "d1"), pdfs.ja_feita("PROJ-1", "d2"), pdfs.ja_feita("PROJ-2", "d1")) == \
           (True, False, False)


def test_a_mesma_passagem_nao_e_gravada_duas_vezes(conexao):
    pdfs = Pdfs(conexao)
    pdfs.registrar(RegistroPdf("PROJ-1", "d1", "ok"))
    with pytest.raises(sqlite3.IntegrityError):
        pdfs.registrar(RegistroPdf("PROJ-1", "d1", "ok"))


def test_banco_ja_na_versao_1_ganha_a_tabela_sem_perder_as_revisoes(tmp_path):
    caminho = str(tmp_path / "revisor.sqlite")
    antigo = abrir(caminho)
    with antigo:
        antigo.execute("DROP TABLE pdfs")
        antigo.execute("INSERT INTO revisoes (chave, data_transicao, resultado, criado_em) VALUES ('PROJ-1', 'd', 'ok', 'x')")
        antigo.execute("PRAGMA user_version = 1")
    antigo.close()
    reaberto = abrir(caminho)
    assert gravados(reaberto) == []
    assert reaberto.execute("SELECT COUNT(*) FROM revisoes").fetchone()[0] == 1


def test_passagem_concluida_leva_o_commit_o_texto_e_o_custo(conexao, caplog):
    caplog.set_level("INFO")
    passagem = PassagemDoPdf(Pdfs(conexao), Pendente("PROJ-1", "d1"))
    passagem.preparada(PREPARO)
    passagem.concluir(Resultado.OK, TEXTO, Metricas(custo_usd=0.4))
    [(chave, data, commit, resultado, _, custo)] = gravados(conexao)
    assert (chave, data, commit, resultado, custo) == ("PROJ-1", "d1", "h" * 40, "ok", 0.4)
    assert caplog.messages == ["PDF de PROJ-1: ok"]


def test_capa_leva_o_dia_da_transicao_no_fuso_do_jira(conexao):
    passagem = PassagemDoPdf(Pdfs(conexao), Pendente("PROJ-1", "2026-12-14T23:30:00.000-0300"))
    assert passagem.capa(sombra=True) == Capa("PROJ-1", True, date(2026, 12, 14))


def test_desistencia_grava_so_o_erro_repetido(conexao):
    passagem = PassagemDoPdf(Pdfs(conexao), Pendente("PROJ-1", "d1"))
    passagem.preparada(PREPARO)
    passagem.desistir()
    assert gravados(conexao) == [("PROJ-1", "d1", None, "erro_repetido", None, 0.0)]


def test_falha_do_pdf_conta_pela_propria_passagem(conexao):
    tentativas = TentativasDoChamado(conexao)
    tentativas.contar("PROJ-1", "d0", "revisão")
    passagem = PassagemDoPdf(Pdfs(conexao), Pendente("PROJ-1", "d1"))
    assert [passagem.contar_falha(tentativas, ValueError("x")) for _ in range(2)] == [1, 2]
