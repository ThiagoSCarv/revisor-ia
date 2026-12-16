import pytest
from conftest import DockerFalso, config_teste

from revisor_ia import erp_qa, saida_qa
from revisor_ia.vigia import Pendente

RODADA = erp_qa.NomeDaRodada.da_pendente(Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300"))
CONFIG_SAIDA = config_teste(banco_host="192.0.2.10", banco_porta=3307, banco_senha="senha-banco-segredo-1")
CONTAINER = "revisor-saida-proj-1-20261214100000"
REDE = "revisor-qa-proj-1-20261214100000"


def test_nome_do_container_de_saida_vem_da_rodada():
    assert RODADA.saida() == CONTAINER


def test_comando_da_saida_roda_na_bridge_sem_privilegio_e_sem_porta_publicada():
    linha = saida_qa.comando_saida(CONFIG_SAIDA, RODADA)
    texto = " ".join(linha)
    assert linha[:3] == ["docker", "run", "-d"] and "--rm" not in linha
    assert linha[linha.index("--name") + 1] == CONTAINER
    assert linha[linha.index("--network") + 1] == "bridge"
    for trecho in ("--cap-drop ALL", "--security-opt no-new-privileges", "--memory 64m", "--memory-swap 64m"):
        assert trecho in texto, trecho
    assert "--publish" not in linha and "-p" not in linha
    assert [linha[i + 1] for i, parte in enumerate(linha) if parte == "-e"] == ["BANCO_HOST", "BANCO_PORTA"]
    assert linha[-1] == "revisor-ia-saida-qa:fase1"


def test_banco_chega_a_saida_so_pelo_ambiente_do_docker(monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "oauth-segredo-123")
    ambiente = saida_qa.ambiente_saida(CONFIG_SAIDA)
    assert (ambiente["BANCO_HOST"], ambiente["BANCO_PORTA"]) == ("192.0.2.10", "3307")
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in ambiente
    assert "senha-banco-segredo-1" not in " ".join(ambiente.values())


def test_ambiente_do_tester_aponta_o_proxy_e_o_banco_para_a_saida():
    assert saida_qa.ambiente_da_saida() == {
        "HTTPS_PROXY": "http://saida:8888", "https_proxy": "http://saida:8888",
        "NO_PROXY": "erp,localhost,127.0.0.1", "no_proxy": "erp,localhost,127.0.0.1",
        "QA_BANCO_HOST": "saida", "QA_BANCO_PORTA": "3306",
    }


def subir(docker):
    return saida_qa.saida_no_ar(CONFIG_SAIDA, RODADA, erp_qa.Docker(docker))


def test_sobe_a_saida_liga_na_rede_da_rodada_e_remove_no_fim():
    docker = DockerFalso()
    with subir(docker):
        assert docker.resumo() == ["rm -f", "run -d", "network connect"]
        assert docker.linhas()[-1] == ["docker", "network", "connect", "--alias", "saida", REDE, CONTAINER]
    assert docker.linhas()[-1] == ["docker", "rm", "-f", CONTAINER]
    linha, opcoes = next((linha, opcoes) for linha, opcoes in docker.chamadas if linha[1] == "run")
    assert opcoes["env"]["BANCO_HOST"] == "192.0.2.10"


@pytest.mark.parametrize("falha", [("run",), ("network", "connect")])
def test_falha_do_docker_ao_subir_a_saida_e_infra_e_remove_o_container(falha):
    docker = DockerFalso({falha: (1, "", "Error response from daemon: falhou")})
    with pytest.raises(erp_qa.Infra, match="falhou"), subir(docker):
        pytest.fail("o corpo do with não roda sem a saída no ar")
    assert docker.linhas()[-1] == ["docker", "rm", "-f", CONTAINER]


def test_erro_dentro_do_with_propaga_e_remove_a_saida():
    docker = DockerFalso()
    with pytest.raises(RuntimeError, match="tester quebrou"), subir(docker):
        raise RuntimeError("tester quebrou")
    assert docker.linhas()[-1] == ["docker", "rm", "-f", CONTAINER]
