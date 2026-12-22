"""Revisão de um chamado, do levantamento da mudança ao registro do que aconteceu."""
from .analise import Mudanca
from .avisos import Avisos
from .constantes import Modo
from .erros import DesfechoSemRevisao, DiffVazio
from .parecer import Conclusao
from .passagem import Passagem
from .preparador import Preparador


class Levantamento:
    """Junta o que se revisa: o texto do chamado, a revisão anterior e o diff da branch."""

    def __init__(self, jira, preparador: Preparador):
        self._jira = jira
        self._preparador = preparador

    def levantar(self, passagem: Passagem) -> Mudanca:
        chamado = self._jira.chamado(passagem.chave)
        anterior = passagem.anterior()
        preparo = self._preparador.preparar(passagem.chave, anterior)
        passagem.preparada(preparo)
        if preparo.vazio and preparo.modo == Modo.COMPLETA:
            raise DiffVazio(preparo.removidos)
        return Mudanca(chamado, preparo, anterior)


class EtapasDaRevisao:
    def __init__(self, levantamento: Levantamento, conclusao: Conclusao):
        self._levantamento = levantamento
        self._conclusao = conclusao

    def executar(self, passagem: Passagem) -> None:
        self._conclusao.concluir(passagem, self._levantamento.levantar(passagem))


class RevisaoDoChamado:
    """Conduz a passagem; quando ela termina sem revisão, avisa no chamado e grava o desfecho."""

    def __init__(self, etapas: EtapasDaRevisao, avisos: Avisos):
        self._etapas = etapas
        self._avisos = avisos

    def executar(self, passagem: Passagem) -> None:
        try:
            self._etapas.executar(passagem)
        except DesfechoSemRevisao as desfecho:
            self._avisos.avisar(passagem.chave, desfecho.mensagem())
            passagem.concluir(desfecho.resultado, metricas=desfecho.metricas)
