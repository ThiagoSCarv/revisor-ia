"""Etapa de revisão de código: um agente lê o diff e devolve os achados no schema_saida.json."""

import copy
from dataclasses import dataclass

from .agente import carregar_schema, executar_agente, executar_docker
from .config import Configuracao
from .constantes import Gravidade
from .modelos import Metricas
from .util import rebaixado

SCHEMA_COMPACTO, VALIDADOR = carregar_schema("schema_saida.json")


@dataclass
class ResultadoRevisao:
    saida: dict
    metricas: Metricas


def rebaixar_graves_sem_prova(saida: dict) -> dict:
    copia = copy.deepcopy(saida)
    copia["achados"] = [rebaixado(a) if a["gravidade"] == Gravidade.GRAVE and not _provado(a) else a
                        for a in copia["achados"]]
    return copia


def _provado(achado: dict) -> bool:
    return bool(achado["arquivo"].strip() and achado["linha"] > 0 and achado["cenario"].strip())


def revisar(config: Configuracao, prompt: str, nome: str, executar=executar_docker) -> ResultadoRevisao:
    estruturada, metricas = executar_agente(config, prompt, nome, SCHEMA_COMPACTO, VALIDADOR, executar)
    return ResultadoRevisao(rebaixar_graves_sem_prova(estruturada), metricas)
