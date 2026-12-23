"""O redator: roda o agente que escreve, para o cliente, o que a branch mudou no sistema."""
from dataclasses import dataclass

from .agente import AgenteDocker
from .modelos import Metricas
from .resposta import SchemaDaResposta
from .texto_do_cliente import TextoDoCliente

SCHEMA_TEXTO = SchemaDaResposta("schema_texto.json")


@dataclass(frozen=True)
class Redacao:
    texto: TextoDoCliente
    metricas: Metricas


class Redator:
    def __init__(self, agente: AgenteDocker):
        self._agente = agente

    def redigir(self, prompt: str, nome: str) -> Redacao:
        estruturada, metricas = self._agente.rodar(prompt, nome, SCHEMA_TEXTO)
        return Redacao(TextoDoCliente.de_dict(estruturada), metricas)
