from enum import StrEnum

LIMITE_MENSAGEM_ERRO = 500
TAMANHO_COMMIT_CURTO = 10
STATUS_HTTP_ERRO_SERVIDOR = 500
STATUS_HTTP_RECUSA = 400
STATUS_HTTP_LIMITE = 429
STATUS_HTTP_AUTENTICACAO = (401, 403)
TIMEOUT_GIT_S = 600


class Gravidade(StrEnum):
    GRAVE = "grave"
    MEDIO = "medio"
    BAIXO = "baixo"


class Modo(StrEnum):
    COMPLETA = "completa"
    INCREMENTAL = "incremental"
    CALIBRAGEM = "calibragem"


class Resultado(StrEnum):
    OK = "ok"
    DEVOLVIDO = "devolvido"
    GRAVE_SEM_DEVOLUCAO = "grave_sem_devolucao"
    DEVOLUCAO_FALHOU = "devolucao_falhou"
    CREDENCIAL = "credencial"
    SEM_BRANCH = "sem_branch"
    DIFF_VAZIO = "diff_vazio"
    TETO_PASSOS = "teto_passos"
    FALHA = "falha"
    ERRO_REPETIDO = "erro_repetido"
    CALIBRAGEM = "calibragem"
    PARCIAL = "parcial"
    BRANCH_AMBIGUA = "branch_ambigua"
    TEXTO_BARRADO = "texto_barrado"


class SituacaoVerificacao(StrEnum):
    OK = "ok"
    FALHOU = "falhou"
    NAO_RODOU = "nao_rodou"


class Veredito(StrEnum):
    CONFIRMADO = "confirmado"
    PLAUSIVEL = "plausivel"
    REFUTADO = "refutado"


GRAVIDADES_VERIFICADAS = (Gravidade.GRAVE, Gravidade.MEDIO)
