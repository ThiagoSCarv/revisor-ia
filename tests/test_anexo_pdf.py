import io
from dataclasses import replace
from datetime import date

import pytest
from pypdf import PdfReader

from revisor_ia.anexo_pdf import AnexoPdf
from revisor_ia.capa import Capa
from revisor_ia.texto_do_cliente import TextoDoCliente

TEXTO = TextoDoCliente(titulo="Emissão de nota com desconto",
                       mudancas=("O desconto aparece na nota — já calculado.", "O total é conferido ao salvar."),
                       onde_fica="Vendas › Notas › Emitir",
                       uso=("Informe o “desconto” antes de emitir.",))
LONGO = replace(TEXTO, mudancas=tuple(f"Mudança número {numero}." for numero in range(200)))


class CanalFalso:
    def __init__(self):
        self.anexos = []

    def anexar(self, nome, conteudo):
        self.anexos.append((nome, conteudo))


def capa(sombra=False):
    return Capa("PROJ-1", sombra, date(2026, 12, 23))


def leitor(texto=TEXTO, sombra=False):
    return PdfReader(io.BytesIO(AnexoPdf(capa(sombra), texto).conteudo()))


def lido(texto=TEXTO, sombra=False):
    """Texto do PDF numa linha só, porque a quebra depende da largura da página."""
    paginas = (pagina.extract_text() for pagina in leitor(texto, sombra).pages)
    return " ".join(" ".join(paginas).split())


@pytest.mark.parametrize("trecho", ["PROJ-1", TEXTO.titulo, *TEXTO.mudancas, TEXTO.onde_fica, *TEXTO.uso])
def test_pdf_traz_cada_parte_do_texto_com_acentos_e_travessao(trecho):
    assert trecho in lido()


def test_secoes_seguem_a_ordem_de_leitura_do_cliente():
    conteudo = lido()
    marcos = ["O que mudou", "Onde fica no sistema", "O que você passa a fazer de diferente"]
    assert sorted(marcos, key=conteudo.index) == marcos


def test_texto_curto_cabe_em_uma_pagina():
    assert len(leitor().pages) == 1


def test_texto_longo_continua_na_pagina_seguinte_sem_perder_o_fim():
    assert len(leitor(LONGO).pages) > 1 and "Mudança número 199." in lido(LONGO)


def test_toda_pagina_traz_o_logo_a_chave_a_data_e_o_proprio_numero():
    for numero, pagina in enumerate(leitor(LONGO).pages, start=1):
        conteudo = pagina.extract_text()
        assert len(pagina.images) == 1
        assert all(trecho in conteudo for trecho in ("PROJ-1", "23/12/2026", f"Página {numero}"))


def test_linhas_do_topico_se_alinham_entre_si_e_a_direita_do_marcador():
    posicoes = []

    def anotar(texto, _matriz, matriz_do_texto, _fonte, _tamanho):
        posicoes.append((texto, round(matriz_do_texto[4])))

    comprido = replace(TEXTO, mudancas=("palavra " * 30,), uso=())
    leitor(comprido).pages[0].extract_text(visitor_text=anotar)
    marcador, = [posicao for texto, posicao in posicoes if "•" in texto]
    linhas = [posicao for texto, posicao in posicoes if "palavra" in texto]
    assert len(linhas) > 1 and len(set(linhas)) == 1 and marcador < linhas[0]


def test_marcacao_e_endereco_saem_como_texto_puro_e_sem_link():
    hostil = replace(TEXTO, onde_fica="**negrito** [clique](https://exemplo.invalid) <b>oi</b>")
    assert "**negrito** [clique](https://exemplo.invalid) <b>oi</b>" in lido(hostil)
    assert all("/Annots" not in pagina for pagina in leitor(hostil).pages)


def test_caractere_de_controle_sai_do_texto():
    assert "Vendas e notas" in lido(replace(TEXTO, onde_fica="Vendas\x00 e\x07 notas"))


def test_sem_mudanca_no_uso_a_secao_nao_aparece():
    assert "passa a fazer de diferente" not in lido(replace(TEXTO, uso=()))


def test_sombra_marca_o_nome_do_arquivo_e_o_conteudo():
    canal = CanalFalso()
    AnexoPdf(capa(sombra=True), TEXTO).anexar_em(canal)
    assert [nome for nome, _ in canal.anexos] == ["teste-alteracoes-PROJ-1.pdf"]
    assert "[revisão IA – teste]" in lido(sombra=True)


def test_fora_da_sombra_anexa_o_pdf_sem_marca_da_ferramenta():
    canal = CanalFalso()
    AnexoPdf(capa(), TEXTO).anexar_em(canal)
    (nome, conteudo), = canal.anexos
    assert nome == "alteracoes-PROJ-1.pdf" and conteudo.startswith(b"%PDF-")
    assert "revisão IA" not in lido()
