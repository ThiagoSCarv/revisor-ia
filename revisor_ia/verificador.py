from dataclasses import dataclass

from .constantes import Gravidade, SituacaoVerificacao
from .dominio import SaidaRevisao, Vereditos
from .modelos import Chamado, Metricas
from .preparador import Preparo
from .prompt import montar_prompt_verificacao
from .revisor import FalhaRevisao, TetoPassos, carregar_schema, executar_agente, executar_docker

SCHEMA_VERIFICACAO_COMPACTO, VALIDADOR_VERIFICACAO = carregar_schema("schema_verificacao.json")


@dataclass
class ResultadoVerificacao:
    saida: SaidaRevisao
    metricas: Metricas
    situacao: str
    descartados: int = 0
    rebaixados: int = 0


def _falhou(saida: SaidaRevisao, metricas: Metricas) -> ResultadoVerificacao:
    achados = saida.achados
    graves = len(achados.de_gravidade(Gravidade.GRAVE))
    return ResultadoVerificacao(saida.com_achados(achados.com_graves_rebaixados()), metricas,
                                SituacaoVerificacao.FALHOU, rebaixados=graves)


def verificar(config, chamado: Chamado, preparo: Preparo, saida: SaidaRevisao, nome: str,
              executar=executar_docker) -> ResultadoVerificacao:
    achados = saida.achados
    quantidade = len(achados.verificaveis())
    if not quantidade:
        return ResultadoVerificacao(saida, Metricas(), SituacaoVerificacao.NAO_RODOU)
    prompt = montar_prompt_verificacao(chamado, preparo, achados.para_verificacao())
    try:
        estruturada, metricas = executar_agente(config, prompt, nome, SCHEMA_VERIFICACAO_COMPACTO,
                                                VALIDADOR_VERIFICACAO, executar)
    except (FalhaRevisao, TetoPassos) as erro:
        return _falhou(saida, erro.metricas)
    vereditos = Vereditos.de_verificacoes(estruturada["verificacoes"])
    if not vereditos.todos_no_intervalo(quantidade):
        return _falhou(saida, metricas)
    desfecho = achados.aplicar(vereditos)
    return ResultadoVerificacao(saida.com_achados(desfecho.achados), metricas, SituacaoVerificacao.OK,
                                desfecho.descartados, desfecho.rebaixados)
