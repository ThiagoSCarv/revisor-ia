from .constantes import LIMITE_MENSAGEM_ERRO, TAMANHO_COMMIT_CURTO


def commit_curto(commit: str) -> str:
    return commit[:TAMANHO_COMMIT_CURTO]


def truncar(texto: str, limite: int = LIMITE_MENSAGEM_ERRO) -> str:
    return texto.strip()[:limite]
