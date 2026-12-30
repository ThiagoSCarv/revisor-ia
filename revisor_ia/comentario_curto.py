"""Comentário que acompanha um PDF, da revisão ou do cliente: título, resultado com a branch e o arquivo."""
from .adf import documento, negrito, paragrafo, texto, titulo
from .anexo_publicado import AnexoPublicado
from .contexto import Contexto


class ComentarioCurto:
    def __init__(self, contexto: Contexto, resultado: str):
        self._contexto = contexto
        self._resultado = resultado

    def documento(self, pdf: AnexoPublicado) -> dict:
        return documento([titulo(self._contexto.para_titulo()),
                          paragrafo(negrito(self._resultado), texto(f" | {self._contexto.branch}")),
                          pdf.para_bloco()])
