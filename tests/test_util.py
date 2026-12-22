from revisor_ia.constantes import Gravidade, Resultado
from revisor_ia.util import commit_curto, truncar


def test_commit_curto_tem_dez_caracteres():
    assert commit_curto("abcdef1234567890") == "abcdef1234"


def test_truncar_tira_espaco_e_corta_no_limite():
    assert truncar("  " + "x" * 600 + "\n") == "x" * 500
    assert truncar(" abc ", 2) == "ab"


def test_enums_valem_como_texto():
    assert Resultado.OK == "ok" and f"{Gravidade.MEDIO}" == "medio"
