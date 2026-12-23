"""Anexo PDF com o texto do cliente; tudo entra como texto puro, sem link nem marcação interpretada."""
from dataclasses import dataclass
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import Align, XPos, YPos

from .contexto import PREFIXO_SOMBRA
from .texto_do_cliente import TextoDoCliente

DIR_FONTES = Path(__file__).parent / "fontes"
FONTE = "DejaVu"
NEGRITO = "B"
NORMAL = ""
MARGEM_MM = 20
ALTURA_DA_LINHA = 1.5
ESPACO_MM = 4
TAMANHO_TITULO = 16
TAMANHO_SECAO = 12
TAMANHO_TEXTO = 10.5
TITULO_MUDANCAS = "O que mudou"
TITULO_ONDE_FICA = "Onde fica no sistema"
TITULO_USO = "O que você passa a fazer de diferente"


@dataclass(frozen=True)
class Capa:
    chave: str
    sombra: bool

    def para_nome_do_arquivo(self) -> str:
        marca = "teste-" if self.sombra else ""
        return f"{marca}alteracoes-{self.chave}.pdf"

    def para_cabecalho(self) -> str:
        return f"{PREFIXO_SOMBRA} {self.chave}" if self.sombra else self.chave


class Folha:
    """Escreve blocos de texto puro, um abaixo do outro, e abre página nova quando falta espaço."""

    def __init__(self) -> None:
        self._pdf = FPDF(format="A4")
        self._pdf.add_font(FONTE, NORMAL, DIR_FONTES / "DejaVuSans.ttf")
        self._pdf.add_font(FONTE, NEGRITO, DIR_FONTES / "DejaVuSans-Bold.ttf")
        self._pdf.set_margin(MARGEM_MM)
        self._pdf.add_page()

    def destacar(self, texto: str, tamanho: float) -> None:
        self._pdf.ln(ESPACO_MM)
        self._escrever(texto, NEGRITO, tamanho)

    def escrever(self, texto: str) -> None:
        self._escrever(texto, NORMAL, TAMANHO_TEXTO)

    def para_bytes(self) -> bytes:
        return bytes(self._pdf.output() or b"")

    def _escrever(self, texto: str, estilo: str, tamanho: float) -> None:
        self._pdf.set_font(FONTE, estilo, tamanho)
        self._pdf.multi_cell(0, self._pdf.font_size * ALTURA_DA_LINHA, texto, align=Align.L, markdown=False,
                             new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self._pdf.ln(ESPACO_MM / 2)


def _secao(folha: Folha, titulo: str, paragrafos: tuple[str, ...]) -> None:
    if not paragrafos:
        return
    folha.destacar(titulo, TAMANHO_SECAO)
    for paragrafo in paragrafos:
        folha.escrever(paragrafo)


def _em_topicos(itens: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(f"• {item}" for item in itens)


class AnexoPdf:
    def __init__(self, capa: Capa, texto: TextoDoCliente):
        self._capa = capa
        self._texto = texto

    def anexar_em(self, canal) -> None:
        canal.anexar(self._capa.para_nome_do_arquivo(), self.conteudo())

    def conteudo(self) -> bytes:
        folha = Folha()
        folha.escrever(self._capa.para_cabecalho())
        folha.destacar(self._texto.titulo, TAMANHO_TITULO)
        _secao(folha, TITULO_MUDANCAS, _em_topicos(self._texto.mudancas))
        _secao(folha, TITULO_ONDE_FICA, (self._texto.onde_fica,))
        _secao(folha, TITULO_USO, _em_topicos(self._texto.uso))
        return folha.para_bytes()
