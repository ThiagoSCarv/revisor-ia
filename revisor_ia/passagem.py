"""Passagem de um chamado pelo status de teste: o que se sabe dela e como termina."""
import logging
from dataclasses import replace

from .constantes import Resultado
from .dominio import SaidaRevisao
from .modelos import SEM_METRICAS, Metricas, RegistroRevisao, RevisaoAnterior
from .preparador import Preparo
from .revisoes import Revisoes
from .tentativas import TentativasDoChamado
from .vigia import Pendente

log = logging.getLogger("revisor_ia")
SEM_RESULTADO = ""


class Passagem:
    """Guarda o rascunho do registro, que ganha os dados da branch assim que ela é preparada."""

    trabalho_perdido = "Revisão não rodou"

    def __init__(self, revisoes: Revisoes, pendente: Pendente):
        self._revisoes = revisoes
        self._rascunho = RegistroRevisao(pendente.chave, pendente.data_transicao, SEM_RESULTADO)

    @property
    def chave(self) -> str:
        return self._rascunho.chave

    def anterior(self) -> RevisaoAnterior | None:
        return self._revisoes.ultima_base(self.chave)

    def preparada(self, preparo: Preparo) -> None:
        self._rascunho = replace(self._rascunho, **preparo.para_registro())

    def concluir(self, resultado: Resultado | str, saida: SaidaRevisao | None = None,
                 metricas: Metricas = SEM_METRICAS) -> None:
        self._registrar(replace(self._rascunho, resultado=resultado, saida=saida, metricas=metricas))

    def desistir(self) -> None:
        """Fecha a passagem que falhou vezes demais, sem os dados da branch: ela não serve de base para outra."""
        self._registrar(RegistroRevisao(self.chave, self._rascunho.data_transicao, Resultado.ERRO_REPETIDO))

    def contar_falha(self, tentativas: TentativasDoChamado, erro: Exception) -> int:
        return tentativas.contar(self.chave, self._rascunho.data_transicao, type(erro).__name__)

    def _registrar(self, registro: RegistroRevisao) -> None:
        self._revisoes.registrar(registro)
        log.info("%s: %s", registro.chave, registro.resultado)
