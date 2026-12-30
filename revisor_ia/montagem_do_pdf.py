"""Monta o que vai ao chamado na ida para produção: o PDF do cliente e o comentário que o acompanha."""
from . import frases
from .anexo_pdf import AnexoPdf
from .comentario_curto import ComentarioCurto
from .material import MaterialEmPdf, PdfDesenhado
from .passagem_do_pdf import PassagemDoPdf
from .revisoes import Revisoes
from .texto_do_cliente import TextoDoCliente


class MontagemDoPdf:
    def __init__(self, revisoes: Revisoes, sombra: bool):
        self._revisoes = revisoes
        self._sombra = sombra

    def montar(self, passagem: PassagemDoPdf, texto: TextoDoCliente) -> MaterialEmPdf:
        capa = passagem.capa(self._sombra)
        pdf = PdfDesenhado(capa.para_nome_do_arquivo(), AnexoPdf(capa, texto).conteudo())
        comentario = ComentarioCurto(passagem.contexto(self._sombra), self._resultado_anterior(passagem.chave))
        return MaterialEmPdf(pdf, comentario)

    def _resultado_anterior(self, chave: str) -> str:
        anterior = self._revisoes.ultima_base(chave)
        return frases.SEM_REVISAO_ANTERIOR if anterior is None else frases.resultado(anterior.saida.achados)
