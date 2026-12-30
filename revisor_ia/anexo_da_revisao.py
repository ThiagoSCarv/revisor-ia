"""PDF com a revisão inteira, no visual do PDF do cliente; tudo entra como texto puro."""
from . import frases
from .anexo import TITULOS, local_do_achado
from .capa import CapaDaRevisao
from .contexto import Contexto
from .dominio import Achado, SaidaRevisao
from .folha import RODAPE, Folha

TITULO_ROTEIRO = "Roteiro de testes"


def _abertura(folha: Folha, contexto: Contexto, saida: SaidaRevisao) -> None:
    folha.titulo(contexto.para_titulo())
    atende = f"{frases.ROTULO_ATENDE} {frases.atende(saida.para_dict())}"
    folha.destaque(f"{frases.resultado(saida.achados)}\n{atende}")
    for frase in (frases.branch(contexto), *frases.ressalvas(contexto)):
        folha.paragrafo(frase)


def _resumo(folha: Folha, resumo: str) -> None:
    if resumo.strip():
        folha.secao_com_conteudo("Resumo")
        folha.paragrafo(resumo)


def _topicos(folha: Folha, titulo: str, itens: list[str]) -> None:
    if itens:
        folha.secao_com_conteudo(titulo)
    for item in itens:
        folha.topico(item)


def _rotulado(folha: Folha, rotulo: str, texto: str) -> None:
    if texto.strip():
        folha.rotulado(rotulo, texto)


def _achado(folha: Folha, achado: Achado) -> None:
    folha.subtitulo(local_do_achado(achado))
    folha.paragrafo(achado.problema)
    _rotulado(folha, "Cenário:", achado.cenario)
    _rotulado(folha, "Sugestão:", achado.sugestao)


def _achados(folha: Folha, titulo: str, achados: list[Achado]) -> None:
    if achados:
        folha.secao_com_conteudo(titulo)
    for achado in achados:
        _achado(folha, achado)


def _passo(folha: Folha, numero: int, passo: dict) -> None:
    folha.subtitulo(f"{numero}. {passo['tela']}")
    for acao in passo["passos"]:
        folha.topico(acao)
    _rotulado(folha, "Resultado esperado:", passo["esperado"])


def _roteiro(folha: Folha, passos: list[dict]) -> None:
    if passos:
        folha.secao_com_conteudo(TITULO_ROTEIRO)
    for numero, passo in enumerate(passos, start=1):
        _passo(folha, numero, passo)


class AnexoDaRevisao:
    def __init__(self, contexto: Contexto, saida: SaidaRevisao):
        self._contexto = contexto
        self._saida = saida

    def conteudo(self) -> bytes:
        folha, campos = Folha(CapaDaRevisao(self._contexto)), self._saida.para_dict()
        _abertura(folha, self._contexto, self._saida)
        _resumo(folha, campos["resumo"])
        _topicos(folha, frases.TITULO_FALTANDO, campos["faltando"])
        _topicos(folha, frases.TITULO_FORA_DO_ESCOPO, campos["fora_do_escopo"])
        for gravidade, titulo in TITULOS:
            _achados(folha, titulo, list(self._saida.achados.de_gravidade(gravidade)))
        _roteiro(folha, campos["roteiro_qa"])
        _topicos(folha, frases.TITULO_REGRESSAO, campos["regressao"])
        folha.paragrafo(frases.tokens(self._contexto), RODAPE)
        return folha.para_bytes()
