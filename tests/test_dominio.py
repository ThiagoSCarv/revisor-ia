import pytest

from revisor_ia.dominio import ChaveChamado, ChaveInvalida


def test_chave_valida_gera_o_nome_do_agente():
    assert ChaveChamado("PROJ-12").nome_do_agente(1700000000) == "revisor-agente-proj-12-1700000000"


def test_nome_do_agente_aceita_o_papel_antes_da_chave():
    assert ChaveChamado("PROJ-50").nome_do_agente(7, "calibragem-") == "revisor-agente-calibragem-proj-50-7"


@pytest.mark.parametrize("texto", ["proj-1", "AB_C-1", "PROJ", "../x", "PROJ-1 ", "P-1"])
def test_chave_fora_do_padrao_nao_nasce(texto):
    with pytest.raises(ChaveInvalida):
        ChaveChamado(texto)


def test_chave_vira_texto():
    assert str(ChaveChamado("PROJ-1")) == "PROJ-1"
