import io
import urllib.error

import pytest

from revisor_ia.conexao import AcessoJira, ArquivoMultipart, ConexaoJira
from revisor_ia.erros import ErroJira, JiraIndisponivel

ACESSO = AcessoJira("https://x", "a@b", "tok")


def conexao_que_levanta(erro):
    def abrir(pedido, timeout):
        raise erro

    return ConexaoJira(ACESSO, abrir)


def erro_http(status):
    return urllib.error.HTTPError("https://x", status, "erro", {}, io.BytesIO(b"motivo"))


def test_acesso_nao_mostra_o_token():
    assert "tok" not in repr(ACESSO)


@pytest.mark.parametrize("erro", [TimeoutError("lento"), urllib.error.URLError("recusada"), erro_http(503),
                                  erro_http(429)])
def test_jira_que_nao_atende_vira_jira_indisponivel(erro):
    with pytest.raises(JiraIndisponivel):
        conexao_que_levanta(erro).pedir("GET", "/a")


def test_jira_que_recusa_vira_erro_jira_comum():
    with pytest.raises(ErroJira) as erro:
        conexao_que_levanta(erro_http(400)).pedir("GET", "/a")
    assert not isinstance(erro.value, JiraIndisponivel)


def test_arquivo_multipart_separa_o_conteudo_pela_fronteira():
    arquivo = ArquivoMultipart("r.md", "ação", "f1")
    assert arquivo.para_bytes() == (
        '--f1\r\nContent-Disposition: form-data; name="file"; filename="r.md"\r\n'
        "Content-Type: text/markdown; charset=utf-8\r\n\r\nação\r\n--f1--\r\n").encode("utf-8")
    assert arquivo.para_cabecalhos() == {"Content-Type": "multipart/form-data; boundary=f1",
                                         "X-Atlassian-Token": "no-check"}


def test_arquivo_multipart_leva_o_pdf_em_bytes_sem_alterar():
    arquivo = ArquivoMultipart("a.pdf", b"%PDF-1.4\n\xff\x00", "f1")
    assert arquivo.para_bytes() == (
        b'--f1\r\nContent-Disposition: form-data; name="file"; filename="a.pdf"\r\n'
        b"Content-Type: application/pdf\r\n\r\n%PDF-1.4\n\xff\x00\r\n--f1--\r\n")


def test_cada_arquivo_multipart_tem_a_propria_fronteira():
    assert ArquivoMultipart("a", "b").fronteira != ArquivoMultipart("a", "b").fronteira
