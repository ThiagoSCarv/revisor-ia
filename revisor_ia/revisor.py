"""A revisão do chamado: roda o agente com o schema da saída e rebaixa o grave sem prova."""
from dataclasses import dataclass

from .agente import AgenteDocker, Executar
from .config import Configuracao
from .dominio import SaidaRevisao
from .modelos import Metricas
from .resposta import SchemaDaResposta

SCHEMA_REVISAO = SchemaDaResposta("schema_saida.json")


@dataclass(frozen=True)
class ResultadoRevisao:
    saida: SaidaRevisao
    metricas: Metricas


class Revisor:
    def __init__(self, agente: AgenteDocker):
        self._agente = agente

    def revisar(self, prompt: str, nome: str) -> ResultadoRevisao:
        estruturada, metricas = self._agente.rodar(prompt, nome, SCHEMA_REVISAO)
        saida = SaidaRevisao.de_dict(estruturada)
        return ResultadoRevisao(saida.com_graves_sem_prova_rebaixados(), metricas)


def revisar(config: Configuracao, prompt: str, nome: str, executar: Executar | None = None) -> ResultadoRevisao:
    """Ponte para o `Ciclo` e a calibragem, que recebem uma função até a fatia 6."""
    revisor = Revisor(AgenteDocker(config, executar))
    return revisor.revisar(prompt, nome)
