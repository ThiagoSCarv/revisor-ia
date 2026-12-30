"""Frases da revisão que os comentários e o PDF repetem."""
from .config import STATUS_DEVOLUCAO
from .constantes import Gravidade, SituacaoVerificacao
from .contexto import Contexto
from .dominio import Achados

MSG_VERIFICACAO_FALHOU = ("A verificação dos achados não rodou: os graves foram rebaixados para médio e o chamado não "
                          "foi devolvido.")
SEM_REVISAO_ANTERIOR = "Resultado: sem revisão anterior"
ROTULO_ATENDE = "Atende ao chamado:"
TITULO_FALTANDO = "Falta do chamado"
TITULO_FORA_DO_ESCOPO = "Fora do escopo"
TITULO_REGRESSAO = "Testar também (risco de regressão)"


def resultado(achados: Achados) -> str:
    graves = len(achados.de_gravidade(Gravidade.GRAVE))
    return f"Resultado: {graves} achado(s) grave(s)" if graves else "Resultado: sem achado grave"


def atende(campos: dict) -> str:
    return "sim" if campos["atende_chamado"] else "não"


def branch(contexto: Contexto) -> str:
    ignoradas = f" (ignoradas: {', '.join(contexto.ignoradas)})" if contexto.ignoradas else ""
    return f"Branch revisada: {contexto.branch}{ignoradas}"


def tokens(contexto: Contexto) -> str:
    metricas = contexto.metricas
    return (f"Tokens: {metricas.tokens_entrada} de entrada, {metricas.tokens_saida} de saída, "
            f"{metricas.cache_leitura} lidos do cache · custo equivalente US$ {metricas.custo_usd:.2f} · "
            f"{metricas.passos} passos")


def ressalvas(contexto: Contexto) -> list[str]:
    julgados = contexto.descartados or contexto.rebaixados
    candidatas = (
        (contexto.sem_mudanca, "Nada mudou desde a revisão anterior: o resultado dela se repete."),
        (contexto.arquivos_fora, f"O diff passou do limite e foi cortado: {contexto.arquivos_fora} arquivo(s) "
                                 "ficaram fora do diff enviado e foram lidos sob demanda."),
        (contexto.verificacao == SituacaoVerificacao.FALHOU, MSG_VERIFICACAO_FALHOU),
        (contexto.verificacao == SituacaoVerificacao.OK and julgados,
         f"Verificação: {contexto.descartados} achado(s) descartado(s) e {contexto.rebaixados} "
         "grave(s) rebaixado(s) para médio."))
    return [frase for vale, frase in candidatas if vale]


def contagem(achados: Achados) -> str:
    graves, medios, baixos = (len(achados.de_gravidade(gravidade)) for gravidade in Gravidade)
    return f"Achados técnicos ({graves} grave(s), {medios} médio(s), {baixos} baixo(s))"


def devolucao(contexto: Contexto) -> str:
    if contexto.devolve:
        return f"O chamado será devolvido para {STATUS_DEVOLUCAO}."
    if contexto.sombra:
        return "Modo sombra: o chamado não foi devolvido."
    return "Devolução automática desligada: o chamado não foi devolvido."
