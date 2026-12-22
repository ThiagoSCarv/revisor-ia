import pytest

from revisor_ia.erros import (BranchAmbigua, BranchNaoEncontrada, ComentarioPublico, DesfechoSemRevisao, ErroDocker,
                              ErroJira, FalhaRevisao, InterrompeCiclo, JiraIndisponivel, LimiteUso, TetoPassos,
                              erro_do_jira)
from revisor_ia.modelos import Metricas


@pytest.mark.parametrize("erro", [LimiteUso("cheio"), ErroDocker("daemon parado")])
def test_limite_e_docker_interrompem_o_ciclo(erro):
    assert isinstance(erro, InterrompeCiclo) and not isinstance(erro, DesfechoSemRevisao)


@pytest.mark.parametrize("status", [0, 429, 500, 503])
def test_jira_fora_do_ar_interrompe_o_ciclo_e_continua_sendo_erro_jira(status):
    erro = erro_do_jira(status, " fora ")
    assert isinstance(erro, JiraIndisponivel) and isinstance(erro, ErroJira) and isinstance(erro, InterrompeCiclo)
    assert (str(erro), erro.status) == (f"Jira respondeu {status}: fora", status)


@pytest.mark.parametrize("status", [200, 400, 404, 499])
def test_recusa_do_jira_nao_interrompe_o_ciclo(status):
    erro = erro_do_jira(status, "x")
    assert type(erro) is ErroJira and not isinstance(erro, InterrompeCiclo)


def test_comentario_publico_interrompe_o_ciclo_e_leva_o_resultado():
    erro = ComentarioPublico("público", "devolucao_falhou")
    assert isinstance(erro, InterrompeCiclo)
    assert (str(erro), erro.resultado, ComentarioPublico("x").resultado) == ("público", "devolucao_falhou", None)


def test_teto_leva_as_metricas_e_a_mensagem_de_hoje():
    erro = TetoPassos(Metricas(passos=40))
    assert isinstance(erro, DesfechoSemRevisao) and not isinstance(erro, InterrompeCiclo)
    assert (str(erro), erro.metricas.passos) == ("teto de passos atingido", 40)


def test_falha_leva_o_motivo_e_as_metricas():
    erro = FalhaRevisao("código 3: quebrou", Metricas(custo_usd=0.5))
    assert isinstance(erro, DesfechoSemRevisao) and not isinstance(erro, InterrompeCiclo)
    assert (str(erro), erro.metricas.custo_usd) == ("código 3: quebrou", 0.5)


def test_branch_nao_encontrada_leva_a_chave_e_metricas_zeradas():
    erro = BranchNaoEncontrada("PROJ-1")
    assert isinstance(erro, DesfechoSemRevisao) and not isinstance(erro, InterrompeCiclo)
    assert (str(erro), erro.metricas) == ("PROJ-1", Metricas())


def test_branch_ambigua_leva_as_branches_e_as_junta_na_mensagem():
    erro = BranchAmbigua(["feature/PROJ-1", "bugfix/PROJ-1-x"])
    assert isinstance(erro, DesfechoSemRevisao) and not isinstance(erro, InterrompeCiclo)
    assert erro.branches == ["feature/PROJ-1", "bugfix/PROJ-1-x"]
    assert (str(erro), erro.metricas) == ("feature/PROJ-1, bugfix/PROJ-1-x", Metricas())
