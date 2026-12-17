from datetime import UTC, datetime, timedelta

from conftest import achado, saida

from revisor_ia.banco import RESULTADOS_BASE, Banco
from revisor_ia.constantes import Decisao, Etapa, ResultadoRevisao, ResultadoTeste
from revisor_ia.modelos import DevolucaoPendente, Metricas, RegistroRevisao, RegistroTeste

AGORA = datetime(2026, 12, 14, 13, 0, tzinfo=UTC)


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


def test_rodada_fechada_pelo_par_chave_e_data():
    banco = Banco(":memory:")
    banco.registrar_rodada("PROJ-1", "d1", (Etapa.REVISAO,), Decisao.OK)
    assert banco.rodada_fechada("PROJ-1", "d1")
    assert not banco.rodada_fechada("PROJ-1", "d2")
    assert not banco.rodada_fechada("PROJ-2", "d1")


def test_revisao_gravada_sem_decisao_deixa_a_rodada_aberta_e_e_reaproveitada():
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "grave", saida=saida([achado("grave")])))
    assert not banco.rodada_fechada("PROJ-1", "d1")
    resultado, gravada = banco.revisao_da_rodada("PROJ-1", "d1")
    assert resultado == "grave" and gravada["achados"][0]["gravidade"] == "grave"
    assert banco.revisao_da_rodada("PROJ-1", "d2") is None


def test_migracao_fecha_as_rodadas_das_revisoes_antigas_uma_vez_so(tmp_path):
    caminho = str(tmp_path / "revisor.sqlite")
    antigo = Banco(caminho)
    antigo.con.execute("PRAGMA user_version = 0")
    antigo.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "devolvido", saida=saida()))
    antigo.registrar_revisao(RegistroRevisao("PROJ-1", "c1", "calibragem", modo="calibragem", saida=saida()))
    antigo.con.close()
    banco = Banco(caminho)
    assert banco.rodada_fechada("PROJ-1", "d1") and not banco.rodada_fechada("PROJ-1", "c1")
    assert [tuple(linha) for linha in banco.con.execute("SELECT etapas, decisao FROM rodadas")] == [
        ("revisao", "devolvido")]
    banco.registrar_revisao(RegistroRevisao("PROJ-2", "d1", "grave", saida=saida()))
    banco.con.close()
    assert not Banco(caminho).rodada_fechada("PROJ-2", "d1")


def test_migracao_traduz_os_resultados_antigos_para_o_vocabulario_das_rodadas(tmp_path):
    caminho = str(tmp_path / "revisor.sqlite")
    antigo = Banco(caminho)
    antigo.con.execute("PRAGMA user_version = 0")
    for chave, resultado in (("PROJ-1", "falha"), ("PROJ-2", "teto_passos"), ("PROJ-3", "credencial"),
                             ("PROJ-4", "sem_branch"), ("PROJ-5", "devolvido")):
        antigo.registrar_revisao(RegistroRevisao(chave, "d1", resultado))
    antigo.con.close()
    linhas = Banco(caminho).con.execute("SELECT chave, etapas, decisao FROM rodadas ORDER BY chave").fetchall()
    assert [tuple(linha) for linha in linhas] == [
        ("PROJ-1", "revisao", "incompleto"), ("PROJ-2", "revisao", "incompleto"),
        ("PROJ-3", "revisao", "incompleto"), ("PROJ-4", "", "sem_branch"), ("PROJ-5", "revisao", "devolvido")]


def test_ultima_revisao_base_so_considera_as_que_rodaram():
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "ok", "feature/PROJ-1", "c1", "m1", "completa",
                                            saida([achado("medio")])))
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d2", "teto_passos", commit="c2"))
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d3", "falha", commit="c3"))
    anterior = banco.ultima_revisao_base("PROJ-1")
    assert (anterior.commit, anterior.merge_base, anterior.branch) == ("c1", "m1", "feature/PROJ-1")
    assert anterior.saida["achados"][0]["gravidade"] == "medio"
    assert banco.ultima_revisao_base("PROJ-2") is None


def test_ultima_revisao_base_e_a_mais_recente():
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "devolvido", commit="c1", saida=saida()))
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d2", "falha", commit="c2"))
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d3", "ok", commit="c3", saida=saida()))
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d4", "teto_passos", commit="c4"))
    assert banco.ultima_revisao_base("PROJ-1").commit == "c3"


def test_devolucao_falhou_serve_de_base():
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "devolucao_falhou", commit="c1", saida=saida()))
    assert banco.ultima_revisao_base("PROJ-1").commit == "c1"


def test_registra_metricas_e_limites(monkeypatch):
    monkeypatch.setattr("revisor_ia.banco.agora_iso", lambda: "2026-12-14T13:00:00+00:00")
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "ok", saida=saida(),
                                            metricas=Metricas(custo_usd=0.5, tokens_entrada=10, passos=8)))
    banco.registrar_limite("PROJ-1", "usage limit")
    banco.registrar_rodada("PROJ-1", "d1", (Etapa.REVISAO,), Decisao.OK)
    resumo = banco.resumo_mes("2026-12")
    assert resumo["total"] == 1 and resumo["custo"] == 0.5 and resumo["entrada"] == 10 and resumo["limites"] == 1
    assert resumo["rodadas"] == 1 and resumo["decisoes"] == {"ok": 1}


def test_tentativas_contam_por_chave_e_data():
    banco = Banco(":memory:")
    assert banco.tentativas("PROJ-1", "d1") == 0
    assert banco.contar_tentativa("PROJ-1", "d1", "RuntimeError") == 1
    assert banco.contar_tentativa("PROJ-1", "d1", "ErroGit") == 2
    assert banco.contar_tentativa("PROJ-1", "d2", "ErroGit") == 1
    assert banco.tentativas("PROJ-1", "d1") == 2
    assert banco.con.execute("SELECT ultimo_erro FROM tentativas WHERE data_transicao = 'd1'").fetchone()[0] == "ErroGit"


def test_erro_repetido_antigo_nao_serve_de_base():
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "erro_repetido"))
    assert banco.ultima_revisao_base("PROJ-1") is None


def test_graves_repetidos_do_mesmo_chamado_aparecem_uma_vez_pela_revisao_mais_antiga():
    banco = Banco(":memory:")
    repetido = achado("grave", arquivo="src/A.java", problema="mesmo problema")
    outro = achado("grave", arquivo="src/B.java", problema="outro problema")
    primeira = banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "devolvido", saida=saida([repetido])))
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d2", "devolvido", saida=saida([repetido, outro])))
    banco.registrar_revisao(RegistroRevisao("PROJ-2", "d1", "devolvido", saida=saida([repetido])))
    graves = banco.graves()
    assert [(g["chave"], g["achado"]["problema"]) for g in graves] == [
        ("PROJ-1", "mesmo problema"), ("PROJ-1", "outro problema"), ("PROJ-2", "mesmo problema")]
    assert graves[0]["revisao_id"] == primeira


def test_grave_e_os_resultados_antigos_com_saida_contam_como_revisao_base():
    assert {ResultadoRevisao.OK, ResultadoRevisao.GRAVE, Decisao.DEVOLVIDO, Decisao.REPROVADO_SEM_DEVOLUCAO,
            Decisao.DEVOLUCAO_FALHOU} == set(RESULTADOS_BASE)


D_TESTE = "2026-12-14T10:00:00.000-0300"


def test_teste_de_usuario_gravado_volta_pela_rodada():
    banco = Banco(":memory:")
    banco.registrar_teste_usuario(RegistroTeste("PROJ-1", D_TESTE, "abc123", ResultadoTeste.TESTE_REPROVADO,
                                                Metricas(custo_usd=1.5, passos=7)))
    assert banco.teste_da_rodada("PROJ-1", D_TESTE) == "teste_reprovado"
    assert banco.teste_da_rodada("PROJ-1", "2026-12-15T10:00:00.000-0300") is None
    linha = banco.con.execute("SELECT commit_testado, custo_usd, passos FROM testes_usuario").fetchone()
    assert tuple(linha) == ("abc123", 1.5, 7)


DEVOLUCAO = DevolucaoPendente("PROJ-1", D_TESTE, "206.1", ("206.2", "206.3"), "206.1")


def test_devolucao_anotada_sobrevive_ao_processo_ate_ser_esquecida(tmp_path):
    caminho = str(tmp_path / "revisor.sqlite")
    Banco(caminho).anotar_devolucao(DEVOLUCAO)
    reaberto = Banco(caminho)
    reaberto.anotar_devolucao(DEVOLUCAO)  # a nova tentativa da mesma rodada substitui a anotação
    assert reaberto.devolucoes_pendentes() == [DEVOLUCAO]
    reaberto.esquecer_devolucao("PROJ-1", D_TESTE)
    assert Banco(caminho).devolucoes_pendentes() == []
