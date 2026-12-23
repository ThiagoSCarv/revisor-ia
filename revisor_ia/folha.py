"""Página do PDF do cliente com a marca da Safeware: a faixa com o logo, o rodapé e os blocos de texto puro."""
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fpdf import FPDF
from fpdf.enums import Align, XPos, YPos

from .capa import Capa

DIR_PACOTE = Path(__file__).parent
DIR_FONTES = DIR_PACOTE / "fontes"
# A palavra "safe" do logo é branca: ele só aparece inteiro sobre a faixa escura.
LOGO = DIR_PACOTE / "marca" / "logo-safeware.png"
FONTE = "DejaVu"
NEGRITO = "B"
NORMAL = ""

GRAFITE = "#2B2E2B"
VERDE_CLARO = "#84BD32"
VERDE_ESCURO = "#007E09"
VERDE_FUNDO = "#F2F7EA"
BRANCO = "#FFFFFF"
CINZA = "#666666"
CINZA_CLARO = "#DDDDDD"

MARGEM_MM = 20
ALTURA_DA_FAIXA_MM = 20
ALTURA_DO_FILETE_MM = 1
ALTURA_DO_LOGO_MM = 13
INICIO_DO_TEXTO_MM = 29
ALTURA_DO_RODAPE_MM = 14
ALTURA_DA_LINHA_DO_RODAPE_MM = 7
MARGEM_INFERIOR_MM = 17
# Com mais espaço que isto, o maior texto que o schema aceita não cabe em uma página.
ALTURA_DA_LINHA = 1.3
ESPACO_MM = 3
RECUO_MM = 5
LARGURA_DA_BARRA_MM = 1
FOLGA_DA_CAIXA_MM = (2, 4)


@dataclass(frozen=True)
class Letra:
    peso: str
    tamanho: float
    cor: str


TOPO = Letra(NORMAL, 9, BRANCO)
RODAPE = Letra(NORMAL, 8, CINZA)
TITULO = Letra(NEGRITO, 16, GRAFITE)
SECAO = Letra(NEGRITO, 12, VERDE_ESCURO)
MARCADOR = Letra(NEGRITO, 10.5, VERDE_ESCURO)
CORPO = Letra(NORMAL, 10.5, GRAFITE)


class PaginaDaMarca(FPDF):
    """Repete em toda página a faixa com o logo e o rodapé."""

    def __init__(self, capa: Capa) -> None:
        super().__init__(format="A4")
        self._capa = capa
        self.add_font(FONTE, NORMAL, DIR_FONTES / "DejaVuSans.ttf")
        self.add_font(FONTE, NEGRITO, DIR_FONTES / "DejaVuSans-Bold.ttf")
        self.set_margins(MARGEM_MM, INICIO_DO_TEXTO_MM)
        self.set_auto_page_break(True, MARGEM_INFERIOR_MM)
        self.add_page()

    def header(self) -> None:
        self._pintar_faixa(0, ALTURA_DA_FAIXA_MM, GRAFITE)
        self._pintar_faixa(ALTURA_DA_FAIXA_MM, ALTURA_DO_FILETE_MM, VERDE_CLARO)
        self.image(LOGO, x=MARGEM_MM, y=(ALTURA_DA_FAIXA_MM - ALTURA_DO_LOGO_MM) / 2, h=ALTURA_DO_LOGO_MM)
        self.set_y(0)
        self.usar(TOPO)
        self.cell(0, ALTURA_DA_FAIXA_MM, self._capa.para_topo(), align=Align.R)
        self.set_y(INICIO_DO_TEXTO_MM)

    def footer(self) -> None:
        self.set_y(-ALTURA_DO_RODAPE_MM)
        self.set_draw_color(CINZA_CLARO)
        self.set_line_width(0.2)
        self.line(MARGEM_MM, self.y, self.w - MARGEM_MM, self.y)
        self.usar(RODAPE)
        self.cell(0, ALTURA_DA_LINHA_DO_RODAPE_MM, self._capa.para_rodape(), new_x=XPos.LMARGIN)
        self.cell(0, ALTURA_DA_LINHA_DO_RODAPE_MM, f"Página {self.page_no()}", align=Align.R)

    def usar(self, letra: Letra) -> None:
        self.set_font(FONTE, letra.peso, letra.tamanho)
        self.set_text_color(letra.cor)

    def altura_da_linha(self) -> float:
        return self.font_size * ALTURA_DA_LINHA

    def _pintar_faixa(self, inicio: float, altura: float, cor: str) -> None:
        self.set_fill_color(cor)
        self.rect(0, inicio, self.w, altura, style="F")


class Folha:
    """Escreve blocos de texto puro, um abaixo do outro, e abre página nova quando falta espaço."""

    def __init__(self, capa: Capa) -> None:
        self._pagina = PaginaDaMarca(capa)

    def titulo(self, texto: str) -> None:
        self._escrever(texto, TITULO)

    def secao(self, texto: str) -> None:
        self._pagina.ln(ESPACO_MM)
        self._escrever(texto, SECAO)

    def topico(self, texto: str) -> None:
        self._pagina.usar(MARCADOR)
        self._pagina.cell(RECUO_MM, self._pagina.altura_da_linha(), "•")
        self._escrever(texto, CORPO)

    def destaque(self, texto: str) -> None:
        self._pagina.set_fill_color(VERDE_FUNDO)
        self._pagina.set_draw_color(VERDE_CLARO)
        self._pagina.set_line_width(LARGURA_DA_BARRA_MM)
        self._escrever(texto, CORPO, fill=True, border="L", padding=FOLGA_DA_CAIXA_MM)

    def para_bytes(self) -> bytes:
        return bytes(self._pagina.output() or b"")

    def _escrever(self, texto: str, letra: Letra, **moldura: Any) -> None:
        self._pagina.usar(letra)
        self._pagina.multi_cell(0, self._pagina.altura_da_linha(), texto, align=Align.L, markdown=False,
                                new_x=XPos.LMARGIN, new_y=YPos.NEXT, **moldura)
        self._pagina.ln(ESPACO_MM / 2)
