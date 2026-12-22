import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from conftest import achado, saida, saida_revisao
from revisor_ia.banco import Banco
from revisor_ia.constantes import Modo, Resultado
from revisor_ia.dominio import SaidaRevisao
from revisor_ia.modelos import Metricas, RegistroRevisao, RevisaoAnterior

AGORA = datetime(2026, 12, 14, 13, 0, tzinfo=timezone.utc)


def test_ultimo_ciclo_ok_ignora_ciclo_com_erro():
    banco = Banco(":memory:")
    assert banco.ultimo_ciclo_ok() is None
    banco.registrar_ciclo(AGORA, AGORA, True)
    banco.registrar_ciclo(AGORA + timedelta(minutes=3), AGORA + timedelta(minutes=4), False)
    assert banco.ultimo_ciclo_ok() == AGORA


def test_inicio_da_janela_sem_ciclo_ok_usa_o_primeiro_ciclo():
    banco = Banco(":memory:")
    banco.registrar_ciclo(AGORA, AGORA, False)
    banco.registrar_ciclo(AGORA + timedelta(minutes=3), AGORA + timedelta(minutes=4), False)
    assert banco.inicio_da_janela() == AGORA


def test_inicio_da_janela_com_ciclo_ok_usa_o_ultimo_ok():
    banco = Banco(":memory:")
    banco.registrar_ciclo(AGORA, AGORA, False)
    banco.registrar_ciclo(AGORA + timedelta(minutes=3), AGORA + timedelta(minutes=4), True)
    banco.registrar_ciclo(AGORA + timedelta(minutes=6), AGORA + timedelta(minutes=7), False)
    assert banco.inicio_da_janela() == AGORA + timedelta(minutes=3)


def test_inicio_da_janela_vazio():
    assert Banco(":memory:").inicio_da_janela() is None


def test_ja_revisado_pelo_par_chave_e_data():
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "ok", saida=saida_revisao()))
    assert banco.ja_revisado("PROJ-1", "d1")
    assert not banco.ja_revisado("PROJ-1", "d2")
    assert not banco.ja_revisado("PROJ-2", "d1")


def test_ultima_revisao_base_so_considera_as_que_rodaram():
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "ok", "feature/PROJ-1", "c1", "m1", "completa",
                                            saida_revisao([achado("medio")])))
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d2", "teto_passos", commit="c2"))
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d3", "falha", commit="c3"))
    anterior = banco.ultima_revisao_base("PROJ-1")
    assert (anterior.commit, anterior.merge_base, anterior.branch) == ("c1", "m1", "feature/PROJ-1")
    assert anterior.saida.para_dict()["achados"][0]["gravidade"] == "medio"
    assert banco.ultima_revisao_base("PROJ-2") is None


def test_ultima_revisao_base_e_a_mais_recente():
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "devolvido", commit="c1", saida=saida_revisao()))
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d2", "falha", commit="c2"))
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d3", "ok", commit="c3", saida=saida_revisao()))
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d4", "teto_passos", commit="c4"))
    assert banco.ultima_revisao_base("PROJ-1").commit == "c3"


def test_devolucao_falhou_serve_de_base():
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "devolucao_falhou", commit="c1", saida=saida_revisao()))
    assert banco.ultima_revisao_base("PROJ-1").commit == "c1"


def test_registra_metricas_e_limites(monkeypatch):
    for modulo in ("revisoes", "limites"):
        monkeypatch.setattr(f"revisor_ia.{modulo}.agora_iso", lambda: "2026-12-14T13:00:00+00:00")
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "ok", saida=saida_revisao(),
                                            metricas=Metricas(custo_usd=0.5, tokens_entrada=10, passos=8)))
    banco.registrar_limite("PROJ-1", "usage limit")
    resumo = banco.resumo_mes("2026-12")
    assert resumo["total"] == 1 and resumo["custo"] == 0.5 and resumo["entrada"] == 10 and resumo["limites"] == 1


def test_tentativas_contam_por_chave_e_data():
    banco = Banco(":memory:")
    assert banco.tentativas("PROJ-1", "d1") == 0
    assert banco.contar_tentativa("PROJ-1", "d1", "RuntimeError") == 1
    assert banco.contar_tentativa("PROJ-1", "d1", "ErroGit") == 2
    assert banco.contar_tentativa("PROJ-1", "d2", "ErroGit") == 1
    assert banco.tentativas("PROJ-1", "d1") == 2
    assert banco.con.execute("SELECT ultimo_erro FROM tentativas WHERE data_transicao = 'd1'").fetchone()[0] == "ErroGit"


def test_erro_repetido_nao_serve_de_base():
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "erro_repetido"))
    assert banco.ja_revisado("PROJ-1", "d1") and banco.ultima_revisao_base("PROJ-1") is None


def test_graves_repetidos_do_mesmo_chamado_aparecem_uma_vez_pela_revisao_mais_antiga():
    banco = Banco(":memory:")
    repetido = achado("grave", arquivo="src/A.java", problema="mesmo problema")
    outro = achado("grave", arquivo="src/B.java", problema="outro problema")
    primeira = banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "devolvido", saida=saida_revisao([repetido])))
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d2", "devolvido", saida=saida_revisao([repetido, outro])))
    banco.registrar_revisao(RegistroRevisao("PROJ-2", "d1", "devolvido", saida=saida_revisao([repetido])))
    graves = banco.graves()
    assert [(g["chave"], g["achado"]["problema"]) for g in graves] == [
        ("PROJ-1", "mesmo problema"), ("PROJ-1", "outro problema"), ("PROJ-2", "mesmo problema")]
    assert graves[0]["revisao_id"] == primeira


def test_saida_gravada_volta_igual_e_na_mesma_ordem():
    banco = Banco(":memory:")
    gravada = saida([achado("grave", problema="g1"), achado("baixo")], faltando=["f1"])
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "ok", commit="c1", saida=SaidaRevisao.de_dict(gravada)))
    texto = banco.con.execute("SELECT saida_json FROM revisoes").fetchone()[0]
    assert texto == json.dumps(gravada, ensure_ascii=False)
    lida = banco.ultima_revisao_base("PROJ-1").saida.para_dict()
    assert lida == gravada and list(lida) == list(gravada)


def _linhas(banco, tabela):
    return [dict(linha) for linha in banco.con.execute(f"SELECT * FROM {tabela}")]


def test_revisao_completa_grava_cada_coluna():
    banco = Banco(":memory:")
    resposta = saida_revisao([achado("grave")])
    metricas = Metricas(custo_usd=0.5, tokens_entrada=1, tokens_saida=2, cache_leitura=3, cache_gravacao=4, passos=5,
                        duracao_ms=6)
    numero = banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", Resultado.OK, "feature/PROJ-1", "c1", "m1",
                                                     Modo.COMPLETA, resposta, metricas))
    linha, = _linhas(banco, "revisoes")
    criado_em = datetime.fromisoformat(linha.pop("criado_em"))
    assert criado_em.utcoffset() == timedelta(0) and criado_em.microsecond == 0
    assert linha == {
        "id": numero, "chave": "PROJ-1", "data_transicao": "d1", "branch": "feature/PROJ-1", "commit_revisado": "c1",
        "merge_base": "m1", "modo": "completa", "resultado": "ok",
        "saida_json": json.dumps(resposta.para_dict(), ensure_ascii=False), "custo_usd": 0.5, "tokens_entrada": 1,
        "tokens_saida": 2, "tokens_cache_leitura": 3, "tokens_cache_gravacao": 4, "passos": 5, "duracao_ms": 6}
    assert banco.ultima_revisao_base("PROJ-1") == RevisaoAnterior(numero, "ok", "feature/PROJ-1", "c1", "m1", resposta)


def test_revisao_minima_grava_nulos_e_metricas_zeradas():
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "sem_branch"))
    linha, = _linhas(banco, "revisoes")
    vazias = ("branch", "commit_revisado", "merge_base", "modo", "saida_json")
    zeradas = ("custo_usd", "tokens_entrada", "tokens_saida", "tokens_cache_leitura", "tokens_cache_gravacao",
               "passos", "duracao_ms")
    assert all(linha[coluna] is None for coluna in vazias) and all(linha[coluna] == 0 for coluna in zeradas)


def test_par_repetido_e_recusado_e_o_banco_segue_gravando():
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "sem_branch"))
    with pytest.raises(sqlite3.IntegrityError):
        banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "ok"))
    assert not banco.con.in_transaction
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d2", "sem_branch"))
    assert [linha["data_transicao"] for linha in _linhas(banco, "revisoes")] == ["d1", "d2"]


def test_ciclo_limite_e_avaliacao_gravam_cada_coluna():
    banco = Banco(":memory:")
    banco.registrar_ciclo(AGORA, AGORA + timedelta(minutes=1), False)
    banco.registrar_limite("PROJ-1", "usage limit")
    banco.registrar_avaliacao(7, 2, True)
    banco.registrar_avaliacao(7, 2, False)
    assert _linhas(banco, "ciclos") == [
        {"id": 1, "inicio": "2026-12-14T13:00:00+00:00", "fim": "2026-12-14T13:01:00+00:00", "ok": 0}]
    limite, = _linhas(banco, "limites")
    assert datetime.fromisoformat(limite.pop("quando")).utcoffset() == timedelta(0)
    assert limite == {"id": 1, "chave": "PROJ-1", "mensagem": "usage limit"}
    assert _linhas(banco, "avaliacoes") == [{"revisao_id": 7, "indice": 2, "certo": 0}]


def test_graves_trazem_indice_e_avaliacao_e_deixam_a_calibragem_de_fora():
    banco = Banco(":memory:")
    primeiro, segundo, terceiro = (achado("grave", problema=nome) for nome in ("g1", "g2", "g3"))
    banco.registrar_revisao(RegistroRevisao("PROJ-0", "d1", "sem_branch"))
    banco.registrar_revisao(RegistroRevisao("PROJ-0", "calibragem-x", "calibragem", modo="calibragem",
                                            saida=saida_revisao([achado("grave")])))
    revisao = banco.registrar_revisao(RegistroRevisao(
        "PROJ-1", "d1", "devolvido", modo="completa",
        saida=saida_revisao([achado("medio", problema="g1"), primeiro, segundo, terceiro])))
    banco.registrar_avaliacao(revisao, 1, True)
    banco.registrar_avaliacao(revisao, 2, False)
    comum = {"revisao_id": revisao, "chave": "PROJ-1"}
    assert banco.graves() == [{**comum, "indice": 1, "achado": primeiro, "certo": True},
                              {**comum, "indice": 2, "achado": segundo, "certo": False},
                              {**comum, "indice": 3, "achado": terceiro, "certo": None}]


def test_resumo_do_mes_soma_tudo_e_separa_calibragem_e_outros_meses():
    banco = Banco(":memory:")
    metricas = Metricas(custo_usd=0.5, tokens_entrada=1, tokens_saida=2, cache_leitura=3, cache_gravacao=4)
    for indice, (resultado, modo) in enumerate((("ok", "completa"), ("ok", None), ("falha", "incremental"),
                                                ("calibragem", "calibragem"), ("ok", "completa"))):
        banco.registrar_revisao(RegistroRevisao("PROJ-1", f"d{indice}", resultado, modo=modo, metricas=metricas))
    banco.registrar_limite("PROJ-1", "usage limit")
    banco.registrar_limite("PROJ-1", "usage limit")
    with banco.con:
        banco.con.execute("UPDATE revisoes SET criado_em = '2026-12-14T13:00:00+00:00'")
        banco.con.execute("UPDATE revisoes SET criado_em = '2026-11-30T23:59:59+00:00' WHERE data_transicao = 'd4'")
        banco.con.execute("UPDATE limites SET quando = '2026-12-14T13:00:00+00:00' WHERE id = 1")
        banco.con.execute("UPDATE limites SET quando = '2026-11-30T23:59:59+00:00' WHERE id = 2")
    assert banco.resumo_mes("2026-12") == {
        "total": 3, "resultados": {"ok": 2, "falha": 1}, "custo": 1.5, "entrada": 3, "saida": 6, "cache_leitura": 9,
        "cache_gravacao": 12, "limites": 1, "calibragem": {"total": 1, "custo": 0.5}}
    assert banco.resumo_mes("2025-01") == {
        "total": 0, "resultados": {}, "custo": 0, "entrada": 0, "saida": 0, "cache_leitura": 0, "cache_gravacao": 0,
        "limites": 0, "calibragem": {"total": 0, "custo": 0}}


def test_dados_continuam_ao_reabrir_o_arquivo(tmp_path):
    caminho = str(tmp_path / "revisor.sqlite")
    banco = Banco(caminho)
    banco.registrar_ciclo(AGORA, AGORA, True)
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "ok", saida=saida_revisao()))
    banco.contar_tentativa("PROJ-1", "d2", "ErroGit")
    reaberto = Banco(caminho)
    assert reaberto.ultimo_ciclo_ok() == AGORA and reaberto.ja_revisado("PROJ-1", "d1")
    assert reaberto.tentativas("PROJ-1", "d2") == 1


@pytest.mark.parametrize("gravar", [
    lambda banco: banco.registrar_ciclo(AGORA, AGORA, True),
    lambda banco: banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "sem_branch")),
    lambda banco: banco.registrar_limite("PROJ-1", "usage limit"),
    lambda banco: banco.contar_tentativa("PROJ-1", "d1", "ErroGit"),
    lambda banco: banco.registrar_avaliacao(1, 0, True),
], ids=["ciclo", "revisao", "limite", "tentativa", "avaliacao"])
def test_cada_gravacao_fecha_a_propria_transacao(gravar):
    banco = Banco(":memory:")
    gravar(banco)
    assert banco.con.total_changes == 1 and not banco.con.in_transaction
