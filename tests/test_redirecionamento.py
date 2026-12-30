"""O endereço do anexo é lido sem seguir o redirecionamento: a credencial do Jira não vai a outro servidor."""
import io
import urllib.error
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from revisor_ia.erros import ErroJira, JiraIndisponivel
from revisor_ia.jira import ClienteJira

UUID = "0a1b2c3d-1111-2222-3333-444455556666"
ENDERECO = f"https://api.media.atlassian.com/file/{UUID}/binary?token=segredo-temporario"


@contextmanager
def servidor(status, destino=None):
    pedidos = []

    class Atendente(BaseHTTPRequestHandler):
        def do_GET(self):
            pedidos.append((self.path, self.headers.get("Authorization")))
            self.send_response(status)
            if destino:
                self.send_header("Location", destino)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    http = HTTPServer(("127.0.0.1", 0), Atendente)
    Thread(target=http.serve_forever, args=(0.01,), daemon=True).start()
    try:
        yield f"http://127.0.0.1:{http.server_port}", pedidos
    finally:
        http.shutdown()
        http.server_close()


def cliente(url="https://x/"):
    return ClienteJira(url, "a@b", "tok")


def que_responde(status, cabecalhos, pedidos=None):
    def abrir(pedido, timeout):
        if pedidos is not None:
            pedidos.append(pedido)
        raise urllib.error.HTTPError(pedido.full_url, status, "resposta", cabecalhos, io.BytesIO(b""))

    return abrir


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_o_redirecionamento_nao_e_seguido(status):
    with servidor(200) as (outro, recebidos), servidor(status, f"{outro}/file/{UUID}/binary") as (jira, pedidos):
        assert cliente(jira).midia_do_anexo("900") == ""
    assert recebidos == []
    [(caminho, credencial)] = pedidos
    assert caminho == "/rest/api/3/attachment/content/900" and credencial.startswith("Basic ")


def test_endereco_malformado_no_redirecionamento_nao_derruba():
    with servidor(302, "https://[quebrado/file") as (jira, _):
        assert cliente(jira).midia_do_anexo("900") == ""


def test_o_identificador_vem_do_endereco_da_midia():
    pedidos = []
    assert cliente().midia_do_anexo("9/0", que_responde(303, {"Location": ENDERECO}, pedidos)) == UUID
    assert pedidos[0].full_url == "https://x/rest/api/3/attachment/content/9%2F0"


def test_sem_location_nao_ha_identificador():
    assert cliente().midia_do_anexo("900", que_responde(302, {})) == ""


def test_resposta_sem_redirecionamento_nao_da_identificador():
    with servidor(200) as (jira, _):
        assert cliente(jira).midia_do_anexo("900") == ""


@pytest.mark.parametrize("status, indisponivel", [(404, False), (503, True)])
def test_recusa_vira_erro_do_jira_sem_o_endereco(status, indisponivel):
    with pytest.raises(ErroJira) as erro:
        cliente().midia_do_anexo("900", que_responde(status, {"Location": ENDERECO}))
    assert isinstance(erro.value, JiraIndisponivel) is indisponivel
    assert "segredo-temporario" not in str(erro.value) and "atlassian" not in str(erro.value)


def test_falha_de_rede_vira_indisponivel_sem_o_endereco():
    def abrir(pedido, timeout):
        raise urllib.error.URLError(f"falhou em {ENDERECO}")

    with pytest.raises(JiraIndisponivel) as erro:
        cliente().midia_do_anexo("900", abrir)
    assert "segredo-temporario" not in str(erro.value)


def test_o_link_usa_o_endereco_configurado_do_jira():
    assert cliente().endereco_do_anexo("900") == "https://x/rest/api/3/attachment/content/900"
