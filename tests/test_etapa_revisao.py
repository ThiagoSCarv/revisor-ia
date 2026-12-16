import pytest
from conftest import (
    FakeJira,
    RepoTeste,
    RevisarFalso,
    VerificarFalso,
    achado,
    config_teste,
    saida,
    textos_dos_comentarios,
)

from revisor_ia import etapa_revisao, preparador
from revisor_ia.agente import FalhaAgente
from revisor_ia.banco import Banco
from revisor_ia.constantes import Etapa, ResultadoRevisao
from revisor_ia.etapa_revisao import EtapaRevisao
from revisor_ia.modelos import Metricas, RegistroRevisao
from revisor_ia.rodada import Rodada
from revisor_ia.vigia import Pendente

D1 = "2026-12-14T10:00:00.000-0300"


@pytest.fixture
def cenario(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-1")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("PROJ-1")
    repo.master()
    return repo, FakeJira(), Banco(":memory:"), str(tmp_path / "wt")


def montar(cenario, revisar):
    repo, jira, banco, caminho = cenario
    repo.buscar()
    pendente = Pendente("PROJ-1", D1)
    preparo = preparador.preparar(repo.git, "PROJ-1", None, segredos=())
    rodada = Rodada(pendente, jira.chamado("PROJ-1"), preparo, None, (Etapa.REVISAO,))
    etapa = EtapaRevisao(config_teste(), banco, jira, repo.git, revisar, VerificarFalso(), caminho)
    return etapa, rodada


def test_falha_do_agente_publica_aviso_e_grava_falha_sem_saida(cenario):
    _, jira, banco, _ = cenario
    revisar = RevisarFalso(FalhaAgente("saída inválida", Metricas(passos=3)))
    etapa, rodada = montar(cenario, revisar)
    veredito = etapa(rodada)
    assert veredito.resultado == ResultadoRevisao.FALHA
    assert not veredito.reprova and not veredito.completo
    comentarios = textos_dos_comentarios(jira)
    assert len(comentarios) == 1 and etapa_revisao.MSG_FALHA[:20] in comentarios[0]
    assert banco.revisao_da_rodada("PROJ-1", D1) == ("falha", None)
    assert jira.transicionados == []


def test_retomada_devolve_o_veredito_gravado_sem_revisar_nem_comentar(cenario):
    _, jira, banco, _ = cenario
    banco.registrar_revisao(RegistroRevisao("PROJ-1", D1, "grave", saida=saida([achado("grave")])))
    revisar = RevisarFalso(FalhaAgente("não deveria rodar", Metricas()))
    etapa, rodada = montar(cenario, revisar)
    veredito = etapa(rodada)
    assert veredito.reprova
    assert revisar.prompts == [] and jira.comentarios == []
