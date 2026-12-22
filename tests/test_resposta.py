import json

import pytest

from conftest import resultado_cli, saida
from revisor_ia.erros import ErroDocker, FalhaRevisao, LimiteUso, TetoPassos
from revisor_ia.resposta import RespostaClaude, SchemaDaResposta

SCHEMA = SchemaDaResposta("schema_saida.json")


def interpretar(texto):
    return RespostaClaude.de_texto(texto).interpretada(SCHEMA)


def test_resposta_valida_devolve_a_saida_e_as_metricas():
    estruturada, metricas = interpretar(resultado_cli())
    assert estruturada == saida()
    assert (metricas.custo_usd, metricas.passos, metricas.cache_gravacao, metricas.duracao_ms) == (0.5, 8, 200, 1000)


def test_resposta_em_lista_usa_a_ultima_mensagem_result():
    mensagens = [json.loads(resultado_cli(total_cost_usd=9.0)), {"type": "assistant"}, json.loads(resultado_cli())]
    _, metricas = interpretar(json.dumps(mensagens))
    assert metricas.custo_usd == 0.5


def test_texto_que_nao_e_json_falha_sem_metricas():
    with pytest.raises(FalhaRevisao, match="não é JSON") as erro:
        RespostaClaude.de_texto("lixo")
    assert erro.value.metricas.custo_usd == 0


def test_json_que_nao_e_objeto_falha():
    with pytest.raises(FalhaRevisao, match="não é um objeto"):
        RespostaClaude.de_texto("42")


def test_teto_leva_as_metricas_da_resposta():
    with pytest.raises(TetoPassos) as erro:
        interpretar(resultado_cli(subtype="error_max_turns", is_error=True, structured_output=None, num_turns=40))
    assert erro.value.metricas.passos == 40


def test_limite_de_uso_vem_antes_da_falha():
    with pytest.raises(LimiteUso):
        interpretar(resultado_cli(is_error=True, structured_output=None, api_error_status=429))


def test_autenticacao_recusada_vira_erro_docker():
    with pytest.raises(ErroDocker, match="autenticação do Claude recusada"):
        interpretar(resultado_cli(is_error=True, structured_output=None, api_error_status=401, result=""))


def test_errors_que_nao_e_lista_quebra_mesmo_na_resposta_de_sucesso():
    with pytest.raises(TypeError):
        interpretar(resultado_cli(errors=5))


def test_schema_recusa_saida_fora_dele_com_as_metricas():
    with pytest.raises(FalhaRevisao, match="^JSON fora do schema: ") as erro:
        interpretar(resultado_cli(structured_output={"resumo": 1}))
    assert erro.value.metricas.custo_usd == 0.5


def test_schema_vai_compacto_nas_opcoes_do_claude():
    opcao, texto = SCHEMA.opcoes_do_claude()
    assert opcao == "--json-schema" and "achados" in json.loads(texto)["properties"]
    assert texto == json.dumps(json.loads(texto), separators=(",", ":"))
