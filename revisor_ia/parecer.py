"""Parecer de uma mudança: o que se publica no chamado e o que fica gravado dele."""
from dataclasses import dataclass, replace

from .analise import AnaliseRegistrada, Mudanca
from .constantes import Resultado
from .contexto import Contexto
from .dominio import SaidaRevisao
from .erros import ComentarioPublico
from .modelos import RevisaoAnterior
from .passagem import Passagem
from .publicador import PublicacaoRevisao


@dataclass(frozen=True)
class Parecer:
    contexto: Contexto
    saida: SaidaRevisao


class Relator:
    """Escreve o parecer com a análise dos agentes ou, se nada mudou, com a revisão anterior."""

    def __init__(self, sombra: bool, analise: AnaliseRegistrada):
        self._sombra = sombra
        self._analise = analise

    def parecer(self, mudanca: Mudanca) -> Parecer:
        contexto = self._contexto(mudanca)
        if mudanca.preparo.vazio and mudanca.anterior:
            return _repetido(contexto, mudanca.anterior)
        verificado = self._analise.analisar(mudanca)
        return Parecer(replace(contexto, metricas=verificado.metricas, verificacao=verificado.situacao,
                               descartados=verificado.descartados, rebaixados=verificado.rebaixados),
                       verificado.saida)

    def _contexto(self, mudanca: Mudanca) -> Contexto:
        preparo = mudanca.preparo
        return Contexto(chave=mudanca.chamado.chave, sombra=self._sombra, modo=preparo.modo,
                        base_incremento=preparo.base_incremento, commit=preparo.head, branch=preparo.branch,
                        ignoradas=preparo.ignoradas, arquivos_fora=len(preparo.fora))


def _repetido(contexto: Contexto, anterior: RevisaoAnterior) -> Parecer:
    return Parecer(replace(contexto, sem_mudanca=True), anterior.saida)


class Conclusao:
    """Publica o parecer e grava o resultado, mesmo quando o último comentário sai público."""

    def __init__(self, relator: Relator, publicacao: PublicacaoRevisao):
        self._relator = relator
        self._publicacao = publicacao

    def concluir(self, passagem: Passagem, mudanca: Mudanca) -> None:
        parecer = self._relator.parecer(mudanca)
        try:
            resultado = self._publicacao.publicar(parecer.contexto, parecer.saida)
        except ComentarioPublico as erro:
            _gravar_se_publicou(passagem, erro.resultado, parecer)
            raise
        _gravar(passagem, resultado, parecer)


def _gravar_se_publicou(passagem: Passagem, resultado: str | None, parecer: Parecer) -> None:
    if resultado:
        _gravar(passagem, resultado, parecer)


def _gravar(passagem: Passagem, resultado: str, parecer: Parecer) -> None:
    saida = None if resultado == Resultado.CREDENCIAL else parecer.saida
    passagem.concluir(resultado, saida, parecer.contexto.metricas)
