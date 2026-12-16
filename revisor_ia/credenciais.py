"""Procura credenciais na saída de um agente ou num texto, inclusive codificadas (URL, hex, base64, JSON, HTML)."""
import base64
import html
import json
import math
import re
import urllib.parse

TAMANHO_MINIMO_CREDENCIAL = 8
TAMANHO_MINIMO_MIOLO = 8


def textos(valor):
    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, dict):
        for item in valor.values():
            yield from textos(item)
    elif isinstance(valor, list):
        for item in valor:
            yield from textos(item)


def _variantes_da_credencial(valor: str) -> set[str]:
    bruto = valor.encode("utf-8")
    variantes = {valor, urllib.parse.quote(valor, safe=""), bruto.hex(), bruto.hex().upper()}
    # Trace e relatório do Playwright são JSON e HTML: a senha aparece escapada (\" \\ é &quot; &amp;).
    variantes |= {json.dumps(valor, ensure_ascii=True)[1:-1], json.dumps(valor, ensure_ascii=False)[1:-1],
                  html.escape(valor, quote=True), html.escape(valor, quote=False)}
    for codificar in (base64.b64encode, base64.urlsafe_b64encode):
        variantes.add(codificar(bruto).decode("ascii").rstrip("="))
        for deslocamento in (0, 1, 2):
            codificado = codificar(b"\0" * deslocamento + bruto).decode("ascii").rstrip("=")
            miolo = codificado[math.ceil(4 * deslocamento / 3):-3]
            if len(miolo) >= TAMANHO_MINIMO_MIOLO:
                variantes.add(miolo)
    return variantes


def alvos_da_conferencia(credenciais: dict[str, str],
                         exatas: dict[str, str] | None = None) -> list[tuple[str, set[str]]]:
    """[(nome, variantes)] na ordem de conferência: monte uma vez e procure em quantos textos for preciso."""
    candidatas = [(nome, valor) for nome, valor in credenciais.items() if len(valor) >= TAMANHO_MINIMO_CREDENCIAL]
    candidatas += [(nome, valor) for nome, valor in (exatas or {}).items() if valor]
    return [(nome, _variantes_da_credencial(valor)) for nome, valor in candidatas]


def procurar_credencial(texto: str, alvos: list[tuple[str, set[str]]]) -> str | None:
    compacto = re.sub(r"\s", "", texto)
    for nome, variantes in alvos:
        if any(variante in texto or variante in compacto for variante in variantes):
            return nome
    return None


def credencial_vazada(saida: dict, credenciais: dict[str, str], exatas: dict[str, str] | None = None) -> str | None:
    return procurar_credencial("\n".join(textos(saida)), alvos_da_conferencia(credenciais, exatas))
