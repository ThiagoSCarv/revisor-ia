import pytest
from conftest import achado

from revisor_ia.constantes import Gravidade
from revisor_ia.dominio import Achado, ChaveChamado, ChaveInvalida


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


def test_achado_vai_e_volta_de_dict():
    dados = achado("grave", arquivo="src/B.java", linha=3, problema="p", cenario="c", sugestao="s")
    convertido = Achado.de_dict(dados)
    assert convertido.gravidade is Gravidade.GRAVE
    assert convertido.para_dict() == dados and list(convertido.para_dict()) == list(dados)


def test_achado_para_dict_escreve_a_gravidade_como_texto():
    assert type(Achado.de_dict(achado("medio")).para_dict()["gravidade"]) is str
