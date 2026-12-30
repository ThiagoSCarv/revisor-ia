import pytest

from revisor_ia.midia import identificador_da_midia

UUID = "0a1b2c3d-1111-2222-3333-444455556666"


def test_le_o_identificador_do_endereco_da_midia():
    endereco = f"https://api.media.atlassian.com/file/{UUID}/binary?token=segredo&name=a.pdf"
    assert identificador_da_midia(endereco) == UUID


@pytest.mark.parametrize("endereco", [
    "",
    f"http://api.media.atlassian.com/file/{UUID}/binary",
    f"https://outro.exemplo/file/{UUID}/binary",
    f"https://api.media.atlassian.com.outro.exemplo/file/{UUID}/binary",
    f"https://api.media.atlassian.com@outro.exemplo/file/{UUID}/binary",
    f"https://outro.exemplo/https://api.media.atlassian.com/file/{UUID}/binary",
    f"https://api.media.atlassian.com/outro/{UUID}/binary",
    f"https://api.media.atlassian.com/file/{UUID}",
    f"https://api.media.atlassian.com/file/{UUID}0/binary",
    "https://api.media.atlassian.com/file/nao-e-uuid/binary",
    "https://[quebrado/file",
    f"/file/{UUID}/binary",
])
def test_endereco_fora_do_esperado_nao_da_identificador(endereco):
    assert identificador_da_midia(endereco) == ""
