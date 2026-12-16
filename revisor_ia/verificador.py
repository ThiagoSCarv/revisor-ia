import copy
from dataclasses import dataclass

from .agente import FalhaAgente, TetoPassos, carregar_schema, executar_agente, executar_docker
from .constantes import GRAVIDADES_VERIFICADAS, Gravidade, SituacaoVerificacao
from .modelos import Chamado, Metricas
from .preparador import Preparo
from .prompt import montar_prompt_verificacao
from .util import achados_de, rebaixado

SCHEMA_VERIFICACAO_COMPACTO, VALIDADOR_VERIFICACAO = carregar_schema("schema_verificacao.json")


@dataclass
class ResultadoVerificacao:
    saida: dict
    metricas: Metricas
    situacao: str
    descartados: int = 0
    rebaixados: int = 0


def _rebaixar_graves(saida: dict) -> dict:
    achados = [rebaixado(a) if a["gravidade"] == Gravidade.GRAVE else a for a in saida["achados"]]
    return {**saida, "achados": achados}


def _falhou(saida: dict, metricas: Metricas) -> ResultadoVerificacao:
    graves = len(achados_de(saida, Gravidade.GRAVE))
    return ResultadoVerificacao(_rebaixar_graves(saida), metricas, SituacaoVerificacao.FALHOU, rebaixados=graves)


def aplicar_vereditos(saida: dict, alvos: list[int], verificacoes: list[dict]) -> tuple[dict, int, int]:
    vereditos: dict[int, str] = {}
    for verificacao in verificacoes:
        indice, veredito = verificacao["indice"], verificacao["veredito"]
        vereditos[indice] = veredito if vereditos.get(indice, veredito) == veredito else "plausivel"
    numero_de = {posicao: numero for numero, posicao in enumerate(alvos)}
    achados, descartados, rebaixados = [], 0, 0
    for posicao, achado in enumerate(saida["achados"]):
        if posicao not in numero_de:
            achados.append(achado)
            continue
        veredito = vereditos.get(numero_de[posicao], "plausivel")
        if veredito == "refutado":
            descartados += 1
            continue
        if veredito == "plausivel" and achado["gravidade"] == Gravidade.GRAVE:
            achado = rebaixado(achado)
            rebaixados += 1
        achados.append(achado)
    return {**saida, "achados": achados}, descartados, rebaixados


def verificar(config, chamado: Chamado, preparo: Preparo, saida: dict, nome: str,
              executar=executar_docker) -> ResultadoVerificacao:
    saida = copy.deepcopy(saida)
    alvos = [posicao for posicao, a in enumerate(saida["achados"]) if a["gravidade"] in GRAVIDADES_VERIFICADAS]
    if not alvos:
        return ResultadoVerificacao(saida, Metricas(), SituacaoVerificacao.NAO_RODOU)
    prompt = montar_prompt_verificacao(chamado, preparo,
                                       [(numero, saida["achados"][posicao]) for numero, posicao in enumerate(alvos)])
    try:
        estruturada, metricas = executar_agente(config, prompt, nome, SCHEMA_VERIFICACAO_COMPACTO,
                                                VALIDADOR_VERIFICACAO, executar)
    except (FalhaAgente, TetoPassos) as erro:
        return _falhou(saida, erro.metricas)
    if any(v["indice"] not in range(len(alvos)) for v in estruturada["verificacoes"]):
        return _falhou(saida, metricas)
    nova, descartados, rebaixados = aplicar_vereditos(saida, alvos, estruturada["verificacoes"])
    return ResultadoVerificacao(nova, metricas, SituacaoVerificacao.OK, descartados, rebaixados)
