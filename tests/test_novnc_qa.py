import pytest
from conftest import DockerFalso, config_teste

from revisor_ia import erp_qa, novnc_qa
from revisor_ia.vigia import Pendente

RODADA = erp_qa.NomeDaRodada.da_pendente(Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300"))
NOVNC = "revisor-novnc-proj-1-20261214100000"
REDE = "revisor-qa-proj-1-20261214100000"


def test_url_do_novnc_e_so_de_olhar_e_conecta_sozinha():
    assert novnc_qa.url_do_novnc(config_teste(porta_novnc=6081)) == (
        "http://127.0.0.1:6081/vnc.html?autoconnect=1&view_only=1")


def test_repasse_publica_so_em_127_na_bridge_e_so_repassa_para_o_tester():
    linha = novnc_qa.comando_novnc(config_teste(), RODADA)
    texto = " ".join(linha)
    assert linha[:3] == ["docker", "run", "-d"] and linha[linha.index("--name") + 1] == NOVNC
    assert linha[linha.index("--network") + 1] == "bridge"
    assert linha[linha.index("--publish") + 1] == "127.0.0.1:6080:6080"
    for trecho in ("--cap-drop ALL", "--security-opt no-new-privileges", "--read-only", "--entrypoint socat",
                   "revisor-ia-saida-qa:fase1"):
        assert trecho in texto, trecho
    assert linha[-2:] == ["TCP-LISTEN:6080,fork,reuseaddr", "TCP:tester:6080"]
    assert "-e" not in linha


def test_sem_janelas_o_repasse_nem_sobe():
    docker = DockerFalso()
    with novnc_qa.novnc_no_ar(config_teste(janelas=False), RODADA, erp_qa.Docker(docker)):
        pass
    assert docker.chamadas == []


def test_com_janelas_o_repasse_entra_na_rede_da_rodada_e_sai_no_fim():
    docker = DockerFalso()
    with novnc_qa.novnc_no_ar(config_teste(janelas=True), RODADA, erp_qa.Docker(docker)):
        assert docker.linhas()[-1] == ["docker", "network", "connect", REDE, NOVNC]
    assert docker.linhas()[0] == docker.linhas()[-1] == ["docker", "rm", "-f", NOVNC]


def test_repasse_que_nao_sobe_e_infra_e_sai_mesmo_assim():
    docker = DockerFalso({("run",): (1, "", "port is already allocated")})
    with pytest.raises(erp_qa.Infra), novnc_qa.novnc_no_ar(config_teste(janelas=True), RODADA,
                                                           erp_qa.Docker(docker)):
        pass
    assert docker.linhas()[-1] == ["docker", "rm", "-f", NOVNC]


def test_navegador_abre_quando_o_novnc_responde():
    abertos, esperas = [], []

    def esperar(url, teto_s):
        esperas.append((url, teto_s))
        return True

    novnc_qa.mostrar_quando_pronto("http://127.0.0.1:6080/vnc.html", esperar, abertos.append)
    assert esperas == [("http://127.0.0.1:6080/vnc.html", 120)] and abertos == ["http://127.0.0.1:6080/vnc.html"]


def test_novnc_mudo_so_avisa_no_log(caplog):
    abertos = []
    novnc_qa.mostrar_quando_pronto("http://127.0.0.1:6080/vnc.html", lambda url, teto_s: False, abertos.append)
    assert abertos == [] and "noVNC" in caplog.text


def test_mostrar_em_segundo_plano_nao_prende_quem_chamou():
    abertos = []
    linha = novnc_qa.mostrar_em_segundo_plano("http://x", lambda url, teto_s: True, abertos.append)
    linha.join(timeout=5)
    assert linha.daemon and abertos == ["http://x"]
