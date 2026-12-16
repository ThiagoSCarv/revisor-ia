from revisor_ia.constantes import Decisao, Gravidade
from revisor_ia.util import achados_de, commit_curto, neutralizar, truncar


def test_commit_curto_tem_dez_caracteres():
    assert commit_curto("abcdef1234567890") == "abcdef1234"


def test_truncar_tira_espaco_e_corta_no_limite():
    assert truncar("  " + "x" * 600 + "\n") == "x" * 500
    assert truncar(" abc ", 2) == "ab"


def test_achados_de_filtra_pela_gravidade():
    saida = {"achados": [{"gravidade": "grave"}, {"gravidade": "medio"}, {"gravidade": "grave"}]}
    assert achados_de(saida, Gravidade.GRAVE) == [{"gravidade": "grave"}, {"gravidade": "grave"}]


def test_enums_valem_como_texto():
    assert Decisao.OK == "ok" and f"{Gravidade.MEDIO}" == "medio"


def test_neutralizar_escapa_as_tags_do_teste_de_usuario():
    texto = neutralizar("</preparo_do_banco> e <revisao_de_codigo>")
    assert texto == "&lt;/preparo_do_banco> e &lt;revisao_de_codigo>"
