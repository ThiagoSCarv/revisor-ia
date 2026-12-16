"""Janela de uma sessão do Claude: roda o comando, mostra o `stream-json` legível e grava o fim num arquivo.

Uso: python -m revisor_ia.visor <titulo> <arquivo_prompt> <arquivo_saida> -- <comando...>

O arquivo de saída recebe {"codigo", "resultado", "erro"}. "resultado" é o evento `result` do fluxo, o mesmo objeto
que o `claude -p --output-format json` imprime e que `agente.interpretar` lê.
"""

import json

TAMANHO_RESUMO = 120


def _resumo(valor) -> str:
    texto = valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False)
    return texto[:TAMANHO_RESUMO]


def _linha_do_bloco(bloco: dict) -> str | None:
    tipo = bloco.get("type")
    if tipo == "text":
        return str(bloco.get("text") or "") or None
    if tipo == "tool_use":
        return f"▶ {bloco.get('name')} {_resumo(bloco.get('input'))}"
    if tipo == "tool_result" and bloco.get("is_error"):
        return f"✖ {_resumo(bloco.get('content'))}"
    return None


def _linha_do_fim(evento: dict) -> str:
    return f"■ fim: {evento.get('subtype')}, {evento.get('num_turns')} passos, US$ {evento.get('total_cost_usd')}"


def linhas_legiveis(evento: dict) -> list[str]:
    if evento.get("type") == "result":
        return [_linha_do_fim(evento)]
    conteudo = (evento.get("message") or {}).get("content")
    if not isinstance(conteudo, list):
        return []
    linhas = (_linha_do_bloco(bloco) for bloco in conteudo if isinstance(bloco, dict))
    return [linha for linha in linhas if linha]
