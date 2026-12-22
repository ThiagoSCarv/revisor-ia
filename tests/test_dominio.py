import dataclasses

import pytest
from conftest import achado, saida, saida_revisao

from revisor_ia.constantes import Gravidade, Veredito
from revisor_ia.dominio import (Achado, Achados, ChaveChamado, ChaveInvalida, DesfechoDaVerificacao, SaidaRevisao,
                                Vereditos)
from revisor_ia.modelos import Metricas, RegistroRevisao


def test_chave_valida_gera_o_nome_do_agente():
    assert ChaveChamado("PROJ-12").nome_do_agente(1700000000) == "revisor-agente-proj-12-1700000000"


def test_nome_do_agente_aceita_o_papel_antes_da_chave():
    assert ChaveChamado("PROJ-50").nome_do_agente(7, "calibragem") == "revisor-agente-calibragem-proj-50-7"


@pytest.mark.parametrize("texto", ["proj-1", "AB_C-1", "PROJ", "../x", "PROJ-1 ", "P-1"])
def test_chave_fora_do_padrao_nao_nasce(texto):
    with pytest.raises(ChaveInvalida):
        ChaveChamado(texto)


def test_chave_vira_texto():
    assert str(ChaveChamado("PROJ-1")) == "PROJ-1"


def test_chave_diz_o_projeto():
    assert ChaveChamado("AB2-10").projeto() == "AB2"


def test_achado_vai_e_volta_de_dict():
    dados = achado("grave", arquivo="src/B.java", linha=3, problema="p", cenario="c", sugestao="s")
    convertido = Achado.de_dict(dados)
    assert convertido.gravidade is Gravidade.GRAVE
    assert convertido.para_dict() == dados and list(convertido.para_dict()) == list(dados)


def test_achado_para_dict_escreve_a_gravidade_como_texto():
    assert type(Achado.de_dict(achado("medio")).para_dict()["gravidade"]) is str


def gravidades(achados):
    return [item["gravidade"] for item in achados.para_lista()]


def test_achados_vao_e_voltam_de_lista():
    lista = [achado("grave", problema="a"), achado("baixo", problema="b")]
    achados = Achados.de_lista(lista)
    assert achados.para_lista() == lista and len(achados) == 2
    assert [item.problema for item in achados] == ["a", "b"]


def test_achados_de_filtra_pela_gravidade():
    achados = Achados.de_lista([achado("grave", problema="1"), achado("medio"), achado("grave", problema="2")])
    assert [item["problema"] for item in achados.de_gravidade(Gravidade.GRAVE).para_lista()] == ["1", "2"]


def test_com_graves_rebaixados_so_mexe_nos_graves():
    achados = Achados.de_lista([achado("grave"), achado("medio"), achado("baixo")])
    assert gravidades(achados.com_graves_rebaixados()) == ["medio", "medio", "baixo"]


def test_rebaixa_so_o_grave_sem_arquivo_linha_ou_cenario():
    achados = Achados.de_lista([achado("grave", linha=0), achado("grave", cenario=" "), achado("grave", arquivo=""),
                                achado("grave"), achado("baixo", linha=0)])
    assert gravidades(achados.com_graves_sem_prova_rebaixados()) == ["medio", "medio", "medio", "grave", "baixo"]


def test_para_verificacao_leva_so_graves_e_medios():
    achados = Achados.de_lista([achado("baixo"), achado("grave"), achado("baixo"), achado("medio")])
    numerados = achados.para_verificacao()
    assert [(numero, dados["gravidade"]) for numero, dados in numerados] == [(0, "grave"), (1, "medio")]
    assert len(achados.verificaveis()) == 2


def test_verificaveis_mantem_graves_e_medios_na_ordem():
    achados = Achados.de_lista([achado("medio", problema="m"), achado("baixo"), achado("grave", problema="g")])
    assert [item["problema"] for item in achados.verificaveis().para_lista()] == ["m", "g"]


def test_para_verificacao_numera_os_alvos_em_ordem():
    achados = Achados.de_lista([achado("baixo"), achado("grave", problema="g"), achado("medio", problema="m")])
    numerados = achados.para_verificacao()
    assert [(numero, dados["problema"]) for numero, dados in numerados] == [(0, "g"), (1, "m")]


def test_achados_nao_mudam_quando_rebaixados():
    achados = Achados.de_lista([achado("grave")])
    achados.com_graves_rebaixados()
    assert gravidades(achados) == ["grave"]


def vereditos(*itens):
    return Vereditos.de_verificacoes([{"indice": indice, "veredito": veredito, "motivo": "src/A.java:10"}
                                      for indice, veredito in itens])


def test_veredito_do_alvo_e_o_do_agente():
    assert vereditos((0, "refutado")).do_alvo(0) is Veredito.REFUTADO


def test_alvo_sem_veredito_vale_plausivel():
    assert vereditos().do_alvo(0) is Veredito.PLAUSIVEL


def test_fora_dos_alvos_o_achado_fica_como_esta():
    achados = Achados.de_lista([achado("baixo", problema="b"), achado("grave", problema="g")])
    desfecho = achados.aplicar(vereditos((0, "refutado")))
    assert [(item.problema, item.gravidade) for item in desfecho.achados] == [("b", "baixo")]
    assert desfecho.descartados == 1


@pytest.mark.parametrize("itens, esperado", [
    (((0, "refutado"), (0, "confirmado")), Veredito.PLAUSIVEL),
    (((0, "refutado"), (0, "plausivel")), Veredito.PLAUSIVEL),
    (((0, "refutado"), (0, "refutado")), Veredito.REFUTADO),
    (((0, "plausivel"), (0, "confirmado"), (0, "confirmado")), Veredito.PLAUSIVEL),
])
def test_veredito_repetido(itens, esperado):
    assert vereditos(*itens).do_alvo(0) is esperado


def test_todos_os_indices_no_intervalo():
    assert vereditos((0, "refutado"), (1, "confirmado")).todos_no_intervalo(2)
    assert not vereditos((0, "refutado"), (2, "confirmado")).todos_no_intervalo(2)
    assert vereditos().todos_no_intervalo(0)


def test_aplicar_descarta_refutado_rebaixa_grave_plausivel_e_mantem_o_resto():
    achados = Achados.de_lista([achado("grave", problema="g-confirmado"), achado("baixo", problema="b"),
                                achado("grave", problema="g-plausivel"), achado("medio", problema="m-refutado")])
    desfecho = achados.aplicar(vereditos((0, "confirmado"), (1, "plausivel"), (2, "refutado")))
    assert [(item.problema, item.gravidade) for item in desfecho.achados] == \
           [("g-confirmado", "grave"), ("b", "baixo"), ("g-plausivel", "medio")]
    assert (desfecho.descartados, desfecho.rebaixados) == (1, 1)


def test_aplicar_medio_plausivel_continua_medio_e_nao_conta_rebaixado():
    achados = Achados.de_lista([achado("medio")])
    desfecho = achados.aplicar(vereditos((0, "plausivel")))
    assert desfecho == DesfechoDaVerificacao(achados, 0, 0)


def test_aplicar_ignora_veredito_de_indice_fora_do_intervalo():
    desfecho = Achados.de_lista([achado("grave")]).aplicar(vereditos((5, "refutado")))
    assert gravidades(desfecho.achados) == ["medio"]
    assert (desfecho.descartados, desfecho.rebaixados) == (0, 1)


def test_aplicar_sem_alvos_devolve_a_mesma_colecao():
    achados = Achados.de_lista([achado("baixo"), achado("baixo", problema="outro")])
    assert achados.aplicar(vereditos()) == DesfechoDaVerificacao(achados, 0, 0)


def test_aplicar_grave_refutado_conta_como_descartado():
    desfecho = Achados.de_lista([achado("grave")]).aplicar(vereditos((0, "refutado")))
    assert desfecho == DesfechoDaVerificacao(Achados(), 1, 0)


def test_saida_vai_e_volta_de_dict_na_mesma_ordem():
    dados = saida([achado("grave"), achado("baixo")], faltando=["f"], fora_do_escopo=["x"])
    convertida = SaidaRevisao.de_dict(dados)
    assert convertida.para_dict() == dados and list(convertida.para_dict()) == list(dados)


def test_saida_com_achados_na_primeira_chave_mantem_a_posicao():
    dados = {"achados": [achado("medio")], "resumo": "r"}
    assert list(SaidaRevisao.de_dict(dados).para_dict()) == ["achados", "resumo"]


def test_saida_sabe_se_tem_grave():
    assert saida_revisao([achado("medio"), achado("grave")]).tem_grave()
    assert not saida_revisao([achado("medio")]).tem_grave()
    assert not saida_revisao([]).tem_grave()


def test_com_achados_troca_so_os_achados():
    original = saida_revisao([achado("grave")], resumo="mantido")
    nova = original.com_achados(Achados())
    assert nova.para_dict() == saida([], resumo="mantido")
    assert original.para_dict() == saida([achado("grave")], resumo="mantido")


def test_para_dict_devolve_objetos_novos_a_cada_chamada():
    convertida = saida_revisao([achado("grave")])
    primeira = convertida.para_dict()
    primeira["achados"][0]["problema"] = "alterado"
    primeira["roteiro_qa"][0]["tela"] = "alterado"
    assert convertida.para_dict() == saida([achado("grave")])


def test_saidas_iguais_sao_iguais():
    assert saida_revisao([achado("grave")]) == saida_revisao([achado("grave")])


def test_saida_conta_os_graves():
    assert saida_revisao([achado("grave"), achado("medio"), achado("grave")]).quantidade_de_graves() == 2


def test_saida_rebaixa_todos_os_graves_e_mantem_o_resto():
    original = saida_revisao([achado("grave"), achado("baixo")], resumo="r")
    rebaixada = original.com_graves_rebaixados().para_dict()
    assert [a["gravidade"] for a in rebaixada["achados"]] == ["medio", "baixo"]
    assert rebaixada["resumo"] == "r" and original.quantidade_de_graves() == 1


def test_saida_rebaixa_so_os_graves_sem_prova():
    original = saida_revisao([achado("grave", linha=0), achado("grave")])
    rebaixada = original.com_graves_sem_prova_rebaixados().para_dict()
    assert [a["gravidade"] for a in rebaixada["achados"]] == ["medio", "grave"]


def test_saida_entrega_os_achados_verificaveis_como_lista():
    dados = saida([achado("grave"), achado("baixo"), achado("medio", problema="m")])
    verificaveis = SaidaRevisao.de_dict(dados).achados_verificaveis()
    assert verificaveis == [dados["achados"][0], dados["achados"][2]]


def test_metricas_somam_campo_a_campo_sem_mudar_as_parcelas():
    primeira = Metricas(custo_usd=0.5, tokens_entrada=1, tokens_saida=2, cache_leitura=3, cache_gravacao=4, passos=5,
                        duracao_ms=6)
    segunda = Metricas(custo_usd=0.25, tokens_entrada=10, tokens_saida=20, cache_leitura=30, cache_gravacao=40,
                       passos=50, duracao_ms=60)
    assert primeira + segunda == Metricas(custo_usd=0.75, tokens_entrada=11, tokens_saida=22, cache_leitura=33,
                                          cache_gravacao=44, passos=55, duracao_ms=66)
    assert primeira.passos == 5


@pytest.mark.parametrize("objeto, campo", [(Metricas(), "passos"),
                                           (RegistroRevisao("PROJ-1", "d1", "ok"), "resultado")])
def test_metricas_e_registro_sao_imutaveis(objeto, campo):
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(objeto, campo, "x")
