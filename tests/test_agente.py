import os
import subprocess

import pytest
from conftest import DockerFalso, ExecutarFalso, config_teste, resultado_cli, saida

from revisor_ia import agente
from revisor_ia.revisor import SCHEMA_COMPACTO, VALIDADOR


def comando(nome="revisor-agente-x"):
    return agente.comando_docker(config_teste(), nome, SCHEMA_COMPACTO)


def test_para_stream_json_troca_o_formato_e_acrescenta_verbose():
    original = comando()
    linha = agente.para_stream_json(original)
    texto = " ".join(linha)
    assert "--output-format stream-json --verbose" in texto
    assert "--output-format json" not in texto
    assert len(linha) == len(original) + 1
    assert " ".join(original).count("--output-format json") == 1


def test_nome_do_container_sai_do_comando():
    assert agente.nome_do_container(comando("revisor-agente-PROJ-1-t2")) == "revisor-agente-PROJ-1-t2"


def test_comando_docker_isola_o_agente():
    linha = comando()
    texto = " ".join(linha)
    assert {"--rm", "-i", "--strict-mcp-config"} <= set(linha)
    for trecho in ("--memory 2g", "--memory-swap 2g", "--pids-limit 256", "--user 10001:10001",
                   "--permission-mode dontAsk", "--cap-drop ALL", "--security-opt no-new-privileges",
                   "-v revisor-trabalho:/trabalho:ro", "-w /trabalho/wt", "--tools Read,Grep,Glob",
                   "--disallowedTools mcp__*", "--setting-sources project",
                   "--settings /opt/revisor/settings-agente.json", "--max-turns 40", "--effort high",
                   "--model claude-opus-5-5", "--output-format json", "-e LANG=C.UTF-8"):
        assert trecho in texto, trecho
    assert linha[linha.index("-e") + 1] == "CLAUDE_CODE_OAUTH_TOKEN"
    assert linha[linha.index("--json-schema") + 1] == SCHEMA_COMPACTO
    assert "ANTHROPIC_API_KEY" not in texto
    assert "oauth-segredo-123" not in texto
    assert "docker.sock" not in texto and "revisor-repo" not in texto and "revisor-dados" not in texto


def test_ambiente_do_docker_leva_so_o_token_oauth(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-api")
    monkeypatch.setenv("REVISOR_JIRA_TOKEN", "jira-segredo-456")
    ambiente = agente.ambiente_docker(config_teste())
    assert ambiente["CLAUDE_CODE_OAUTH_TOKEN"] == "oauth-segredo-123"
    assert "ANTHROPIC_API_KEY" not in ambiente and "REVISOR_JIRA_TOKEN" not in ambiente


def test_timeout_remove_o_container_com_rm_f_e_conta_como_falha(monkeypatch):
    chamadas = []

    def run_falso(linha, **opcoes):
        chamadas.append((linha, opcoes))
        if len(chamadas) == 1:
            raise subprocess.TimeoutExpired(linha, 1)
        raise subprocess.TimeoutExpired(linha, 60)

    monkeypatch.setattr(agente.subprocess, "run", run_falso)
    codigo, saida_padrao, saida_erro = agente.executar_docker(comando("n-t1"), "p", {})
    assert chamadas[1][0] == ["docker", "rm", "-f", "n-t1"]
    assert chamadas[1][1]["timeout"] == 60
    assert codigo is None and "1800" in saida_erro


def test_timeout_com_docker_ausente_nao_propaga(monkeypatch):
    chamadas = []

    def run_falso(linha, **opcoes):
        chamadas.append(linha)
        if len(chamadas) == 1:
            raise subprocess.TimeoutExpired(linha, 1)
        raise OSError("docker sumiu")

    monkeypatch.setattr(agente.subprocess, "run", run_falso)
    assert agente.executar_docker(comando("n-t1"), "p", {})[0] is None


class ComandoFalso:
    def __init__(self, ids="abc\ndef\n", erro=None):
        self.ids = ids
        self.erro = erro
        self.chamadas = []

    def __call__(self, linha, **opcoes):
        self.chamadas.append((linha, opcoes))
        if self.erro:
            raise self.erro
        return subprocess.CompletedProcess(linha, 0, self.ids if linha[1] == "ps" else "", "")


def test_remover_orfaos_apaga_agente_tester_erp_e_depois_as_redes(monkeypatch):
    monkeypatch.setenv("SEGREDO_QUALQUER", "x")
    docker = DockerFalso({("ps", "-aq", "--filter", "name=^revisor-agente-"): (0, "abc\ndef\n", ""),
                          ("ps", "-aq", "--filter", "name=^revisor-erp-"): (0, "e1\n", ""),
                          ("ps", "-aq", "--filter", "name=^revisor-saida-"): (0, "s1\n", ""),
                          ("network", "ls"): (0, "r1 revisor-qa-proj-1-2026\n", "")})
    agente.remover_orfaos(docker)
    assert docker.linhas() == [
        ["docker", "ps", "-aq", "--filter", "name=^revisor-agente-"],
        ["docker", "rm", "-f", "abc"], ["docker", "rm", "-f", "def"],
        ["docker", "ps", "-aq", "--filter", "name=^revisor-tester-"],
        ["docker", "ps", "-aq", "--filter", "name=^revisor-erp-"],
        ["docker", "rm", "-f", "e1"],
        ["docker", "ps", "-aq", "--filter", "name=^revisor-saida-"],
        ["docker", "rm", "-f", "s1"],
        ["docker", "ps", "-aq", "--filter", "name=^revisor-novnc-"],
        ["docker", "network", "ls", "--format", "{{.ID}} {{.Name}}"],
        ["docker", "network", "rm", "r1"],
    ]
    assert all(opcoes["timeout"] == 60 and "SEGREDO_QUALQUER" not in opcoes["env"] for _, opcoes in docker.chamadas)


def test_remover_orfaos_so_apaga_o_que_comeca_com_o_prefixo():
    # O filtro ancorado (^) deixa o Docker de fora de um `meu-revisor-erp-x`; a rede é filtrada aqui.
    docker = DockerFalso({("network", "ls"): (0, "n1 outra-revisor-qa-y\nn2 revisor-qa-z\nn3 bridge\n", "")})
    agente.remover_orfaos(docker)
    filtros = [linha[-1] for linha in docker.linhas() if linha[1] == "ps"]
    assert filtros == ["name=^revisor-agente-", "name=^revisor-tester-", "name=^revisor-erp-", "name=^revisor-saida-",
                       "name=^revisor-novnc-"]
    assert [linha for linha in docker.linhas() if linha[1:3] == ["network", "rm"]] == [
        ["docker", "network", "rm", "n2"]]


def test_erro_numa_etapa_da_limpeza_nao_impede_as_outras():
    docker = DockerFalso({("ps", "-aq", "--filter", "name=^revisor-agente-"): subprocess.TimeoutExpired("docker", 60),
                          ("ps", "-aq", "--filter", "name=^revisor-tester-"): FileNotFoundError("docker"),
                          ("ps", "-aq", "--filter", "name=^revisor-erp-"): (0, "e1\n", ""),
                          ("network", "ls"): (0, "r1 revisor-qa-x\n", "")})
    agente.remover_orfaos(docker)
    assert ["docker", "rm", "-f", "e1"] in docker.linhas()
    assert docker.linhas()[-1] == ["docker", "network", "rm", "r1"]


def test_remover_orfaos_engole_erro_e_timeout():
    agente.remover_orfaos(ComandoFalso(erro=subprocess.TimeoutExpired("docker", 60)))
    agente.remover_orfaos(ComandoFalso(erro=FileNotFoundError("docker")))


def test_comando_docker_usa_a_origem_do_trabalho(monkeypatch):
    monkeypatch.setenv("REVISOR_DIR_BASE", "/b")
    linha = comando()
    assert linha[linha.index("-v") + 1] == f"{os.path.join('/b', 'trabalho')}:/trabalho:ro"
    assert linha[linha.index("-w") + 1] == "/trabalho/wt"


def test_ambiente_do_docker_leva_o_minimo_do_windows_e_nenhum_segredo(monkeypatch):
    monkeypatch.setenv("SYSTEMROOT", r"C:\Windows")
    monkeypatch.setenv("USERPROFILE", r"C:\Users\revisor")
    monkeypatch.setenv("REVISOR_BANCO_SENHA", "senha-banco-1")
    ambiente = agente.ambiente_docker(config_teste())
    assert ambiente["SYSTEMROOT"] == r"C:\Windows" and ambiente["USERPROFILE"] == r"C:\Users\revisor"
    assert "REVISOR_BANCO_SENHA" not in ambiente


def test_ambiente_minimo_leva_o_que_o_docker_precisa_e_nenhum_token(monkeypatch):
    monkeypatch.setenv("DOCKER_HOST", "tcp://127.0.0.1:2375")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "oauth-segredo-123")
    ambiente = agente.ambiente_minimo()
    assert ambiente["DOCKER_HOST"] == "tcp://127.0.0.1:2375"
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in ambiente


def test_executar_docker_usa_o_teto_pedido(monkeypatch):
    tetos = []

    def run_falso(linha, **opcoes):
        tetos.append(opcoes["timeout"])
        if len(tetos) == 1:
            raise subprocess.TimeoutExpired(linha, 1)
        return subprocess.CompletedProcess(linha, 0, "", "")

    monkeypatch.setattr(agente.subprocess, "run", run_falso)
    assert agente.executar_docker(comando("n-t1"), "p", {}, timeout_s=3600) == (None, "", "agente passou de 3600 s")
    assert tetos[0] == 3600


def test_executar_uma_vez_devolve_a_saida_e_as_metricas():
    estruturada, metricas = agente.executar_uma_vez(ExecutarFalso(resultado_cli()), comando(), "p", {}, VALIDADOR)
    assert estruturada == saida() and metricas.passos == 8


def test_executar_uma_vez_nao_repete_a_sessao_que_falhou():
    executar = ExecutarFalso(resultado_cli(subtype="error_during_execution", is_error=True, result="quebrou"),
                             resultado_cli())
    with pytest.raises(agente.FalhaAgente):
        agente.executar_uma_vez(executar, comando(), "p", {}, VALIDADOR)
    assert len(executar.chamadas) == 1


def test_executar_uma_vez_sem_saida_mostra_o_erro_da_execucao():
    with pytest.raises(agente.FalhaAgente, match="agente passou de 3600 s"):
        agente.executar_uma_vez(ExecutarFalso((None, "", "agente passou de 3600 s")), comando(), "p", {}, VALIDADOR)


def test_comando_docker_monta_os_catalogos_so_para_leitura_quando_pedido():
    linha = agente.comando_docker(config_teste(), "revisor-agente-x", SCHEMA_COMPACTO, catalogos="/srv/catalogos")
    assert "-v /srv/catalogos:/catalogos:ro" in " ".join(linha)
    assert "/catalogos" not in " ".join(comando())


def test_executar_agente_leva_os_catalogos_ao_comando():
    executar = ExecutarFalso(resultado_cli())
    agente.executar_agente(config_teste(), "p", "revisor-agente-x", SCHEMA_COMPACTO, VALIDADOR, executar,
                           catalogos="/srv/catalogos")
    assert "/srv/catalogos:/catalogos:ro" in " ".join(executar.chamadas[0][0])


def test_executar_uma_vez_com_imagem_ausente_e_erro_docker():
    with pytest.raises(agente.ErroDocker):
        agente.executar_uma_vez(ExecutarFalso((125, "", "Unable to find image")), comando(), "p", {}, VALIDADOR)
