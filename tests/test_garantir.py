import pytest
from conftest import DockerFalso, config_qa, config_teste

from revisor_ia.config import (
    IMAGEM_AGENTE,
    IMAGEM_ERP_QA,
    IMAGEM_SAIDA_QA,
    IMAGEM_TESTER,
    ConfiguracaoInvalida,
    locais,
)
from revisor_ia.erp_qa import Docker
from revisor_ia.garantir import FALTA_DIR_BASE, FALTA_DOCKER, exigir_ambiente, faltas_do_ambiente

NA_MAQUINA = locais({"REVISOR_DIR_BASE": "/srv/revisor"})
NO_CONTAINER = locais({})
SEM_IMAGEM = (1, "", "Error: No such image")


def sem_as_imagens(*imagens):
    return {("image", "inspect", "--format", "{{.Id}}", imagem): SEM_IMAGEM for imagem in imagens}


def test_maquina_pronta_para_a_revisao_nao_tem_falta():
    docker = DockerFalso()
    assert faltas_do_ambiente(config_teste(), NO_CONTAINER, Docker(docker)) == []
    assert docker.resumo() == ["version --format", "image inspect"]


def test_maquina_pronta_para_o_teste_confere_as_quatro_imagens():
    docker = DockerFalso()
    assert faltas_do_ambiente(config_qa(), NA_MAQUINA, Docker(docker)) == []
    assert [linha[-1] for linha in docker.linhas()[1:]] == [IMAGEM_AGENTE, IMAGEM_TESTER, IMAGEM_ERP_QA,
                                                             IMAGEM_SAIDA_QA]


def test_sem_o_teste_as_imagens_do_teste_nao_sao_exigidas():
    docker = DockerFalso(sem_as_imagens(IMAGEM_TESTER, IMAGEM_ERP_QA, IMAGEM_SAIDA_QA))
    assert faltas_do_ambiente(config_teste(), NO_CONTAINER, Docker(docker)) == []


def test_cada_imagem_que_falta_vira_uma_frase_com_o_que_fazer():
    docker = DockerFalso(sem_as_imagens(IMAGEM_TESTER, IMAGEM_SAIDA_QA))
    faltas = faltas_do_ambiente(config_qa(), NA_MAQUINA, Docker(docker))
    assert len(faltas) == 2
    assert IMAGEM_TESTER in faltas[0] and IMAGEM_SAIDA_QA in faltas[1]
    assert all("preparar-maquina.ps1" in falta for falta in faltas)


@pytest.mark.parametrize("resposta", [(1, "", "Cannot connect to the Docker daemon"), FileNotFoundError("docker")])
def test_docker_parado_ou_ausente_e_uma_falta_so_e_as_imagens_nem_sao_conferidas(resposta):
    docker = DockerFalso({("version",): resposta})
    assert faltas_do_ambiente(config_qa(), NA_MAQUINA, Docker(docker)) == [FALTA_DOCKER]
    assert docker.resumo() == ["version --format"]


def test_teste_ligado_no_modo_container_e_falta():
    faltas = faltas_do_ambiente(config_qa(), NO_CONTAINER, Docker(DockerFalso()))
    assert faltas == [FALTA_DIR_BASE]


def test_sem_o_teste_o_modo_container_nao_e_falta():
    assert faltas_do_ambiente(config_teste(), NO_CONTAINER, Docker(DockerFalso())) == []


def test_exigir_junta_as_faltas_numa_configuracao_invalida():
    docker = DockerFalso(sem_as_imagens(IMAGEM_AGENTE))
    with pytest.raises(ConfiguracaoInvalida) as erro:
        exigir_ambiente(config_qa(), NO_CONTAINER, Docker(docker))
    assert FALTA_DIR_BASE in str(erro.value) and IMAGEM_AGENTE in str(erro.value)


def test_exigir_com_a_maquina_pronta_nao_levanta():
    exigir_ambiente(config_qa(), NA_MAQUINA, Docker(DockerFalso()))
