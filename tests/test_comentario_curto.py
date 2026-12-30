import pytest

from conftest import achado, saida_revisao
from revisor_ia import frases
from revisor_ia.adf import adf_para_texto
from revisor_ia.anexo_publicado import AnexoPublicado
from revisor_ia.comentario_curto import ComentarioCurto
from revisor_ia.contexto import Contexto

NOME = "revisao-ia-PROJ-1-abcdef1234.pdf"
ENDERECO = "https://jira.exemplo/rest/api/3/attachment/content/900"
CARTAO = {"type": "mediaGroup", "content": [
    {"type": "media", "attrs": {"type": "file", "id": "uuid-1", "collection": ""}}]}
COMPLETA = "Revisão IA · revisão completa"
SEM_GRAVE, COM_GRAVE = "Resultado: sem achado grave", "Resultado: 1 achado(s) grave(s)"


def comentario(*achados, endereco="", midia="", **campos):
    contexto = Contexto("PROJ-1", **{"sombra": False, "branch": "feature/PROJ-1", "arquivos_fora": 3, **campos})
    resultado = frases.resultado(saida_revisao(achados, faltando=["exportar em Excel"]).achados)
    return ComentarioCurto(contexto, resultado).documento(AnexoPublicado(NOME, endereco, midia))


@pytest.mark.parametrize("achados, campos, titulo, resultado", [
    ([], {}, COMPLETA, SEM_GRAVE),
    ([achado("medio")], {}, COMPLETA, SEM_GRAVE),
    ([achado("grave"), achado("medio")], {"devolve": True}, COMPLETA, COM_GRAVE),
    ([achado("grave")], {"sombra": True}, "[revisão IA – teste] · revisão completa", COM_GRAVE),
    ([], {"modo": "incremental", "base_incremento": "abcdef1234567890"},
     "Revisão IA · revisão incremental desde abcdef1234", SEM_GRAVE),
])
def test_comentario_tem_titulo_resultado_com_branch_e_cartao_e_nada_mais(achados, campos, titulo, resultado):
    assert comentario(*achados, endereco=ENDERECO, midia="uuid-1", **campos)["content"] == [
        {"type": "heading", "attrs": {"level": 3}, "content": [{"type": "text", "text": titulo}]},
        {"type": "paragraph", "content": [{"type": "text", "text": resultado, "marks": [{"type": "strong"}]},
                                          {"type": "text", "text": " | feature/PROJ-1"}]},
        CARTAO]


@pytest.mark.parametrize("endereco, marca", [(ENDERECO, {"type": "link", "attrs": {"href": ENDERECO}}),
                                             ("", {"type": "strong"})])
def test_sem_cartao_o_nome_do_pdf_fica_sozinho_no_paragrafo(endereco, marca):
    adf = comentario(endereco=endereco)
    assert adf["content"][2:] == [
        {"type": "paragraph", "content": [{"type": "text", "text": NOME, "marks": [marca]}]}]
    assert adf_para_texto(adf).splitlines() == [COMPLETA, f"{SEM_GRAVE} | feature/PROJ-1", NOME]
