import unicodedata
from datetime import datetime, timezone

from .constantes import LIMITE_MENSAGEM_ERRO, TAMANHO_COMMIT_CURTO

CATEGORIAS_INVISIVEIS = ("Cc", "Cf")


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def commit_curto(commit: str) -> str:
    return commit[:TAMANHO_COMMIT_CURTO]


def so_o_visivel(texto: str) -> str:
    return "".join(letra for letra in texto
                   if letra == "\n" or unicodedata.category(letra) not in CATEGORIAS_INVISIVEIS)


def truncar(texto: str, limite: int = LIMITE_MENSAGEM_ERRO) -> str:
    return texto.strip()[:limite]
