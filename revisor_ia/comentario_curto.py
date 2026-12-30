"""Comentário que acompanha o PDF da revisão: só o que decide o próximo passo do chamado."""
from . import frases
from .adf import documento, negrito, paragrafo, texto, titulo
from .anexo_publicado import AnexoPublicado
from .contexto import Contexto
from .dominio import SaidaRevisao


class ComentarioCurto:
    def __init__(self, contexto: Contexto, saida: SaidaRevisao):
        self._contexto = contexto
        self._saida = saida

    def documento(self, pdf: AnexoPublicado) -> dict:
        contexto, atende = self._contexto, frases.atende(self._saida.para_dict())
        return documento([titulo(contexto.para_titulo()), paragrafo(negrito(frases.resultado(self._saida.achados))),
                          paragrafo(texto(frases.branch(contexto))),
                          *(paragrafo(texto(ressalva)) for ressalva in frases.ressalvas(contexto)),
                          paragrafo(negrito(frases.ROTULO_ATENDE), texto(f" {atende}")),
                          self._mencao_ao_pdf(pdf), *self._devolucao(), *pdf.para_cartao()])

    def _mencao_ao_pdf(self, pdf: AnexoPublicado) -> dict:
        achados = self._saida.achados
        contagem = f"{frases.contagem(achados)}. " if achados else ""
        return paragrafo(texto(f"{contagem}A revisão completa está no anexo "), pdf.para_nome(), texto("."))

    def _devolucao(self) -> list[dict]:
        return [paragrafo(negrito(frases.devolucao(self._contexto)))] if self._saida.tem_grave() else []
