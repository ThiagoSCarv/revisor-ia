import pytest

from revisor_ia.segredos import SEM_SEGREDOS, Segredos

SEGREDOS = Segredos(("config/app.properties", "deploy/*/secret.yaml", "docs/senhas.txt"))


@pytest.mark.parametrize("caminho", ["deploy/prod/secret.yaml", "config/app.properties", "docs/senhas.txt"])
def test_eh_segredo(caminho):
    assert SEGREDOS.cobre(caminho)


@pytest.mark.parametrize("caminho", ["src/A.java", "config/outro.properties"])
def test_nao_eh_segredo(caminho):
    assert not SEGREDOS.cobre(caminho)


def test_sem_padroes_nada_eh_segredo():
    assert not SEM_SEGREDOS.cobre("config/app.properties")
