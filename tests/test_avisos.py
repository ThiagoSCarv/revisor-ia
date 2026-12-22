import pytest

from conftest import FakeJira, textos_dos_comentarios
from revisor_ia.avisos import Avisos


@pytest.mark.parametrize("sombra, prefixo", [(False, "Revisão IA"), (True, "[revisão IA – teste]")])
def test_aviso_sai_no_chamado_como_interno_com_o_prefixo_do_modo(sombra, prefixo):
    jira = FakeJira()
    Avisos(jira, sombra).avisar("PROJ-1", "não rodou")
    assert [chave for chave, _ in jira.comentarios] == ["PROJ-1"] and jira.internos == [True]
    assert textos_dos_comentarios(jira) == [f"{prefixo}\nnão rodou"]
