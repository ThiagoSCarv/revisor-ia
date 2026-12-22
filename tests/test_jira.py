import base64
import http.client
import io
import json
import urllib.error

import pytest

from revisor_ia.erros import ErroJira
from revisor_ia.jira import ClienteJira, adf_para_texto


class Resposta:
    def __init__(self, corpo):
        self.corpo = corpo

    def read(self):
        return b"" if self.corpo is None else json.dumps(self.corpo).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *erro):
        return False


class AbrirFalso:
    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.pedidos = []

    def __call__(self, pedido, timeout):
        self.pedidos.append(pedido)
        return Resposta(self.respostas.pop(0))


def corpo(pedido):
    return json.loads(pedido.data.decode("utf-8"))


def test_comentario_vai_com_propriedade_interna_e_autenticacao():
    abrir = AbrirFalso({"id": "1"})
    ClienteJira("https://x/", "a@b", "tok", abrir).comentar("PROJ-1", {"type": "doc", "version": 1, "content": []})
    pedido = abrir.pedidos[0]
    assert pedido.full_url == "https://x/rest/api/3/issue/PROJ-1/comment"
    assert corpo(pedido)["properties"] == [{"key": "sd.public.comment", "value": {"internal": True}}]
    assert pedido.get_header("Authorization") == "Basic " + base64.b64encode(b"a@b:tok").decode("ascii")


def test_buscar_segue_next_page_token():
    abrir = AbrirFalso({"issues": [{"key": "PROJ-1"}], "nextPageToken": "p2"}, {"issues": [{"key": "PROJ-2"}]})
    chamados = ClienteJira("https://x", "a@b", "tok", abrir).buscar("project = PROJ", ["summary"])
    assert [c["key"] for c in chamados] == ["PROJ-1", "PROJ-2"]
    assert abrir.pedidos[0].full_url == "https://x/rest/api/3/search/jql"
    assert corpo(abrir.pedidos[1])["nextPageToken"] == "p2"


def test_changelog_pagina_ate_is_last():
    abrir = AbrirFalso({"values": [{"id": "1"}], "isLast": False}, {"values": [{"id": "2"}], "isLast": True})
    historico = ClienteJira("https://x", "a@b", "tok", abrir).changelog("PROJ-1")
    assert [h["id"] for h in historico] == ["1", "2"]
    assert "startAt=1" in abrir.pedidos[1].full_url


def test_chamado_converte_descricao_adf_em_texto():
    descricao = {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Ao salvar"}]},
                                            {"type": "paragraph", "content": [{"type": "text", "text": "some o campo"}]}]}
    abrir = AbrirFalso({"fields": {"summary": "Corrigir salvar", "description": descricao}})
    chamado = ClienteJira("https://x", "a@b", "tok", abrir).chamado("PROJ-1")
    assert (chamado.resumo, chamado.descricao) == ("Corrigir salvar", "Ao salvar\nsome o campo")


def test_transicionar_manda_o_id():
    abrir = AbrirFalso(None)
    ClienteJira("https://x", "a@b", "tok", abrir).transicionar("PROJ-1", "31")
    assert corpo(abrir.pedidos[0]) == {"transition": {"id": "31"}}


def test_erro_http_vira_erro_jira():
    def abrir(pedido, timeout):
        raise urllib.error.HTTPError(pedido.full_url, 403, "proibido", {}, io.BytesIO(b"sem permissao"))

    with pytest.raises(ErroJira) as erro:
        ClienteJira("https://x", "a@b", "tok", abrir).transicoes("PROJ-1")
    assert erro.value.status == 403


def test_adf_para_texto_vazio():
    assert adf_para_texto(None) == ""


class RespostaBruta:
    status = 200

    def __init__(self, texto):
        self.texto = texto

    def read(self):
        return self.texto.encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *erro):
        return False


def test_falhas_de_rede_e_resposta_invalida_viram_erro_jira():
    def estourar_tempo(pedido, timeout):
        raise TimeoutError("lento")

    def sem_conexao(pedido, timeout):
        raise urllib.error.URLError("recusada")

    def html(pedido, timeout):
        return RespostaBruta("<html>")

    for abrir in (estourar_tempo, sem_conexao, html):
        with pytest.raises(ErroJira):
            ClienteJira("https://x", "a@b", "tok", abrir).transicoes("PROJ-1")
    with pytest.raises(ErroJira) as erro:
        ClienteJira("https://x", "a@b", "tok", estourar_tempo).transicoes("PROJ-1")
    assert erro.value.status == 0


def test_adf_para_texto_trata_mencao_e_cartao():
    adf = {"type": "doc", "content": [{"type": "paragraph", "content": [
        {"type": "text", "text": "Ver "},
        {"type": "mention", "attrs": {"text": "@Fulano"}},
        {"type": "text", "text": " e "},
        {"type": "inlineCard", "attrs": {"url": "https://exemplo/x"}}]}]}
    texto = adf_para_texto(adf)
    assert "@Fulano" in texto
    assert "https://exemplo/x" in texto


def test_service_desk_le_o_tipo_do_projeto_uma_vez_so():
    abrir = AbrirFalso({"key": "PROJ", "projectTypeKey": "software"})
    cliente = ClienteJira("https://x", "a@b", "tok", abrir)
    assert cliente.service_desk("PROJ") is False
    assert cliente.service_desk("PROJ") is False
    assert [p.full_url for p in abrir.pedidos] == ["https://x/rest/api/3/project/PROJ"]


def test_service_desk_reconhece_projeto_de_atendimento():
    abrir = AbrirFalso({"key": "SUP", "projectTypeKey": "service_desk"})
    assert ClienteJira("https://x", "a@b", "tok", abrir).service_desk("SUP") is True


def test_comentario_fora_de_service_desk_vai_sem_a_propriedade_interna():
    abrir = AbrirFalso({"id": "1"})
    ClienteJira("https://x", "a@b", "tok", abrir).comentar("PROJ-1", {"type": "doc", "version": 1, "content": []},
                                                           interno=False)
    assert "properties" not in corpo(abrir.pedidos[0])


def test_anexo_vai_em_multipart_com_o_campo_file_e_sem_checagem_de_xsrf():
    abrir = AbrirFalso([{"id": "900", "filename": "r.md"}])
    ClienteJira("https://x", "a@b", "tok", abrir).anexar("PROJ-1", "r.md", "# Revisão\n\nação")
    pedido = abrir.pedidos[0]
    assert pedido.full_url == "https://x/rest/api/3/issue/PROJ-1/attachments"
    assert pedido.get_header("X-atlassian-token") == "no-check"
    tipo = pedido.get_header("Content-type")
    assert tipo.startswith("multipart/form-data; boundary=")
    fronteira = tipo.split("boundary=")[1]
    texto = pedido.data.decode("utf-8")
    assert texto.startswith(f"--{fronteira}\r\n") and texto.endswith(f"\r\n--{fronteira}--\r\n")
    assert 'name="file"; filename="r.md"' in texto and "# Revisão\n\nação" in texto
    assert pedido.get_header("Authorization").startswith("Basic ")


def test_erro_jira_indisponivel_so_sem_resposta_ou_5xx():
    assert ErroJira(0, "").indisponivel
    assert ErroJira(503, "").indisponivel
    assert not ErroJira(404, "").indisponivel


def test_erro_jira_429_conta_como_indisponivel():
    assert ErroJira(429, "").indisponivel


def test_leitura_cortada_vira_erro_jira_indisponivel():
    class RespostaCortada:
        def read(self):
            raise http.client.IncompleteRead(b"")

        def __enter__(self):
            return self

        def __exit__(self, *erro):
            return False

    with pytest.raises(ErroJira) as erro:
        ClienteJira("https://x", "a@b", "tok", lambda pedido, timeout: RespostaCortada()).transicoes("PROJ-1")
    assert erro.value.indisponivel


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


def test_pedido_leva_metodo_prazo_cabecalhos_e_corpo_em_utf8():
    prazos = []

    def abrir(pedido, timeout):
        prazos.append((pedido, timeout))
        return Resposta({"id": "1"})

    ClienteJira("https://x/", "a@b", "tok", abrir).comentar("PROJ-1", {"text": "ação"})
    [(pedido, prazo)] = prazos
    assert (pedido.method, prazo) == ("POST", 60)
    assert pedido.get_header("Accept") == pedido.get_header("Content-type") == "application/json"
    assert "ação".encode("utf-8") in pedido.data


def test_leitura_vai_sem_corpo_e_com_a_chave_escapada():
    abrir = AbrirFalso({"transitions": [{"id": "31"}]}, None)
    cliente = ClienteJira("https://x", "a@b", "tok", abrir)
    assert cliente.transicoes("../a") == [{"id": "31"}]
    assert cliente.excluir_comentario("PROJ-1", "9/8") is None
    leitura, exclusao = abrir.pedidos
    assert (leitura.method, leitura.data) == ("GET", None)
    assert leitura.full_url == "https://x/rest/api/3/issue/..%2Fa/transitions"
    assert (exclusao.method, exclusao.full_url) == ("DELETE", "https://x/rest/api/3/issue/PROJ-1/comment/9%2F8")


def test_changelog_para_na_pagina_vazia_e_busca_pede_os_campos():
    abrir = AbrirFalso({"values": [], "isLast": False}, {"issues": []})
    cliente = ClienteJira("https://x", "a@b", "tok", abrir)
    assert cliente.changelog("PROJ-1") == [] and cliente.buscar("project = PROJ", ["summary"]) == []
    assert abrir.pedidos[0].full_url.endswith("/issue/PROJ-1/changelog?startAt=0&maxResults=100")
    assert corpo(abrir.pedidos[1]) == {"jql": "project = PROJ", "fields": ["summary"], "maxResults": 100}


def test_resposta_que_nao_e_json_leva_o_status_e_nao_conta_como_indisponivel():
    with pytest.raises(ErroJira, match="^Jira respondeu 200: resposta não é JSON$") as erro:
        ClienteJira("https://x", "a@b", "tok", lambda pedido, timeout: RespostaBruta("<html>")).transicoes("PROJ-1")
    assert not erro.value.indisponivel


@pytest.mark.parametrize("status, indisponivel", [(400, False), (403, False), (429, True), (500, True), (503, True)])
def test_status_do_jira_diz_se_ele_esta_indisponivel(status, indisponivel):
    def abrir(pedido, timeout):
        raise urllib.error.HTTPError(pedido.full_url, status, "erro", {}, io.BytesIO(b"motivo"))

    with pytest.raises(ErroJira, match=f"^Jira respondeu {status}: motivo$") as erro:
        ClienteJira("https://x", "a@b", "tok", abrir).transicoes("PROJ-1")
    assert erro.value.indisponivel is indisponivel
