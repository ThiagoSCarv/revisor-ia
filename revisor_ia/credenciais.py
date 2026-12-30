"""Conferência que impede a saída do agente de levar uma credencial do serviço para fora."""
import base64
import math
import re
import urllib.parse
from typing import Callable

from .util import so_o_visivel

TAMANHO_MINIMO_CREDENCIAL = 8
TAMANHO_MINIMO_MIOLO = 8
DESLOCAMENTOS_BASE64 = (0, 1, 2)


def _textos(valor: object) -> list[str]:
    if isinstance(valor, str):
        return [valor]
    if isinstance(valor, dict):
        return _textos(list(valor.values()))
    if isinstance(valor, list):
        return [texto for item in valor for texto in _textos(item)]
    return []


def _codificado(bruto: bytes, codificar: Callable[[bytes], bytes]) -> str:
    return codificar(bruto).decode("ascii").rstrip("=")


def _miolo(bruto: bytes, codificar: Callable[[bytes], bytes], deslocamento: int) -> str:
    """Trecho do base64 que não muda com o texto em volta da credencial."""
    return _codificado(b"\0" * deslocamento + bruto, codificar)[math.ceil(4 * deslocamento / 3):-3]


def _em_base64(bruto: bytes, codificar: Callable[[bytes], bytes]) -> set[str]:
    miolos = [_miolo(bruto, codificar, deslocamento) for deslocamento in DESLOCAMENTOS_BASE64]
    return {_codificado(bruto, codificar), *(miolo for miolo in miolos if len(miolo) >= TAMANHO_MINIMO_MIOLO)}


def _variantes(credencial: str) -> set[str]:
    bruto = credencial.encode("utf-8")
    diretas = {credencial, urllib.parse.quote(credencial, safe=""), bruto.hex(), bruto.hex().upper()}
    return diretas | _em_base64(bruto, base64.b64encode) | _em_base64(bruto, base64.urlsafe_b64encode)


class ConferenciaDeCredenciais:
    def __init__(self, credenciais: dict[str, str]):
        self._credenciais = {nome: valor for nome, valor in credenciais.items()
                             if len(valor) >= TAMANHO_MINIMO_CREDENCIAL}

    def vazada_em(self, dados: dict) -> str | None:
        """Nome da primeira credencial achada nos textos de `dados`, em qualquer codificação conhecida."""
        texto = "\n".join(_textos(dados))
        procurado = (texto, re.sub(r"\s", "", so_o_visivel(texto)))
        return next((nome for nome, valor in self._credenciais.items() if _aparece(valor, procurado)), None)


def _aparece(credencial: str, procurado: tuple[str, str]) -> bool:
    return any(variante in texto for variante in _variantes(credencial) for texto in procurado)
