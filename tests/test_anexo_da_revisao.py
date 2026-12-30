import io
from dataclasses import replace

import pytest
from pypdf import PdfReader

from conftest import achado, saida
from revisor_ia.anexo_da_revisao import AnexoDaRevisao
from revisor_ia.contexto import Contexto
from revisor_ia.dominio import SaidaRevisao
from revisor_ia.modelos import Metricas

CONTEXTO = Contexto("PROJ-1", False, branch="feature/PROJ-1", ignoradas=["bugfix/PROJ-1"], commit="abcdef1234567890",
                    arquivos_fora=3, metricas=Metricas(custo_usd=1.234, tokens_entrada=10, tokens_saida=20,
                                                       cache_leitura=30, passos=8))
ROTEIRO = [{"tela": "Estoque › Produto", "passos": ["abrir um produto", "salvar"], "esperado": "salva sem erro"},
           {"tela": "Vendas › Nota", "passos": ["emitir"], "esperado": "a nota sai"}]
SEM_GRAVE = saida([achado("baixo", arquivo="src/B.java", problema="nome ruim"),
                   achado("medio", arquivo="src/M.java", linha=7, problema="borda X", cenario="lista vazia",
                          sugestao="conferir antes")],
                  roteiro=ROTEIRO, faltando=["exportar em Excel"], fora_do_escopo=["mudou a ordenação"])
COM_GRAVE = saida([achado("medio", problema="borda Y"), achado("grave", problema="perde dado")], roteiro=ROTEIRO)
VAZIA = saida(roteiro=[], regressao=[])
HOSTIL = "**x** [a](http://x.invalid) <b>oi</b> __y__"


def leitor(resposta, contexto=CONTEXTO):
    return PdfReader(io.BytesIO(AnexoDaRevisao(contexto, SaidaRevisao.de_dict(resposta)).conteudo()))


def lido(resposta, contexto=CONTEXTO):
    """Texto do PDF numa linha só, porque a quebra depende da largura da página."""
    paginas = (pagina.extract_text() for pagina in leitor(resposta, contexto).pages)
    return " ".join(" ".join(paginas).split())


def test_secoes_saem_na_ordem_da_spec():
    marcos = ["Revisão IA · revisão completa", "Resultado: sem achado grave", "Atende ao chamado: sim",
              "Branch revisada: feature/PROJ-1 (ignoradas: bugfix/PROJ-1)", "O diff passou do limite",
              "Resumo", "Resumo da revisão.", "Falta do chamado", "exportar em Excel", "Fora do escopo",
              "mudou a ordenação", "Achados médios", "borda X", "Achados baixos", "nome ruim", "Roteiro de testes",
              "1. Estoque › Produto", "2. Vendas › Nota", "Testar também (risco de regressão)",
              "Listagem de produtos", "Tokens: 10 de entrada"]
    conteudo = lido(SEM_GRAVE)
    assert [marco for marco in marcos if marco not in conteudo] == []
    assert sorted(marcos, key=conteudo.index) == marcos


def test_achado_traz_local_problema_cenario_e_sugestao():
    assert "src/M.java:7 borda X Cenário: lista vazia Sugestão: conferir antes" in lido(SEM_GRAVE)


def test_achado_sem_arquivo_cenario_nem_sugestao_nao_deixa_rotulo_vazio():
    conteudo = lido(saida([achado("medio", arquivo="", cenario=" ", sugestao="")]))
    assert "sem arquivo problema" in conteudo
    assert "Cenário:" not in conteudo and "Sugestão:" not in conteudo


def test_passo_do_roteiro_traz_os_passos_e_o_esperado():
    conteudo = lido(SEM_GRAVE)
    assert "1. Estoque › Produto • abrir um produto • salvar Resultado esperado: salva sem erro" in conteudo


def test_com_grave_o_roteiro_e_a_regressao_continuam_no_pdf():
    marcos = ["Resultado: 1 achado(s) grave(s)", "Achados graves", "perde dado", "Achados médios", "borda Y",
              "Roteiro de testes", "1. Estoque › Produto", "2. Vendas › Nota", "Testar também (risco de regressão)",
              "Listagem de produtos", "Tokens: 10 de entrada"]
    conteudo = lido(COM_GRAVE)
    assert [marco for marco in marcos if marco not in conteudo] == []
    assert sorted(marcos, key=conteudo.index) == marcos


def test_secoes_vazias_somem():
    conteudo = lido(VAZIA)
    for titulo in ("Falta do chamado", "Fora do escopo", "Achados", "Roteiro de testes", "Testar também"):
        assert titulo not in conteudo
    assert "Resumo da revisão." in conteudo and "US$ 1.23" in conteudo


def test_resumo_em_branco_nao_deixa_a_secao():
    assert "Resumo" not in lido(saida(resumo="  "))


def test_revisao_que_nao_atende_diz_no_destaque():
    assert "Atende ao chamado: não" in lido(saida(atende=False))


def test_muitos_achados_seguem_por_varias_paginas_sem_perder_o_fim():
    muitos = saida([achado("medio", arquivo=f"src/M{numero}.java", problema="p" * 300) for numero in range(120)])
    paginas = leitor(muitos).pages
    assert len(paginas) > 5
    conteudo = lido(muitos)
    assert all(f"src/M{numero}.java:10" in conteudo for numero in range(120))
    assert "Testar também" in conteudo and "Tokens: 10 de entrada" in conteudo


def test_nenhum_titulo_de_achado_fica_sozinho_no_fim_da_pagina():
    muitos = saida([achado("medio", arquivo=f"src/M{numero}.java", problema="p" * 90 * (numero % 4 + 1))
                    for numero in range(60)])
    for pagina in leitor(muitos).pages:
        linhas = pagina.extract_text().splitlines()
        corpo = [linha for linha in linhas if linha.strip() and "Página" not in linha and "commit" not in linha]
        assert not corpo[-1].startswith("src/M")


@pytest.mark.parametrize("commit, rodape", [("abcdef1234567890", "commit abcdef1234"), ("", "Revisão IA")])
def test_toda_pagina_traz_a_chave_o_rodape_e_o_numero(commit, rodape):
    longo = saida([achado("medio", problema="p " * 400) for _ in range(8)])
    paginas = leitor(longo, replace(CONTEXTO, commit=commit)).pages
    assert len(paginas) > 1
    for numero, pagina in enumerate(paginas, start=1):
        conteudo = pagina.extract_text()
        assert len(pagina.images) == 1
        assert all(trecho in conteudo for trecho in ("PROJ-1", rodape, f"Página {numero}"))


def em_todo_campo(texto):
    return saida([achado("medio", arquivo=texto, problema=texto, cenario=texto, sugestao=texto)], resumo=texto,
                 faltando=[texto], fora_do_escopo=[texto], regressao=[texto],
                 roteiro=[{"tela": texto, "passos": [texto], "esperado": texto}])


def test_marcacao_e_endereco_saem_como_texto_puro_e_sem_link():
    resposta = em_todo_campo(HOSTIL)
    assert lido(resposta).count(HOSTIL) == 11
    assert all("/Annots" not in pagina for pagina in leitor(resposta).pages)


def test_caractere_invisivel_sai_e_tabulacao_vira_espaco():
    contexto = replace(CONTEXTO, branch="feature/PROJ-1\u202eoculto")
    conteudo = lido(em_todo_campo("ven\x00da\u200b e\x07\tnota"), contexto)
    assert conteudo.count("venda e nota") == 11
    assert "feature/PROJ-1oculto" in conteudo


def test_emoji_nao_derruba_o_desenho():
    assert "antes" in lido(em_todo_campo("antes \U0001f600 depois"))


def test_palavra_enorme_sem_espaco_sai_inteira():
    contexto = replace(CONTEXTO, branch="b" * 500)
    conteudo = "".join(lido(em_todo_campo("w" * 500), contexto).split())
    assert conteudo.count("w") == 11 * 500 and conteudo.count("b" * 80) >= 1


def test_sombra_aparece_no_topo():
    assert "[revisão IA – teste] PROJ-1" in lido(VAZIA, replace(CONTEXTO, sombra=True))


def test_nada_do_agente_e_cortado_por_tamanho():
    conteudo = lido(saida(resumo="r " * 25_000 + "fim-do-resumo"))
    assert "fim-do-resumo" in conteudo
