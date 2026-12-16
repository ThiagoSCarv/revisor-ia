import base64
import http.client
import json
import urllib.error
import urllib.parse
import urllib.request
import uuid

from .config import TIPO_SERVICE_DESK
from .constantes import STATUS_HTTP_ERRO_SERVIDOR, STATUS_HTTP_LIMITE
from .modelos import Chamado
from .util import truncar

BLOCOS_ADF = {"paragraph", "heading", "listItem", "codeBlock", "blockquote", "rule"}


class ErroJira(Exception):
    def __init__(self, status: int, corpo: str):
        super().__init__(f"Jira respondeu {status}: {truncar(corpo)}")
        self.status = status

    @property
    def indisponivel(self) -> bool:
        return self.status in (0, STATUS_HTTP_LIMITE) or self.status >= STATUS_HTTP_ERRO_SERVIDOR


def adf_para_texto(no) -> str:
    if not no:
        return ""
    if isinstance(no, str):
        return no
    partes = []

    def visitar(atual):
        if atual.get("type") == "text":
            partes.append(atual.get("text", ""))
        elif atual.get("type") in ("mention", "emoji"):
            partes.append((atual.get("attrs") or {}).get("text", ""))
        elif atual.get("type") in ("inlineCard", "blockCard"):
            partes.append((atual.get("attrs") or {}).get("url", ""))
        elif atual.get("type") == "hardBreak":
            partes.append("\n")
        for filho in atual.get("content") or []:
            visitar(filho)
        if atual.get("type") in BLOCOS_ADF:
            partes.append("\n")

    visitar(no)
    return "".join(partes).strip()


def _chave(chave: str) -> str:
    return urllib.parse.quote(chave, safe="")


class ClienteJira:
    def __init__(self, url: str, email: str, token: str, abrir=urllib.request.urlopen):
        self.url = url.rstrip("/")
        credencial = base64.b64encode(f"{email}:{token}".encode()).decode("ascii")
        self.cabecalhos = {"Authorization": f"Basic {credencial}", "Accept": "application/json",
                           "Content-Type": "application/json"}
        self.abrir = abrir
        self.tipos_de_projeto: dict[str, bool] = {}

    def _requisitar(self, metodo: str, caminho: str, corpo=None, dados: bytes | None = None,
                    cabecalhos: dict | None = None):
        if corpo is not None:
            dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        pedido = urllib.request.Request(self.url + caminho, data=dados, method=metodo,
                                        headers={**self.cabecalhos, **(cabecalhos or {})})
        try:
            with self.abrir(pedido, timeout=60) as resposta:
                status = getattr(resposta, "status", 200)
                texto = resposta.read().decode("utf-8")
        except urllib.error.HTTPError as erro:
            raise ErroJira(erro.code, erro.read().decode("utf-8", "replace")) from None
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as erro:
            raise ErroJira(0, f"{type(erro).__name__}: {erro}"[:200]) from None
        try:
            return json.loads(texto) if texto.strip() else None
        except json.JSONDecodeError:
            raise ErroJira(status, "resposta não é JSON") from None

    def buscar(self, jql: str, campos: list[str]) -> list[dict]:
        chamados, token = [], None
        while True:
            corpo = {"jql": jql, "fields": campos, "maxResults": 100}
            if token:
                corpo["nextPageToken"] = token
            pagina = self._requisitar("POST", "/rest/api/3/search/jql", corpo)
            chamados.extend(pagina.get("issues", []))
            token = pagina.get("nextPageToken")
            if not token:
                return chamados

    def changelog(self, chave: str) -> list[dict]:
        historico, inicio = [], 0
        while True:
            pagina = self._requisitar("GET", f"/rest/api/3/issue/{_chave(chave)}/changelog"
                                             f"?startAt={inicio}&maxResults=100")
            valores = pagina.get("values", [])
            historico.extend(valores)
            inicio += len(valores)
            if pagina.get("isLast", True) or not valores:
                return historico

    def chamado(self, chave: str) -> Chamado:
        dados = self._requisitar("GET", f"/rest/api/3/issue/{_chave(chave)}?fields=summary,description")
        campos = dados.get("fields", {})
        return Chamado(chave, campos.get("summary") or "", adf_para_texto(campos.get("description")))

    def service_desk(self, projeto: str) -> bool:
        if projeto not in self.tipos_de_projeto:
            dados = self._requisitar("GET", f"/rest/api/3/project/{_chave(projeto)}")
            self.tipos_de_projeto[projeto] = dados.get("projectTypeKey") == TIPO_SERVICE_DESK
        return self.tipos_de_projeto[projeto]

    def comentar(self, chave: str, adf: dict, interno: bool = True) -> dict:
        corpo: dict[str, object] = {"body": adf}
        if interno:
            corpo["properties"] = [{"key": "sd.public.comment", "value": {"internal": True}}]
        comentario: dict = self._requisitar("POST", f"/rest/api/3/issue/{_chave(chave)}/comment", corpo)
        return comentario

    def excluir_comentario(self, chave: str, id_comentario: str) -> None:
        self._requisitar("DELETE", f"/rest/api/3/issue/{_chave(chave)}/comment/{_chave(id_comentario)}")

    def anexar(self, chave: str, nome: str, conteudo: str) -> list[dict]:
        return self.anexar_arquivo(chave, nome, conteudo.encode("utf-8"), "text/markdown; charset=utf-8")

    def anexar_arquivo(self, chave: str, nome: str, dados: bytes, tipo: str) -> list[dict]:
        nome = "".join("_" if c in '\r\n"' else c for c in nome)
        fronteira = uuid.uuid4().hex
        corpo = (f'--{fronteira}\r\nContent-Disposition: form-data; name="file"; filename="{nome}"\r\n'
                 f"Content-Type: {tipo}\r\n\r\n").encode()
        corpo += dados + f"\r\n--{fronteira}--\r\n".encode("ascii")
        anexos: list[dict] = self._requisitar(
            "POST", f"/rest/api/3/issue/{_chave(chave)}/attachments", dados=corpo,
            cabecalhos={"Content-Type": f"multipart/form-data; boundary={fronteira}",
                        "X-Atlassian-Token": "no-check"})
        return anexos

    def transicoes(self, chave: str) -> list[dict]:
        resposta: dict = self._requisitar("GET", f"/rest/api/3/issue/{_chave(chave)}/transitions")
        transicoes: list[dict] = resposta.get("transitions", [])
        return transicoes

    def transicionar(self, chave: str, id_transicao: str) -> None:
        self._requisitar("POST", f"/rest/api/3/issue/{_chave(chave)}/transitions",
                         {"transition": {"id": id_transicao}})
