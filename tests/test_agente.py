import os
import subprocess

from conftest import config_teste

from revisor_ia import agente
from revisor_ia.revisor import SCHEMA_COMPACTO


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


def test_remover_orfaos_lista_e_remove_cada_container(monkeypatch):
    monkeypatch.setenv("SEGREDO_QUALQUER", "x")
    executar = ComandoFalso()
    agente.remover_orfaos(executar)
    assert executar.chamadas[0][0] == ["docker", "ps", "-aq", "--filter", "name=revisor-agente-"]
    assert [c[0] for c in executar.chamadas[1:]] == [["docker", "rm", "-f", "abc"], ["docker", "rm", "-f", "def"]]
    assert all(c[1]["timeout"] == 60 and "SEGREDO_QUALQUER" not in c[1]["env"] for c in executar.chamadas)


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
