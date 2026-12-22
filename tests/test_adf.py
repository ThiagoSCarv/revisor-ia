from revisor_ia.adf import adf_para_texto, documento, lista, negrito, paragrafo, texto, titulo


def test_nos_do_comentario_seguem_o_formato_do_jira():
    assert texto("a") == {"type": "text", "text": "a"}
    assert negrito("a") == {"type": "text", "text": "a", "marks": [{"type": "strong"}]}
    assert titulo("a") == {"type": "heading", "attrs": {"level": 3}, "content": [texto("a")]}
    assert titulo("a", 4)["attrs"] == {"level": 4}
    assert documento([titulo("a")]) == {"type": "doc", "version": 1, "content": [titulo("a")]}


def test_paragrafo_deixa_de_fora_o_no_sem_texto():
    assert paragrafo(texto(""), negrito("a")) == {"type": "paragraph", "content": [negrito("a")]}


def test_lista_embrulha_cada_item_e_aceita_a_ordenada():
    item = paragrafo(texto("a"))
    assert lista([item]) == {"type": "bulletList", "content": [{"type": "listItem", "content": [item]}]}
    assert lista([item], "orderedList")["type"] == "orderedList"


def test_adf_para_texto_vazio():
    assert adf_para_texto(None) == ""


def test_adf_para_texto_trata_mencao_e_cartao():
    adf = {"type": "doc", "content": [{"type": "paragraph", "content": [
        {"type": "text", "text": "Ver "},
        {"type": "mention", "attrs": {"text": "@Fulano"}},
        {"type": "text", "text": " e "},
        {"type": "inlineCard", "attrs": {"url": "https://exemplo/x"}}]}]}
    lido = adf_para_texto(adf)
    assert "@Fulano" in lido
    assert "https://exemplo/x" in lido


def test_adf_para_texto_quebra_linha_em_bloco_e_ignora_no_desconhecido():
    adf = {"type": "doc", "content": [
        {"type": "heading", "content": [{"type": "text", "text": "Título"}]},
        {"type": "bulletList", "content": [{"type": "listItem", "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": "um"}, {"type": "hardBreak"},
                                              {"type": "text", "text": "dois"}]}]}]},
        {"type": "blockCard", "attrs": {"url": "https://exemplo/y"}},
        {"type": "emoji", "attrs": {"text": ":)"}}, {"type": "mention"}, {"type": "mediaSingle", "content": None}]}
    assert adf_para_texto(adf) == "Título\num\ndois\n\nhttps://exemplo/y:)"
    assert adf_para_texto("texto cru") == "texto cru"
