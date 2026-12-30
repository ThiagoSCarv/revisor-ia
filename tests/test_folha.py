import io
from datetime import date

import pytest
from PIL import Image
from pypdf import PdfReader

from revisor_ia.capa import Capa
from revisor_ia.folha import ALTURA_DA_FAIXA_MM, LOGO, Folha

PONTOS_POR_MM = 72 / 25.4


def pagina():
    return PdfReader(io.BytesIO(Folha(Capa("PROJ-1", False, date(2026, 12, 30))).para_bytes())).pages[0]


def moldura_da_imagem(pagina):
    """Largura, altura e distância do topo, em mm, da única imagem da página."""
    matrizes = []

    def anotar(operador, _operandos, matriz, _matriz_do_texto):
        if operador == b"Do":
            matrizes.append(matriz)

    pagina.extract_text(visitor_operand_before=anotar)
    [(largura, _, _, altura, _, base)] = matrizes
    topo = float(pagina.mediabox.height) - base - altura
    return tuple(medida / PONTOS_POR_MM for medida in (largura, altura, topo))


def test_logo_e_o_da_unika_e_vai_inteiro_para_o_pdf():
    assert LOGO.name == "logo-unika.png" and LOGO.is_file()
    [imagem] = pagina().images
    with Image.open(LOGO) as original:
        assert imagem.image.size == original.size


def test_logo_mantem_a_proporcao_e_tem_respiro_na_faixa():
    largura, altura, topo = moldura_da_imagem(pagina())
    with Image.open(LOGO) as original:
        assert largura / altura == pytest.approx(original.width / original.height, rel=0.01)
    assert topo >= 4 and topo + altura <= ALTURA_DA_FAIXA_MM - 4
