import pytest

from conftest import ExecutarFalso, achado, config_teste, resultado_cli, saida
from revisor_ia import revisor
from revisor_ia.agente import ErroDocker, FalhaAgente, LimiteUso, TetoPassos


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
    assert [a["gravidade"] for a in resultado.saida["achados"]] == ["medio", "medio", "medio", "grave"]
    assert (resultado.metricas.custo_usd, resultado.metricas.passos, resultado.metricas.cache_leitura) == (0.5, 8, 1000)


def test_json_invalido_tenta_tres_vezes_e_falha_somando_o_custo():
    executar = ExecutarFalso("não é json", resultado_cli(structured_output={"resumo": 1}),
                             resultado_cli(subtype="error_during_execution", is_error=True, structured_output=None))
    with pytest.raises(FalhaAgente) as erro:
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
    with pytest.raises(FalhaAgente, match="1800"):
        revisor.revisar(config_teste(), "p", "n", executar)


def test_cada_tentativa_usa_um_nome_de_container_proprio():
    executar = ExecutarFalso("lixo", "lixo", "lixo")
    with pytest.raises(FalhaAgente):
        revisor.revisar(config_teste(), "p", "n", executar)
    nomes = [comando[comando.index("--name") + 1] for comando, _, _ in executar.chamadas]
    assert nomes == ["n-t1", "n-t2", "n-t3"]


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
    with pytest.raises(FalhaAgente, match="código 3: quebrou"):
        revisor.revisar(config_teste(), "p", "n", executar)


def test_erro_sem_texto_usa_o_subtipo_como_motivo():
    sem_texto = resultado_cli(subtype="error_during_execution", is_error=True, result="", errors=[""])
    executar = ExecutarFalso(*[(1, sem_texto, "")] * 3)
    with pytest.raises(FalhaAgente, match="código 1: error_during_execution"):
        revisor.revisar(config_teste(), "p", "n", executar)
