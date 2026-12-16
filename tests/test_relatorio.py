import io

from conftest import achado, saida

from revisor_ia.banco import Banco, agora_iso
from revisor_ia.config import CODIGO_CONFIGURACAO_INVALIDA
from revisor_ia.modelos import Metricas, RegistroRevisao
from revisor_ia.relatorio import main


def rodar(banco, *argumentos):
    texto = io.StringIO()
    codigo = main(list(argumentos), banco, texto)
    return codigo, texto.getvalue()


def test_avaliacao_dos_graves_e_taxa_de_acerto():
    banco = Banco(":memory:")
    revisao = banco.registrar_revisao(RegistroRevisao(
        "PROJ-1", "d1", "grave_sem_devolucao", modo="completa",
        saida=saida([achado("grave", problema="g1"), achado("medio"), achado("grave", problema="g2")])))
    rodar(banco, "avaliar", str(revisao), "0", "certo")
    rodar(banco, "avaliar", str(revisao), "2", "errado")
    codigo, texto = rodar(banco, "graves")
    assert codigo == 0
    assert f"{revisao}:0 PROJ-1 src/A.java:10 g1 [certo]" in texto
    assert f"{revisao}:2 PROJ-1 src/A.java:10 g2 [errado]" in texto
    assert "Graves avaliados: 2 de 2; certos: 1 de 2 (50%)" in texto


def test_resumo_do_mes():
    banco = Banco(":memory:")
    for custo in (0.5, 1.0):
        banco.registrar_revisao(RegistroRevisao(f"PROJ-{custo}", "d1", "ok", saida=saida(),
                                                metricas=Metricas(custo_usd=custo)))
    banco.registrar_limite("PROJ-9", "usage limit")
    _, texto = rodar(banco, "mes", agora_iso()[:7])
    assert "Revisões: 2" in texto and "US$ 1.50" in texto and "Limites de uso atingidos: 1" in texto


def test_comando_invalido_devolve_2():
    assert rodar(Banco(":memory:"), "qualquer")[0] == 2


def test_mes_invalido_devolve_2():
    for mes in ("2026-1", "abc", "2026-123", "2026%"):
        assert rodar(Banco(":memory:"), "mes", mes)[0] == 2


def test_avaliar_valida_numero_revisao_e_indice():
    banco = Banco(":memory:")
    revisao = banco.registrar_revisao(RegistroRevisao(
        "PROJ-1", "d1", "grave_sem_devolucao", modo="completa", saida=saida([achado("grave")])))
    assert rodar(banco, "avaliar", "x", "0", "certo")[0] == 2
    assert rodar(banco, "avaliar", str(revisao), "y", "certo")[0] == 2
    assert rodar(banco, "avaliar", str(revisao + 1), "0", "certo")[0] == 2
    assert rodar(banco, "avaliar", str(revisao), "5", "certo")[0] == 2
    assert banco.con.execute("SELECT COUNT(*) FROM avaliacoes").fetchone()[0] == 0
    assert rodar(banco, "avaliar", str(revisao), "0", "certo")[0] == 0


def test_graves_sem_avaliacoes_nao_mostra_percentual():
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "grave_sem_devolucao", modo="completa",
                                            saida=saida([achado("grave")])))
    _, texto = rodar(banco, "graves")
    assert "Graves avaliados: 0 de 1; sem avaliações" in texto and "%" not in texto


def test_calibragem_fica_separada_no_resumo_do_mes():
    banco = Banco(":memory:")
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "ok", saida=saida(), metricas=Metricas(custo_usd=0.5)))
    banco.registrar_revisao(RegistroRevisao("PROJ-2", "calibragem-x", "calibragem", modo="calibragem",
                                            saida=saida(), metricas=Metricas(custo_usd=2.0)))
    _, texto = rodar(banco, "mes", agora_iso()[:7])
    assert "Revisões: 1" in texto and "US$ 0.50" in texto and "calibragem:" not in texto
    assert "Calibragem: 1 revisões, US$ 2.00" in texto


def test_resumo_do_mes_lista_erro_repetido_e_devolucao_falhou():
    banco = Banco(":memory:")
    for indice, resultado in enumerate(("erro_repetido", "devolucao_falhou", "devolucao_falhou")):
        banco.registrar_revisao(RegistroRevisao(f"PROJ-{indice}", "d1", resultado))
    _, texto = rodar(banco, "mes", agora_iso()[:7])
    assert "Revisões: 3" in texto and "  erro_repetido: 1" in texto and "  devolucao_falhou: 2" in texto


def test_main_com_arquivo_de_ambiente_ausente_devolve_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("REVISOR_ENV_ARQUIVO", str(tmp_path / "nao-existe.env"))
    assert main(["graves"]) == CODIGO_CONFIGURACAO_INVALIDA
    assert "configuração inválida" in capsys.readouterr().err


def test_main_com_base_relativa_devolve_2(monkeypatch):
    monkeypatch.setenv("REVISOR_DIR_BASE", "dados")
    assert main(["graves"]) == CODIGO_CONFIGURACAO_INVALIDA
