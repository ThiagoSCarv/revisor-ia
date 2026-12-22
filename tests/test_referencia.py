"""Texto de referência do que sai no Jira: nenhuma refatoração muda um byte do comentário nem do anexo."""
import json
from pathlib import Path

import pytest

from conftest import FakeJira, achado, config_teste, saida
from revisor_ia.modelos import Metricas
from revisor_ia.publicador import Contexto, montar_comentario, publicar_revisao

REFERENCIAS = Path(__file__).resolve().parent / "referencias"
METRICAS = Metricas(custo_usd=1.234, tokens_entrada=10, tokens_saida=20, cache_leitura=30, passos=8)
ROTEIRO = [{"tela": "Estoque > Produto", "passos": ["abrir", "salvar"], "esperado": "salva sem erro"},
           {"tela": "Vendas", "passos": ["emitir a nota"], "esperado": "nota autorizada"}]
ACHADOS = [achado("baixo", arquivo="", linha=0, problema="nome ruim", cenario=" ", sugestao=""),
           achado("grave", arquivo="src/J.java", linha=36, problema="sem recorte", cenario="empresa A vê B"),
           achado("medio", problema="borda", sugestao=" ")]

CASOS = {
    "sem_achado": (
        dict(modo="incremental", base_incremento="0123456789abcdef", commit="abcdef1234567890",
             ignoradas=["bugfix/PROJ-1", "hotfix/PROJ-1"], arquivos_fora=3, verificacao="ok", descartados=2,
             rebaixados=1),
        saida(roteiro=ROTEIRO)),
    "com_grave": (
        dict(commit="abcdef1234567890", verificacao="falhou"),
        saida(ACHADOS, atende=False, faltando=["exportar em Excel"], fora_do_escopo=["mudou a ordenação"])),
    "sombra": (dict(sombra=True, sem_mudanca=True, verificacao="ok"), saida(ACHADOS[1:], regressao=[])),
}


def contexto(**campos):
    return Contexto(**{"chave": "PROJ-1", "sombra": False, "branch": "feature/PROJ-1", "metricas": METRICAS, **campos})


def publicado(campos, resposta):
    jira = FakeJira()
    publicar_revisao(jira, config_teste(), contexto(**campos), resposta)
    [(_, adf)] = jira.comentarios
    return adf, "".join(conteudo for _, _, conteudo in jira.anexos)


def comentario_cortado(limite):
    resposta = saida(ACHADOS[2:], roteiro=ROTEIRO, faltando=["falta"] * 4, fora_do_escopo=["escopo"] * 2,
                     regressao=["tela"] * 4)
    return montar_comentario(contexto(), resposta, False, limite=limite)


def em_linhas(adf):
    assert (adf["type"], adf["version"], list(adf)) == ("doc", 1, ["type", "version", "content"])
    return "".join(json.dumps(bloco, ensure_ascii=False) + "\n" for bloco in adf["content"])


def referencia(arquivo):
    return (REFERENCIAS / arquivo).read_text(encoding="utf-8")


@pytest.mark.parametrize("nome", list(CASOS))
def test_comentario_publicado_igual_a_referencia(nome):
    adf, _ = publicado(*CASOS[nome])
    assert em_linhas(adf) == referencia(f"{nome}.jsonl")


@pytest.mark.parametrize("nome", ["com_grave", "sombra"])
def test_anexo_publicado_igual_a_referencia(nome):
    _, anexo = publicado(*CASOS[nome])
    assert anexo == referencia(f"{nome}.md")


@pytest.mark.parametrize("nome, limite", [("corte_das_listas", 2200), ("corte_minimo", 1000)])
def test_comentario_cortado_igual_a_referencia(nome, limite):
    assert em_linhas(comentario_cortado(limite)) == referencia(f"{nome}.jsonl")


@pytest.mark.parametrize("limite, passos, regressao, faltando, fora", [
    (3051, 2, 4, 4, 2), (3050, 1, 4, 4, 2), (2800, 0, 4, 4, 2), (2600, 0, 2, 4, 2), (2500, 0, 1, 4, 2),
    (2200, 0, 0, 3, 2), (1600, 0, 0, 0, 1)])
def test_corte_tira_o_roteiro_depois_regressao_falta_e_fora_do_escopo(limite, passos, regressao, faltando, fora):
    texto = em_linhas(comentario_cortado(limite))
    assert [texto.count(trecho) for trecho in (" Esperado: ", '"tela"', '"falta"', '"escopo"')] == \
        [passos, regressao, faltando, fora]
