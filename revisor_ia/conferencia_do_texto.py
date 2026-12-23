"""Conferência do texto do cliente: barra credencial, arquivo e código antes de o PDF existir."""
import os
import re
from collections.abc import Iterator

from .constantes import Resultado
from .credenciais import ConferenciaDeCredenciais
from .erros import DesfechoSemRevisao
from .preparador import Preparo
from .redator import Redacao
from .texto_do_cliente import TextoDoCliente

TAMANHO_MINIMO_DA_LINHA = 12
EXTENSOES_DE_CODIGO = ("java|kt|xhtml|html?|jspx?|jsx?|tsx?|s?css|sql|xml|ya?ml|json|properties|ini|py|sh|md|jrxml|"
                       "jasper")
PADRAO_ARQUIVO = re.compile(rf"[\w.-]+[/\\][\w./\\-]*\w\.[A-Za-z]\w*|\w[\w-]*\.(?:{EXTENSOES_DE_CODIGO})\b")
# Duas minúsculas no começo deixam passar nomes como eSocial, que o cliente conhece.
PADRAO_IDENTIFICADOR = re.compile(r"\b(?:[a-z]{2,}[A-Z]\w*|\w+_\w+)\b")
PADRAO_NOME_COMPOSTO = re.compile(r"[a-z][A-Z]")
PADRAO_SINAL_DE_CODIGO = re.compile(r"[;{}=<>]|\w\(")


class CredencialNoTexto(DesfechoSemRevisao):
    """O motivo é o nome da credencial, nunca o valor."""

    resultado = Resultado.CREDENCIAL


class CodigoNoTexto(DesfechoSemRevisao):
    """O motivo é o trecho achado: vai para o log, e não para o chamado."""

    resultado = Resultado.TEXTO_BARRADO


class ConferenciaDoTexto:
    def __init__(self, credenciais: ConferenciaDeCredenciais):
        self._credenciais = credenciais

    def conferir(self, redacao: Redacao, preparo: Preparo) -> None:
        vazada = self._credenciais.vazada_em(redacao.texto.para_dict())
        if vazada:
            raise CredencialNoTexto(vazada, redacao.metricas)
        trecho = next(_trechos_de_codigo(_corrido(redacao.texto), preparo), None)
        if trecho:
            raise CodigoNoTexto(trecho, redacao.metricas)


def _corrido(texto: TextoDoCliente) -> str:
    return _espacos_simples(" ".join([texto.titulo, *texto.mudancas, texto.onde_fica, *texto.uso]))


def _espacos_simples(texto: str) -> str:
    return " ".join(texto.split())


def _trechos_de_codigo(texto: str, preparo: Preparo) -> Iterator[str]:
    yield from PADRAO_ARQUIVO.findall(texto)
    yield from (nome for nome in _nomes_proibidos(preparo) if re.search(rf"(?<!\w){re.escape(nome)}(?!\w)", texto))
    yield from set(PADRAO_IDENTIFICADOR.findall(texto)) & set(PADRAO_IDENTIFICADOR.findall(preparo.diff))
    yield from (linha for linha in _linhas_de_codigo(preparo.diff) if linha in texto)


def _nomes_proibidos(preparo: Preparo) -> Iterator[str]:
    """O arquivo com extensão e, quando é nome composto, a classe que ele guarda."""
    for caminho in (*preparo.enviados, *preparo.fora, *preparo.removidos):
        nome = os.path.basename(caminho)
        classe, extensao = os.path.splitext(nome)
        yield from filter(None, (nome if extensao else "", classe if PADRAO_NOME_COMPOSTO.search(classe) else ""))


def _linhas_de_codigo(diff: str) -> Iterator[str]:
    linhas = (_espacos_simples(linha[1:]) for linha in diff.splitlines())
    return (linha for linha in linhas
            if len(linha) >= TAMANHO_MINIMO_DA_LINHA and PADRAO_SINAL_DE_CODIGO.search(linha))
