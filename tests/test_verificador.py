import copy
import dataclasses
import json

import pytest

from conftest import ExecutarFalso, achado, config_teste, resultado_cli, saida
from revisor_ia.dominio import SaidaRevisao
from revisor_ia.modelos import Chamado
from revisor_ia.preparador import Preparo
from revisor_ia.erros import ErroDocker, LimiteUso
from revisor_ia.agente import AgenteDocker
from revisor_ia.verificador import Verificador

CHAMADO = Chamado("PROJ-1", "Corrigir salvar", "Ao salvar, some o campo")
PREPARO = Preparo("feature/PROJ-1", [], "h" * 40, "m" * 40, "completa", None,
                  "diff --git a/src/A.java b/src/A.java\n+x\n", ["src/A.java"], [], [], "src/A.java | +1 -0")


def vereditos(*itens):
    return {"verificacoes": [{"indice": indice, "veredito": veredito, "motivo": "src/A.java:10"}
                             for indice, veredito in itens]}


def rodar(resposta, *respostas):
    executar = ExecutarFalso(*respostas)
    verificador = Verificador(AgenteDocker(config_teste(), executar))
    return verificador.verificar(CHAMADO, PREPARO, SaidaRevisao.de_dict(resposta), "n"), executar


def achados_do(resultado):
    return resultado.saida.para_dict()["achados"]


def test_sem_grave_nem_medio_nao_chama_o_agente():
    resultado, executar = rodar(saida([achado("baixo")]))
    assert resultado.situacao == "nao_rodou" and executar.chamadas == []


def test_refutado_sai_plausivel_rebaixa_confirmado_fica_e_baixo_nao_vai():
    resposta = saida([achado("grave", problema="g-confirmado"), achado("baixo", problema="b"),
                      achado("grave", problema="g-plausivel"), achado("medio", problema="m-refutado")])
    resultado, executar = rodar(resposta, resultado_cli(
        structured_output=vereditos((0, "confirmado"), (1, "plausivel"), (2, "refutado"))))
    assert [(a["problema"], a["gravidade"]) for a in achados_do(resultado)] == \
           [("g-confirmado", "grave"), ("b", "baixo"), ("g-plausivel", "medio")]
    assert (resultado.situacao, resultado.descartados, resultado.rebaixados) == ("ok", 1, 1)
    prompt = executar.chamadas[0][1]
    assert '"indice": 2' in prompt and "m-refutado" in prompt and '"problema": "b"' not in prompt
    assert resultado.metricas.custo_usd == 0.5


def test_achado_sem_veredito_conta_como_plausivel():
    resultado, _ = rodar(saida([achado("grave")]), resultado_cli(structured_output=vereditos()))
    assert achados_do(resultado)[0]["gravidade"] == "medio" and resultado.rebaixados == 1


def test_usa_o_schema_da_verificacao():
    _, executar = rodar(saida([achado("medio")]), resultado_cli(structured_output=vereditos((0, "confirmado"))))
    comando = executar.chamadas[0][0]
    assert "verificacoes" in json.loads(comando[comando.index("--json-schema") + 1])["properties"]


def test_falha_da_verificacao_rebaixa_todos_os_graves():
    resultado, executar = rodar(saida([achado("grave"), achado("medio")]), "lixo", "lixo", "lixo")
    assert len(executar.chamadas) == 3
    assert resultado.situacao == "falhou" and resultado.rebaixados == 1
    assert [a["gravidade"] for a in achados_do(resultado)] == ["medio", "medio"]


def test_teto_da_verificacao_tambem_rebaixa():
    resultado, _ = rodar(saida([achado("grave")]),
                         resultado_cli(subtype="error_max_turns", is_error=True, structured_output=None))
    assert resultado.situacao == "falhou" and achados_do(resultado)[0]["gravidade"] == "medio"


def test_limite_de_uso_propaga():
    with pytest.raises(LimiteUso):
        rodar(saida([achado("grave")]), resultado_cli(is_error=True, structured_output=None, api_error_status=429))


def test_veredito_duplicado_divergente_vale_plausivel():
    resultado, _ = rodar(saida([achado("grave")]),
                         resultado_cli(structured_output=vereditos((0, "refutado"), (0, "confirmado"))))
    assert achados_do(resultado)[0]["gravidade"] == "medio"
    assert (resultado.descartados, resultado.rebaixados) == (0, 1)


def test_veredito_duplicado_igual_vale_o_veredito():
    resultado, _ = rodar(saida([achado("grave")]),
                         resultado_cli(structured_output=vereditos((0, "refutado"), (0, "refutado"))))
    assert achados_do(resultado) == [] and resultado.descartados == 1


def test_indice_fora_do_intervalo_falha_a_verificacao():
    resposta = saida([achado("grave"), achado("grave"), achado("medio")])
    resultado, _ = rodar(resposta, resultado_cli(
        structured_output=vereditos((1, "refutado"), (2, "refutado"), (3, "refutado"))))
    assert resultado.situacao == "falhou" and resultado.descartados == 0
    assert [a["gravidade"] for a in achados_do(resultado)] == ["medio", "medio", "medio"]
    assert resultado.rebaixados == 2 and resultado.metricas.custo_usd == 0.5


def test_saida_devolvida_nao_compartilha_dicionarios_com_a_recebida():
    original = saida([achado("grave"), achado("baixo")])
    copia = copy.deepcopy(original)
    resultado, _ = rodar(original, resultado_cli(structured_output=vereditos((0, "confirmado"))))
    devolvida = resultado.saida.para_dict()
    devolvida["achados"][0]["problema"] = "alterado"
    devolvida["achados"][1]["problema"] = "alterado"
    devolvida["roteiro_qa"][0]["tela"] = "alterado"
    assert original == copia and resultado.saida.para_dict() != devolvida


def test_medio_plausivel_continua_medio_e_nao_conta_rebaixado():
    resultado, _ = rodar(saida([achado("medio")]), resultado_cli(structured_output=vereditos((0, "plausivel"))))
    assert achados_do(resultado)[0]["gravidade"] == "medio" and resultado.rebaixados == 0


def test_grave_refutado_conta_como_descartado():
    resultado, _ = rodar(saida([achado("grave")]), resultado_cli(structured_output=vereditos((0, "refutado"))))
    assert achados_do(resultado) == [] and (resultado.descartados, resultado.rebaixados) == (1, 0)


def test_erro_do_docker_propaga():
    with pytest.raises(ErroDocker):
        rodar(saida([achado("grave")]), (125, "", "daemon parado"))


def test_teto_chama_uma_vez_e_devolve_as_metricas_do_teto():
    resultado, executar = rodar(saida([achado("grave")]),
                                resultado_cli(subtype="error_max_turns", is_error=True, structured_output=None))
    assert len(executar.chamadas) == 1
    assert (resultado.metricas.custo_usd, resultado.metricas.passos) == (0.5, 8)


def test_verificador_confirma_o_grave_e_devolve_resultado_imutavel():
    executar = ExecutarFalso(resultado_cli(structured_output=vereditos((0, "confirmado"))))
    verificador = Verificador(AgenteDocker(config_teste(), executar))
    resultado = verificador.verificar(CHAMADO, PREPARO, SaidaRevisao.de_dict(saida([achado("grave")])), "n")
    assert (resultado.situacao, achados_do(resultado)[0]["gravidade"]) == ("ok", "grave")
    with pytest.raises(dataclasses.FrozenInstanceError):
        resultado.situacao = "falhou"
