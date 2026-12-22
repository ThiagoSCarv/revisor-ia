"""Comentário da revisão, cortado até caber no limite do Jira."""
import json
from dataclasses import replace
from typing import Callable, Iterator

from .adf import documento, paragrafo, texto, titulo
from .config import LIMITE_COMENTARIO_JSON
from .contexto import Contexto, prefixo
from .corpo import CorpoDoComentario, Recorte
from .dominio import SaidaRevisao

AVISO_CORTE = "Atenção: comentário cortado pelo limite do Jira: "
AVISO_CORTE_LISTAS = AVISO_CORTE + "itens de regressão, falta do chamado e fora do escopo foram omitidos."
AVISO_CORTE_MINIMO = AVISO_CORTE + "só o resultado foi mantido."
LISTAS_CORTADAS = ("regressao", "faltando", "fora_do_escopo")


def comentario_aviso(sombra: bool, mensagem: str) -> dict:
    return documento([titulo(prefixo(sombra)), paragrafo(texto(mensagem))])


def _com_a_lista_ate(recorte: Recorte, campo: str, quantidade: int) -> Recorte:
    return replace(recorte, campos={**recorte.campos, campo: recorte.campos[campo][:quantidade]})


def _com_o_roteiro_ate(recorte: Recorte, quantidade: int) -> Recorte:
    omitidos = len(recorte.campos["roteiro_qa"]) - quantidade
    return replace(_com_a_lista_ate(recorte, "roteiro_qa", quantidade), roteiro_omitido=omitidos)


def _maior_que_cabe(maximo: int, cabe: Callable[[int], bool]) -> int:
    menor, maior = 0, maximo
    while menor < maior:
        meio = (menor + maior + 1) // 2
        menor, maior = (meio, maior) if cabe(meio) else (menor, meio - 1)
    return menor


class ComentarioAdf:
    def __init__(self, contexto: Contexto, saida: SaidaRevisao):
        self._contexto = contexto
        self._completo = Recorte.de_saida(saida)

    def documento(self, limite: int = LIMITE_COMENTARIO_JSON) -> dict:
        minimo = replace(self._completo, avisos=(AVISO_CORTE_MINIMO,), minimo=True)
        cabem = (recorte for recorte in self._recortes(limite) if self._cabe(recorte, limite))
        return self._montado(next(cabem, minimo))

    def _recortes(self, limite: int) -> Iterator[Recorte]:
        """Do corte mais leve ao mais pesado: o roteiro e depois cada lista, uma por vez."""
        passos = len(self._completo.campos["roteiro_qa"])
        yield self._maior(limite, passos, lambda quantidade: _com_o_roteiro_ate(self._completo, quantidade))
        recorte = replace(_com_o_roteiro_ate(self._completo, 0), avisos=(AVISO_CORTE_LISTAS,))
        for campo in LISTAS_CORTADAS:
            recorte = self._lista_cortada(recorte, campo, limite)
            yield recorte

    def _lista_cortada(self, recorte: Recorte, campo: str, limite: int) -> Recorte:
        itens = len(recorte.campos[campo])
        return self._maior(limite, itens, lambda quantidade: _com_a_lista_ate(recorte, campo, quantidade))

    def _maior(self, limite: int, maximo: int, cortar: Callable[[int], Recorte]) -> Recorte:
        return cortar(_maior_que_cabe(maximo, lambda quantidade: self._cabe(cortar(quantidade), limite)))

    def _cabe(self, recorte: Recorte, limite: int) -> bool:
        return len(json.dumps(self._montado(recorte), ensure_ascii=False)) <= limite

    def _montado(self, recorte: Recorte) -> dict:
        return CorpoDoComentario(self._contexto, recorte).documento()
