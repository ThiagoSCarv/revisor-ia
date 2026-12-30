import pytest

from conftest import achado, saida_revisao
from revisor_ia.adf import adf_para_texto
from revisor_ia.anexo_publicado import AnexoPublicado
from revisor_ia.comentario_curto import ComentarioCurto
from revisor_ia.contexto import Contexto

CONTEXTO = {"branch": "feature/PROJ-1", "commit": "abcdef1234567890", "arquivos_fora": 3}
NOME = "revisao-ia-PROJ-1-abcdef1234.pdf"
ENDERECO = "https://jira.exemplo/rest/api/3/attachment/content/900"
MEDIO, GRAVE = achado("medio", problema="borda X"), achado("grave", problema="perde dado")


def comentario(*achados, sombra=False, devolve=False, endereco="", midia=""):
    contexto = Contexto("PROJ-1", sombra, devolve=devolve, **CONTEXTO)
    return ComentarioCurto(contexto, saida_revisao(achados, faltando=["exportar em Excel"])).documento(
        AnexoPublicado(contexto.para_nome_do_pdf(), endereco, midia))


def linhas(*achados, **campos):
    return adf_para_texto(comentario(*achados, **campos)).splitlines()


def negritos(adf):
    return [no["text"] for bloco in adf["content"] for no in bloco["content"] if no.get("marks")]


def test_sem_achado_leva_so_o_que_decide_o_proximo_passo():
    assert linhas() == [
        "Revisão IA · revisão completa", "Resultado: sem achado grave", "Branch revisada: feature/PROJ-1",
        "O diff passou do limite e foi cortado: 3 arquivo(s) ficaram fora do diff enviado e foram lidos sob demanda.",
        "Atende ao chamado: sim", f"A revisão completa está no anexo {NOME}."]


def test_com_achados_conta_por_gravidade_e_termina_na_devolucao():
    assert linhas(GRAVE, MEDIO, MEDIO, devolve=True)[-2:] == [
        f"Achados técnicos (1 grave(s), 2 médio(s), 0 baixo(s)). A revisão completa está no anexo {NOME}.",
        "O chamado será devolvido para Em Desenvolvimento."]


def test_sem_grave_nao_fala_de_devolucao():
    assert "devolvido" not in "\n".join(linhas(MEDIO))


@pytest.mark.parametrize("campos, frase", [({"sombra": True}, "Modo sombra: o chamado não foi devolvido."),
                                           ({}, "Devolução automática desligada: o chamado não foi devolvido.")])
def test_grave_sem_devolucao_diz_o_motivo(campos, frase):
    assert linhas(GRAVE, **campos)[-1] == frase


def test_resultado_e_nome_do_pdf_ficam_em_negrito():
    destacados = negritos(comentario(MEDIO))
    assert "Resultado: sem achado grave" in destacados and NOME in destacados


def test_sombra_cita_o_nome_de_teste_do_pdf():
    assert f"teste-{NOME}." in linhas(sombra=True)[-1]


def test_com_endereco_o_nome_do_pdf_vira_link():
    [no] = [no for bloco in comentario(endereco=ENDERECO)["content"] for no in bloco["content"] if no["text"] == NOME]
    assert no["marks"] == [{"type": "link", "attrs": {"href": ENDERECO}}]


def test_o_cartao_do_pdf_fecha_o_comentario():
    adf = comentario(GRAVE, endereco=ENDERECO, midia="uuid-1")
    assert adf["content"][-1] == {"type": "mediaGroup", "content": [
        {"type": "media", "attrs": {"type": "file", "id": "uuid-1", "collection": ""}}]}
    assert adf["content"][:-1] == comentario(GRAVE, endereco=ENDERECO)["content"]


def test_sem_midia_nao_ha_cartao():
    assert "mediaGroup" not in [bloco["type"] for bloco in comentario(endereco=ENDERECO)["content"]]
