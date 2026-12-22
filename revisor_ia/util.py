from datetime import datetime, timezone

from .constantes import LIMITE_MENSAGEM_ERRO, TAMANHO_COMMIT_CURTO


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def commit_curto(commit: str) -> str:
    return commit[:TAMANHO_COMMIT_CURTO]


def truncar(texto: str, limite: int = LIMITE_MENSAGEM_ERRO) -> str:
    return texto.strip()[:limite]
