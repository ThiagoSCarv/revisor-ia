"""Fechamento de uma rodada: junta os vereditos das etapas que rodaram e decide se o chamado volta.

É o único lugar que transiciona o chamado no Jira. Cada etapa só publica o que achou e devolve um `Veredito`
(`rodada.py`); assim cada uma roda sozinha, e o classificador escolhe quais entram na rodada.
"""

import logging

from .config import STATUS_DEVOLUCAO, Configuracao
from .constantes import Etapa, Resultado
from .jira import ErroJira
from .publicador import ComentarioPublico, FalhaComentario, comentar, comentario_aviso
from .rodada import Veredito, Vereditos

MSG_SERA_DEVOLVIDO = f"O chamado será devolvido para {STATUS_DEVOLUCAO}."
MSG_SOMBRA = "Modo sombra: o chamado não foi devolvido."
MSG_DESLIGADA = "Devolução automática desligada: o chamado não foi devolvido."
MSG_DECISAO_NO_FIM = "Devolução decidida ao fim da rodada, depois das outras etapas."
MSG_DEVOLUCAO_FALHOU = f"Não consegui devolver o chamado para {STATUS_DEVOLUCAO}: devolva à mão."
MSG_DECISAO = "Decisão da rodada: reprovado por {etapas}."
NOMES_DAS_ETAPAS: dict[str, str] = {Etapa.REVISAO: "revisão de código", Etapa.TESTE_USUARIO: "teste de usuário"}

log = logging.getLogger("revisor_ia")


class TransicaoInexistente(Exception):
    pass


def devolucao_ligada(config: Configuracao) -> bool:
    return config.devolver and not config.sombra


def aviso_de_devolucao(config: Configuracao, decide_agora: bool) -> str:
    """O que o comentário de uma etapa que reprovou diz sobre a devolução. `decide_agora` é falso quando outras
    etapas ainda vão rodar na mesma rodada: aí quem fala da devolução é o comentário da decisão."""
    if config.sombra:
        return MSG_SOMBRA
    if not config.devolver:
        return MSG_DESLIGADA
    return MSG_SERA_DEVOLVIDO if decide_agora else MSG_DECISAO_NO_FIM


def devolver(jira, chave: str) -> None:
    for transicao in jira.transicoes(chave):
        if ((transicao.get("to") or {}).get("name") or "").casefold() == STATUS_DEVOLUCAO.casefold():
            jira.transicionar(chave, transicao["id"])
            return
    raise TransicaoInexistente(f"{chave} não tem transição para {STATUS_DEVOLUCAO}")


def _devolver_ou_avisar(jira, config: Configuracao, chave: str) -> str:
    try:
        devolver(jira, chave)
        return Resultado.DEVOLVIDO
    except (ErroJira, TransicaoInexistente):
        try:
            comentar(jira, chave, comentario_aviso(config.sombra, MSG_DEVOLUCAO_FALHOU))
        except (FalhaComentario, ErroJira):
            pass
        except ComentarioPublico as erro:
            raise ComentarioPublico(str(erro), Resultado.DEVOLUCAO_FALHOU) from None
        return Resultado.DEVOLUCAO_FALHOU


def _comentar_decisao(jira, config: Configuracao, chave: str, reprovam: list[Veredito]) -> None:
    """Melhor esforço: o comentário de cada etapa já mostra o que ela achou. Perder este não pode impedir a
    devolução nem travar a desistência da rodada; comentário público e Jira fora do ar continuam subindo."""
    etapas = " e ".join(NOMES_DAS_ETAPAS.get(v.etapa, v.etapa) for v in reprovam)
    try:
        comentar(jira, chave, comentario_aviso(config.sombra, MSG_DECISAO.format(etapas=etapas),
                                               aviso_de_devolucao(config, True)))
    except FalhaComentario as erro:
        log.warning("comentário da decisão de %s não saiu: %s", chave, erro)


def fechar(jira, config: Configuracao, chave: str, vereditos: Vereditos) -> str:
    """Resultado da rodada. Com mais de uma etapa, a reprovação ganha um comentário próprio com a decisão (os das
    etapas disseram `MSG_DECISAO_NO_FIM`); com uma só, o comentário da etapa já disse o que acontece."""
    reprovam = vereditos.reprovados()
    if not reprovam:
        return Resultado.OK if vereditos.completos() else Resultado.INCOMPLETO
    if len(vereditos) > 1:
        _comentar_decisao(jira, config, chave, reprovam)
    if not devolucao_ligada(config):
        return Resultado.REPROVADO_SEM_DEVOLUCAO
    return _devolver_ou_avisar(jira, config, chave)
