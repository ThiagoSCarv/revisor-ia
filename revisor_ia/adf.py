"""Blocos do Atlassian Document Format usados nos comentários de todas as etapas."""

PREFIXO = "Revisão IA"
PREFIXO_SOMBRA = "[revisão IA – teste]"


def texto(conteudo: str, negrito: bool = False) -> dict:
    no: dict[str, object] = {"type": "text", "text": conteudo}
    if negrito:
        no["marks"] = [{"type": "strong"}]
    return no


def paragrafo(*nos: dict) -> dict:
    return {"type": "paragraph", "content": [no for no in nos if no.get("text")]}


def titulo(conteudo: str, nivel: int = 3) -> dict:
    return {"type": "heading", "attrs": {"level": nivel}, "content": [texto(conteudo)]}


def lista(itens: list[dict], ordenada: bool = False) -> dict:
    return {"type": "orderedList" if ordenada else "bulletList",
            "content": [{"type": "listItem", "content": [item]} for item in itens]}


def documento(blocos: list[dict]) -> dict:
    return {"type": "doc", "version": 1, "content": blocos}


def prefixo(sombra: bool) -> str:
    return PREFIXO_SOMBRA if sombra else PREFIXO
