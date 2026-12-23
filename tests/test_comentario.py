import json

import pytest
from conftest import achado, saida_revisao

from revisor_ia.adf import adf_para_texto
from revisor_ia.comentario import ComentarioAdf, comentario_aviso
from revisor_ia.contexto import Contexto


def comentario(resposta, **campos):
    return ComentarioAdf(Contexto(**{"chave": "PROJ-1", "sombra": False, **campos}), resposta)


def test_aviso_leva_o_prefixo_e_a_mensagem():
    assert adf_para_texto(comentario_aviso(False, "não rodou")) == "Revisão IA\nnão rodou"
    assert adf_para_texto(comentario_aviso(True, "não rodou")) == "[revisão IA – teste]\nnão rodou"


@pytest.mark.parametrize("campos, frase", [
    (dict(devolve=True), "O chamado será devolvido para Em Desenvolvimento."),
    (dict(sombra=True), "Modo sombra: o chamado não foi devolvido."),
    (dict(), "Devolução automática desligada: o chamado não foi devolvido.")])
def test_com_grave_diz_o_que_acontece_com_o_chamado(campos, frase):
    assert frase in adf_para_texto(comentario(saida_revisao([achado("grave")]), **campos).documento())


def test_sem_grave_nao_fala_de_devolucao():
    assert "devolvido" not in adf_para_texto(comentario(saida_revisao([achado("medio")])).documento())


@pytest.mark.parametrize("campos", [dict(verificacao="ok"), dict(verificacao="nao_rodou", descartados=1)])
def test_verificacao_sem_mudanca_ou_que_nao_rodou_nao_aparece(campos):
    assert "erificação" not in adf_para_texto(comentario(saida_revisao(), **campos).documento())


def test_comentario_no_limite_exato_sai_inteiro():
    inteiro = comentario(saida_revisao()).documento()
    limite = len(json.dumps(inteiro, ensure_ascii=False))
    assert comentario(saida_revisao()).documento(limite) == inteiro
    assert comentario(saida_revisao()).documento(limite - 1) != inteiro


def test_comentario_minimo_sai_mesmo_acima_do_limite():
    texto = adf_para_texto(comentario(saida_revisao()).documento(1))
    assert "só o resultado foi mantido" in texto and "Resumo da revisão." not in texto
    assert "Testar também (risco de regressão)" not in texto
