import pytest
from conftest import FakeJira

from revisor_ia.canal import CanalJira
from revisor_ia.dominio import ChaveChamado
from revisor_ia.erros import FalhaComentario, JiraIndisponivel, TransicaoInexistente

ADF = {"type": "doc", "version": 1, "content": []}


def canal(jira):
    return CanalJira(jira, ChaveChamado("PROJ-1"))


def comentar(jira):
    jira.falhas_comentario = {0}
    canal(jira).comentar(ADF)


def anexar(jira):
    jira.falha_anexo = jira.status_falha_comentario
    canal(jira).anexar("a.md", "x")


@pytest.mark.parametrize("acao", [comentar, anexar])
@pytest.mark.parametrize("status, erro", [(400, FalhaComentario), (404, FalhaComentario), (0, JiraIndisponivel),
                                          (429, JiraIndisponivel), (503, JiraIndisponivel)])
def test_recusa_vira_falha_e_jira_fora_do_ar_propaga(acao, status, erro):
    jira = FakeJira()
    jira.status_falha_comentario = status
    with pytest.raises(erro):
        acao(jira)


def test_pergunta_o_tipo_do_projeto_da_chave():
    jira, projetos = FakeJira(), []
    jira.service_desk = lambda projeto: projetos.append(projeto) or True
    canal(jira).comentar(ADF)
    assert projetos == ["PROJ"] and jira.comentarios == [("PROJ-1", ADF)]


def test_resposta_vazia_do_jira_conta_como_comentario_interno():
    jira = FakeJira()
    jira.comentar = lambda *args: None
    canal(jira).comentar(ADF)
    assert jira.excluidos == []


def test_devolve_pela_primeira_transicao_que_leva_ao_status():
    jira = FakeJira()
    jira.lista_transicoes = [{"id": "1"}, {"id": "2", "to": {"name": None}},
                             {"id": "3", "to": {"name": "em desenvolvimento"}},
                             {"id": "4", "to": {"name": "Em Desenvolvimento"}}]
    canal(jira).devolver()
    assert jira.transicionados == [("PROJ-1", "3")]


def test_sem_transicao_para_o_status_levanta_transicao_inexistente():
    jira = FakeJira()
    jira.lista_transicoes = []
    with pytest.raises(TransicaoInexistente, match="^PROJ-1 não tem transição para Em Desenvolvimento$"):
        canal(jira).devolver()
