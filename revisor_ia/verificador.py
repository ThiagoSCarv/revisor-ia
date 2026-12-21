"""A verificação: outro agente tenta refutar os achados graves e médios da revisão."""
from dataclasses import dataclass

from .agente import AgenteDocker, Executar
from .config import Configuracao
from .constantes import SituacaoVerificacao
from .dominio import Achados, SaidaRevisao, Vereditos
from .erros import FalhaRevisao, TetoPassos
from .modelos import Chamado, Metricas
from .preparador import Preparo
from .prompt import montar_prompt_verificacao
from .resposta import SchemaDaResposta

SCHEMA_VERIFICACAO = SchemaDaResposta("schema_verificacao.json")


@dataclass(frozen=True)
class ResultadoVerificacao:
    saida: SaidaRevisao
    metricas: Metricas
    situacao: str
    descartados: int = 0
    rebaixados: int = 0


class Verificador:
    def __init__(self, agente: AgenteDocker):
        self._agente = agente

    def verificar(self, chamado: Chamado, preparo: Preparo, saida: SaidaRevisao, nome: str) -> ResultadoVerificacao:
        achados = saida.achados
        quantidade = len(achados.verificaveis())
        if not quantidade:
            return ResultadoVerificacao(saida, Metricas(), SituacaoVerificacao.NAO_RODOU)
        prompt = montar_prompt_verificacao(chamado, preparo, achados.para_verificacao())
        try:
            estruturada, metricas = self._agente.rodar(prompt, nome, SCHEMA_VERIFICACAO)
        except (FalhaRevisao, TetoPassos) as erro:
            return _falhou(saida, erro.metricas)
        return _julgada(saida, achados, Vereditos.de_verificacoes(estruturada["verificacoes"]), metricas, quantidade)


def _julgada(saida: SaidaRevisao, achados: Achados, vereditos: Vereditos, metricas: Metricas,
             quantidade: int) -> ResultadoVerificacao:
    if not vereditos.todos_no_intervalo(quantidade):
        return _falhou(saida, metricas)
    desfecho = achados.aplicar(vereditos)
    return ResultadoVerificacao(saida.com_achados(desfecho.achados), metricas, SituacaoVerificacao.OK,
                                desfecho.descartados, desfecho.rebaixados)


def _falhou(saida: SaidaRevisao, metricas: Metricas) -> ResultadoVerificacao:
    return ResultadoVerificacao(saida.com_graves_rebaixados(), metricas, SituacaoVerificacao.FALHOU,
                                rebaixados=saida.quantidade_de_graves())


def verificar(config: Configuracao, chamado: Chamado, preparo: Preparo, saida: SaidaRevisao, nome: str,
              executar: Executar | None = None) -> ResultadoVerificacao:
    """Ponte para o `Ciclo` e a calibragem, que recebem uma função até a fatia 6."""
    verificador = Verificador(AgenteDocker(config, executar))
    return verificador.verificar(chamado, preparo, saida, nome)
