"""Página dos PDFs com a marca da Unika Sistemas: a faixa com o logo, o rodapé e os blocos de texto puro."""
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from fpdf import FPDF
from fpdf.enums import Align, XPos, YPos

from .util import so_o_visivel

DIR_PACOTE = Path(__file__).parent
DIR_FONTES = DIR_PACOTE / "fontes"
# As letras do logo são brancas: ele só aparece inteiro sobre a faixa escura.
LOGO = DIR_PACOTE / "marca" / "logo-unika.png"
FONTE = "DejaVu"
NEGRITO = "B"
NORMAL = ""

PRETO = "#0B0B0B"
AZUL = "#5A78FF"
# Mais escuro que o azul do logo, para o texto ter contraste no fundo branco.
AZUL_DO_TEXTO = "#4A63E6"
TINTA = "#14161F"
FUNDO_DO_DESTAQUE = "#EEF0F5"
BRANCO = "#FFFFFF"
CINZA = "#5B6270"
CINZA_CLARO = "#E5E7EE"

MARGEM_MM = 20
ALTURA_DA_FAIXA_MM = 20
ALTURA_DO_FILETE_MM = 1
ALTURA_DO_LOGO_MM = 10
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
# Sem este espaço até o fim da página, o título desce junto com o conteúdo dele.
ESPACO_DA_SECAO_MM = 40
ESPACO_DO_SUBTITULO_MM = 25


class CapaDaPagina(Protocol):
    def para_topo(self) -> str: ...

    def para_rodape(self) -> str: ...


@dataclass(frozen=True)
class Letra:
    peso: str
    tamanho: float
    cor: str


TOPO = Letra(NORMAL, 9, BRANCO)
RODAPE = Letra(NORMAL, 8, CINZA)
TITULO = Letra(NEGRITO, 16, TINTA)
SECAO = Letra(NEGRITO, 12, AZUL_DO_TEXTO)
MARCADOR = Letra(NEGRITO, 10.5, AZUL_DO_TEXTO)
CORPO = Letra(NORMAL, 10.5, TINTA)
SUBTITULO = Letra(NEGRITO, 10.5, TINTA)


def _limpo(texto: str) -> str:
    return so_o_visivel(texto.replace("\t", " "))


class PaginaDaMarca(FPDF):
    """Repete em toda página a faixa com o logo e o rodapé."""

    def __init__(self, capa: CapaDaPagina) -> None:
        super().__init__(format="A4")
        self._capa = capa
        self.add_font(FONTE, NORMAL, DIR_FONTES / "DejaVuSans.ttf")
        self.add_font(FONTE, NEGRITO, DIR_FONTES / "DejaVuSans-Bold.ttf")
        self.set_margins(MARGEM_MM, INICIO_DO_TEXTO_MM)
        self.set_auto_page_break(True, MARGEM_INFERIOR_MM)
        self.add_page()

    def header(self) -> None:
        self._pintar_faixa(0, ALTURA_DA_FAIXA_MM, PRETO)
        self._pintar_faixa(ALTURA_DA_FAIXA_MM, ALTURA_DO_FILETE_MM, AZUL)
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

    def garantir_espaco(self, altura: float) -> None:
        if self.will_page_break(altura):
            self.add_page()

    def _pintar_faixa(self, inicio: float, altura: float, cor: str) -> None:
        self.set_fill_color(cor)
        self.rect(0, inicio, self.w, altura, style="F")


class Folha:
    """Escreve blocos de texto puro, um abaixo do outro, e abre página nova quando falta espaço."""

    def __init__(self, capa: CapaDaPagina) -> None:
        self._pagina = PaginaDaMarca(capa)

    def titulo(self, texto: str) -> None:
        self._escrever(texto, TITULO)

    def secao(self, texto: str) -> None:
        self._pagina.ln(ESPACO_MM)
        self._escrever(texto, SECAO)

    def secao_com_conteudo(self, texto: str) -> None:
        self._pagina.garantir_espaco(ESPACO_DA_SECAO_MM)
        self.secao(texto)

    def subtitulo(self, texto: str) -> None:
        self._pagina.garantir_espaco(ESPACO_DO_SUBTITULO_MM)
        self._escrever(texto, SUBTITULO)

    def paragrafo(self, texto: str, letra: Letra = CORPO) -> None:
        self._escrever(texto, letra)

    def rotulado(self, rotulo: str, texto: str) -> None:
        for letra, trecho in ((SUBTITULO, f"{rotulo} "), (CORPO, _limpo(texto))):
            self._pagina.usar(letra)
            self._pagina.write(self._pagina.altura_da_linha(), trecho)
        self._pagina.ln(self._pagina.altura_da_linha() + ESPACO_MM / 2)

    def topico(self, texto: str) -> None:
        self._pagina.usar(MARCADOR)
        self._pagina.cell(RECUO_MM, self._pagina.altura_da_linha(), "•")
        self._escrever(texto, CORPO)

    def destaque(self, texto: str) -> None:
        self._pagina.set_fill_color(FUNDO_DO_DESTAQUE)
        self._pagina.set_draw_color(AZUL)
        self._pagina.set_line_width(LARGURA_DA_BARRA_MM)
        self._escrever(texto, CORPO, fill=True, border="L", padding=FOLGA_DA_CAIXA_MM)

    def para_bytes(self) -> bytes:
        return bytes(self._pagina.output() or b"")

    def _escrever(self, texto: str, letra: Letra, **moldura: Any) -> None:
        self._pagina.usar(letra)
        self._pagina.multi_cell(0, self._pagina.altura_da_linha(), _limpo(texto), align=Align.L, markdown=False,
                                new_x=XPos.LMARGIN, new_y=YPos.NEXT, **moldura)
        self._pagina.ln(ESPACO_MM / 2)
