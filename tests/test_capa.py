from datetime import date

from revisor_ia.capa import Capa

DATA = date(2026, 12, 3)


def test_capa_mostra_a_chave_no_topo_e_a_data_no_rodape():
    capa = Capa("PROJ-1", False, DATA)
    assert (capa.para_topo(), capa.para_rodape()) == ("PROJ-1", "03/12/2026")
    assert capa.para_nome_do_arquivo() == "alteracoes-PROJ-1.pdf"


def test_sombra_marca_o_topo_e_o_nome_do_arquivo():
    capa = Capa("PROJ-1", True, DATA)
    assert capa.para_topo() == "[revisão IA – teste] PROJ-1"
    assert capa.para_nome_do_arquivo() == "teste-alteracoes-PROJ-1.pdf"
