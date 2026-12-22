import subprocess

import pytest

from conftest import ExecutarFalso, config_teste, resultado_cli, saida
from revisor_ia.agente import AgenteDocker, ContainerDocker
from revisor_ia.erros import FalhaRevisao, TetoPassos
from revisor_ia.resposta import SchemaDaResposta

SCHEMA = SchemaDaResposta("schema_saida.json")
FORA_DO_SCHEMA = {"resumo": 1}


def rodar(*respostas, nome="n"):
    executar = ExecutarFalso(*respostas)
    return AgenteDocker(config_teste(), executar).rodar("p", nome, SCHEMA), executar


def test_rodar_devolve_a_saida_estruturada_e_as_metricas():
    (estruturada, metricas), executar = rodar(resultado_cli())
    assert estruturada == saida() and metricas.custo_usd == 0.5 and len(executar.chamadas) == 1


def test_falhas_antes_do_sucesso_entram_na_soma():
    (_, metricas), _ = rodar(resultado_cli(structured_output=FORA_DO_SCHEMA), resultado_cli())
    assert (metricas.custo_usd, metricas.passos) == (pytest.approx(1.0), 16)


def test_tres_falhas_desistem_com_o_motivo_da_ultima():
    with pytest.raises(FalhaRevisao, match="^código 5: a saída do claude -p não é JSON$") as erro:
        rodar((3, "", "primeira"), resultado_cli(structured_output=FORA_DO_SCHEMA), (5, "lixo", "ignorado"))
    assert erro.value.metricas.custo_usd == 0.5


def test_teto_soma_as_tentativas_anteriores():
    teto = resultado_cli(subtype="error_max_turns", is_error=True, structured_output=None, num_turns=40)
    with pytest.raises(TetoPassos) as erro:
        rodar(resultado_cli(structured_output=FORA_DO_SCHEMA), teto)
    assert (erro.value.metricas.custo_usd, erro.value.metricas.passos) == (pytest.approx(1.0), 48)


def test_comando_docker_isola_o_agente():
    _, executar = rodar(resultado_cli(), nome="revisor-agente-x")
    comando = executar.chamadas[0][0]
    texto = " ".join(comando)
    assert {"--rm", "-i", "--strict-mcp-config"} <= set(comando)
    for trecho in ("--memory 2g", "--memory-swap 2g", "--pids-limit 256", "--user 10001:10001",
                   "--permission-mode dontAsk", "--cap-drop ALL", "--security-opt no-new-privileges",
                   "-v revisor-trabalho:/trabalho:ro", "-w /trabalho/wt", "--tools Read,Grep,Glob",
                   "--disallowedTools mcp__*", "--setting-sources project",
                   "--settings /opt/revisor/settings-agente.json", "--max-turns 40", "--effort high",
                   "--model claude-opus-5-5", "--output-format json", "-e LANG=C.UTF-8"):
        assert trecho in texto, trecho
    assert comando[comando.index("-e") + 1] == "CLAUDE_CODE_OAUTH_TOKEN"
    assert "ANTHROPIC_API_KEY" not in texto
    assert "oauth-segredo-123" not in texto
    assert "docker.sock" not in texto and "revisor-repo" not in texto and "revisor-dados" not in texto


def test_ambiente_do_docker_leva_so_o_token_oauth(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-api")
    monkeypatch.setenv("REVISOR_JIRA_TOKEN", "jira-segredo-456")
    _, executar = rodar(resultado_cli())
    ambiente = executar.chamadas[0][2]
    assert ambiente["CLAUDE_CODE_OAUTH_TOKEN"] == "oauth-segredo-123"
    assert "ANTHROPIC_API_KEY" not in ambiente and "REVISOR_JIRA_TOKEN" not in ambiente


def test_timeout_remove_o_container_com_rm_f_e_conta_como_falha():
    chamadas = []

    def run_falso(comando, **opcoes):
        chamadas.append((comando, opcoes))
        if len(chamadas) == 1:
            raise subprocess.TimeoutExpired(comando, 1)
        raise subprocess.TimeoutExpired(comando, 60)

    codigo, saida_padrao, saida_erro = ContainerDocker(run_falso).executar(
        ["docker", "run", "--name", "n-t1"], "p", {})
    assert chamadas[1][0] == ["docker", "rm", "-f", "n-t1"]
    assert chamadas[1][1]["timeout"] == 60
    assert codigo is None and "1800" in saida_erro


def test_timeout_com_docker_ausente_nao_propaga():
    chamadas = []

    def run_falso(comando, **opcoes):
        chamadas.append(comando)
        if len(chamadas) == 1:
            raise subprocess.TimeoutExpired(comando, 1)
        raise OSError("docker sumiu")

    assert ContainerDocker(run_falso).executar(["docker", "run", "--name", "n-t1"], "p", {})[0] is None


def test_container_devolve_codigo_e_saidas_do_docker():
    def run_falso(comando, **opcoes):
        assert opcoes["input"] == "p" and opcoes["timeout"] == 1800 and opcoes["errors"] == "replace"
        return subprocess.CompletedProcess(comando, 3, "saída", "erro")

    assert ContainerDocker(run_falso).executar(["docker", "run", "--name", "n"], "p", {}) == (3, "saída", "erro")


class ComandoFalso:
    def __init__(self, ids="abc\ndef\n", erro=None):
        self.ids = ids
        self.erro = erro
        self.chamadas = []

    def __call__(self, comando, **opcoes):
        self.chamadas.append((comando, opcoes))
        if self.erro:
            raise self.erro
        return subprocess.CompletedProcess(comando, 0, self.ids if comando[1] == "ps" else "", "")


def test_remover_orfaos_lista_e_remove_cada_container(monkeypatch):
    monkeypatch.setenv("SEGREDO_QUALQUER", "x")
    executar = ComandoFalso()
    ContainerDocker(executar).remover_orfaos()
    assert executar.chamadas[0][0] == ["docker", "ps", "-aq", "--filter", "name=revisor-agente-"]
    assert [c[0] for c in executar.chamadas[1:]] == [["docker", "rm", "-f", "abc"], ["docker", "rm", "-f", "def"]]
    assert all(c[1]["timeout"] == 60 and "SEGREDO_QUALQUER" not in c[1]["env"] for c in executar.chamadas)


def test_remover_orfaos_engole_erro_e_timeout():
    ContainerDocker(ComandoFalso(erro=subprocess.TimeoutExpired("docker", 60))).remover_orfaos()
    ContainerDocker(ComandoFalso(erro=FileNotFoundError("docker"))).remover_orfaos()
