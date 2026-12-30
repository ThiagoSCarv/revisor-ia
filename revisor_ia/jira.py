"""Operações do Jira que o revisor usa."""
import urllib.parse
import urllib.request
from typing import Any, Callable, Iterator

from .adf import adf_para_texto
from .conexao import AcessoJira, ArquivoMultipart, ConexaoJira, abrir_sem_seguir
from .config import TIPO_SERVICE_DESK
from .midia import identificador_da_midia
from .modelos import Chamado

COMENTARIO_INTERNO = [{"key": "sd.public.comment", "value": {"internal": True}}]


def _escapado(texto: str) -> str:
    return urllib.parse.quote(texto, safe="")


def _caminho(chave: str, resto: str) -> str:
    return f"/rest/api/3/issue/{_escapado(chave)}{resto}"


def _conteudo_do_anexo(id_anexo: str) -> str:
    return f"/rest/api/3/attachment/content/{_escapado(id_anexo)}"


def _paginas_da_busca(conexao: ConexaoJira, corpo: dict) -> Iterator[dict]:
    pagina = conexao.pedir("POST", "/rest/api/3/search/jql", corpo)
    yield pagina
    while token := pagina.get("nextPageToken"):
        pagina = conexao.pedir("POST", "/rest/api/3/search/jql", {**corpo, "nextPageToken": token})
        yield pagina


def _valores_do_changelog(conexao: ConexaoJira, chave: str) -> Iterator[list[dict]]:
    inicio, ultima = 0, False
    while not ultima:
        pagina = conexao.pedir("GET", _caminho(chave, f"/changelog?startAt={inicio}&maxResults=100"))
        valores = pagina.get("values", [])
        yield valores
        inicio += len(valores)
        ultima = pagina.get("isLast", True) or not valores


class ClienteJira:
    def __init__(self, url: str, email: str, token: str, abrir: Callable[..., Any] = urllib.request.urlopen):
        self._conexao = ConexaoJira(AcessoJira(url.rstrip("/"), email, token), abrir)
        self._tipos_de_projeto: dict[str, bool] = {}

    def buscar(self, jql: str, campos: list[str]) -> list[dict]:
        corpo = {"jql": jql, "fields": campos, "maxResults": 100}
        return [chamado for pagina in _paginas_da_busca(self._conexao, corpo) for chamado in pagina.get("issues", [])]

    def changelog(self, chave: str) -> list[dict]:
        return [valor for valores in _valores_do_changelog(self._conexao, chave) for valor in valores]

    def chamado(self, chave: str) -> Chamado:
        dados = self._conexao.pedir("GET", _caminho(chave, "?fields=summary,description"))
        campos = dados.get("fields", {})
        return Chamado(chave, campos.get("summary") or "", adf_para_texto(campos.get("description")))

    def service_desk(self, projeto: str) -> bool:
        if projeto not in self._tipos_de_projeto:
            dados = self._conexao.pedir("GET", f"/rest/api/3/project/{_escapado(projeto)}")
            self._tipos_de_projeto[projeto] = dados.get("projectTypeKey") == TIPO_SERVICE_DESK
        return self._tipos_de_projeto[projeto]

    def comentar(self, chave: str, adf: dict, interno: bool = True) -> dict:
        propriedades = {"properties": COMENTARIO_INTERNO} if interno else {}
        comentario: dict = self._conexao.pedir("POST", _caminho(chave, "/comment"), {"body": adf, **propriedades})
        return comentario

    def excluir_comentario(self, chave: str, id_comentario: str) -> None:
        self._conexao.pedir("DELETE", _caminho(chave, f"/comment/{_escapado(id_comentario)}"))

    def anexar(self, chave: str, nome: str, conteudo: str | bytes) -> list[dict]:
        anexos: list[dict] = self._conexao.enviar(_caminho(chave, "/attachments"), ArquivoMultipart(nome, conteudo))
        return anexos

    def endereco_do_anexo(self, id_anexo: str) -> str:
        return self._conexao.endereco(_conteudo_do_anexo(id_anexo))

    def midia_do_anexo(self, id_anexo: str, abrir: Callable[..., Any] = abrir_sem_seguir) -> str:
        return identificador_da_midia(self._conexao.redirecionamento(_conteudo_do_anexo(id_anexo), abrir))

    def transicoes(self, chave: str) -> list[dict]:
        dados = self._conexao.pedir("GET", _caminho(chave, "/transitions"))
        transicoes: list[dict] = dados.get("transitions", [])
        return transicoes

    def transicionar(self, chave: str, id_transicao: str) -> None:
        self._conexao.pedir("POST", _caminho(chave, "/transitions"), {"transition": {"id": id_transicao}})
