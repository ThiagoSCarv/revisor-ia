import pytest

from revisor_ia.erros import (BranchAmbigua, BranchNaoEncontrada, ComentarioPublico, DesfechoSemRevisao, DiffVazio,
                              ErroDocker, ErroJira,FalhaRevisao, InterrompeCiclo, JiraIndisponivel, LimiteUso, TetoPassos,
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


@pytest.mark.parametrize("erro, resultado, mensagem", [
    (BranchNaoEncontrada("PROJ-1"), "sem_branch",
     "Revisão não rodou: branch não encontrada (feature/, bugfix/ ou hotfix/PROJ-1)."),
    (BranchAmbigua(["feature/PROJ-1", "bugfix/PROJ-1-x"]), "branch_ambigua",
     "Revisão não rodou: mais de uma branch aberta com a chave do chamado (feature/PROJ-1, bugfix/PROJ-1-x). Deixe só "
     "uma (apague ou mescle as outras) e mova o chamado de novo para teste."),
    (DiffVazio([]), "diff_vazio", "Revisão não rodou: diff vazio."),
    (DiffVazio(["package-lock.json", "a.jasper"]), "diff_vazio",
     "Revisão não rodou: diff vazio. O diff só tinha arquivos que não entram na revisão: package-lock.json, a.jasper."),
    (TetoPassos(Metricas(passos=40, custo_usd=2.0)), "teto_passos",
     "Revisão não concluiu: teto de passos atingido (40 passos, custo equivalente US$ 2.00)."),
    (FalhaRevisao("código 3: quebrou", Metricas()), "falha",
     "Revisão falhou: o agente não devolveu um resultado válido em 3 tentativas. O chamado segue sem revisão."),
])
def test_desfecho_sem_revisao_sabe_o_resultado_e_a_mensagem_do_aviso(erro, resultado, mensagem):
    assert isinstance(erro, DesfechoSemRevisao)
    assert (erro.resultado, erro.mensagem()) == (resultado, mensagem)
