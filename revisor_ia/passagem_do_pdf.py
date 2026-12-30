"""Ida de um chamado para produção: o que se sabe do PDF dela e como termina."""
import logging
from dataclasses import replace
from datetime import datetime

from .capa import Capa
from .constantes import Resultado
from .contexto import Contexto
from .modelos import SEM_METRICAS, Metricas
from .pdfs import Pdfs, RegistroPdf
from .preparador import Preparo
from .tentativas import TentativasDoChamado
from .texto_do_cliente import TextoDoCliente
from .vigia import Pendente

log = logging.getLogger("revisor_ia")
SEM_RESULTADO = ""


class PassagemDoPdf:
    """Guarda o rascunho do registro, que ganha a branch e o commit assim que a branch é preparada."""

    trabalho_perdido = "PDF das alterações não gerado"

    def __init__(self, pdfs: Pdfs, pendente: Pendente):
        self._pdfs = pdfs
        self._rascunho = RegistroPdf(pendente.chave, pendente.data_transicao, SEM_RESULTADO)

    @property
    def chave(self) -> str:
        return self._rascunho.chave

    def capa(self, sombra: bool) -> Capa:
        transicao = datetime.fromisoformat(self._rascunho.data_transicao)
        return Capa(self.chave, sombra, transicao.date())

    def contexto(self, sombra: bool) -> Contexto:
        return Contexto(self.chave, sombra, branch=self._rascunho.branch)

    def preparada(self, preparo: Preparo) -> None:
        self._rascunho = replace(self._rascunho, commit=preparo.head, branch=preparo.branch)

    def concluir(self, resultado: Resultado, texto: TextoDoCliente | None = None,
                 metricas: Metricas = SEM_METRICAS) -> None:
        self._registrar(replace(self._rascunho, resultado=resultado, texto=texto, metricas=metricas))

    def desistir(self) -> None:
        self._registrar(RegistroPdf(self.chave, self._rascunho.data_transicao, Resultado.ERRO_REPETIDO))

    def contar_falha(self, tentativas: TentativasDoChamado, erro: Exception) -> int:
        return tentativas.contar(self.chave, self._rascunho.data_transicao, type(erro).__name__)

    def _registrar(self, registro: RegistroPdf) -> None:
        self._pdfs.registrar(registro)
        log.info("PDF de %s: %s", registro.chave, registro.resultado)
