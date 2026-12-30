"""Seções do comentário da revisão, montadas a partir do contexto e do recorte da saída que coube."""
from dataclasses import dataclass

from . import frases
from .adf import documento, lista, negrito, paragrafo, texto, titulo
from .constantes import Gravidade
from .contexto import Contexto
from .dominio import Achados, SaidaRevisao


@dataclass(frozen=True)
class Recorte:
    """Parte da saída que vai para o comentário. No mínimo, ficam só o cabeçalho e a menção ao anexo."""

    achados: Achados
    campos: dict
    roteiro_omitido: int = 0
    avisos: tuple[str, ...] = ()
    minimo: bool = False

    @classmethod
    def de_saida(cls, saida: SaidaRevisao) -> "Recorte":
        return cls(saida.achados, saida.para_dict())


def _frase(conteudo: str) -> dict:
    return paragrafo(texto(conteudo))


def _frases(*candidatas: tuple[object, str]) -> list[dict]:
    return [_frase(conteudo) for condicao, conteudo in candidatas if condicao]


def _mencao_ao_anexo(achados: Achados, nome: str) -> list[dict]:
    mencao = paragrafo(texto(f"{frases.contagem(achados)} no anexo "), negrito(nome), texto("."))
    return [mencao] if achados else []


def _lista_com_titulo(nome: str, itens: list[str]) -> list[dict]:
    return [titulo(nome, 4), lista([_frase(item) for item in itens])] if itens else []


def _passo(item: dict) -> dict:
    return paragrafo(negrito(item["tela"]), texto(f" — {'; '.join(item['passos'])}. Esperado: {item['esperado']}"))


def _roteiro(passos: list[dict]) -> list[dict]:
    return [titulo("Roteiro de QA", 4), lista([_passo(item) for item in passos], "orderedList")] if passos else []


class CorpoDoComentario:
    def __init__(self, contexto: Contexto, recorte: Recorte):
        self._contexto = contexto
        self._recorte = recorte

    def documento(self) -> dict:
        return documento(self._cabecalho() + self._chamado() + self._anexo() + self._qa())

    def _graves(self) -> int:
        return len(self._recorte.achados.de_gravidade(Gravidade.GRAVE))

    def _cabecalho(self) -> list[dict]:
        atende = f" {frases.atende(self._recorte.campos)}"
        return [titulo(self._contexto.para_titulo()), paragrafo(negrito(frases.resultado(self._recorte.achados))),
                _frase(frases.branch(self._contexto)), _frase(frases.tokens(self._contexto)),
                *map(_frase, frases.ressalvas(self._contexto)), *map(_frase, self._recorte.avisos),
                paragrafo(negrito(frases.ROTULO_ATENDE), texto(atende))]

    def _chamado(self) -> list[dict]:
        if self._recorte.minimo:
            return []
        campos = self._recorte.campos
        return [*_lista_com_titulo(frases.TITULO_FALTANDO, campos["faltando"]),
                *_lista_com_titulo(frases.TITULO_FORA_DO_ESCOPO, campos["fora_do_escopo"]), _frase(campos["resumo"])]

    def _anexo(self) -> list[dict]:
        mencao = _mencao_ao_anexo(self._recorte.achados, self._contexto.para_nome_do_anexo())
        return mencao + ([paragrafo(negrito(frases.devolucao(self._contexto)))] if self._graves() else [])

    def _qa(self) -> list[dict]:
        if self._recorte.minimo or self._graves():
            return []
        omitidos, campos = self._recorte.roteiro_omitido, self._recorte.campos
        omissao = f"{omitidos} passo(s) do roteiro omitido(s) pelo limite do comentário."
        return (_roteiro(campos["roteiro_qa"]) + _frases((omitidos, omissao))
                + _lista_com_titulo(frases.TITULO_REGRESSAO, campos["regressao"]))
