import re

from .constantes import LIMITE_MENSAGEM_ERRO, TAMANHO_COMMIT_CURTO, Gravidade

TAGS_DO_PROMPT = ("chamado", "diff", "mapa_da_branch", "achados_anteriores", "achados", "preparo_do_banco",
                  "revisao_de_codigo")
PADRAO_TAG = re.compile(rf"<(?=/?(?:{'|'.join(TAGS_DO_PROMPT)})(?!\w))", re.IGNORECASE)


def neutralizar(texto: str) -> str:
    """Escapa as tags do prompt que aparecem nos dados, para o dado não fechar o bloco em que está."""
    return PADRAO_TAG.sub("&lt;", texto)


def bloco(tag: str, texto: str) -> str:
    return f"<{tag}>\n{neutralizar(texto)}\n</{tag}>"


def commit_curto(commit: str) -> str:
    return commit[:TAMANHO_COMMIT_CURTO]


def commit_da_base(base_incremento: str | None) -> str:
    """Commit curto da base de uma revisão incremental; o modo incremental sempre traz a base (preparador.py)."""
    if base_incremento is None:
        raise ValueError("revisão incremental sem commit de base")
    return commit_curto(base_incremento)


def truncar(texto: str, limite: int = LIMITE_MENSAGEM_ERRO) -> str:
    return texto.strip()[:limite]


def achados_de(saida: dict, gravidade: str) -> list[dict]:
    return [achado for achado in saida["achados"] if achado["gravidade"] == gravidade]


def rebaixado(achado: dict) -> dict:
    return dict(achado, gravidade=Gravidade.MEDIO)
