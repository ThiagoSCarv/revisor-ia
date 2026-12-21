import json
import subprocess
from pathlib import Path

import pytest

from conftest import ExecutarFalso, achado, config_teste, resultado_cli, saida
from revisor_ia import revisor
from revisor_ia.revisor import ErroDocker, FalhaRevisao, LimiteUso, TetoPassos


def test_comando_docker_isola_o_agente():
    comando = revisor.comando_docker(config_teste(), "revisor-agente-x")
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
    ambiente = revisor.ambiente_docker(config_teste())
    assert ambiente["CLAUDE_CODE_OAUTH_TOKEN"] == "oauth-segredo-123"
    assert "ANTHROPIC_API_KEY" not in ambiente and "REVISOR_JIRA_TOKEN" not in ambiente


def test_prompt_grande_vai_pelo_stdin_e_nao_no_argumento():
    executar = ExecutarFalso(resultado_cli())
    prompt = "x" * 300_000
    revisor.revisar(config_teste(), prompt, "n", executar)
    comando, enviado, _ = executar.chamadas[0]
    assert enviado == prompt
    assert max(len(argumento) for argumento in comando) < 131072


def test_sucesso_devolve_metricas_e_rebaixa_grave_sem_prova():
    resposta = saida([achado("grave", linha=0), achado("grave", cenario=" "), achado("grave", arquivo=""),
                      achado("grave")])
    resultado = revisor.revisar(config_teste(), "p", "n", ExecutarFalso(resultado_cli(structured_output=resposta)))
    assert [a["gravidade"] for a in resultado.saida.para_dict()["achados"]] == ["medio", "medio", "medio", "grave"]
    assert (resultado.metricas.custo_usd, resultado.metricas.passos, resultado.metricas.cache_leitura) == (0.5, 8, 1000)


def test_json_invalido_tenta_tres_vezes_e_falha_somando_o_custo():
    executar = ExecutarFalso("não é json", resultado_cli(structured_output={"resumo": 1}),
                             resultado_cli(subtype="error_during_execution", is_error=True, structured_output=None))
    with pytest.raises(FalhaRevisao) as erro:
        revisor.revisar(config_teste(), "p", "n", executar)
    assert len(executar.chamadas) == 3
    assert erro.value.metricas.custo_usd == pytest.approx(1.0)


def test_segunda_tentativa_valida_encerra():
    executar = ExecutarFalso("lixo", resultado_cli())
    revisor.revisar(config_teste(), "p", "n", executar)
    assert len(executar.chamadas) == 2


def test_teto_de_passos_nao_tenta_de_novo():
    executar = ExecutarFalso(resultado_cli(subtype="error_max_turns", is_error=True, structured_output=None,
                                           num_turns=40))
    with pytest.raises(TetoPassos) as erro:
        revisor.revisar(config_teste(), "p", "n", executar)
    assert erro.value.metricas.passos == 40 and len(executar.chamadas) == 1


@pytest.mark.parametrize("campos", [{"api_error_status": 429, "result": ""},
                                    {"result": "Claude usage limit reached. Your limit will reset at 5pm"}])
def test_limite_de_uso_levanta_sem_tentar_de_novo(campos):
    executar = ExecutarFalso(resultado_cli(is_error=True, structured_output=None, **campos))
    with pytest.raises(LimiteUso):
        revisor.revisar(config_teste(), "p", "n", executar)
    assert len(executar.chamadas) == 1


def test_erro_do_proprio_docker_nao_conta_como_tentativa():
    executar = ExecutarFalso((125, "", "Cannot connect to the Docker daemon"))
    with pytest.raises(ErroDocker):
        revisor.revisar(config_teste(), "p", "n", executar)
    assert len(executar.chamadas) == 1


def test_timeout_conta_como_falha():
    executar = ExecutarFalso(*[(None, "", "agente passou de 1800 s")] * 3)
    with pytest.raises(FalhaRevisao, match="1800"):
        revisor.revisar(config_teste(), "p", "n", executar)


def test_cada_tentativa_usa_um_nome_de_container_proprio():
    executar = ExecutarFalso("lixo", "lixo", "lixo")
    with pytest.raises(FalhaRevisao):
        revisor.revisar(config_teste(), "p", "n", executar)
    nomes = [comando[comando.index("--name") + 1] for comando, _, _ in executar.chamadas]
    assert nomes == ["n-t1", "n-t2", "n-t3"]


def test_timeout_remove_o_container_com_rm_f_e_conta_como_falha(monkeypatch):
    chamadas = []

    def run_falso(comando, **opcoes):
        chamadas.append((comando, opcoes))
        if len(chamadas) == 1:
            raise subprocess.TimeoutExpired(comando, 1)
        raise subprocess.TimeoutExpired(comando, 60)

    monkeypatch.setattr(revisor.subprocess, "run", run_falso)
    codigo, saida_padrao, saida_erro = revisor.executar_docker(
        revisor.comando_docker(config_teste(), "n-t1"), "p", {})
    assert chamadas[1][0] == ["docker", "rm", "-f", "n-t1"]
    assert chamadas[1][1]["timeout"] == 60
    assert codigo is None and "1800" in saida_erro


def test_timeout_com_docker_ausente_nao_propaga(monkeypatch):
    chamadas = []

    def run_falso(comando, **opcoes):
        chamadas.append(comando)
        if len(chamadas) == 1:
            raise subprocess.TimeoutExpired(comando, 1)
        raise OSError("docker sumiu")

    monkeypatch.setattr(revisor.subprocess, "run", run_falso)
    assert revisor.executar_docker(revisor.comando_docker(config_teste(), "n-t1"), "p", {})[0] is None


def test_mensagem_atual_de_limite_levanta_limite_de_uso():
    executar = ExecutarFalso(resultado_cli(is_error=True, structured_output=None,
                                           result="You've hit your session limit · resets 3:45pm"))
    with pytest.raises(LimiteUso):
        revisor.revisar(config_teste(), "p", "n", executar)


@pytest.mark.parametrize("campos", [{"api_error_status": 401, "result": ""},
                                    {"result": "Invalid API key · Please run /login"}])
def test_autenticacao_recusada_vira_erro_de_infraestrutura(campos):
    executar = ExecutarFalso(resultado_cli(is_error=True, structured_output=None, **campos))
    with pytest.raises(ErroDocker, match="autenticação do Claude recusada"):
        revisor.revisar(config_teste(), "p", "n", executar)
    assert len(executar.chamadas) == 1


def test_docker_que_nao_executa_a_imagem_vira_erro_de_infraestrutura():
    executar = ExecutarFalso((127, "", "exec: claude: not found"))
    with pytest.raises(ErroDocker):
        revisor.revisar(config_teste(), "p", "n", executar)
    assert len(executar.chamadas) == 1


def test_motivo_da_falha_traz_o_codigo_de_saida():
    executar = ExecutarFalso(*[(3, "", "quebrou")] * 3)
    with pytest.raises(FalhaRevisao, match="código 3: quebrou"):
        revisor.revisar(config_teste(), "p", "n", executar)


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
    revisor.remover_orfaos(executar)
    assert executar.chamadas[0][0] == ["docker", "ps", "-aq", "--filter", "name=revisor-agente-"]
    assert [c[0] for c in executar.chamadas[1:]] == [["docker", "rm", "-f", "abc"], ["docker", "rm", "-f", "def"]]
    assert all(c[1]["timeout"] == 60 and "SEGREDO_QUALQUER" not in c[1]["env"] for c in executar.chamadas)


def test_remover_orfaos_engole_erro_e_timeout():
    revisor.remover_orfaos(ComandoFalso(erro=subprocess.TimeoutExpired("docker", 60)))
    revisor.remover_orfaos(ComandoFalso(erro=FileNotFoundError("docker")))


def test_erro_sem_texto_usa_o_subtipo_como_motivo():
    sem_texto = resultado_cli(subtype="error_during_execution", is_error=True, result="", errors=[""])
    executar = ExecutarFalso(*[(1, sem_texto, "")] * 3)
    with pytest.raises(FalhaRevisao, match="código 1: error_during_execution"):
        revisor.revisar(config_teste(), "p", "n", executar)


FORA_DO_SCHEMA = {"resumo": 1}


def _schema_compacto(nome):
    schema = json.loads((Path(revisor.__file__).with_name(nome)).read_text(encoding="utf-8"))
    return json.dumps(schema, separators=(",", ":"))


def test_comando_do_agente_sai_inteiro_e_na_ordem():
    executar = ExecutarFalso(resultado_cli())
    revisor.revisar(config_teste(), "p", "revisor-agente-x", executar)
    assert executar.chamadas[0][0] == [
        "docker", "run", "--rm", "-i", "--name", "revisor-agente-x-t1",
        "--memory", "2g", "--memory-swap", "2g", "--pids-limit", "256", "--user", "10001:10001",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/home/agente:rw,uid=10001,gid=10001,size=256m",
        "-v", "revisor-trabalho:/trabalho:ro", "-w", "/trabalho/wt",
        "-e", "CLAUDE_CODE_OAUTH_TOKEN", "-e", "LANG=C.UTF-8",
        "revisor-ia-agente:fase1",
        "claude", "-p", "--model", "claude-opus-5-5", "--effort", "high",
        "--max-turns", "40", "--output-format", "json", "--json-schema", _schema_compacto("schema_saida.json"),
        "--tools", "Read,Grep,Glob", "--disallowedTools", "mcp__*",
        "--setting-sources", "project", "--strict-mcp-config", "--settings", "/opt/revisor/settings-agente.json",
        "--permission-mode", "dontAsk",
    ]


def test_resposta_em_lista_usa_a_ultima_mensagem_result():
    mensagens = [json.loads(resultado_cli(total_cost_usd=9.0)), {"type": "assistant"}, json.loads(resultado_cli())]
    resultado = revisor.revisar(config_teste(), "p", "n", ExecutarFalso(json.dumps(mensagens)))
    assert resultado.metricas.custo_usd == 0.5


def test_resposta_que_nao_e_objeto_falha():
    with pytest.raises(FalhaRevisao, match="^código 0: a saída do claude -p não é um objeto$"):
        revisor.revisar(config_teste(), "p", "n", ExecutarFalso("42", "42", "42"))


def test_saida_fora_do_schema_diz_o_motivo():
    executar = ExecutarFalso(*[resultado_cli(structured_output=FORA_DO_SCHEMA)] * 3)
    with pytest.raises(FalhaRevisao, match="^código 0: JSON fora do schema: "):
        revisor.revisar(config_teste(), "p", "n", executar)


def test_teto_depois_de_falha_soma_as_metricas():
    teto = resultado_cli(subtype="error_max_turns", is_error=True, structured_output=None, num_turns=40)
    executar = ExecutarFalso(resultado_cli(structured_output=FORA_DO_SCHEMA), teto)
    with pytest.raises(TetoPassos) as erro:
        revisor.revisar(config_teste(), "p", "n", executar)
    assert (erro.value.metricas.custo_usd, erro.value.metricas.passos) == (pytest.approx(1.0), 48)


def test_sucesso_depois_de_falha_soma_as_metricas():
    executar = ExecutarFalso(resultado_cli(structured_output=FORA_DO_SCHEMA), resultado_cli())
    resultado = revisor.revisar(config_teste(), "p", "n", executar)
    assert (resultado.metricas.custo_usd, resultado.metricas.passos) == (pytest.approx(1.0), 16)


@pytest.mark.parametrize("codigo", [125, 126, 127])
def test_codigo_de_erro_do_docker_para_na_primeira_tentativa(codigo):
    executar = ExecutarFalso((codigo, "", "docker recusou"))
    with pytest.raises(ErroDocker, match="docker recusou"):
        revisor.revisar(config_teste(), "p", "n", executar)
    assert len(executar.chamadas) == 1
