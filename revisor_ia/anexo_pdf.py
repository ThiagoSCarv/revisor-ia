"""Anexo PDF com o texto do cliente; tudo entra como texto puro, sem link nem marcação interpretada."""
from .capa import Capa
from .folha import Folha
from .texto_do_cliente import TextoDoCliente

TITULO_MUDANCAS = "O que mudou"
TITULO_ONDE_FICA = "Onde fica no sistema"
TITULO_USO = "O que você passa a fazer de diferente"


def _secao_em_topicos(folha: Folha, titulo: str, itens: tuple[str, ...]) -> None:
    if not itens:
        return
    folha.secao(titulo)
    for item in itens:
        folha.topico(item)


class AnexoPdf:
    def __init__(self, capa: Capa, texto: TextoDoCliente):
        self._capa = capa
        self._texto = texto

    def anexar_em(self, canal) -> None:
        canal.anexar(self._capa.para_nome_do_arquivo(), self.conteudo())

    def conteudo(self) -> bytes:
        folha = Folha(self._capa)
        folha.titulo(self._texto.titulo)
        _secao_em_topicos(folha, TITULO_MUDANCAS, self._texto.mudancas)
        folha.secao(TITULO_ONDE_FICA)
        folha.destaque(self._texto.onde_fica)
        _secao_em_topicos(folha, TITULO_USO, self._texto.uso)
        return folha.para_bytes()
