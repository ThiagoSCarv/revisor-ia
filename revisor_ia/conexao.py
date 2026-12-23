"""HTTP do Jira: monta o pedido autenticado, abre a conexão e traduz a falha em ErroJira."""
import base64
import http.client
import json
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.request import Request

from .erros import erro_do_jira

PRAZO_S = 60
LIMITE_MOTIVO = 200
TIPO_MARKDOWN = "text/markdown; charset=utf-8"
TIPO_PDF = "application/pdf"


def _tipo_do_arquivo(nome: str) -> str:
    return TIPO_PDF if nome.endswith(".pdf") else TIPO_MARKDOWN


def _em_bytes(conteudo: str | bytes) -> bytes:
    return conteudo.encode("utf-8") if isinstance(conteudo, str) else conteudo


@dataclass(frozen=True)
class ArquivoMultipart:
    nome: str
    conteudo: str | bytes
    fronteira: str = field(default_factory=lambda: uuid.uuid4().hex)

    def para_bytes(self) -> bytes:
        abertura = (f'--{self.fronteira}\r\nContent-Disposition: form-data; name="file"; filename="{self.nome}"\r\n'
                    f"Content-Type: {_tipo_do_arquivo(self.nome)}\r\n\r\n")
        return abertura.encode("utf-8") + _em_bytes(self.conteudo) + f"\r\n--{self.fronteira}--\r\n".encode("utf-8")

    def para_cabecalhos(self) -> dict[str, str]:
        return {"Content-Type": f"multipart/form-data; boundary={self.fronteira}", "X-Atlassian-Token": "no-check"}


@dataclass(frozen=True)
class AcessoJira:
    url: str
    email: str
    token: str = field(repr=False)

    def para_cabecalhos(self) -> dict[str, str]:
        credencial = base64.b64encode(f"{self.email}:{self.token}".encode("utf-8")).decode("ascii")
        return {"Authorization": f"Basic {credencial}", "Accept": "application/json",
                "Content-Type": "application/json"}

    def para_pedido(self, metodo: str, caminho: str, dados: bytes | None, cabecalhos: dict[str, str]) -> Request:
        return Request(self.url + caminho, data=dados, method=metodo,
                       headers={**self.para_cabecalhos(), **cabecalhos})


class ConexaoJira:
    def __init__(self, acesso: AcessoJira, abrir: Callable[..., Any] = urllib.request.urlopen):
        self._acesso = acesso
        self._abrir = abrir

    def pedir(self, metodo: str, caminho: str, corpo: dict | None = None) -> Any:
        dados = None if corpo is None else json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        return self._json_de(self._acesso.para_pedido(metodo, caminho, dados, {}))

    def enviar(self, caminho: str, arquivo: ArquivoMultipart) -> Any:
        cabecalhos = arquivo.para_cabecalhos()
        return self._json_de(self._acesso.para_pedido("POST", caminho, arquivo.para_bytes(), cabecalhos))

    def _json_de(self, pedido: Request) -> Any:
        status, texto = self._resposta_de(pedido)
        try:
            return json.loads(texto) if texto.strip() else None
        except json.JSONDecodeError:
            raise erro_do_jira(status, "resposta não é JSON") from None

    def _resposta_de(self, pedido: Request) -> tuple[int, str]:
        try:
            return self._lida(pedido)
        except urllib.error.HTTPError as erro:
            raise erro_do_jira(erro.code, erro.read().decode("utf-8", "replace")) from None
        except (OSError, http.client.HTTPException) as erro:
            raise erro_do_jira(0, f"{type(erro).__name__}: {erro}"[:LIMITE_MOTIVO]) from None

    def _lida(self, pedido: Request) -> tuple[int, str]:
        with self._abrir(pedido, timeout=PRAZO_S) as resposta:
            return getattr(resposta, "status", 200), resposta.read().decode("utf-8")
