"""Publicação da revisão no chamado: confere as credenciais, anexa, comenta e devolve."""
from dataclasses import replace

from .canal import CanalJira
from .comentario import comentario_aviso
from .config import STATUS_DEVOLUCAO, Configuracao
from .constantes import Resultado
from .contexto import Contexto
from .credenciais import ConferenciaDeCredenciais
from .dominio import ChaveChamado, SaidaRevisao
from .erros import ComentarioPublico, ErroJira, FalhaComentario, TransicaoInexistente
from .material import Material, material_completo, material_em_pdf

MSG_CREDENCIAL = ("Revisão descartada: a saída do agente continha o {nome}. Responsável pelo revisor: revogue esse "
                  "token e gere outro.")
MSG_DEVOLUCAO_FALHOU = f"Não consegui devolver o chamado para {STATUS_DEVOLUCAO}: devolva à mão."


class PublicacaoRevisao:
    def __init__(self, jira, config: Configuracao):
        self._jira = jira
        self._config = config

    def publicar(self, contexto: Contexto, saida: SaidaRevisao) -> Resultado:
        canal = CanalJira(self._jira, ChaveChamado(contexto.chave))
        conferencia = ConferenciaDeCredenciais(self._config.para_credenciais())
        vazada = conferencia.vazada_em(saida.para_dict())
        if vazada:
            canal.comentar(comentario_aviso(contexto.sombra, MSG_CREDENCIAL.format(nome=vazada)))
            return Resultado.CREDENCIAL
        devolve = saida.tem_grave() and self._config.devolver and not contexto.sombra
        self._material(canal, replace(contexto, devolve=devolve), saida).publicar_em(canal)
        return _devolvida(canal, contexto.sombra) if devolve else _sem_devolucao(saida)

    def _material(self, canal: CanalJira, contexto: Contexto, saida: SaidaRevisao) -> Material:
        if not self._config.pdf or canal.visivel_ao_cliente():
            return material_completo(contexto, saida)
        return material_em_pdf(contexto, saida)


def _sem_devolucao(saida: SaidaRevisao) -> Resultado:
    return Resultado.GRAVE_SEM_DEVOLUCAO if saida.tem_grave() else Resultado.OK


def _devolvida(canal: CanalJira, sombra: bool) -> Resultado:
    try:
        canal.devolver()
    except (ErroJira, TransicaoInexistente):
        _pedir_devolucao_a_mao(canal, sombra)
        return Resultado.DEVOLUCAO_FALHOU
    return Resultado.DEVOLVIDO


def _pedir_devolucao_a_mao(canal: CanalJira, sombra: bool) -> None:
    try:
        canal.comentar(comentario_aviso(sombra, MSG_DEVOLUCAO_FALHOU))
    except ComentarioPublico as erro:
        raise ComentarioPublico(str(erro), Resultado.DEVOLUCAO_FALHOU) from None
    except (FalhaComentario, ErroJira):
        return
