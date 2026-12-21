import json
from datetime import datetime, timedelta, timezone

from conftest import achado, saida, saida_revisao
from revisor_ia.banco import Banco
from revisor_ia.dominio import SaidaRevisao
from revisor_ia.modelos import Metricas, RegistroRevisao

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
    monkeypatch.setattr("revisor_ia.banco.agora_iso", lambda: "2026-12-14T13:00:00+00:00")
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
