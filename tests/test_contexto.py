import dataclasses

import pytest

from revisor_ia.contexto import Contexto

COMMIT = "abcdef1234567890"


def test_contexto_nao_muda():
    with pytest.raises(dataclasses.FrozenInstanceError):
        Contexto("PROJ-1", False).devolve = True


@pytest.mark.parametrize("campos, titulo", [
    (dict(sombra=False), "Revisão IA · revisão completa"),
    (dict(sombra=True), "[revisão IA – teste] · revisão completa"),
    (dict(sombra=False, modo="incremental", base_incremento=COMMIT),
     "Revisão IA · revisão incremental desde abcdef1234")])
def test_titulo_diz_o_modo_e_a_sombra(campos, titulo):
    assert Contexto("PROJ-1", **campos).para_titulo() == titulo


@pytest.mark.parametrize("commit, nome", [("", "revisao-ia-PROJ-1.md"), (COMMIT, "revisao-ia-PROJ-1-abcdef1234.md")])
def test_nome_do_anexo_leva_o_commit_curto_quando_ha_commit(commit, nome):
    assert Contexto("PROJ-1", False, commit=commit).para_nome_do_anexo() == nome


@pytest.mark.parametrize("sombra, commit, nome", [
    (False, "abcdef1234567890", "revisao-ia-PROJ-1-abcdef1234.pdf"), (False, "", "revisao-ia-PROJ-1.pdf"),
    (True, "abcdef1234567890", "teste-revisao-ia-PROJ-1-abcdef1234.pdf"), (True, "", "teste-revisao-ia-PROJ-1.pdf")])
def test_nome_do_pdf_leva_o_commit_e_a_marca_da_sombra(sombra, commit, nome):
    assert Contexto("PROJ-1", sombra, commit=commit).para_nome_do_pdf() == nome
