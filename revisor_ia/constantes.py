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


# Resultados e decisões. Os valores ficam gravados no banco: mude o nome do membro, nunca o valor.

class ResultadoRevisao(StrEnum):
    """O que a etapa de revisão grava em `revisoes.resultado`."""
    OK = "ok"
    GRAVE = "grave"
    CREDENCIAL = "credencial"
    TETO_PASSOS = "teto_passos"
    FALHA = "falha"


class ResultadoCalibragem(StrEnum):
    """O que `calibrar.py` grava em `revisoes.resultado` (modo calibragem) e no JSON da calibragem."""
    CALIBRAGEM = "calibragem"
    PARCIAL = "parcial"
    DIFF_VAZIO = "diff_vazio"
    CREDENCIAL = "credencial"
    TETO_PASSOS = "teto_passos"
    FALHA = "falha"


class ResultadoTeste(StrEnum):
    """O que a etapa de teste de usuário publica e devolve no veredito."""
    TESTE_OK = "teste_ok"
    TESTE_REPROVADO = "teste_reprovado"
    TESTE_INCOMPLETO = "teste_incompleto"
    CREDENCIAL = "credencial"


class Decisao(StrEnum):
    """O que `rodadas.decisao` guarda: como a rodada terminou."""
    OK = "ok"
    INCOMPLETO = "incompleto"
    DEVOLVIDO = "devolvido"
    # O nome antigo do valor fica no banco; vale para reprovação de qualquer etapa sem devolução.
    REPROVADO_SEM_DEVOLUCAO = "grave_sem_devolucao"
    DEVOLUCAO_FALHOU = "devolucao_falhou"
    SEM_BRANCH = "sem_branch"
    DIFF_VAZIO = "diff_vazio"
    BRANCH_AMBIGUA = "branch_ambigua"
    ERRO_REPETIDO = "erro_repetido"


# Verificação da revisão, achados e casos do teste de usuário.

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


class PapelDoTester(StrEnum):
    """Os dois testers do teste de usuário: o admin roda os casos e ajusta o perfil; o permissoes entra como a
    persona do perfil."""
    ADMIN = "admin"
    PERMISSOES = "permissoes"


class StatusCaso(StrEnum):
    PASSOU = "passou"
    FALHOU = "falhou"
    BLOQUEADO = "bloqueado"
    DIVERGENCIA = "divergencia"


GRAVIDADES_QUE_DEVOLVEM = (GravidadeTeste.BLOQUEANTE, GravidadeTeste.ALTA)
