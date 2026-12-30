"""ADF, o formato de texto do Jira: monta os nós do comentário e lê o texto da descrição."""

BLOCOS_ADF = {"paragraph", "heading", "listItem", "codeBlock", "blockquote", "rule"}
CAMPO_COM_TEXTO = {"text": "text", "mention": "text", "emoji": "text", "inlineCard": "url", "blockCard": "url"}


def texto(conteudo: str) -> dict:
    return {"type": "text", "text": conteudo}


def negrito(conteudo: str) -> dict:
    return {**texto(conteudo), "marks": [{"type": "strong"}]}


def link(conteudo: str, endereco: str) -> dict:
    return {**texto(conteudo), "marks": [{"type": "link", "attrs": {"href": endereco}}]}


def cartao_de_arquivo(midia: str) -> dict:
    return {"type": "mediaGroup",
            "content": [{"type": "media", "attrs": {"type": "file", "id": midia, "collection": ""}}]}


def paragrafo(*nos: dict) -> dict:
    return {"type": "paragraph", "content": [no for no in nos if no.get("text")]}


def titulo(conteudo: str, nivel: int = 3) -> dict:
    return {"type": "heading", "attrs": {"level": nivel}, "content": [texto(conteudo)]}


def lista(itens: list[dict], tipo: str = "bulletList") -> dict:
    return {"type": tipo, "content": [{"type": "listItem", "content": [item]} for item in itens]}


def documento(blocos: list[dict]) -> dict:
    return {"type": "doc", "version": 1, "content": blocos}


def adf_para_texto(no: dict | str | None) -> str:
    if not no:
        return ""
    if isinstance(no, str):
        return no
    return _texto_do_no(no).strip()


def _texto_do_no(no: dict) -> str:
    filhos = "".join([_texto_do_no(filho) for filho in no.get("content") or []])
    quebra = "\n" if no.get("type") in BLOCOS_ADF else ""
    return _texto_proprio(no) + filhos + quebra


def _texto_proprio(no: dict) -> str:
    tipo = no.get("type")
    if tipo == "hardBreak":
        return "\n"
    if tipo not in CAMPO_COM_TEXTO:
        return ""
    origem = no if tipo == "text" else no.get("attrs") or {}
    proprio: str = origem.get(CAMPO_COM_TEXTO[tipo], "")
    return proprio
