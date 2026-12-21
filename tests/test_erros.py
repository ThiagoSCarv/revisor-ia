import pytest

from revisor_ia.erros import DesfechoSemRevisao, ErroDocker, FalhaRevisao, InterrompeCiclo, LimiteUso, TetoPassos
from revisor_ia.modelos import Metricas


@pytest.mark.parametrize("erro", [LimiteUso("cheio"), ErroDocker("daemon parado")])
def test_limite_e_docker_interrompem_o_ciclo(erro):
    assert isinstance(erro, InterrompeCiclo) and not isinstance(erro, DesfechoSemRevisao)


def test_teto_leva_as_metricas_e_a_mensagem_de_hoje():
    erro = TetoPassos(Metricas(passos=40))
    assert isinstance(erro, DesfechoSemRevisao) and not isinstance(erro, InterrompeCiclo)
    assert (str(erro), erro.metricas.passos) == ("teto de passos atingido", 40)


def test_falha_leva_o_motivo_e_as_metricas():
    erro = FalhaRevisao("código 3: quebrou", Metricas(custo_usd=0.5))
    assert isinstance(erro, DesfechoSemRevisao) and not isinstance(erro, InterrompeCiclo)
    assert (str(erro), erro.metricas.custo_usd) == ("código 3: quebrou", 0.5)
