"""Servidor HTTP do painel: a página e o quadro em JSON, só para a própria máquina."""
import json
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, cast

from .fontes import FonteIndisponivel

ENDERECO = "127.0.0.1"
PAGINA = Path(__file__).with_name("pagina.html")
HTML = "text/html; charset=utf-8"
JSON = "application/json; charset=utf-8"
CABECALHOS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                               "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
}


class ServidorDoPainel(ThreadingHTTPServer):
    # No Windows, reaproveitar o endereço deixaria dois painéis dividirem a mesma porta sem aviso.
    allow_reuse_address = os.name != "nt"

    def __init__(self, porta: int, montar_quadro: Callable[[], dict]):
        self.montar_quadro = montar_quadro
        super().__init__((ENDERECO, porta), Manipulador)

    def reconhece(self, host: str | None) -> bool:
        porta = self.server_address[1]
        return host in (f"localhost:{porta}", f"{ENDERECO}:{porta}")


class Manipulador(BaseHTTPRequestHandler):
    timeout = 10

    def do_GET(self) -> None:
        if not self._servidor().reconhece(self.headers.get("Host")):
            return self._responder_json(HTTPStatus.FORBIDDEN, {"erro": "Endereço não permitido"})
        rota = self.path.partition("?")[0]
        if rota == "/":
            return self._responder(HTTPStatus.OK, HTML, PAGINA.read_bytes())
        if rota == "/api/quadro":
            return self._responder_quadro()
        return self._responder_json(HTTPStatus.NOT_FOUND, {"erro": "Página não encontrada"})

    def _servidor(self) -> ServidorDoPainel:
        return cast(ServidorDoPainel, self.server)

    def _responder_quadro(self) -> None:
        try:
            dados = self._servidor().montar_quadro()
        except FonteIndisponivel as erro:
            print(f"banco indisponível: {erro}", file=sys.stderr, flush=True)
            return self._responder_json(HTTPStatus.SERVICE_UNAVAILABLE, {"erro": "Banco indisponível"})
        return self._responder_json(HTTPStatus.OK, dados)

    def _responder_json(self, situacao: HTTPStatus, dados: dict) -> None:
        self._responder(situacao, JSON, json.dumps(dados).encode("utf-8"))

    def _responder(self, situacao: HTTPStatus, tipo: str, corpo: bytes) -> None:
        self.send_response(situacao)
        for nome, valor in {**CABECALHOS, "Content-Type": tipo, "Content-Length": str(len(corpo))}.items():
            self.send_header(nome, valor)
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, format: str, *args: Any) -> None:
        """A página busca os dados a cada minuto: registrar cada pedido só encheria o log."""
