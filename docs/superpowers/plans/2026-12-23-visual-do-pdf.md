# Visual do PDF do cliente — plano de implementação

> **Para agentes:** sub-skill obrigatória: superpowers:subagent-driven-development (recomendada) ou
> superpowers:executing-plans, tarefa por tarefa. Os passos usam caixas (`- [ ]`) para acompanhamento.

**Objetivo:** dar ao PDF do cliente a marca da Safeware: faixa com o logo, cores, caixa de destaque e rodapé.

**Arquitetura:** `capa.py` guarda o que identifica o PDF, `folha.py` desenha a página e `anexo_pdf.py` fica só com o
conteúdo. A faixa e o rodapé usam os métodos `header` e `footer`, que o `fpdf2` chama em toda página.

**Tecnologias:** Python 3.12, `fpdf2`, `pytest`, `pypdf` (só nos testes), `ruff`, `mypy`.

Spec: `docs/superpowers/specs/2026-12-23-visual-do-pdf-design.md`.

Ponto de partida, medido em `ef5546d`: 831 testes passando e `mypy` sem erro.

**Executado em 2026-12-23**, com 839 testes no fim. O que mudou em relação ao plano:

- O teste de alinhamento da tarefa 3 passava sem código novo. Ele passou a exigir também que o texto comece à direita do
  marcador.
- O maior texto aceito foi para a segunda página com os espaçamentos antigos. A linha caiu de 1,5 para 1,3 e o espaço
  entre blocos, de 4 para 3 mm. O teste ganhou um caso com palavras compridas.

---

### Tarefa 1: a capa leva a data da ida para produção

**Arquivos:**
- Criar: `revisor_ia/capa.py`, `tests/test_capa.py`
- Alterar: `revisor_ia/anexo_pdf.py`, `revisor_ia/passagem_do_pdf.py`, `revisor_ia/emissao_do_pdf.py`,
  `tests/test_calistenia.py`, `tests/test_anexo_pdf.py`, `tests/test_redator.py`, `tests/test_pdfs.py`

- [ ] **Passo 1: testes que falham**

`tests/test_capa.py`:

```python
from datetime import date

from revisor_ia.capa import Capa

DATA = date(2026, 12, 3)


def test_capa_mostra_a_chave_no_topo_e_a_data_no_rodape():
    capa = Capa("PROJ-1", False, DATA)
    assert (capa.para_topo(), capa.para_rodape()) == ("PROJ-1", "03/12/2026")
    assert capa.para_nome_do_arquivo() == "alteracoes-PROJ-1.pdf"


def test_sombra_marca_o_topo_e_o_nome_do_arquivo():
    capa = Capa("PROJ-1", True, DATA)
    assert capa.para_topo() == "[revisão IA – teste] PROJ-1"
    assert capa.para_nome_do_arquivo() == "teste-alteracoes-PROJ-1.pdf"
```

Em `tests/test_pdfs.py`:

```python
def test_capa_leva_o_dia_da_transicao_no_fuso_do_jira(conexao):
    passagem = PassagemDoPdf(Pdfs(conexao), Pendente("PROJ-1", "2026-12-14T23:30:00.000-0300"))
    assert passagem.capa(sombra=True) == Capa("PROJ-1", True, date(2026, 12, 14))
```

- [ ] **Passo 2:** `.venv/bin/python -m pytest -q tests/test_capa.py tests/test_pdfs.py`. Esperado: `No module named
  'revisor_ia.capa'`.

- [ ] **Passo 3: código**

`revisor_ia/capa.py`:

```python
"""O que identifica o PDF do cliente: nome do arquivo, topo e rodapé."""
from dataclasses import dataclass
from datetime import date

from .contexto import PREFIXO_SOMBRA


@dataclass(frozen=True)
class Capa:
    """A data é a da ida para produção: gerar o PDF de novo não a muda."""

    chave: str
    sombra: bool
    data: date

    def para_nome_do_arquivo(self) -> str:
        marca = "teste-" if self.sombra else ""
        return f"{marca}alteracoes-{self.chave}.pdf"

    def para_topo(self) -> str:
        return f"{PREFIXO_SOMBRA} {self.chave}" if self.sombra else self.chave

    def para_rodape(self) -> str:
        return f"{self.data:%d/%m/%Y}"
```

Em `PassagemDoPdf`:

```python
    def capa(self, sombra: bool) -> Capa:
        transicao = datetime.fromisoformat(self._rascunho.data_transicao)
        return Capa(self.chave, sombra, transicao.date())
```

Em `EntregaDoPdf`, que passa a ser chamada com `self._entrega.entregar(passagem, redacao.texto)`:

```python
    def entregar(self, passagem: PassagemDoPdf, texto: TextoDoCliente) -> None:
        canal = CanalJira(self._jira, ChaveChamado(passagem.chave))
        AnexoPdf(passagem.capa(self._sombra), texto).anexar_em(canal)
```

`anexo_pdf.py` perde a `Capa` antiga, importa a nova e troca `para_cabecalho()` por `para_topo()`. Os testes que montam
`Capa` passam a data. `revisor_ia/capa.py` entra em `MODULOS_MIGRADOS`.

- [ ] **Passo 4:** suíte inteira, `ruff` e `mypy`. Esperado: tudo passa.

### Tarefa 2: faixa com o logo e rodapé em toda página

**Arquivos:**
- Criar: `revisor_ia/folha.py`, `revisor_ia/marca/logo-safeware.png` (cópia de
  `src/angular/src/angular/assets/macAdmin/img/logosafeware.png` do ERP)
- Alterar: `revisor_ia/anexo_pdf.py`, `tests/test_calistenia.py`, `tests/test_anexo_pdf.py`,
  `tests/test_emissao_do_pdf.py`

- [ ] **Passo 1: testes que falham**

Em `tests/test_anexo_pdf.py`, onde `LONGO` é o texto de 200 mudanças que já existe no teste de texto longo:

```python
def test_toda_pagina_traz_o_logo_a_chave_a_data_e_o_proprio_numero():
    paginas = leitor(LONGO).pages
    assert len(paginas) > 1
    for numero, pagina in enumerate(paginas, start=1):
        assert len(pagina.images) == 1
        assert all(trecho in pagina.extract_text() for trecho in ("PROJ-1", "23/12/2026", f"Página {numero}"))
```

Em `tests/test_emissao_do_pdf.py`, no teste da ida para produção:

```python
    pagina = PdfReader(io.BytesIO(conteudo)).pages[0].extract_text()
    assert "O desconto aparece na nota." in pagina and "14/12/2026" in pagina
```

- [ ] **Passo 2:** `.venv/bin/python -m pytest -q tests/test_anexo_pdf.py tests/test_emissao_do_pdf.py`. Esperado: falha
  por falta de imagem e de data.

- [ ] **Passo 3: código**

`revisor_ia/folha.py` recebe a `Folha` de `anexo_pdf.py` e ganha a página:

```python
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
        self._pintar(0, ALTURA_DA_FAIXA_MM, GRAFITE)
        self._pintar(ALTURA_DA_FAIXA_MM, ALTURA_DO_FILETE_MM, VERDE_CLARO)
        self.image(LOGO, x=MARGEM_MM, y=(ALTURA_DA_FAIXA_MM - ALTURA_DO_LOGO_MM) / 2, h=ALTURA_DO_LOGO_MM)
        self.set_y(0)
        self.usar(TOPO)
        self.cell(0, ALTURA_DA_FAIXA_MM, self._capa.para_topo(), align=Align.R)
        self.set_y(INICIO_DO_TEXTO_MM)

    def footer(self) -> None:
        self.set_y(-ALTURA_DO_RODAPE_MM)
        self.set_draw_color(CINZA_CLARO)
        self.line(MARGEM_MM, self.y, self.w - MARGEM_MM, self.y)
        self.usar(RODAPE)
        self.cell(0, ALTURA_DA_LINHA_DO_RODAPE_MM, self._capa.para_rodape(), new_x=XPos.LMARGIN)
        self.cell(0, ALTURA_DA_LINHA_DO_RODAPE_MM, f"Página {self.page_no()}", align=Align.R)
```

`Folha` recebe a capa, e `AnexoPdf.conteudo` deixa de escrever a chave no corpo. `revisor_ia/folha.py` entra em
`MODULOS_MIGRADOS`.

- [ ] **Passo 4:** suíte inteira, `ruff` e `mypy`. Esperado: tudo passa.

### Tarefa 3: cores, tópicos alinhados e caixa de destaque

**Arquivos:**
- Alterar: `revisor_ia/folha.py`, `revisor_ia/anexo_pdf.py`, `tests/test_anexo_pdf.py`, `README.md`,
  `docs/superpowers/specs/2026-12-22-melhorias-futuras.md`, `docs/superpowers/specs/2026-12-23-visual-do-pdf-design.md`

- [ ] **Passo 1: teste que falha**

O alinhamento é o que dá para conferir por teste: a posição de cada linha vem do `visitor_text` do `pypdf`.

```python
def test_segunda_linha_do_topico_se_alinha_a_primeira():
    longo = replace(TEXTO, mudancas=("palavra " * 30,), uso=())
    margens = set()

    def anotar(texto, _matriz, matriz_do_texto, _fonte, _tamanho):
        if "palavra" in texto:
            margens.add(round(matriz_do_texto[4]))

    leitor(longo).pages[0].extract_text(visitor_text=anotar)
    assert len(margens) == 1
```

- [ ] **Passo 2:** rodar o teste. Esperado: duas margens, porque hoje o marcador faz parte do texto.

- [ ] **Passo 3: código**

Em `Folha`:

```python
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
```

`AnexoPdf.conteudo` escreve título, mudanças em tópicos, "Onde fica" em destaque e uso em tópicos.

- [ ] **Passo 4:** suíte inteira, `ruff` e `mypy`. O teste do maior texto em uma página, que já roda em modo sombra,
  tem de passar; se falhar, diminuir os espaçamentos.

- [ ] **Passo 5: conferência à vista.** Gerar e converter em imagem: texto curto, maior texto aceito, duas páginas e modo
  sombra. Conferir contraste, alinhamento e se nada fica sob a faixa ou sobre o rodapé.

- [ ] **Passo 6:** README e specs com o estado novo, e commit.
