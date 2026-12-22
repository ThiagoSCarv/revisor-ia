# Fatia 4 da refatoração POO: publicação — plano de implementação

> **Para agentes:** sub-skill obrigatória: superpowers:subagent-driven-development (recomendada) ou
> superpowers:executing-plans, tarefa por tarefa. Os passos usam caixas (`- [ ]`) para acompanhamento.

**Objetivo:** trocar as funções soltas de `publicador.py` por `ConferenciaDeCredenciais`, `ComentarioAdf`,
`AnexoMarkdown`, `CanalJira` e `PublicacaoRevisao`, e deixar `publicador.py` e `jira.py` sem violação da régua e sem
erro do `mypy`, sem mudar um byte do que sai no Jira.

**Arquitetura:** cada responsabilidade ganha um módulo:

- `adf.py`: monta e lê o formato de texto do Jira;
- `conexao.py`: o HTTP do Jira (`AcessoJira`, `ArquivoMultipart`, `ConexaoJira`); `jira.py` fica só com o `ClienteJira`;
- `credenciais.py`: `ConferenciaDeCredenciais`;
- `contexto.py`: o registro `Contexto`;
- `anexo.py`: `AnexoMarkdown`;
- `corpo.py` e `comentario.py`: as seções do comentário e o corte até caber no limite;
- `canal.py`: `CanalJira`, que comenta, anexa e devolve num chamado.

`publicador.py` fica só com a `PublicacaoRevisao`. As tarefas 2 a 8 criam as peças ao lado do código antigo, e a
tarefa 9 liga tudo e apaga o antigo.

**Tecnologias:** Python 3.12, `dataclasses`, `urllib`, `pytest`, `ruff`, `mypy`, verificador `tests/calistenia.py`.

Spec: `docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md`, tabela "Fatias", "Política de erros" e
"Estratégia de testes".

---

## Ponto de partida

Medido em `701ceff`: 463 testes, `ruff` limpo, 6 erros do `mypy`, todos em `jira.py`. A régua acusa 17 violações em
`publicador.py` e 10 em `jira.py`. As de `ciclo.py` (8), `calibrar.py` (6) e `__main__.py` (4) não mudam nesta fatia.

O código deste plano foi montado e testado numa cópia do repositório, e as contagens da tabela abaixo foram medidas
nela. Um script comparou o código antigo com o novo em 4.000 publicações aleatórias (resultado, comentário, anexo,
eventos e erros), 20.000 árvores ADF e 12 pedidos HTTP. Não houve diferença.

## Decisões que ajustam a spec

Cada decisão entra no commit da tarefa em que aparece.

1. **`erro_do_jira(status, corpo)` escolhe a classe.** `JiraIndisponivel` é `ErroJira` e `InterrompeCiclo`. O
   `ErroJira.indisponivel` continua até a fatia 6, porque o `Ciclo` o usa e o `test_ciclo.py` levanta `ErroJira(503)`
   direto. O `FakeJira` passa a usar `erro_do_jira`, como o cliente de verdade.
2. **A calibragem continua imprimindo `falhou (ErroJira)`.** Ela imprime o nome da classe, e a subclasse nova mudaria o
   texto. `_nome_da_falha` mantém o de hoje.
3. **`FalhaComentario` e `TransicaoInexistente` também vão para `erros.py`**, fora das duas famílias: são falha local.
4. **`jira.py` entra na fatia.** O texto da tabela só cita `publicador.py`, mas nenhuma outra fatia cuida dele. O HTTP
   sai para `ConexaoJira`, porque o `ClienteJira` tem 4 atributos e mais de 50 linhas.
5. **`ComentarioAdf` corta, `CorpoDoComentario` monta.** O registro `Recorte` diz que parte da saída vai no comentário e
   substitui os 7 parâmetros de `_blocos`.
6. **`Contexto` fica `frozen` e ganha o campo `devolve`.** O `Ciclo` passa a usar `replace` em vez de atribuir campos.
   `para_titulo()` e `para_nome_do_anexo()` são conversões, então o registro continua isento da regra 8.
7. **`CanalJira` recebe `ChaveChamado`.** Uma chave inválida passaria a levantar `ChaveInvalida`, mas ela não chega aqui:
   as chaves vêm de `project = <REVISOR_PROJETO>`, que é obrigatório e validado, e a busca só devolve
   `<projeto>-<número>`.
8. **`comentario_aviso` continua função**, em `comentario.py`. O objeto `Avisos` é da fatia 6.
9. **Os testes antigos do publicador não mudam de caso.** `publicar_revisao` e `montar_comentario` viram dois ajudantes
   do `conftest.py` que chamam os objetos novos.

## Mapa dos arquivos

| Arquivo | O que muda |
|---|---|
| `revisor_ia/erros.py` | ganha `ErroJira`, `JiraIndisponivel`, `erro_do_jira`, `ComentarioPublico`, `FalhaComentario`, `TransicaoInexistente` |
| `revisor_ia/adf.py`, `conexao.py`, `credenciais.py`, `contexto.py`, `anexo.py`, `corpo.py`, `comentario.py`, `canal.py` | novos |
| `revisor_ia/jira.py`, `revisor_ia/publicador.py` | reescritos |
| `revisor_ia/dominio.py` | `ChaveChamado` ganha `projeto()` |
| `revisor_ia/ciclo.py`, `revisor_ia/calibrar.py` | imports e chamadas |
| `ruff.toml` | perde a exceção `B023` do `publicador.py` |
| `CLAUDE.md` | a fronteira de confiança cita `ConferenciaDeCredenciais` |
| `tests/test_referencia.py`, `tests/referencias/` | novos: o texto publicado, byte a byte |
| `tests/test_adf.py`, `test_conexao.py`, `test_credenciais.py`, `test_contexto.py`, `test_anexo.py`, `test_comentario.py`, `test_canal.py` | novos |

## Contagem de testes esperada

| Depois da tarefa | Testes | De onde vem |
|---|---|---|
| início | 463 | |
| 1 | 487 | 14 de referência, 10 em `test_jira.py` |
| 2 | 496 | 9 em `test_erros.py` |
| 3 | 500 | 6 em `test_adf.py`, 3 deles movidos; `adf.py` na régua |
| 4 | 510 | 8 em `test_conexao.py`; `conexao.py` e `jira.py` na régua |
| 5 | 527 | 16 em `test_credenciais.py`; régua |
| 6 | 538 | 6 em `test_contexto.py`, 3 em `test_anexo.py`; 2 na régua |
| 7 | 549 | 9 em `test_comentario.py`; 2 na régua |
| 8 | 565 | 14 em `test_canal.py`, 1 em `test_dominio.py`; régua |
| 9 | 566 | `publicador.py` na régua |

"Rodar as checagens" quer dizer, da raiz do repositório:

```bash
.venv/bin/ruff check .
.venv/bin/mypy
.venv/bin/python -m pytest -q
```

"Entra na régua" quer dizer acrescentar a linha ao fim de `MODULOS_MIGRADOS`, em `tests/test_calistenia.py`.

---

### Tarefa 1: caracterizar o que sai no Jira

Os testes fixam o comportamento atual e passam logo de cara. Se algum falhar, o teste está errado, não o código.

**Arquivos:**
- Criar: `tests/test_referencia.py`, 7 arquivos em `tests/referencias/`
- Modificar: `tests/test_jira.py`

- [ ] **Passo 1: criar `tests/test_referencia.py`**

```python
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
```

- [ ] **Passo 2: criar os arquivos de referência**

Todos terminam com uma quebra de linha.

`tests/referencias/sem_achado.jsonl`:

```json
{"type": "heading", "attrs": {"level": 3}, "content": [{"type": "text", "text": "Revisão IA · revisão incremental desde 0123456789"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Resultado: sem achado grave", "marks": [{"type": "strong"}]}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Branch revisada: feature/PROJ-1 (ignoradas: bugfix/PROJ-1, hotfix/PROJ-1)"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Tokens: 10 de entrada, 20 de saída, 30 lidos do cache · custo equivalente US$ 1.23 · 8 passos"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "O diff passou do limite e foi cortado: 3 arquivo(s) ficaram fora do diff enviado e foram lidos sob demanda."}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Verificação: 2 achado(s) descartado(s) e 1 grave(s) rebaixado(s) para médio."}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Atende ao chamado:", "marks": [{"type": "strong"}]}, {"type": "text", "text": " sim"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Resumo da revisão."}]}
{"type": "heading", "attrs": {"level": 4}, "content": [{"type": "text", "text": "Roteiro de QA"}]}
{"type": "orderedList", "content": [{"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Estoque > Produto", "marks": [{"type": "strong"}]}, {"type": "text", "text": " — abrir; salvar. Esperado: salva sem erro"}]}]}, {"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Vendas", "marks": [{"type": "strong"}]}, {"type": "text", "text": " — emitir a nota. Esperado: nota autorizada"}]}]}]}
{"type": "heading", "attrs": {"level": 4}, "content": [{"type": "text", "text": "Regressão"}]}
{"type": "bulletList", "content": [{"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Listagem de produtos"}]}]}]}
```

`tests/referencias/com_grave.jsonl`:

```json
{"type": "heading", "attrs": {"level": 3}, "content": [{"type": "text", "text": "Revisão IA · revisão completa"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Resultado: 1 achado(s) grave(s)", "marks": [{"type": "strong"}]}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Branch revisada: feature/PROJ-1"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Tokens: 10 de entrada, 20 de saída, 30 lidos do cache · custo equivalente US$ 1.23 · 8 passos"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "A verificação dos achados não rodou: os graves foram rebaixados para médio e o chamado não foi devolvido."}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Atende ao chamado:", "marks": [{"type": "strong"}]}, {"type": "text", "text": " não"}]}
{"type": "heading", "attrs": {"level": 4}, "content": [{"type": "text", "text": "Falta do chamado"}]}
{"type": "bulletList", "content": [{"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "exportar em Excel"}]}]}]}
{"type": "heading", "attrs": {"level": 4}, "content": [{"type": "text", "text": "Fora do escopo"}]}
{"type": "bulletList", "content": [{"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "mudou a ordenação"}]}]}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Resumo da revisão."}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Achados técnicos (1 grave(s), 1 médio(s), 1 baixo(s)) no anexo "}, {"type": "text", "text": "revisao-ia-PROJ-1-abcdef1234.md", "marks": [{"type": "strong"}]}, {"type": "text", "text": "."}]}
{"type": "paragraph", "content": [{"type": "text", "text": "O chamado será devolvido para Em Desenvolvimento.", "marks": [{"type": "strong"}]}]}
```

`tests/referencias/com_grave.md`:

```markdown
# Revisão IA · revisão completa — PROJ-1

Branch revisada: feature/PROJ-1 · commit abcdef1234

## Achados graves

- **src/J.java:36** — sem recorte
  - Cenário: empresa A vê B
  - Sugestão: sugestão

## Achados médios

- **src/A.java:10** — borda
  - Cenário: cenário

## Achados baixos

- **sem arquivo** — nome ruim
```

`tests/referencias/sombra.jsonl`:

```json
{"type": "heading", "attrs": {"level": 3}, "content": [{"type": "text", "text": "[revisão IA – teste] · revisão completa"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Resultado: 1 achado(s) grave(s)", "marks": [{"type": "strong"}]}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Branch revisada: feature/PROJ-1"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Tokens: 10 de entrada, 20 de saída, 30 lidos do cache · custo equivalente US$ 1.23 · 8 passos"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Nada mudou desde a revisão anterior: o resultado dela se repete."}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Atende ao chamado:", "marks": [{"type": "strong"}]}, {"type": "text", "text": " sim"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Resumo da revisão."}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Achados técnicos (1 grave(s), 1 médio(s), 0 baixo(s)) no anexo "}, {"type": "text", "text": "revisao-ia-PROJ-1.md", "marks": [{"type": "strong"}]}, {"type": "text", "text": "."}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Modo sombra: o chamado não foi devolvido.", "marks": [{"type": "strong"}]}]}
```

`tests/referencias/sombra.md`:

```markdown
# [revisão IA – teste] · revisão completa — PROJ-1

Branch revisada: feature/PROJ-1

## Achados graves

- **src/J.java:36** — sem recorte
  - Cenário: empresa A vê B
  - Sugestão: sugestão

## Achados médios

- **src/A.java:10** — borda
  - Cenário: cenário
```

`tests/referencias/corte_das_listas.jsonl`:

```json
{"type": "heading", "attrs": {"level": 3}, "content": [{"type": "text", "text": "Revisão IA · revisão completa"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Resultado: sem achado grave", "marks": [{"type": "strong"}]}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Branch revisada: feature/PROJ-1"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Tokens: 10 de entrada, 20 de saída, 30 lidos do cache · custo equivalente US$ 1.23 · 8 passos"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Atenção: comentário cortado pelo limite do Jira: itens de regressão, falta do chamado e fora do escopo foram omitidos."}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Atende ao chamado:", "marks": [{"type": "strong"}]}, {"type": "text", "text": " sim"}]}
{"type": "heading", "attrs": {"level": 4}, "content": [{"type": "text", "text": "Falta do chamado"}]}
{"type": "bulletList", "content": [{"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "falta"}]}]}, {"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "falta"}]}]}, {"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "falta"}]}]}]}
{"type": "heading", "attrs": {"level": 4}, "content": [{"type": "text", "text": "Fora do escopo"}]}
{"type": "bulletList", "content": [{"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "escopo"}]}]}, {"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "escopo"}]}]}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Resumo da revisão."}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Achados técnicos (0 grave(s), 1 médio(s), 0 baixo(s)) no anexo "}, {"type": "text", "text": "revisao-ia-PROJ-1.md", "marks": [{"type": "strong"}]}, {"type": "text", "text": "."}]}
{"type": "paragraph", "content": [{"type": "text", "text": "2 passo(s) do roteiro omitido(s) pelo limite do comentário."}]}
```

`tests/referencias/corte_minimo.jsonl`:

```json
{"type": "heading", "attrs": {"level": 3}, "content": [{"type": "text", "text": "Revisão IA · revisão completa"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Resultado: sem achado grave", "marks": [{"type": "strong"}]}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Branch revisada: feature/PROJ-1"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Tokens: 10 de entrada, 20 de saída, 30 lidos do cache · custo equivalente US$ 1.23 · 8 passos"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Atenção: comentário cortado pelo limite do Jira: só o resultado foi mantido."}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Atende ao chamado:", "marks": [{"type": "strong"}]}, {"type": "text", "text": " sim"}]}
{"type": "paragraph", "content": [{"type": "text", "text": "Achados técnicos (0 grave(s), 1 médio(s), 0 baixo(s)) no anexo "}, {"type": "text", "text": "revisao-ia-PROJ-1.md", "marks": [{"type": "strong"}]}, {"type": "text", "text": "."}]}
```

- [ ] **Passo 3: acrescentar no fim de `tests/test_jira.py`**

```python


def test_adf_para_texto_quebra_linha_em_bloco_e_ignora_no_desconhecido():
    adf = {"type": "doc", "content": [
        {"type": "heading", "content": [{"type": "text", "text": "Título"}]},
        {"type": "bulletList", "content": [{"type": "listItem", "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": "um"}, {"type": "hardBreak"},
                                              {"type": "text", "text": "dois"}]}]}]},
        {"type": "blockCard", "attrs": {"url": "https://exemplo/y"}},
        {"type": "emoji", "attrs": {"text": ":)"}}, {"type": "mention"}, {"type": "mediaSingle", "content": None}]}
    assert adf_para_texto(adf) == "Título\num\ndois\n\nhttps://exemplo/y:)"
    assert adf_para_texto("texto cru") == "texto cru"


def test_pedido_leva_metodo_prazo_cabecalhos_e_corpo_em_utf8():
    prazos = []

    def abrir(pedido, timeout):
        prazos.append((pedido, timeout))
        return Resposta({"id": "1"})

    ClienteJira("https://x/", "a@b", "tok", abrir).comentar("PROJ-1", {"text": "ação"})
    [(pedido, prazo)] = prazos
    assert (pedido.method, prazo) == ("POST", 60)
    assert pedido.get_header("Accept") == pedido.get_header("Content-type") == "application/json"
    assert "ação".encode("utf-8") in pedido.data


def test_leitura_vai_sem_corpo_e_com_a_chave_escapada():
    abrir = AbrirFalso({"transitions": [{"id": "31"}]}, None)
    cliente = ClienteJira("https://x", "a@b", "tok", abrir)
    assert cliente.transicoes("../a") == [{"id": "31"}]
    assert cliente.excluir_comentario("PROJ-1", "9/8") is None
    leitura, exclusao = abrir.pedidos
    assert (leitura.method, leitura.data) == ("GET", None)
    assert leitura.full_url == "https://x/rest/api/3/issue/..%2Fa/transitions"
    assert (exclusao.method, exclusao.full_url) == ("DELETE", "https://x/rest/api/3/issue/PROJ-1/comment/9%2F8")


def test_changelog_para_na_pagina_vazia_e_busca_pede_os_campos():
    abrir = AbrirFalso({"values": [], "isLast": False}, {"issues": []})
    cliente = ClienteJira("https://x", "a@b", "tok", abrir)
    assert cliente.changelog("PROJ-1") == [] and cliente.buscar("project = PROJ", ["summary"]) == []
    assert abrir.pedidos[0].full_url.endswith("/issue/PROJ-1/changelog?startAt=0&maxResults=100")
    assert corpo(abrir.pedidos[1]) == {"jql": "project = PROJ", "fields": ["summary"], "maxResults": 100}


def test_resposta_que_nao_e_json_leva_o_status_e_nao_conta_como_indisponivel():
    with pytest.raises(ErroJira, match="^Jira respondeu 200: resposta não é JSON$") as erro:
        ClienteJira("https://x", "a@b", "tok", lambda pedido, timeout: RespostaBruta("<html>")).transicoes("PROJ-1")
    assert not erro.value.indisponivel


@pytest.mark.parametrize("status, indisponivel", [(400, False), (403, False), (429, True), (500, True), (503, True)])
def test_status_do_jira_diz_se_ele_esta_indisponivel(status, indisponivel):
    def abrir(pedido, timeout):
        raise urllib.error.HTTPError(pedido.full_url, status, "erro", {}, io.BytesIO(b"motivo"))

    with pytest.raises(ErroJira, match=f"^Jira respondeu {status}: motivo$") as erro:
        ClienteJira("https://x", "a@b", "tok", abrir).transicoes("PROJ-1")
    assert erro.value.indisponivel is indisponivel
```

- [ ] **Passo 4: rodar as checagens**

Esperado: `ruff` limpo, 6 erros do `mypy`, `487 passed`.

- [ ] **Passo 5: commit, com este plano junto**

```bash
git add tests/test_referencia.py tests/referencias tests/test_jira.py docs/superpowers/plans/2026-12-22-refatoracao-poo-fatia-4-publicacao.md
git commit -m "refatoração: testes fixam byte a byte o comentário e o anexo publicados e os pedidos ao Jira" \
  -m "Inclui o plano da fatia 4." -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"
```

---

### Tarefa 2: os erros do Jira em `erros.py`

**Arquivos:**
- Modificar: `revisor_ia/erros.py`, `revisor_ia/jira.py`, `revisor_ia/publicador.py`, `revisor_ia/ciclo.py`,
  `revisor_ia/calibrar.py`
- Testes: `tests/test_erros.py`, `tests/conftest.py`, `tests/test_calibrar.py`, `tests/test_ciclo.py`,
  `tests/test_publicador.py`, `tests/test_jira.py`

- [ ] **Passo 1: escrever os testes em `tests/test_erros.py`**

Troque o import de `revisor_ia.erros` por:

```python
from revisor_ia.erros import (BranchAmbigua, BranchNaoEncontrada, ComentarioPublico, DesfechoSemRevisao, ErroDocker,
                              ErroJira, FalhaRevisao, InterrompeCiclo, JiraIndisponivel, LimiteUso, TetoPassos,
                              erro_do_jira)
```

Depois de `test_limite_e_docker_interrompem_o_ciclo`, acrescente:

```python
@pytest.mark.parametrize("status", [0, 429, 500, 503])
def test_jira_fora_do_ar_interrompe_o_ciclo_e_continua_sendo_erro_jira(status):
    erro = erro_do_jira(status, " fora ")
    assert isinstance(erro, JiraIndisponivel) and isinstance(erro, ErroJira) and isinstance(erro, InterrompeCiclo)
    assert (str(erro), erro.status) == (f"Jira respondeu {status}: fora", status)


@pytest.mark.parametrize("status", [200, 400, 404, 499])
def test_recusa_do_jira_nao_interrompe_o_ciclo(status):
    erro = erro_do_jira(status, "x")
    assert type(erro) is ErroJira and not isinstance(erro, InterrompeCiclo)


def test_comentario_publico_interrompe_o_ciclo_e_leva_o_resultado():
    erro = ComentarioPublico("público", "devolucao_falhou")
    assert isinstance(erro, InterrompeCiclo)
    assert (str(erro), erro.resultado, ComentarioPublico("x").resultado) == ("público", "devolucao_falhou", None)
```

- [ ] **Passo 2: ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_erros.py`.
Esperado: erro de coleta, `ImportError: cannot import name 'ComentarioPublico' from 'revisor_ia.erros'`.

- [ ] **Passo 3: criar as exceções em `revisor_ia/erros.py`**

Os imports ficam assim:

```python
from .constantes import STATUS_HTTP_ERRO_SERVIDOR, STATUS_HTTP_LIMITE
from .modelos import Metricas
from .util import truncar
```

Entre `ErroDocker` e `DesfechoSemRevisao`, acrescente:

```python
class ComentarioPublico(InterrompeCiclo):
    def __init__(self, mensagem: str, resultado: str | None = None):
        super().__init__(mensagem)
        self.resultado = resultado


class ErroJira(Exception):
    def __init__(self, status: int, corpo: str):
        super().__init__(f"Jira respondeu {status}: {truncar(corpo)}")
        self.status = status

    @property
    def indisponivel(self) -> bool:
        return self.status in (0, STATUS_HTTP_LIMITE) or self.status >= STATUS_HTTP_ERRO_SERVIDOR


class JiraIndisponivel(ErroJira, InterrompeCiclo):
    """O Jira não respondeu, limitou o uso ou falhou: tentar de novo no próximo ciclo pode funcionar."""


def erro_do_jira(status: int, corpo: str) -> ErroJira:
    erro = ErroJira(status, corpo)
    return JiraIndisponivel(status, corpo) if erro.indisponivel else erro


class FalhaComentario(Exception):
    """O Jira recusou o comentário ou o anexo."""


class TransicaoInexistente(Exception):
    pass
```

- [ ] **Passo 4: tirar as classes antigas**

Em `revisor_ia/jira.py`: apague a classe `ErroJira` e os imports de `truncar`, `STATUS_HTTP_ERRO_SERVIDOR` e
`STATUS_HTTP_LIMITE`; acrescente `from .erros import erro_do_jira` antes de `from .modelos import Chamado`; troque os 3
`raise ErroJira(` de `_requisitar` por `raise erro_do_jira(`.

Em `revisor_ia/publicador.py`: apague `FalhaComentario`, `ComentarioPublico` e `TransicaoInexistente`; troque
`from .jira import ErroJira` por

```python
from .erros import ComentarioPublico, ErroJira, FalhaComentario, JiraIndisponivel, TransicaoInexistente
```

e o corpo de `_recusa_vira_falha_comentario` por:

```python
    try:
        yield
    except JiraIndisponivel:
        raise
    except ErroJira as erro:
        raise FalhaComentario(str(erro)) from erro
```

- [ ] **Passo 5: chamadores usam `erros.py`**

Em `revisor_ia/ciclo.py`: apague `from .jira import ErroJira`; troque o import de `.erros` por

```python
from .erros import (BranchAmbigua, BranchNaoEncontrada, ComentarioPublico, ErroDocker, ErroJira, FalhaComentario,
                    FalhaRevisao, LimiteUso, TetoPassos)
```

e tire o prefixo `publicador.` das 4 menções a `ComentarioPublico` e da menção a `FalhaComentario`.

Em `revisor_ia/calibrar.py`: `from .jira import ClienteJira, ErroJira` vira `from .jira import ClienteJira`, e
`ErroJira` entra no import de `.erros`, depois de `ErroDocker`.

- [ ] **Passo 6: testes usam `erros.py`**

- `tests/conftest.py`: `from revisor_ia.jira import ErroJira, adf_para_texto` vira
  `from revisor_ia.erros import erro_do_jira` e `from revisor_ia.jira import adf_para_texto`; os 4 `raise ErroJira(` do
  `FakeJira` viram `raise erro_do_jira(`.
- `tests/test_jira.py`: `ErroJira` passa a vir de `revisor_ia.erros`.
- `tests/test_publicador.py`: `ComentarioPublico`, `ErroJira` e `FalhaComentario` passam a vir de `revisor_ia.erros`.
- `tests/test_ciclo.py`: os três também, no import que já traz `LimiteUso` e `TetoPassos`. Nada mais muda nele.
- `tests/test_calibrar.py`: apague `from revisor_ia.jira import ErroJira`; junte os dois imports de `revisor_ia.erros`
  em `from revisor_ia.erros import BranchAmbigua, BranchNaoEncontrada, ErroDocker, LimiteUso, erro_do_jira`; em
  `test_lote_continua_apos_erro_do_chamado_e_devolve_4`, `raise ErroJira(500, "x")` vira `raise erro_do_jira(500, "x")`.

- [ ] **Passo 7: ver o texto da calibragem falhar**

Rode `.venv/bin/python -m pytest -q tests/test_calibrar.py`.
Esperado: falha só `test_lote_continua_apos_erro_do_chamado_e_devolve_4`, porque o lote imprime
`falhou (JiraIndisponivel)`.

- [ ] **Passo 8: manter o texto de hoje em `revisor_ia/calibrar.py`**

Antes de `calibrar_lote`, acrescente:

```python
def _nome_da_falha(erro: ErroJira | ErroGit) -> str:
    return ErroJira.__name__ if isinstance(erro, ErroJira) else type(erro).__name__
```

e, em `calibrar_lote`, troque `falhou ({type(erro).__name__})` por `falhou ({_nome_da_falha(erro)})`.

- [ ] **Passo 9: rodar as checagens**

Esperado: `ruff` limpo, 6 erros do `mypy`, `496 passed`.

- [ ] **Passo 10: commit**

```bash
git add revisor_ia tests
git commit -m "refatoração: o Jira fora do ar vira JiraIndisponivel, e os erros de publicação passam a morar em erros.py" \
  -m "ErroJira.indisponivel fica até a fatia 6, porque o Ciclo ainda o usa. A calibragem continua imprimindo ErroJira." \
  -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"
```

---

### Tarefa 3: `adf.py`

**Arquivos:**
- Criar: `revisor_ia/adf.py`, `tests/test_adf.py`
- Modificar: `revisor_ia/jira.py`, `tests/test_jira.py`, `tests/conftest.py`, `tests/test_publicador.py`,
  `tests/test_calistenia.py`

- [ ] **Passo 1: criar `tests/test_adf.py`**

Os três testes `test_adf_para_texto_*` vêm de `tests/test_jira.py`, com o mesmo nome. Apague-os de lá, junto com o
import de `adf_para_texto`.

```python
from revisor_ia.adf import adf_para_texto, documento, lista, negrito, paragrafo, texto, titulo


def test_nos_do_comentario_seguem_o_formato_do_jira():
    assert texto("a") == {"type": "text", "text": "a"}
    assert negrito("a") == {"type": "text", "text": "a", "marks": [{"type": "strong"}]}
    assert titulo("a") == {"type": "heading", "attrs": {"level": 3}, "content": [texto("a")]}
    assert titulo("a", 4)["attrs"] == {"level": 4}
    assert documento([titulo("a")]) == {"type": "doc", "version": 1, "content": [titulo("a")]}


def test_paragrafo_deixa_de_fora_o_no_sem_texto():
    assert paragrafo(texto(""), negrito("a")) == {"type": "paragraph", "content": [negrito("a")]}


def test_lista_embrulha_cada_item_e_aceita_a_ordenada():
    item = paragrafo(texto("a"))
    assert lista([item]) == {"type": "bulletList", "content": [{"type": "listItem", "content": [item]}]}
    assert lista([item], "orderedList")["type"] == "orderedList"


def test_adf_para_texto_vazio():
    assert adf_para_texto(None) == ""


def test_adf_para_texto_trata_mencao_e_cartao():
    adf = {"type": "doc", "content": [{"type": "paragraph", "content": [
        {"type": "text", "text": "Ver "},
        {"type": "mention", "attrs": {"text": "@Fulano"}},
        {"type": "text", "text": " e "},
        {"type": "inlineCard", "attrs": {"url": "https://exemplo/x"}}]}]}
    lido = adf_para_texto(adf)
    assert "@Fulano" in lido
    assert "https://exemplo/x" in lido


def test_adf_para_texto_quebra_linha_em_bloco_e_ignora_no_desconhecido():
    adf = {"type": "doc", "content": [
        {"type": "heading", "content": [{"type": "text", "text": "Título"}]},
        {"type": "bulletList", "content": [{"type": "listItem", "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": "um"}, {"type": "hardBreak"},
                                              {"type": "text", "text": "dois"}]}]}]},
        {"type": "blockCard", "attrs": {"url": "https://exemplo/y"}},
        {"type": "emoji", "attrs": {"text": ":)"}}, {"type": "mention"}, {"type": "mediaSingle", "content": None}]}
    assert adf_para_texto(adf) == "Título\num\ndois\n\nhttps://exemplo/y:)"
    assert adf_para_texto("texto cru") == "texto cru"
```

- [ ] **Passo 2: ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_adf.py`.
Esperado: `ModuleNotFoundError: No module named 'revisor_ia.adf'`.

- [ ] **Passo 3: criar `revisor_ia/adf.py`**

A compreensão de lista em `_texto_do_no` é de propósito: um gerador gastaria dois quadros da pilha por nível, e a
descrição do chamado é dado hostil.

```python
"""ADF, o formato de texto do Jira: monta os nós do comentário e lê o texto da descrição."""

BLOCOS_ADF = {"paragraph", "heading", "listItem", "codeBlock", "blockquote", "rule"}
CAMPO_COM_TEXTO = {"text": "text", "mention": "text", "emoji": "text", "inlineCard": "url", "blockCard": "url"}


def texto(conteudo: str) -> dict:
    return {"type": "text", "text": conteudo}


def negrito(conteudo: str) -> dict:
    return {**texto(conteudo), "marks": [{"type": "strong"}]}


def paragrafo(*nos: dict) -> dict:
    return {"type": "paragraph", "content": [no for no in nos if no.get("text")]}


def titulo(conteudo: str, nivel: int = 3) -> dict:
    return {"type": "heading", "attrs": {"level": nivel}, "content": [texto(conteudo)]}


def lista(itens: list[dict], tipo: str = "bulletList") -> dict:
    return {"type": tipo, "content": [{"type": "listItem", "content": [item]} for item in itens]}


def documento(blocos: list[dict]) -> dict:
    return {"type": "doc", "version": 1, "content": blocos}


def adf_para_texto(no: dict | str | None) -> str:
    if not no:
        return ""
    if isinstance(no, str):
        return no
    return _texto_do_no(no).strip()


def _texto_do_no(no: dict) -> str:
    filhos = "".join([_texto_do_no(filho) for filho in no.get("content") or []])
    quebra = "\n" if no.get("type") in BLOCOS_ADF else ""
    return _texto_proprio(no) + filhos + quebra


def _texto_proprio(no: dict) -> str:
    tipo = no.get("type")
    if tipo == "hardBreak":
        return "\n"
    if tipo not in CAMPO_COM_TEXTO:
        return ""
    origem = no if tipo == "text" else no.get("attrs") or {}
    proprio: str = origem.get(CAMPO_COM_TEXTO[tipo], "")
    return proprio
```

- [ ] **Passo 4: trocar os imports**

Em `revisor_ia/jira.py`, apague `BLOCOS_ADF` e `adf_para_texto` e acrescente `from .adf import adf_para_texto`. Em
`tests/conftest.py` e `tests/test_publicador.py`, `adf_para_texto` passa a vir de `revisor_ia.adf`. As funções `_texto`,
`_paragrafo` e vizinhas continuam em `publicador.py` até a tarefa 9.

- [ ] **Passo 5: `revisor_ia/adf.py` entra na régua**

- [ ] **Passo 6: rodar as checagens**

Esperado: `ruff` limpo, 6 erros do `mypy` em `jira.py`, `500 passed`.

- [ ] **Passo 7: commit**

```bash
git add revisor_ia tests
git commit -m "refatoração: o formato de texto do Jira passa a ser montado e lido em adf.py" \
  -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"
```

---

### Tarefa 4: `ConexaoJira` e o `ClienteJira` enxuto

**Arquivos:**
- Criar: `revisor_ia/conexao.py`, `tests/test_conexao.py`
- Reescrever: `revisor_ia/jira.py`
- Modificar: `tests/test_calistenia.py`

- [ ] **Passo 1: criar `tests/test_conexao.py`**

```python
import io
import urllib.error

import pytest

from revisor_ia.conexao import AcessoJira, ArquivoMultipart, ConexaoJira
from revisor_ia.erros import ErroJira, JiraIndisponivel

ACESSO = AcessoJira("https://x", "a@b", "tok")


def conexao_que_levanta(erro):
    def abrir(pedido, timeout):
        raise erro

    return ConexaoJira(ACESSO, abrir)


def erro_http(status):
    return urllib.error.HTTPError("https://x", status, "erro", {}, io.BytesIO(b"motivo"))


def test_acesso_nao_mostra_o_token():
    assert "tok" not in repr(ACESSO)


@pytest.mark.parametrize("erro", [TimeoutError("lento"), urllib.error.URLError("recusada"), erro_http(503),
                                  erro_http(429)])
def test_jira_que_nao_atende_vira_jira_indisponivel(erro):
    with pytest.raises(JiraIndisponivel):
        conexao_que_levanta(erro).pedir("GET", "/a")


def test_jira_que_recusa_vira_erro_jira_comum():
    with pytest.raises(ErroJira) as erro:
        conexao_que_levanta(erro_http(400)).pedir("GET", "/a")
    assert not isinstance(erro.value, JiraIndisponivel)


def test_arquivo_multipart_separa_o_conteudo_pela_fronteira():
    arquivo = ArquivoMultipart("r.md", "ação", "f1")
    assert arquivo.para_bytes() == (
        '--f1\r\nContent-Disposition: form-data; name="file"; filename="r.md"\r\n'
        "Content-Type: text/markdown; charset=utf-8\r\n\r\nação\r\n--f1--\r\n").encode("utf-8")
    assert arquivo.para_cabecalhos() == {"Content-Type": "multipart/form-data; boundary=f1",
                                         "X-Atlassian-Token": "no-check"}


def test_cada_arquivo_multipart_tem_a_propria_fronteira():
    assert ArquivoMultipart("a", "b").fronteira != ArquivoMultipart("a", "b").fronteira
```

- [ ] **Passo 2: ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_conexao.py`.
Esperado: `ModuleNotFoundError: No module named 'revisor_ia.conexao'`.

- [ ] **Passo 3: criar `revisor_ia/conexao.py`**

`URLError` e `TimeoutError` são `OSError`, por isso a lista do `except` ficou menor.

```python
"""HTTP do Jira: monta o pedido autenticado, abre a conexão e traduz a falha em ErroJira."""
import base64
import http.client
import json
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.request import Request

from .erros import erro_do_jira

PRAZO_S = 60
LIMITE_MOTIVO = 200


@dataclass(frozen=True)
class ArquivoMultipart:
    nome: str
    conteudo: str
    fronteira: str = field(default_factory=lambda: uuid.uuid4().hex)

    def para_bytes(self) -> bytes:
        return (f'--{self.fronteira}\r\nContent-Disposition: form-data; name="file"; filename="{self.nome}"\r\n'
                f"Content-Type: text/markdown; charset=utf-8\r\n\r\n{self.conteudo}\r\n--{self.fronteira}--\r\n"
                ).encode("utf-8")

    def para_cabecalhos(self) -> dict[str, str]:
        return {"Content-Type": f"multipart/form-data; boundary={self.fronteira}", "X-Atlassian-Token": "no-check"}


@dataclass(frozen=True)
class AcessoJira:
    url: str
    email: str
    token: str = field(repr=False)

    def para_cabecalhos(self) -> dict[str, str]:
        credencial = base64.b64encode(f"{self.email}:{self.token}".encode("utf-8")).decode("ascii")
        return {"Authorization": f"Basic {credencial}", "Accept": "application/json",
                "Content-Type": "application/json"}

    def para_pedido(self, metodo: str, caminho: str, dados: bytes | None, cabecalhos: dict[str, str]) -> Request:
        return Request(self.url + caminho, data=dados, method=metodo,
                       headers={**self.para_cabecalhos(), **cabecalhos})


class ConexaoJira:
    def __init__(self, acesso: AcessoJira, abrir: Callable[..., Any] = urllib.request.urlopen):
        self._acesso = acesso
        self._abrir = abrir

    def pedir(self, metodo: str, caminho: str, corpo: dict | None = None) -> Any:
        dados = None if corpo is None else json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        return self._json_de(self._acesso.para_pedido(metodo, caminho, dados, {}))

    def enviar(self, caminho: str, arquivo: ArquivoMultipart) -> Any:
        cabecalhos = arquivo.para_cabecalhos()
        return self._json_de(self._acesso.para_pedido("POST", caminho, arquivo.para_bytes(), cabecalhos))

    def _json_de(self, pedido: Request) -> Any:
        status, texto = self._resposta_de(pedido)
        try:
            return json.loads(texto) if texto.strip() else None
        except json.JSONDecodeError:
            raise erro_do_jira(status, "resposta não é JSON") from None

    def _resposta_de(self, pedido: Request) -> tuple[int, str]:
        try:
            return self._lida(pedido)
        except urllib.error.HTTPError as erro:
            raise erro_do_jira(erro.code, erro.read().decode("utf-8", "replace")) from None
        except (OSError, http.client.HTTPException) as erro:
            raise erro_do_jira(0, f"{type(erro).__name__}: {erro}"[:LIMITE_MOTIVO]) from None

    def _lida(self, pedido: Request) -> tuple[int, str]:
        with self._abrir(pedido, timeout=PRAZO_S) as resposta:
            return getattr(resposta, "status", 200), resposta.read().decode("utf-8")
```

- [ ] **Passo 4: reescrever `revisor_ia/jira.py`**

```python
"""Operações do Jira que o revisor usa."""
import urllib.parse
import urllib.request
from typing import Any, Callable, Iterator

from .adf import adf_para_texto
from .conexao import AcessoJira, ArquivoMultipart, ConexaoJira
from .config import TIPO_SERVICE_DESK
from .modelos import Chamado

COMENTARIO_INTERNO = [{"key": "sd.public.comment", "value": {"internal": True}}]


def _escapado(texto: str) -> str:
    return urllib.parse.quote(texto, safe="")


def _caminho(chave: str, resto: str) -> str:
    return f"/rest/api/3/issue/{_escapado(chave)}{resto}"


def _paginas_da_busca(conexao: ConexaoJira, corpo: dict) -> Iterator[dict]:
    pagina = conexao.pedir("POST", "/rest/api/3/search/jql", corpo)
    yield pagina
    while token := pagina.get("nextPageToken"):
        pagina = conexao.pedir("POST", "/rest/api/3/search/jql", {**corpo, "nextPageToken": token})
        yield pagina


def _valores_do_changelog(conexao: ConexaoJira, chave: str) -> Iterator[list[dict]]:
    inicio, ultima = 0, False
    while not ultima:
        pagina = conexao.pedir("GET", _caminho(chave, f"/changelog?startAt={inicio}&maxResults=100"))
        valores = pagina.get("values", [])
        yield valores
        inicio += len(valores)
        ultima = pagina.get("isLast", True) or not valores


class ClienteJira:
    def __init__(self, url: str, email: str, token: str, abrir: Callable[..., Any] = urllib.request.urlopen):
        self._conexao = ConexaoJira(AcessoJira(url.rstrip("/"), email, token), abrir)
        self._tipos_de_projeto: dict[str, bool] = {}

    def buscar(self, jql: str, campos: list[str]) -> list[dict]:
        corpo = {"jql": jql, "fields": campos, "maxResults": 100}
        return [chamado for pagina in _paginas_da_busca(self._conexao, corpo) for chamado in pagina.get("issues", [])]

    def changelog(self, chave: str) -> list[dict]:
        return [valor for valores in _valores_do_changelog(self._conexao, chave) for valor in valores]

    def chamado(self, chave: str) -> Chamado:
        dados = self._conexao.pedir("GET", _caminho(chave, "?fields=summary,description"))
        campos = dados.get("fields", {})
        return Chamado(chave, campos.get("summary") or "", adf_para_texto(campos.get("description")))

    def service_desk(self, projeto: str) -> bool:
        if projeto not in self._tipos_de_projeto:
            dados = self._conexao.pedir("GET", f"/rest/api/3/project/{_escapado(projeto)}")
            self._tipos_de_projeto[projeto] = dados.get("projectTypeKey") == TIPO_SERVICE_DESK
        return self._tipos_de_projeto[projeto]

    def comentar(self, chave: str, adf: dict, interno: bool = True) -> dict:
        propriedades = {"properties": COMENTARIO_INTERNO} if interno else {}
        comentario: dict = self._conexao.pedir("POST", _caminho(chave, "/comment"), {"body": adf, **propriedades})
        return comentario

    def excluir_comentario(self, chave: str, id_comentario: str) -> None:
        self._conexao.pedir("DELETE", _caminho(chave, f"/comment/{_escapado(id_comentario)}"))

    def anexar(self, chave: str, nome: str, conteudo: str) -> list[dict]:
        anexos: list[dict] = self._conexao.enviar(_caminho(chave, "/attachments"), ArquivoMultipart(nome, conteudo))
        return anexos

    def transicoes(self, chave: str) -> list[dict]:
        dados = self._conexao.pedir("GET", _caminho(chave, "/transitions"))
        transicoes: list[dict] = dados.get("transitions", [])
        return transicoes

    def transicionar(self, chave: str, id_transicao: str) -> None:
        self._conexao.pedir("POST", _caminho(chave, "/transitions"), {"transition": {"id": id_transicao}})
```

- [ ] **Passo 5: `revisor_ia/conexao.py` e `revisor_ia/jira.py` entram na régua**

- [ ] **Passo 6: rodar as checagens**

Esperado: `ruff` limpo, `mypy` com `Success: no issues found`, `510 passed`.

- [ ] **Passo 7: commit**

```bash
git add revisor_ia tests
git commit -m "refatoração: ConexaoJira faz o HTTP do Jira e o ClienteJira fica só com as operações" \
  -m "jira.py não estava na tabela da fatia 4, mas nenhuma outra fatia cuida dele." \
  -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"
```

---

### Tarefa 5: `ConferenciaDeCredenciais`

**Arquivos:**
- Criar: `revisor_ia/credenciais.py`, `tests/test_credenciais.py`
- Modificar: `tests/test_calistenia.py`

- [ ] **Passo 1: criar `tests/test_credenciais.py`**

```python
import base64

import pytest

from revisor_ia.credenciais import ConferenciaDeCredenciais

TOKEN = "segredo-123"


def conferir(dados, **credenciais):
    return ConferenciaDeCredenciais(credenciais or {"token": TOKEN}).vazada_em(dados)


def test_diz_o_nome_da_primeira_credencial_que_aparece():
    dados = {"resumo": "usa token-dois-22 e segredo-123"}
    assert conferir(dados, um="nao-aparece", dois="token-dois-22", tres=TOKEN) == "dois"


def test_texto_limpo_nao_acusa():
    assert conferir({"resumo": "segredo", "achados": [{"linha": 3, "problema": None}]}) is None


@pytest.mark.parametrize("dados", [{"a": [{"b": [TOKEN]}]}, {"a": {"b": "x " + TOKEN + " y"}},
                                   {"a": "segre", "b": "do-123"}, {"a": "s e g r e d o - 1\n2\t3"}])
def test_procura_em_qualquer_profundidade_e_ignora_espacos(dados):
    assert conferir(dados) == "token"


def test_so_confere_os_valores_e_nao_as_chaves():
    assert conferir({TOKEN: "x"}) is None


@pytest.mark.parametrize("valor, nome", [("1234567", None), ("12345678", "token"), ("", None)])
def test_credencial_com_menos_de_8_caracteres_fica_de_fora(valor, nome):
    assert conferir({"resumo": "0123456789"}, token=valor) == nome


@pytest.mark.parametrize("codificar", [base64.b64encode, base64.urlsafe_b64encode])
@pytest.mark.parametrize("antes", ["", "x", "xy"])
def test_acha_o_base64_em_qualquer_alinhamento(codificar, antes):
    token = "~~~???>>>segredo"
    codificado = codificar(f"{antes}{token} fim".encode("utf-8")).decode("ascii")
    assert conferir({"resumo": codificado}, token=token) == "token"
```

- [ ] **Passo 2: ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_credenciais.py`.
Esperado: `ModuleNotFoundError: No module named 'revisor_ia.credenciais'`.

- [ ] **Passo 3: criar `revisor_ia/credenciais.py`**

```python
"""Conferência que impede a saída do agente de levar uma credencial do serviço para fora."""
import base64
import math
import re
import urllib.parse
from typing import Callable

TAMANHO_MINIMO_CREDENCIAL = 8
TAMANHO_MINIMO_MIOLO = 8
DESLOCAMENTOS_BASE64 = (0, 1, 2)


def _textos(valor: object) -> list[str]:
    if isinstance(valor, str):
        return [valor]
    if isinstance(valor, dict):
        return _textos(list(valor.values()))
    if isinstance(valor, list):
        return [texto for item in valor for texto in _textos(item)]
    return []


def _codificado(bruto: bytes, codificar: Callable[[bytes], bytes]) -> str:
    return codificar(bruto).decode("ascii").rstrip("=")


def _miolo(bruto: bytes, codificar: Callable[[bytes], bytes], deslocamento: int) -> str:
    """Trecho do base64 que não muda com o texto em volta da credencial."""
    return _codificado(b"\0" * deslocamento + bruto, codificar)[math.ceil(4 * deslocamento / 3):-3]


def _em_base64(bruto: bytes, codificar: Callable[[bytes], bytes]) -> set[str]:
    miolos = [_miolo(bruto, codificar, deslocamento) for deslocamento in DESLOCAMENTOS_BASE64]
    return {_codificado(bruto, codificar), *(miolo for miolo in miolos if len(miolo) >= TAMANHO_MINIMO_MIOLO)}


def _variantes(credencial: str) -> set[str]:
    bruto = credencial.encode("utf-8")
    diretas = {credencial, urllib.parse.quote(credencial, safe=""), bruto.hex(), bruto.hex().upper()}
    return diretas | _em_base64(bruto, base64.b64encode) | _em_base64(bruto, base64.urlsafe_b64encode)


class ConferenciaDeCredenciais:
    def __init__(self, credenciais: dict[str, str]):
        self._credenciais = {nome: valor for nome, valor in credenciais.items()
                             if len(valor) >= TAMANHO_MINIMO_CREDENCIAL}

    def vazada_em(self, dados: dict) -> str | None:
        """Nome da primeira credencial achada nos textos de `dados`, em qualquer codificação conhecida."""
        texto = "\n".join(_textos(dados))
        procurado = (texto, re.sub(r"\s", "", texto))
        return next((nome for nome, valor in self._credenciais.items() if _aparece(valor, procurado)), None)


def _aparece(credencial: str, procurado: tuple[str, str]) -> bool:
    return any(variante in texto for variante in _variantes(credencial) for texto in procurado)
```

- [ ] **Passo 4: `revisor_ia/credenciais.py` entra na régua**

- [ ] **Passo 5: rodar as checagens**

Esperado: `ruff` e `mypy` limpos, `527 passed`.

- [ ] **Passo 6: commit**

```bash
git add revisor_ia/credenciais.py tests
git commit -m "refatoração: ConferenciaDeCredenciais diz qual credencial aparece na saída do agente" \
  -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"
```

---

### Tarefa 6: `Contexto` imutável e `AnexoMarkdown`

**Arquivos:**
- Criar: `revisor_ia/contexto.py`, `revisor_ia/anexo.py`, `tests/test_contexto.py`, `tests/test_anexo.py`
- Modificar: `tests/test_calistenia.py`

- [ ] **Passo 1: criar `tests/test_contexto.py`**

```python
import dataclasses

import pytest

from revisor_ia.contexto import Contexto

COMMIT = "abcdef1234567890"


def test_contexto_nao_muda():
    with pytest.raises(dataclasses.FrozenInstanceError):
        Contexto("PROJ-1", False).devolve = True


@pytest.mark.parametrize("campos, titulo", [
    (dict(sombra=False), "Revisão IA · revisão completa"),
    (dict(sombra=True), "[revisão IA – teste] · revisão completa"),
    (dict(sombra=False, modo="incremental", base_incremento=COMMIT),
     "Revisão IA · revisão incremental desde abcdef1234")])
def test_titulo_diz_o_modo_e_a_sombra(campos, titulo):
    assert Contexto("PROJ-1", **campos).para_titulo() == titulo


@pytest.mark.parametrize("commit, nome", [("", "revisao-ia-PROJ-1.md"), (COMMIT, "revisao-ia-PROJ-1-abcdef1234.md")])
def test_nome_do_anexo_leva_o_commit_curto_quando_ha_commit(commit, nome):
    assert Contexto("PROJ-1", False, commit=commit).para_nome_do_anexo() == nome
```

- [ ] **Passo 2: criar `tests/test_anexo.py`**

```python
from conftest import achado

from revisor_ia.anexo import AnexoMarkdown
from revisor_ia.contexto import Contexto
from revisor_ia.dominio import Achados


class CanalFalso:
    def __init__(self):
        self.anexos = []

    def anexar(self, nome, conteudo):
        self.anexos.append((nome, conteudo))


def anexo(*achados):
    return AnexoMarkdown(Contexto("PROJ-1", False, branch="feature/PROJ-1"), Achados.de_lista(list(achados)))


def test_sem_achado_nao_anexa():
    canal = CanalFalso()
    anexo().anexar_em(canal)
    assert canal.anexos == []


def test_anexa_o_conteudo_com_o_nome_do_contexto():
    canal, com_achado = CanalFalso(), anexo(achado())
    com_achado.anexar_em(canal)
    assert canal.anexos == [("revisao-ia-PROJ-1.md", com_achado.conteudo())]


def test_secoes_vao_da_mais_grave_a_menos_grave_e_mantem_a_ordem_dos_achados():
    conteudo = anexo(achado("baixo", problema="p1"), achado("grave", problema="p2"),
                     achado("grave", problema="p3")).conteudo()
    marcos = ["## Achados graves", "p2", "p3", "## Achados baixos", "p1"]
    assert sorted(marcos, key=conteudo.index) == marcos and "médios" not in conteudo
```

- [ ] **Passo 3: ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_contexto.py tests/test_anexo.py`.
Esperado: `ModuleNotFoundError` para `revisor_ia.contexto` e `revisor_ia.anexo`.

- [ ] **Passo 4: criar `revisor_ia/contexto.py`**

```python
"""O que se sabe da revisão na hora de publicar, com os nomes que o comentário e o anexo repetem."""
from dataclasses import dataclass, field
from typing import cast

from .constantes import Modo, SituacaoVerificacao
from .modelos import Metricas
from .util import commit_curto

PREFIXO = "Revisão IA"
PREFIXO_SOMBRA = "[revisão IA – teste]"


def prefixo(sombra: bool) -> str:
    return PREFIXO_SOMBRA if sombra else PREFIXO


@dataclass(frozen=True)
class Contexto:
    chave: str
    sombra: bool
    modo: str = Modo.COMPLETA
    base_incremento: str | None = None
    commit: str = ""
    branch: str = ""
    ignoradas: list[str] = field(default_factory=list)
    metricas: Metricas = field(default_factory=Metricas)
    arquivos_fora: int = 0
    sem_mudanca: bool = False
    verificacao: str = SituacaoVerificacao.NAO_RODOU
    descartados: int = 0
    rebaixados: int = 0
    devolve: bool = False

    def para_titulo(self) -> str:
        if self.modo == Modo.INCREMENTAL:
            base = commit_curto(cast(str, self.base_incremento))
            return f"{prefixo(self.sombra)} · revisão incremental desde {base}"
        return f"{prefixo(self.sombra)} · revisão completa"

    def para_nome_do_anexo(self) -> str:
        sufixo = f"-{commit_curto(self.commit)}" if self.commit else ""
        return f"revisao-ia-{self.chave}{sufixo}.md"
```

- [ ] **Passo 5: criar `revisor_ia/anexo.py`**

```python
"""Anexo Markdown com os achados técnicos, que o comentário só conta."""
from .constantes import Gravidade
from .contexto import Contexto
from .dominio import Achado, Achados
from .util import commit_curto

TITULOS = ((Gravidade.GRAVE, "Achados graves"), (Gravidade.MEDIO, "Achados médios"),
           (Gravidade.BAIXO, "Achados baixos"))


def _detalhe(rotulo: str, conteudo: str) -> str:
    return f"\n  - {rotulo}: {conteudo}" if conteudo.strip() else ""


def _item(achado: Achado) -> str:
    local = f"{achado.arquivo}:{achado.linha}" if achado.arquivo else "sem arquivo"
    return (f"- **{local}** — {achado.problema}" + _detalhe("Cenário", achado.cenario)
            + _detalhe("Sugestão", achado.sugestao))


def _secao(titulo: str, achados: Achados) -> list[str]:
    return [f"## {titulo}", "\n".join(_item(achado) for achado in achados)] if achados else []


class AnexoMarkdown:
    def __init__(self, contexto: Contexto, achados: Achados):
        self._contexto = contexto
        self._achados = achados

    def anexar_em(self, canal) -> None:
        if self._achados:
            canal.anexar(self._contexto.para_nome_do_anexo(), self.conteudo())

    def conteudo(self) -> str:
        partes = [f"# {self._contexto.para_titulo()} — {self._contexto.chave}", self._branch()]
        for gravidade, titulo in TITULOS:
            partes += _secao(titulo, self._achados.de_gravidade(gravidade))
        return "\n\n".join(partes) + "\n"

    def _branch(self) -> str:
        commit = self._contexto.commit
        return f"Branch revisada: {self._contexto.branch}" + (f" · commit {commit_curto(commit)}" if commit else "")
```

- [ ] **Passo 6: `revisor_ia/contexto.py` e `revisor_ia/anexo.py` entram na régua**

- [ ] **Passo 7: rodar as checagens**

Esperado: `ruff` e `mypy` limpos, `538 passed`.

- [ ] **Passo 8: commit**

```bash
git add revisor_ia/contexto.py revisor_ia/anexo.py tests
git commit -m "refatoração: AnexoMarkdown monta o anexo dos achados a partir de um Contexto imutável" \
  -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"
```

---

### Tarefa 7: `ComentarioAdf`

**Arquivos:**
- Criar: `revisor_ia/corpo.py`, `revisor_ia/comentario.py`, `tests/test_comentario.py`
- Modificar: `tests/test_calistenia.py`

- [ ] **Passo 1: criar `tests/test_comentario.py`**

```python
import json

import pytest
from conftest import achado, saida_revisao

from revisor_ia.adf import adf_para_texto
from revisor_ia.comentario import ComentarioAdf, comentario_aviso
from revisor_ia.contexto import Contexto


def comentario(resposta, **campos):
    return ComentarioAdf(Contexto(**{"chave": "PROJ-1", "sombra": False, **campos}), resposta)


def test_aviso_leva_o_prefixo_e_a_mensagem():
    assert adf_para_texto(comentario_aviso(False, "não rodou")) == "Revisão IA\nnão rodou"
    assert adf_para_texto(comentario_aviso(True, "não rodou")) == "[revisão IA – teste]\nnão rodou"


@pytest.mark.parametrize("campos, frase", [
    (dict(devolve=True), "O chamado será devolvido para Em Desenvolvimento."),
    (dict(sombra=True), "Modo sombra: o chamado não foi devolvido."),
    (dict(), "Devolução automática desligada: o chamado não foi devolvido.")])
def test_com_grave_diz_o_que_acontece_com_o_chamado(campos, frase):
    assert frase in adf_para_texto(comentario(saida_revisao([achado("grave")]), **campos).documento())


def test_sem_grave_nao_fala_de_devolucao():
    assert "devolvido" not in adf_para_texto(comentario(saida_revisao([achado("medio")])).documento())


@pytest.mark.parametrize("campos", [dict(verificacao="ok"), dict(verificacao="nao_rodou", descartados=1)])
def test_verificacao_sem_mudanca_ou_que_nao_rodou_nao_aparece(campos):
    assert "erificação" not in adf_para_texto(comentario(saida_revisao(), **campos).documento())


def test_comentario_no_limite_exato_sai_inteiro():
    inteiro = comentario(saida_revisao()).documento()
    limite = len(json.dumps(inteiro, ensure_ascii=False))
    assert comentario(saida_revisao()).documento(limite) == inteiro
    assert comentario(saida_revisao()).documento(limite - 1) != inteiro


def test_comentario_minimo_sai_mesmo_acima_do_limite():
    texto = adf_para_texto(comentario(saida_revisao()).documento(1))
    assert "só o resultado foi mantido" in texto and "Resumo da revisão." not in texto and "Regressão" not in texto
```

- [ ] **Passo 2: ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_comentario.py`.
Esperado: `ModuleNotFoundError: No module named 'revisor_ia.comentario'`.

- [ ] **Passo 3: criar `revisor_ia/corpo.py`**

```python
"""Seções do comentário da revisão, montadas a partir do contexto e do recorte da saída que coube."""
from dataclasses import dataclass

from .adf import documento, lista, negrito, paragrafo, texto, titulo
from .config import STATUS_DEVOLUCAO
from .constantes import Gravidade, SituacaoVerificacao
from .contexto import Contexto
from .dominio import Achados, SaidaRevisao

MSG_VERIFICACAO_FALHOU = ("A verificação dos achados não rodou: os graves foram rebaixados para médio e o chamado não "
                          "foi devolvido.")


@dataclass(frozen=True)
class Recorte:
    """Parte da saída que vai para o comentário. No mínimo, ficam só o cabeçalho e a menção ao anexo."""

    achados: Achados
    campos: dict
    roteiro_omitido: int = 0
    avisos: tuple[str, ...] = ()
    minimo: bool = False

    @classmethod
    def de_saida(cls, saida: SaidaRevisao) -> "Recorte":
        return cls(saida.achados, saida.para_dict())


def _frase(conteudo: str) -> dict:
    return paragrafo(texto(conteudo))


def _frases(*candidatas: tuple[object, str]) -> list[dict]:
    return [_frase(conteudo) for condicao, conteudo in candidatas if condicao]


def _resultado(graves: int) -> str:
    return f"Resultado: {graves} achado(s) grave(s)" if graves else "Resultado: sem achado grave"


def _branch(contexto: Contexto) -> str:
    ignoradas = f" (ignoradas: {', '.join(contexto.ignoradas)})" if contexto.ignoradas else ""
    return f"Branch revisada: {contexto.branch}{ignoradas}"


def _tokens(contexto: Contexto) -> str:
    metricas = contexto.metricas
    return (f"Tokens: {metricas.tokens_entrada} de entrada, {metricas.tokens_saida} de saída, "
            f"{metricas.cache_leitura} lidos do cache · custo equivalente US$ {metricas.custo_usd:.2f} · "
            f"{metricas.passos} passos")


def _ressalvas(contexto: Contexto) -> list[dict]:
    julgados = contexto.descartados or contexto.rebaixados
    return _frases(
        (contexto.sem_mudanca, "Nada mudou desde a revisão anterior: o resultado dela se repete."),
        (contexto.arquivos_fora, f"O diff passou do limite e foi cortado: {contexto.arquivos_fora} arquivo(s) "
                                 "ficaram fora do diff enviado e foram lidos sob demanda."),
        (contexto.verificacao == SituacaoVerificacao.FALHOU, MSG_VERIFICACAO_FALHOU),
        (contexto.verificacao == SituacaoVerificacao.OK and julgados,
         f"Verificação: {contexto.descartados} achado(s) descartado(s) e {contexto.rebaixados} "
         "grave(s) rebaixado(s) para médio."))


def _devolucao(contexto: Contexto) -> str:
    if contexto.devolve:
        return f"O chamado será devolvido para {STATUS_DEVOLUCAO}."
    if contexto.sombra:
        return "Modo sombra: o chamado não foi devolvido."
    return "Devolução automática desligada: o chamado não foi devolvido."


def _mencao_ao_anexo(achados: Achados, nome: str) -> list[dict]:
    graves, medios, baixos = (len(achados.de_gravidade(gravidade)) for gravidade in Gravidade)
    contagem = f"Achados técnicos ({graves} grave(s), {medios} médio(s), {baixos} baixo(s)) no anexo "
    return [paragrafo(texto(contagem), negrito(nome), texto("."))] if achados else []


def _lista_com_titulo(nome: str, itens: list[str]) -> list[dict]:
    return [titulo(nome, 4), lista([_frase(item) for item in itens])] if itens else []


def _passo(item: dict) -> dict:
    return paragrafo(negrito(item["tela"]), texto(f" — {'; '.join(item['passos'])}. Esperado: {item['esperado']}"))


def _roteiro(passos: list[dict]) -> list[dict]:
    return [titulo("Roteiro de QA", 4), lista([_passo(item) for item in passos], "orderedList")] if passos else []


class CorpoDoComentario:
    def __init__(self, contexto: Contexto, recorte: Recorte):
        self._contexto = contexto
        self._recorte = recorte

    def documento(self) -> dict:
        return documento(self._cabecalho() + self._chamado() + self._anexo() + self._qa())

    def _graves(self) -> int:
        return len(self._recorte.achados.de_gravidade(Gravidade.GRAVE))

    def _cabecalho(self) -> list[dict]:
        atende = " sim" if self._recorte.campos["atende_chamado"] else " não"
        return [titulo(self._contexto.para_titulo()), paragrafo(negrito(_resultado(self._graves()))),
                _frase(_branch(self._contexto)), _frase(_tokens(self._contexto)), *_ressalvas(self._contexto),
                *(_frase(aviso) for aviso in self._recorte.avisos),
                paragrafo(negrito("Atende ao chamado:"), texto(atende))]

    def _chamado(self) -> list[dict]:
        if self._recorte.minimo:
            return []
        campos = self._recorte.campos
        return [*_lista_com_titulo("Falta do chamado", campos["faltando"]),
                *_lista_com_titulo("Fora do escopo", campos["fora_do_escopo"]), _frase(campos["resumo"])]

    def _anexo(self) -> list[dict]:
        mencao = _mencao_ao_anexo(self._recorte.achados, self._contexto.para_nome_do_anexo())
        return mencao + ([paragrafo(negrito(_devolucao(self._contexto)))] if self._graves() else [])

    def _qa(self) -> list[dict]:
        if self._recorte.minimo or self._graves():
            return []
        omitidos, campos = self._recorte.roteiro_omitido, self._recorte.campos
        omissao = f"{omitidos} passo(s) do roteiro omitido(s) pelo limite do comentário."
        return (_roteiro(campos["roteiro_qa"]) + _frases((omitidos, omissao))
                + _lista_com_titulo("Regressão", campos["regressao"]))
```

- [ ] **Passo 4: criar `revisor_ia/comentario.py`**

O comentário mínimo sai da saída completa, e não da cortada: ele não mostra nenhuma das listas, então o texto é o mesmo.

```python
"""Comentário da revisão, cortado até caber no limite do Jira."""
import json
from dataclasses import replace
from typing import Callable, Iterator

from .adf import documento, paragrafo, texto, titulo
from .config import LIMITE_COMENTARIO_JSON
from .contexto import Contexto, prefixo
from .corpo import CorpoDoComentario, Recorte
from .dominio import SaidaRevisao

AVISO_CORTE = "Atenção: comentário cortado pelo limite do Jira: "
AVISO_CORTE_LISTAS = AVISO_CORTE + "itens de regressão, falta do chamado e fora do escopo foram omitidos."
AVISO_CORTE_MINIMO = AVISO_CORTE + "só o resultado foi mantido."
LISTAS_CORTADAS = ("regressao", "faltando", "fora_do_escopo")


def comentario_aviso(sombra: bool, mensagem: str) -> dict:
    return documento([titulo(prefixo(sombra)), paragrafo(texto(mensagem))])


def _com_a_lista_ate(recorte: Recorte, campo: str, quantidade: int) -> Recorte:
    return replace(recorte, campos={**recorte.campos, campo: recorte.campos[campo][:quantidade]})


def _com_o_roteiro_ate(recorte: Recorte, quantidade: int) -> Recorte:
    omitidos = len(recorte.campos["roteiro_qa"]) - quantidade
    return replace(_com_a_lista_ate(recorte, "roteiro_qa", quantidade), roteiro_omitido=omitidos)


def _maior_que_cabe(maximo: int, cabe: Callable[[int], bool]) -> int:
    menor, maior = 0, maximo
    while menor < maior:
        meio = (menor + maior + 1) // 2
        menor, maior = (meio, maior) if cabe(meio) else (menor, meio - 1)
    return menor


class ComentarioAdf:
    def __init__(self, contexto: Contexto, saida: SaidaRevisao):
        self._contexto = contexto
        self._completo = Recorte.de_saida(saida)

    def documento(self, limite: int = LIMITE_COMENTARIO_JSON) -> dict:
        minimo = replace(self._completo, avisos=(AVISO_CORTE_MINIMO,), minimo=True)
        cabem = (recorte for recorte in self._recortes(limite) if self._cabe(recorte, limite))
        return self._montado(next(cabem, minimo))

    def _recortes(self, limite: int) -> Iterator[Recorte]:
        """Do corte mais leve ao mais pesado: o roteiro e depois cada lista, uma por vez."""
        passos = len(self._completo.campos["roteiro_qa"])
        yield self._maior(limite, passos, lambda quantidade: _com_o_roteiro_ate(self._completo, quantidade))
        recorte = replace(_com_o_roteiro_ate(self._completo, 0), avisos=(AVISO_CORTE_LISTAS,))
        for campo in LISTAS_CORTADAS:
            recorte = self._lista_cortada(recorte, campo, limite)
            yield recorte

    def _lista_cortada(self, recorte: Recorte, campo: str, limite: int) -> Recorte:
        itens = len(recorte.campos[campo])
        return self._maior(limite, itens, lambda quantidade: _com_a_lista_ate(recorte, campo, quantidade))

    def _maior(self, limite: int, maximo: int, cortar: Callable[[int], Recorte]) -> Recorte:
        return cortar(_maior_que_cabe(maximo, lambda quantidade: self._cabe(cortar(quantidade), limite)))

    def _cabe(self, recorte: Recorte, limite: int) -> bool:
        return len(json.dumps(self._montado(recorte), ensure_ascii=False)) <= limite

    def _montado(self, recorte: Recorte) -> dict:
        return CorpoDoComentario(self._contexto, recorte).documento()
```

- [ ] **Passo 5: `revisor_ia/corpo.py` e `revisor_ia/comentario.py` entram na régua**

- [ ] **Passo 6: rodar as checagens**

Esperado: `ruff` e `mypy` limpos, `549 passed`.

- [ ] **Passo 7: commit**

```bash
git add revisor_ia/corpo.py revisor_ia/comentario.py tests
git commit -m "refatoração: ComentarioAdf corta a saída até caber e CorpoDoComentario monta as seções" \
  -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"
```

---

### Tarefa 8: `CanalJira`

**Arquivos:**
- Criar: `revisor_ia/canal.py`, `tests/test_canal.py`
- Modificar: `revisor_ia/dominio.py`, `tests/test_dominio.py`, `tests/test_calistenia.py`

- [ ] **Passo 1: teste de `projeto()`, depois de `test_chave_vira_texto` em `tests/test_dominio.py`**

```python
def test_chave_diz_o_projeto():
    assert ChaveChamado("AB2-10").projeto() == "AB2"
```

- [ ] **Passo 2: criar `tests/test_canal.py`**

```python
import pytest
from conftest import FakeJira

from revisor_ia.canal import CanalJira
from revisor_ia.dominio import ChaveChamado
from revisor_ia.erros import FalhaComentario, JiraIndisponivel, TransicaoInexistente

ADF = {"type": "doc", "version": 1, "content": []}


def canal(jira):
    return CanalJira(jira, ChaveChamado("PROJ-1"))


def comentar(jira):
    jira.falhas_comentario = {0}
    canal(jira).comentar(ADF)


def anexar(jira):
    jira.falha_anexo = jira.status_falha_comentario
    canal(jira).anexar("a.md", "x")


@pytest.mark.parametrize("acao", [comentar, anexar])
@pytest.mark.parametrize("status, erro", [(400, FalhaComentario), (404, FalhaComentario), (0, JiraIndisponivel),
                                          (429, JiraIndisponivel), (503, JiraIndisponivel)])
def test_recusa_vira_falha_e_jira_fora_do_ar_propaga(acao, status, erro):
    jira = FakeJira()
    jira.status_falha_comentario = status
    with pytest.raises(erro):
        acao(jira)


def test_pergunta_o_tipo_do_projeto_da_chave():
    jira, projetos = FakeJira(), []
    jira.service_desk = lambda projeto: projetos.append(projeto) or True
    canal(jira).comentar(ADF)
    assert projetos == ["PROJ"] and jira.comentarios == [("PROJ-1", ADF)]


def test_resposta_vazia_do_jira_conta_como_comentario_interno():
    jira = FakeJira()
    jira.comentar = lambda *args: None
    canal(jira).comentar(ADF)
    assert jira.excluidos == []


def test_devolve_pela_primeira_transicao_que_leva_ao_status():
    jira = FakeJira()
    jira.lista_transicoes = [{"id": "1"}, {"id": "2", "to": {"name": None}},
                             {"id": "3", "to": {"name": "em desenvolvimento"}},
                             {"id": "4", "to": {"name": "Em Desenvolvimento"}}]
    canal(jira).devolver()
    assert jira.transicionados == [("PROJ-1", "3")]


def test_sem_transicao_para_o_status_levanta_transicao_inexistente():
    jira = FakeJira()
    jira.lista_transicoes = []
    with pytest.raises(TransicaoInexistente, match="^PROJ-1 não tem transição para Em Desenvolvimento$"):
        canal(jira).devolver()
```

- [ ] **Passo 3: ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_canal.py tests/test_dominio.py`.
Esperado: erro de coleta em `test_canal.py`, `ModuleNotFoundError: No module named 'revisor_ia.canal'`. Rodando só
`tests/test_dominio.py`, falha `test_chave_diz_o_projeto`, com `AttributeError`.

- [ ] **Passo 4: `projeto()` em `ChaveChamado`, antes de `nome_do_agente`**

```python
    def projeto(self) -> str:
        return self.texto.split("-")[0]
```

- [ ] **Passo 5: criar `revisor_ia/canal.py`**

```python
"""Canal de um chamado no Jira: comenta, anexa e devolve, traduzindo a recusa e barrando comentário público."""
from contextlib import contextmanager
from typing import Iterator

from .config import STATUS_DEVOLUCAO
from .dominio import ChaveChamado
from .erros import ComentarioPublico, ErroJira, FalhaComentario, JiraIndisponivel, TransicaoInexistente


@contextmanager
def _recusa_vira_falha_comentario() -> Iterator[None]:
    try:
        yield
    except JiraIndisponivel:
        raise
    except ErroJira as erro:
        raise FalhaComentario(str(erro)) from erro


def _leva_a_devolucao(transicao: dict) -> bool:
    destino = transicao.get("to") or {}
    nome = destino.get("name") or ""
    return nome.casefold() == STATUS_DEVOLUCAO.casefold()


class CanalJira:
    def __init__(self, jira, chave: ChaveChamado):
        self._jira = jira
        self._chave = chave

    def comentar(self, adf: dict) -> None:
        with _recusa_vira_falha_comentario():
            interno = self._jira.service_desk(self._chave.projeto())
            resposta = self._jira.comentar(str(self._chave), adf, interno) or {}
        if interno and resposta.get("jsdPublic") is True:
            self._recolher(resposta["id"])

    def anexar(self, nome: str, conteudo: str) -> None:
        with _recusa_vira_falha_comentario():
            self._jira.anexar(str(self._chave), nome, conteudo)

    def devolver(self) -> None:
        transicao = next(filter(_leva_a_devolucao, self._jira.transicoes(str(self._chave))), None)
        if transicao is None:
            raise TransicaoInexistente(f"{self._chave} não tem transição para {STATUS_DEVOLUCAO}")
        self._jira.transicionar(str(self._chave), transicao["id"])

    def _recolher(self, id_comentario: str) -> None:
        try:
            self._jira.excluir_comentario(str(self._chave), id_comentario)
        except ErroJira as erro:
            raise ComentarioPublico(f"o Jira gravou o comentário {id_comentario} como público e a exclusão falhou "
                                    f"({erro.status}): exclua à mão") from None
        raise ComentarioPublico("o Jira gravou o comentário como público; ele foi excluído")
```

- [ ] **Passo 6: `revisor_ia/canal.py` entra na régua**

- [ ] **Passo 7: rodar as checagens**

Esperado: `ruff` e `mypy` limpos, `565 passed`.

- [ ] **Passo 8: commit**

```bash
git add revisor_ia/canal.py revisor_ia/dominio.py tests
git commit -m "refatoração: CanalJira comenta, anexa e devolve no chamado e recolhe o comentário que sair público" \
  -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"
```

---

### Tarefa 9: `PublicacaoRevisao` liga as peças

**Arquivos:**
- Reescrever: `revisor_ia/publicador.py`
- Modificar: `revisor_ia/ciclo.py`, `revisor_ia/calibrar.py`, `ruff.toml`, `CLAUDE.md`
- Testes: `tests/conftest.py`, `tests/test_publicador.py`, `tests/test_referencia.py`, `tests/test_calistenia.py`

- [ ] **Passo 1: os testes chamam os objetos novos**

Em `tests/conftest.py`, os imports antes de `historico` ficam assim, seguidos dos dois ajudantes:

```python
from revisor_ia.adf import adf_para_texto
from revisor_ia.comentario import ComentarioAdf
from revisor_ia.config import LIMITE_COMENTARIO_JSON
from revisor_ia.erros import erro_do_jira
from revisor_ia.modelos import Chamado
from revisor_ia.publicador import PublicacaoRevisao


def publicar_revisao(jira, config, contexto, resposta):
    return PublicacaoRevisao(jira, config).publicar(contexto, SaidaRevisao.de_dict(resposta))


def montar_comentario(contexto, resposta, devolve, limite=LIMITE_COMENTARIO_JSON):
    return ComentarioAdf(replace(contexto, devolve=devolve), SaidaRevisao.de_dict(resposta)).documento(limite)
```

Em `tests/test_publicador.py`, só os imports mudam:

```python
from conftest import FakeJira, achado, config_teste, montar_comentario, publicar_revisao, saida, \
    textos_dos_comentarios
from revisor_ia.adf import adf_para_texto
from revisor_ia.config import STATUS_DEVOLUCAO
from revisor_ia.contexto import Contexto
from revisor_ia.erros import ComentarioPublico, ErroJira, FalhaComentario
from revisor_ia.modelos import Metricas
```

Em `tests/test_referencia.py`, também. Os arquivos de `tests/referencias/` não mudam:

```python
from conftest import FakeJira, achado, config_teste, montar_comentario, publicar_revisao, saida
from revisor_ia.contexto import Contexto
from revisor_ia.modelos import Metricas
```

- [ ] **Passo 2: ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_publicador.py`.
Esperado: `ImportError: cannot import name 'PublicacaoRevisao' from 'revisor_ia.publicador'`.

- [ ] **Passo 3: reescrever `revisor_ia/publicador.py`**

```python
"""Publicação da revisão no chamado: confere as credenciais, anexa, comenta e devolve."""
from dataclasses import replace

from .anexo import AnexoMarkdown
from .canal import CanalJira
from .comentario import ComentarioAdf, comentario_aviso
from .config import STATUS_DEVOLUCAO, Configuracao
from .constantes import Resultado
from .contexto import Contexto
from .credenciais import ConferenciaDeCredenciais
from .dominio import ChaveChamado, SaidaRevisao
from .erros import ComentarioPublico, ErroJira, FalhaComentario, TransicaoInexistente

MSG_CREDENCIAL = ("Revisão descartada: a saída do agente continha o {nome}. Responsável pelo revisor: revogue esse "
                  "token e gere outro.")
MSG_DEVOLUCAO_FALHOU = f"Não consegui devolver o chamado para {STATUS_DEVOLUCAO}: devolva à mão."


class PublicacaoRevisao:
    def __init__(self, jira, config: Configuracao):
        self._jira = jira
        self._config = config

    def publicar(self, contexto: Contexto, saida: SaidaRevisao) -> Resultado:
        canal = CanalJira(self._jira, ChaveChamado(contexto.chave))
        conferencia = ConferenciaDeCredenciais(self._config.credenciais())
        vazada = conferencia.vazada_em(saida.para_dict())
        if vazada:
            canal.comentar(comentario_aviso(contexto.sombra, MSG_CREDENCIAL.format(nome=vazada)))
            return Resultado.CREDENCIAL
        devolve = saida.tem_grave() and self._config.devolver and not contexto.sombra
        return _publicada(canal, replace(contexto, devolve=devolve), saida)


def _publicada(canal: CanalJira, contexto: Contexto, saida: SaidaRevisao) -> Resultado:
    AnexoMarkdown(contexto, saida.achados).anexar_em(canal)
    canal.comentar(ComentarioAdf(contexto, saida).documento())
    if contexto.devolve:
        return _devolvida(canal, contexto.sombra)
    return Resultado.GRAVE_SEM_DEVOLUCAO if saida.tem_grave() else Resultado.OK


def _devolvida(canal: CanalJira, sombra: bool) -> Resultado:
    try:
        canal.devolver()
    except (ErroJira, TransicaoInexistente):
        _pedir_devolucao_a_mao(canal, sombra)
        return Resultado.DEVOLUCAO_FALHOU
    return Resultado.DEVOLVIDO


def _pedir_devolucao_a_mao(canal: CanalJira, sombra: bool) -> None:
    try:
        canal.comentar(comentario_aviso(sombra, MSG_DEVOLUCAO_FALHOU))
    except ComentarioPublico as erro:
        raise ComentarioPublico(str(erro), Resultado.DEVOLUCAO_FALHOU) from None
    except (FalhaComentario, ErroJira):
        return
```

- [ ] **Passo 4: `revisor_ia/ciclo.py` usa os objetos**

Imports: `from . import preparador, publicador, vigia` vira `from . import preparador, vigia`, e entram:

```python
from dataclasses import replace

from .canal import CanalJira
from .comentario import comentario_aviso
from .contexto import Contexto
from .publicador import PublicacaoRevisao
```

Em `_falha_local`, o corpo do `try` vira:

```python
            canal = CanalJira(self.jira, ChaveChamado(pendente.chave))
            canal.comentar(comentario_aviso(self.config.sombra, MSG_ERRO_REPETIDO))
```

Em `processar`, o trecho de `if preparo.vazio:` vira:

```python
        if preparo.vazio:
            self._publicar(pendente, preparo, replace(contexto, sem_mudanca=True), anterior.saida)
            return
```

e as cinco linhas finais, de `contexto.metricas = ` até `self._publicar(...)`, viram:

```python
        verificado = replace(contexto, metricas=contexto.metricas + resultado.metricas + verificacao.metricas,
                             verificacao=verificacao.situacao, descartados=verificacao.descartados,
                             rebaixados=verificacao.rebaixados)
        self._publicar(pendente, preparo, verificado, verificacao.saida)
```

`_contexto` vira:

```python
    def _contexto(self, pendente, preparo) -> Contexto:
        return Contexto(chave=pendente.chave, sombra=self.config.sombra, modo=preparo.modo,
                        base_incremento=preparo.base_incremento, commit=preparo.head, branch=preparo.branch,
                        ignoradas=preparo.ignoradas, arquivos_fora=len(preparo.fora))
```

Em `_publicar`, a linha do `try` vira:

```python
            resultado = PublicacaoRevisao(self.jira, self.config).publicar(contexto, saida)
```

Em `_avisar`, a primeira linha vira:

```python
        canal = CanalJira(self.jira, ChaveChamado(pendente.chave))
        canal.comentar(comentario_aviso(self.config.sombra, mensagem))
```

- [ ] **Passo 5: `revisor_ia/calibrar.py` usa a `ConferenciaDeCredenciais`**

Apague `from .publicador import credencial_vazada`, acrescente
`from .credenciais import ConferenciaDeCredenciais` antes do import de `.dominio` e troque `_vazou` por:

```python
def _vazou(config, *valores) -> bool:
    conferencia = ConferenciaDeCredenciais(config.credenciais())
    return any(conferencia.vazada_em(valor) for valor in valores if valor)
```

- [ ] **Passo 6: `ruff.toml` e `CLAUDE.md`**

Em `ruff.toml`, apague a linha `"revisor_ia/publicador.py" = ["B023"]`.

Em `CLAUDE.md`, na "Fronteira de confiança", troque

```markdown
- nenhuma saída de agente é publicada sem passar pela conferência de credenciais (`credencial_vazada` em
  `publicador.py`).
```

por

```markdown
- nenhuma saída de agente é publicada sem passar pela conferência de credenciais (`ConferenciaDeCredenciais` em
  `credenciais.py`, chamada por `PublicacaoRevisao` e pela calibragem).
```

- [ ] **Passo 7: `revisor_ia/publicador.py` entra na régua**

- [ ] **Passo 8: rodar as checagens**

Esperado: `ruff` e `mypy` limpos, `566 passed`. Rode também `git diff --stat HEAD -- tests/referencias`. Esperado: nada.

- [ ] **Passo 9: commit**

```bash
git add revisor_ia tests ruff.toml CLAUDE.md
git commit -m "refatoração: PublicacaoRevisao confere as credenciais, anexa, comenta e devolve com os objetos novos" \
  -m "Contexto fica imutável e o Ciclo usa replace. Os casos do publicador não mudam: dois ajudantes do conftest chamam os objetos." \
  -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"
```

---

### Tarefa 10: fechar a fatia

- [ ] **Passo 1: conferir a régua nos módulos que faltam**

```bash
PYTHONPATH=tests .venv/bin/python -c "
from pathlib import Path
from calistenia import violacoes_do_arquivo
for modulo in ('ciclo', 'calibrar', '__main__', 'banco', 'config', 'vigia'):
    print(modulo, len(violacoes_do_arquivo(Path(f'revisor_ia/{modulo}.py'))))"
```

Esperado: `ciclo 8`, `calibrar 6`, `__main__ 4`, `banco 3`, `config 2`, `vigia 1`. Total de 24, contra 51 no início.

- [ ] **Passo 2: revisão de conformidade e de qualidade**

Use a skill superpowers:requesting-code-review sobre `git diff 701ceff..HEAD`. A revisão confere:

- que o comportamento não mudou: `tests/referencias/` só aparece no commit da tarefa 1, e nenhum caso de
  `test_publicador.py` mudou;
- as regras 3, 5, 6 e 9, que a régua não confere;
- a fronteira de confiança: `PublicacaoRevisao` confere as credenciais antes do anexo e do comentário, a calibragem
  confere antes de gravar, e o aviso de credencial leva só o nome dela;
- que um comentário público continua sendo excluído e levantando `ComentarioPublico`.

Corrija o que a revisão achar, cada correção no próprio commit, e rode as checagens de novo.

- [ ] **Passo 3: atualizar a spec**

Em `docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md`:

1. Na tabela "Estado", a linha da fatia 4 vira
   `| 4 | Publicação | feita e enviada ao GitHub | <hash do último commit de código> | 566 |`, seguida de
   `| 5 | Banco | próxima | — | — |` e `| 6 | Ciclo | pendente | — | — |`. Atualize a data acima da tabela.
2. "Ponto de partida das fatias 4 a 6, medido no fim da fatia 3" vira "Ponto de partida das fatias 5 e 6, medido no fim
   da fatia 4". Saem as linhas de `publicador.py` e `jira.py`. O total passa a 24 violações e nenhum erro do `mypy`.
3. Depois da seção da fatia 3, entra "Fatia 4: publicação (feita)", com o caminho deste plano, os 8 módulos novos, as 9
   decisões em uma linha cada e os 3 testes `test_adf_para_texto_*` movidos de `tests/test_jira.py` para
   `tests/test_adf.py`, com o mesmo nome.
4. A seção "Fatias 4 a 6" vira "Fatias 5 e 6".
5. Pontos deixados para a fatia 6: remover `ErroJira.indisponivel` quando o `Ciclo` usar `InterrompeCiclo`; o objeto
   `Avisos` no lugar de `comentario_aviso`; montar a `PublicacaoRevisao` uma vez na raiz de composição; `vigia.py`
   e `config.py` não têm fatia na tabela e precisam entrar em uma.

- [ ] **Passo 4: commit da spec**

```bash
git add docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md
git commit -m "docs: spec registra a fatia 4 feita, as trocas em relação ao texto e o ponto de partida da fatia 5" \
  -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"
```

- [ ] **Passo 5: enviar a cópia de segurança**

Rode `git push github refatoracao/poo-solid`.
Esperado: o push aceito, sem PR. O PR único para a `main` sai só ao fim da fatia 6.
