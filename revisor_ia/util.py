from .constantes import LIMITE_MENSAGEM_ERRO, TAMANHO_COMMIT_CURTO, Gravidade


def commit_curto(commit: str) -> str:
    return commit[:TAMANHO_COMMIT_CURTO]


def truncar(texto: str, limite: int = LIMITE_MENSAGEM_ERRO) -> str:
    return texto.strip()[:limite]


def achados_de(saida: dict, gravidade: str) -> list[dict]:
    return [achado for achado in saida["achados"] if achado["gravidade"] == gravidade]


def rebaixado(achado: dict) -> dict:
    return dict(achado, gravidade=Gravidade.MEDIO)
