import http.client
import os
import subprocess
from dataclasses import dataclass, replace
from urllib.error import HTTPError, URLError

import pytest
from conftest import DockerFalso, RepoTeste, config_teste

from revisor_ia import erp_qa
from revisor_ia.agente import ErroDocker
from revisor_ia.constantes import PapelDoTester
from revisor_ia.vigia import Pendente

RODADA = erp_qa.NomeDaRodada.da_pendente(Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300"))
ERP = "revisor-erp-proj-1-20261214100000"
SAIDA = "revisor-saida-proj-1-20261214100000"
REDE = "revisor-qa-proj-1-20261214100000"
CONFIG_ERP = config_teste(banco_host="192.0.2.10", banco_schema="erp", banco_usuario="orq",
                          banco_senha="senha-banco-segredo-1", maven_settings="/opt/m2/settings.xml")


def test_nome_da_rodada_da_o_tester_o_repasse_do_novnc_e_a_pasta_do_teste():
    assert RODADA.tester(PapelDoTester.ADMIN) == "revisor-tester-proj-1-20261214100000-admin"
    assert RODADA.novnc() == "revisor-novnc-proj-1-20261214100000"
    assert RODADA.pasta_do_teste("/b/trabalho") == os.path.join("/b/trabalho", "qa", "proj-1-20261214100000",
                                                                "teste")


def test_falha_do_erp_comeca_sem_aviso_do_banco():
    assert erp_qa.Infra("log").aviso_banco is None


@pytest.mark.parametrize("sinal", [
    "[ERROR] Failed to execute goal on project erp: Could not resolve dependencies for project br.com:erp:war:1.0",
    "[ERROR] Could not transfer artifact br.com:lib:pom:2.1 from/to artifactory: status code: 401",
    "Caused by: java.net.ConnectException: Connection refused",
    "Caused by: java.net.UnknownHostException: artifactory.interno",
    "npm ERR! nospc ENOSPC: No space left on device, write",
    "npm ERR! code ENOSPC\nnpm ERR! syscall write\nnpm ERR! ENOSPC: no space left on device, write",
    "npm ERR! request to https://registry.npmjs.org/x failed, reason: getaddrinfo ENOTFOUND registry.npmjs.org",
    "npm ERR! errno EAI_AGAIN",
    "npm ERR! code ETIMEDOUT",
    "npm ERR! network read ECONNRESET",
    "Error: connect ECONNREFUSED 10.0.0.5:443",
    "com.mysql.cj.jdbc.exceptions.CommunicationsException: Communications link failure",
    "java.net.SocketTimeoutException: Connect timed out",
    "Caused by: java.net.NoRouteToHostException: No route to host",
    "java.sql.SQLException: Access denied for user 'orq'@'10.0.0.9' (using password: YES)",
    "caused by: java.net.connectexception: CONNECTION REFUSED",
])
def test_sinal_de_infra_no_log_e_infra(sinal):
    assert erp_qa.classificar_falha(f"linha antes\n{sinal}\nlinha depois") is erp_qa.Infra


def test_sem_sinal_de_infra_a_culpa_e_da_branch():
    log = "[ERROR] COMPILATION ERROR :\n[ERROR] A.java:[3,5] cannot find symbol"
    assert erp_qa.classificar_falha(log) is erp_qa.ErpNaoSubiu


@pytest.mark.parametrize("log", ["", "  \n"])
def test_log_vazio_nao_e_culpa_da_branch(log):
    assert erp_qa.classificar_falha(log) is erp_qa.Infra


@pytest.mark.parametrize(("estado", "trecho"), [
    ("true false 0", "600 s"),  # o teto acabou com o container no ar: cache frio, disco lento
    ("false true 137", "memória"), ("false false 137", "memória"), ("false true 1", "memória"),
    ("", "Docker"), ("lixo", "Docker"),  # o Docker não respondeu
])
def test_estado_do_container_que_tira_a_culpa_da_branch_e_infra(estado, trecho):
    erro = erp_qa.falha_do_erp("[ERROR] COMPILATION ERROR\n", erp_qa.EstadoDoContainer(estado))
    assert isinstance(erro, erp_qa.Infra) and trecho in str(erro)
    assert "COMPILATION ERROR" in erro.log


def test_container_parado_sem_sinal_de_infra_e_culpa_da_branch():
    erro = erp_qa.falha_do_erp("[ERROR] COMPILATION ERROR\n", erp_qa.EstadoDoContainer("false false 1"))
    assert isinstance(erro, erp_qa.ErpNaoSubiu) and erro.log == "[ERROR] COMPILATION ERROR\n"


def test_container_parado_com_sinal_de_infra_no_log_e_infra():
    erro = erp_qa.falha_do_erp("npm ERR! code ETIMEDOUT\n", erp_qa.EstadoDoContainer("false false 1"))
    assert isinstance(erro, erp_qa.Infra)


def test_falha_guarda_o_log_inteiro_e_mostra_so_o_fim():
    log = "início " * 200 + "BUILD FAILURE"
    erro = erp_qa.ErpNaoSubiu(log)
    assert erro.log == log
    assert str(erro).endswith("BUILD FAILURE") and len(str(erro)) <= 500


def test_nome_da_rodada_vem_da_chave_e_da_data_da_transicao():
    assert RODADA.valor == "proj-1-20261214100000"
    assert RODADA.container() == "revisor-erp-proj-1-20261214100000"
    assert RODADA.rede() == "revisor-qa-proj-1-20261214100000"
    assert RODADA.pasta_do_erp("/b/trabalho") == os.path.join("/b/trabalho", "qa", "proj-1-20261214100000", "erp")


@pytest.mark.parametrize("valor", ["", "PROJ-1", "proj 1", "../proj-1", "-proj-1", "proj_1"])
def test_nome_da_rodada_fora_do_padrao_e_recusado(valor):
    with pytest.raises(ValueError, match="nome de rodada"):
        erp_qa.NomeDaRodada(valor)


def test_urls_do_erp_dentro_da_rede_e_no_host():
    assert erp_qa.urls_do_erp(config_teste()) == erp_qa.UrlsDoErp(interna="http://erp:8080",
                                                                   externa="http://127.0.0.1:8090")
    assert erp_qa.urls_do_erp(config_teste(porta_erp_qa=8191)).externa == "http://127.0.0.1:8191"


URL = "http://127.0.0.1:8090/wicket"


class RelogioFalso:
    """Tempo de mentira: `dormir` só avança o `agora`."""

    def __init__(self):
        self.agora = 0.0
        self.dormidas = []

    def relogio(self):
        return erp_qa.Relogio(agora=lambda: self.agora, dormir=self._dormir)

    def _dormir(self, segundos):
        self.dormidas.append(segundos)
        self.agora += segundos


@dataclass
class RespostaFalsa:
    status: int
    fechada: bool = False

    def close(self):
        self.fechada = True


class AbrirFalso:
    """No lugar do `urlopen`: cada chamada usa a próxima resposta (status ou exceção); a última se repete."""

    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.pedidos = []
        self.abertas = []

    def __call__(self, url, timeout):
        self.pedidos.append((url, timeout))
        resposta = self.respostas.pop(0) if len(self.respostas) > 1 else self.respostas[0]
        if isinstance(resposta, BaseException):
            raise resposta
        self.abertas.append(RespostaFalsa(resposta))
        return self.abertas[-1]


def test_pronto_quando_o_wicket_responde_200():
    tempo, abrir = RelogioFalso(), AbrirFalso(URLError("recusada"), URLError("recusada"), 200)
    assert erp_qa.aguardar_pronto(URL, 600, abrir=abrir, relogio=tempo.relogio())
    assert abrir.pedidos == [(URL, 5)] * 3
    assert tempo.dormidas == [5, 5]


def test_sem_resposta_ate_o_teto_nao_fica_pronto():
    tempo, abrir = RelogioFalso(), AbrirFalso(URLError("recusada"))
    assert not erp_qa.aguardar_pronto(URL, 600, abrir=abrir, relogio=tempo.relogio())
    assert tempo.agora == 600 and len(abrir.pedidos) == 120


def test_container_morto_para_a_espera_na_hora():
    tempo, abrir = RelogioFalso(), AbrirFalso(200)
    assert not erp_qa.aguardar_pronto(URL, 600, vivo=lambda: False, abrir=abrir, relogio=tempo.relogio())
    assert abrir.pedidos == [] and tempo.dormidas == []


def test_container_que_morre_no_meio_para_a_espera():
    estados = iter([True, True, False])
    tempo, abrir = RelogioFalso(), AbrirFalso(URLError("recusada"))
    assert not erp_qa.aguardar_pronto(URL, 600, vivo=lambda: next(estados), abrir=abrir, relogio=tempo.relogio())
    assert len(abrir.pedidos) == 2 and tempo.agora == 10


@pytest.mark.parametrize("resposta", [
    HTTPError(URL, 503, "Service Unavailable", {}, None),
    URLError("conexão recusada"),
    ConnectionResetError("reiniciada"),
    http.client.RemoteDisconnected("fechou sem responder"),
    TimeoutError("timed out"),
    204,
])
def test_so_200_conta_como_pronto(resposta):
    assert not erp_qa.responde_200(URL, AbrirFalso(resposta))


def test_200_conta_como_pronto_e_fecha_a_resposta():
    abrir = AbrirFalso(200)
    assert erp_qa.responde_200(URL, abrir)
    assert abrir.abertas[0].fechada


def test_comando_publica_so_em_127_e_sobe_o_erp_na_bridge():
    # A rede da rodada é --internal: sem saída e sem porta publicada. O ERP entra nela depois, pelo connect.
    linha = erp_qa.comando_erp(CONFIG_ERP, RODADA, "/b/trabalho/qa/x/erp")
    texto = " ".join(linha)
    assert linha[:3] == ["docker", "run", "-d"] and "--rm" not in linha
    assert linha[linha.index("--name") + 1] == "revisor-erp-proj-1-20261214100000"
    assert linha[linha.index("--network") + 1] == "bridge"
    assert "--network-alias" not in linha
    assert linha[linha.index("--publish") + 1] == "127.0.0.1:8090:8080"
    assert "/opt/m2/settings.xml:/run/erp-qa/settings.xml:ro" not in texto  # -v criaria uma pasta se sumir
    for trecho in ("-v /b/trabalho/qa/x/erp:/fonte:ro",
                   "--mount type=bind,src=/opt/m2/settings.xml,dst=/run/erp-qa/settings.xml,readonly",
                   "-v revisor-maven:/root/.m2", "-v revisor-node:/root/.npm", "--memory 6g",
                   "--security-opt no-new-privileges"):
        assert trecho in texto, trecho
    assert linha[-1] == "revisor-ia-erp-qa:fase1"


def test_comando_usa_a_porta_da_configuracao():
    linha = erp_qa.comando_erp(config_teste(porta_erp_qa=8191), RODADA, "/p")
    assert linha[linha.index("--publish") + 1] == "127.0.0.1:8191:8080"


def test_senha_do_banco_vai_so_pelo_ambiente_do_docker(monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "oauth-segredo-123")
    linha = erp_qa.comando_erp(CONFIG_ERP, RODADA, "/p")
    assert [linha[i + 1] for i, parte in enumerate(linha) if parte == "-e"] == ["DB_URL", "DB_USER", "DB_PASS"]
    assert "senha-banco-segredo-1" not in " ".join(linha)
    ambiente = erp_qa.ambiente_erp(CONFIG_ERP)
    assert (ambiente["DB_USER"], ambiente["DB_PASS"]) == ("orq", "senha-banco-segredo-1")
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in ambiente


def test_url_jdbc_pede_tls_como_o_banco_erp():
    assert erp_qa.url_jdbc(CONFIG_ERP) == "jdbc:mysql://192.0.2.10:3306/erp?sslMode=REQUIRED&characterEncoding=UTF-8"


def test_comando_docker_com_codigo_diferente_de_zero_e_infra():
    docker = erp_qa.Docker(DockerFalso({("network", "create"): (1, "", "Cannot connect to the Docker daemon")}))
    with pytest.raises(erp_qa.Infra, match="Cannot connect"):
        docker.rodar(["docker", "network", "create", "r"])


@pytest.mark.parametrize("erro", [FileNotFoundError("docker"), subprocess.TimeoutExpired("docker", 120)])
def test_docker_que_nao_executa_e_erro_docker(erro):
    with pytest.raises(ErroDocker):
        erp_qa.Docker(DockerFalso({("run",): erro})).rodar(["docker", "run", "-d"])


def test_tentar_engole_a_falha_do_docker():
    docker = erp_qa.Docker(DockerFalso({("rm",): FileNotFoundError("docker")}))
    assert docker.tentar(["docker", "rm", "-f", "x"]) is None


@pytest.mark.parametrize(("resposta", "esperado"), [((0, "true\n", ""), True), ((0, "false\n", ""), False)])
def test_vivo_le_o_estado_do_container(resposta, esperado):
    docker = DockerFalso({("inspect",): resposta})
    assert erp_qa.Docker(docker).vivo("c") is esperado
    assert docker.linhas() == [["docker", "inspect", "-f", "{{.State.Running}}", "c"]]


@pytest.mark.parametrize("resposta", [(1, "", "Cannot connect to the Docker daemon"), (0, "", ""),
                                      subprocess.TimeoutExpired("docker", 120), FileNotFoundError("docker")])
def test_inspect_que_falha_nao_termina_a_espera_como_container_morto(resposta):
    assert erp_qa.Docker(DockerFalso({("inspect",): resposta})).vivo("c") is True


def test_fim_do_log_junta_a_saida_e_o_erro_do_container():
    docker = DockerFalso({("logs",): (0, "linha 1\n", "[ERROR] BUILD FAILURE\n")})
    assert erp_qa.Docker(docker).fim_do_log("c") == "linha 1\n[ERROR] BUILD FAILURE\n"
    assert docker.linhas() == [["docker", "logs", "--tail", "200", "c"]]


def test_docker_logs_que_falha_devolve_log_vazio():
    docker = DockerFalso({("logs",): (1, "", "Error response from daemon: No such container: c")})
    assert erp_qa.Docker(docker).fim_do_log("c") == ""


def test_docker_roda_com_o_ambiente_minimo_e_timeout(monkeypatch):
    monkeypatch.setenv("REVISOR_JIRA_TOKEN", "jira-segredo-456")
    docker = DockerFalso()
    erp_qa.Docker(docker).rodar(["docker", "network", "create", "r"])
    opcoes = docker.chamadas[0][1]
    assert opcoes["timeout"] == 120 and "REVISOR_JIRA_TOKEN" not in opcoes["env"]


class EsperarFalso:
    """No lugar do `aguardar_pronto`: grava o pedido, guarda o `vivo` e responde `pronto`."""

    def __init__(self, pronto=True):
        self.pronto = pronto
        self.chamadas = []
        self.vivo = None

    def __call__(self, url, teto_s, vivo):
        self.chamadas.append((url, teto_s))
        self.vivo = vivo
        return self.pronto


def repo_com_branch(tmp_path, monkeypatch):
    monkeypatch.setenv("REVISOR_DIR_BASE", str(tmp_path / "base"))
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-1")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("branch")
    repo.buscar()
    return repo, repo.head("feature/PROJ-1")


def pasta_do_erp(tmp_path):
    return tmp_path / "base" / "trabalho" / "qa" / RODADA.valor / "erp"


def subir(repo, head, docker, esperar):
    return erp_qa.erp_no_ar(CONFIG_ERP, repo.git, head, RODADA, executar=docker, esperar=esperar)


def test_sobe_o_erp_da_branch_entrega_as_urls_e_derruba_tudo_no_fim(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker, esperar = DockerFalso(), EsperarFalso()
    with subir(repo, head, docker, esperar) as urls:
        assert (pasta_do_erp(tmp_path) / "src" / "B.java").exists()
        assert (pasta_do_erp(tmp_path) / "CLAUDE.md").exists()  # o build lê a árvore inteira
        assert docker.resumo() == ["rm -f", "network rm", "network create", "rm -f", "run -d", "network connect",
                                   "run -d", "network connect"]
        assert ["docker", "network", "create", "--internal", REDE] in docker.linhas()
        assert docker.linhas()[5] == ["docker", "network", "connect", "--alias", "saida", REDE, SAIDA]
        assert docker.linhas()[-1] == ["docker", "network", "connect", "--alias", "erp", REDE, ERP]
    assert urls == erp_qa.UrlsDoErp(interna="http://erp:8080", externa="http://127.0.0.1:8090")
    assert esperar.chamadas == [("http://127.0.0.1:8090/wicket", 600)]
    assert docker.linhas()[-3:] == [["docker", "rm", "-f", SAIDA], ["docker", "rm", "-f", ERP, SAIDA],
                                    ["docker", "network", "rm", REDE]]
    assert not pasta_do_erp(tmp_path).exists()
    assert str(pasta_do_erp(tmp_path)) not in repo.git("worktree", "list")


def test_docker_run_leva_a_senha_so_no_ambiente_e_a_fonte_so_para_leitura(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker = DockerFalso()
    with subir(repo, head, docker, EsperarFalso()):
        pass
    linha, opcoes = next((linha, opcoes) for linha, opcoes in docker.chamadas
                         if linha[1] == "run" and linha[-1] == "revisor-ia-erp-qa:fase1")
    assert opcoes["env"]["DB_PASS"] == "senha-banco-segredo-1"
    assert all("DB_PASS" not in opcoes["env"] for linha, opcoes in docker.chamadas if linha[1:3] == ["network", "connect"])
    assert "senha-banco-segredo-1" not in " ".join(linha)
    assert linha[linha.index("-v") + 1] == f"{pasta_do_erp(tmp_path)}:/fonte:ro"


def test_a_espera_pergunta_ao_docker_se_o_container_da_rodada_vive(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker, esperar = DockerFalso({("inspect",): (0, "true\n", "")}), EsperarFalso()
    with subir(repo, head, docker, esperar):
        assert esperar.vivo() is True
        assert docker.linhas()[-1] == ["docker", "inspect", "-f", "{{.State.Running}}",
                                       "revisor-erp-proj-1-20261214100000"]


PARADO = (0, "false false 1\n", "")
FORMATO_ESTADO = "{{.State.Running}} {{.State.OOMKilled}} {{.State.ExitCode}}"


def test_erp_que_nao_fica_pronto_sobe_erp_nao_subiu_com_o_log_e_limpa_tudo(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker = DockerFalso({("logs",): (0, "[ERROR] COMPILATION ERROR\n", ""), ("inspect",): PARADO})
    with pytest.raises(erp_qa.ErpNaoSubiu) as erro, subir(repo, head, docker, EsperarFalso(pronto=False)):
        pytest.fail("o corpo do with não roda sem o ERP no ar")
    assert "COMPILATION ERROR" in erro.value.log
    assert docker.linhas()[-5] == ["docker", "inspect", "-f", FORMATO_ESTADO, ERP]
    assert docker.resumo()[-4:] == ["logs --tail", "rm -f", "rm -f", "network rm"]
    assert not pasta_do_erp(tmp_path).exists()


@pytest.mark.parametrize("inspect", [(0, "true false 0\n", ""), (0, "false true 137\n", ""),
                                     (1, "", "Cannot connect to the Docker daemon"),
                                     subprocess.TimeoutExpired("docker", 120)])
def test_teto_com_o_container_no_ar_oom_ou_docker_mudo_sobe_infra_com_o_log(tmp_path, monkeypatch, inspect):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker = DockerFalso({("logs",): (0, "[INFO] Building jar\n", ""), ("inspect",): inspect})
    with pytest.raises(erp_qa.Infra) as erro, subir(repo, head, docker, EsperarFalso(pronto=False)):
        pytest.fail("o corpo do with não roda sem o ERP no ar")
    assert "Building jar" in erro.value.log
    assert docker.resumo()[-2:] == ["rm -f", "network rm"]


def test_sinal_de_infra_no_log_sobe_infra(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker = DockerFalso({("logs",): (0, "[ERROR] Could not transfer artifact br.com:lib:pom:2.1\n", ""),
                          ("inspect",): PARADO})
    with pytest.raises(erp_qa.Infra), subir(repo, head, docker, EsperarFalso(pronto=False)):
        pytest.fail("o corpo do with não roda sem o ERP no ar")
    assert docker.resumo()[-2:] == ["rm -f", "network rm"]


def test_erro_dentro_do_with_propaga_e_derruba_tudo(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker = DockerFalso()
    with pytest.raises(RuntimeError, match="tester quebrou"), subir(repo, head, docker, EsperarFalso()):
        raise RuntimeError("tester quebrou")
    assert docker.resumo()[-2:] == ["rm -f", "network rm"]
    assert not pasta_do_erp(tmp_path).exists()


def test_rede_que_nao_cria_sobe_infra_sem_rodar_o_container(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker = DockerFalso({("network", "create"): (1, "", "Error response from daemon: network exists")})
    with pytest.raises(erp_qa.Infra, match="network exists"), subir(repo, head, docker, EsperarFalso()):
        pytest.fail("o corpo do with não roda sem o ERP no ar")
    assert docker.resumo() == ["rm -f", "network rm", "network create", "rm -f", "network rm"]
    assert not pasta_do_erp(tmp_path).exists()


def test_erp_que_nao_entra_na_rede_da_rodada_sobe_infra_e_limpa_tudo(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker = DockerFalso({("network", "connect", "--alias", "erp"): (1, "", "Error response from daemon: sem rede")})
    esperar = EsperarFalso()
    with pytest.raises(erp_qa.Infra, match="sem rede"), subir(repo, head, docker, esperar):
        pytest.fail("o corpo do with não roda sem o ERP no ar")
    assert esperar.chamadas == []
    assert docker.linhas()[-3:] == [["docker", "rm", "-f", SAIDA], ["docker", "rm", "-f", ERP, SAIDA],
                                    ["docker", "network", "rm", REDE]]
    assert not pasta_do_erp(tmp_path).exists()


def test_saida_que_nao_sobe_e_infra_sem_rodar_o_erp(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker = DockerFalso({("network", "connect", "--alias", "saida"): (1, "", "Error response from daemon: x")})
    with pytest.raises(erp_qa.Infra), subir(repo, head, docker, EsperarFalso()):
        pytest.fail("o corpo do with não roda sem a saída no ar")
    assert [linha for linha in docker.linhas() if linha[-1] == "revisor-ia-erp-qa:fase1"] == []
    assert docker.resumo()[-2:] == ["rm -f", "network rm"]


def test_com_janelas_o_erp_sobe_com_o_repasse_do_novnc_na_rede_da_rodada(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker = DockerFalso()
    novnc = RODADA.novnc()
    with erp_qa.erp_no_ar(replace(CONFIG_ERP, janelas=True), repo.git, head, RODADA, executar=docker,
                          esperar=EsperarFalso()):
        assert ["docker", "network", "connect", REDE, novnc] in docker.linhas()
    assert docker.linhas().count(["docker", "rm", "-f", novnc]) == 2


def test_sobra_de_rodada_interrompida_e_limpa_antes_de_subir(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    repo.git("worktree", "add", "--detach", str(pasta_do_erp(tmp_path)), head)
    with subir(repo, head, DockerFalso(), EsperarFalso()):
        assert (pasta_do_erp(tmp_path) / "src" / "B.java").exists()
    assert not pasta_do_erp(tmp_path).exists()


def test_worktree_do_erp_chega_com_lf_mesmo_com_autocrlf_ligado(tmp_path, monkeypatch):
    monkeypatch.setenv("REVISOR_DIR_BASE", str(tmp_path / "base"))
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-1")
    repo.escrever("scripts/rodar.sh", "#!/bin/sh\necho ok\n")
    repo.commit("script")
    repo.buscar()
    repo.git("config", "core.autocrlf", "true")  # como num git do Windows
    with subir(repo, repo.head("feature/PROJ-1"), DockerFalso(), EsperarFalso()):
        assert (pasta_do_erp(tmp_path) / "scripts" / "rodar.sh").read_bytes() == b"#!/bin/sh\necho ok\n"


def test_fim_da_rodada_apaga_tambem_a_pasta_da_rodada(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    with subir(repo, head, DockerFalso(), EsperarFalso()):
        pass
    assert not pasta_do_erp(tmp_path).parent.exists()
    assert (tmp_path / "base" / "trabalho" / "qa").exists()


def test_limpar_sobras_remove_worktrees_e_pastas_das_rodadas_interrompidas(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    qa = tmp_path / "base" / "trabalho" / "qa"
    repo.git("worktree", "add", "--detach", str(qa / "proj-1-1" / "erp"), head)
    repo.git("worktree", "add", "--detach", str(qa / "proj-2-2" / "tester"), head)
    (qa / "proj-3-3" / "erp").mkdir(parents=True)  # pasta solta, sem worktree registrada
    erp_qa.limpar_sobras(repo.git)
    assert list(qa.iterdir()) == []
    assert "qa" not in repo.git("worktree", "list")


def test_limpar_sobras_sem_pasta_qa_nao_faz_nada(tmp_path, monkeypatch):
    repo, _ = repo_com_branch(tmp_path, monkeypatch)
    erp_qa.limpar_sobras(repo.git)
    assert not (tmp_path / "base" / "trabalho" / "qa").exists()


def test_sem_revisor_dir_base_sobe_infra_sem_chamar_o_docker(tmp_path):
    repo = RepoTeste(tmp_path)
    docker = DockerFalso()
    with pytest.raises(erp_qa.Infra, match="REVISOR_DIR_BASE"), subir(repo, repo.head("master"), docker,
                                                                       EsperarFalso()):
        pytest.fail("o corpo do with não roda sem o ERP no ar")
    assert docker.chamadas == []
