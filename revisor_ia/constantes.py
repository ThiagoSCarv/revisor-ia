from enum import StrEnum

LIMITE_MENSAGEM_ERRO = 500
TAMANHO_COMMIT_CURTO = 10
STATUS_HTTP_ERRO_SERVIDOR = 500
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


class Etapa(StrEnum):
    """Etapas independentes de uma rodada; o classificador escolhe quais rodam."""
    REVISAO = "revisao"
    TESTE_USUARIO = "teste_usuario"


class Resultado(StrEnum):
    OK = "ok"
    GRAVE = "grave"
    DEVOLVIDO = "devolvido"
    # O nome antigo do valor fica no banco; vale para reprovação de qualquer etapa sem devolução.
    REPROVADO_SEM_DEVOLUCAO = "grave_sem_devolucao"
    DEVOLUCAO_FALHOU = "devolucao_falhou"
    INCOMPLETO = "incompleto"
    CREDENCIAL = "credencial"
    SEM_BRANCH = "sem_branch"
    DIFF_VAZIO = "diff_vazio"
    TETO_PASSOS = "teto_passos"
    FALHA = "falha"
    ERRO_REPETIDO = "erro_repetido"
    CALIBRAGEM = "calibragem"
    PARCIAL = "parcial"
    BRANCH_AMBIGUA = "branch_ambigua"
    TESTE_OK = "teste_ok"
    TESTE_REPROVADO = "teste_reprovado"
    TESTE_INCOMPLETO = "teste_incompleto"


class SituacaoVerificacao(StrEnum):
    OK = "ok"
    FALHOU = "falhou"
    NAO_RODOU = "nao_rodou"


GRAVIDADES_VERIFICADAS = (Gravidade.GRAVE, Gravidade.MEDIO)


class GravidadeTeste(StrEnum):
    """Gravidade dos achados dos testers (a dos catálogos de QA), da mais séria para a mais leve."""
    BLOQUEANTE = "bloqueante"
    ALTA = "alta"
    MEDIA = "media"
    BAIXA = "baixa"


class StatusCaso(StrEnum):
    PASSOU = "passou"
    FALHOU = "falhou"
    BLOQUEADO = "bloqueado"
    DIVERGENCIA = "divergencia"


GRAVIDADES_QUE_DEVOLVEM = (GravidadeTeste.BLOQUEANTE, GravidadeTeste.ALTA)
