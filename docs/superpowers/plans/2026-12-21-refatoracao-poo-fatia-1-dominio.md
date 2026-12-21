# Fatia 1 da refatoração POO: domínio — plano de implementação

> **Para agentes:** sub-skill obrigatória: superpowers:subagent-driven-development (recomendada) ou
> superpowers:executing-plans, tarefa por tarefa. Os passos usam caixas (`- [ ]`) para acompanhamento.

**Objetivo:** criar `revisor_ia/dominio.py` com `ChaveChamado`, `Achado`, `Achados`, `Vereditos`,
`DesfechoDaVerificacao` e `SaidaRevisao`, tornar `Metricas` e `RegistroRevisao` imutáveis e fazer a saída do agente
circular como objeto entre a validação do schema e as fronteiras (banco, conferência de credenciais, comentário), sem
mudar comportamento.

**Arquitetura:** o `dict` da saída vira `SaidaRevisao` logo depois da validação, em `revisor.revisar`, e na leitura do
banco, em `Banco.ultima_revisao_base`. Volta a ser `dict` só com `para_dict()`: ao gravar no banco, ao conferir
credenciais, ao gravar o JSON da calibragem e ao chamar `publicador.publicar_revisao`, que segue igual por dentro até a
fatia 4. As regras de rebaixar e aplicar vereditos saem de `revisor.py`, `verificador.py` e `util.py` e passam para a
coleção `Achados`.

**Tecnologias:** Python 3.12, `dataclasses`, `enum.StrEnum`, `pytest`, `ruff`, `mypy`, verificador `tests/calistenia.py`.

Spec: `docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md`, seção "Fatia 1: domínio".

---

## Decisões que ajustam a spec

A spec manda seguir a regra e explicar a troca. Estas quatro trocas entram no commit da tarefa em que aparecem:

1. **`Metricas` soma com `__add__`, não com `somada(outra)`.** `Metricas` tem 7 campos. Com um método `somada`, ela
   deixa de ser registro isento e quebra a regra 8. Dunder mantém a isenção: `total + metricas`.
2. **A conversão para `SaidaRevisao` fica em `revisor.revisar`, não em `revisor.interpretar`.** `interpretar` também lê
   a resposta da verificação (`{"verificacoes": [...]}`), que não é uma saída de revisão. `revisar` é o primeiro ponto
   que só vê a saída de revisão já validada.
3. **`publicador.comentar` continua com `chave.split("-")[0]`, e `ChaveChamado.projeto()` fica para a fatia 4.**
   `comentar` recebe chaves que ninguém validou: o aviso de "branch não encontrada" sai justamente para chaves fora de
   `PADRAO_CHAVE` (o Jira aceita `_` na chave do projeto, `PADRAO_CHAVE` não). Construir `ChaveChamado` ali levantaria
   `ChaveInvalida` onde hoje o aviso sai. Na fatia 1, `ChaveChamado` só nasce onde a chave já passou por
   `escolher_branch`: o nome do agente em `ciclo.py` e `calibrar.py`. `nome_do_agente` ganha o parâmetro opcional
   `papel` para o prefixo `calibragem-`.
4. **`util.achados_de` sai de `util.py` e vira `_achados_de`, privado, em `publicador.py`.** O publicador recebe `dict`
   até a fatia 4. Trocar o filtro por uma ida e volta em `Achados` antes da fatia 4 só acrescenta conversão. O teste
   `test_achados_de_filtra_pela_gravidade` vai para `tests/test_dominio.py`, com o mesmo nome, contra
   `Achados.de_gravidade`.

**Ajustes da revisão de qualidade das Tarefas 1 a 7.** O código das Tarefas 2 a 7 abaixo é o que foi escrito
primeiro. A revisão trocou:

- `Vereditos.cobre` passou a se chamar `todos_no_intervalo`, porque o nome antigo sugeria que faltar veredito é falha, e
  não é;
- `Achados` passou a calcular os próprios alvos, e `alvos_da_verificacao()` virou `_alvos()`, privado. Ficaram sem
  parâmetro `para_verificacao()` e `aplicar(vereditos)`. Quem precisa da quantidade usa `len(achados.verificaveis())`;
- `Vereditos.do_alvo` passou a receber só `int`, e o achado fora dos alvos não é julgado;
- `nome_do_agente(carimbo, papel)` passou a pôr o hífen sozinho, e o chamador passa `"calibragem"`;
- o campo de `Achados` virou `_itens`, privado.

As Tarefas 9 e 10 já usam essas assinaturas.

Duas consequências que ficam registradas:

- `Achado.para_dict()` devolve as chaves na ordem do schema (`gravidade`, `arquivo`, `linha`, `problema`, `cenario`,
  `sugestao`). Se o agente devolver as 6 chaves em outra ordem, o JSON gravado e o texto do prompt incremental saem na
  ordem do schema. O conteúdo é o mesmo e nada lê essa ordem. As chaves do nível de cima da saída mantêm a ordem
  original, como a spec pede.
- `SaidaRevisao` guarda o resto do JSON como texto (`restante: str`). Assim ela é imutável de fato, e cada
  `para_dict()` devolve objetos novos. É isso que permite apagar os `copy.deepcopy` de `revisor.py` e `verificador.py`
  e manter `test_saida_devolvida_nao_compartilha_dicionarios_com_a_recebida`.

## Arquivos

| Arquivo | O que muda |
|---|---|
| `revisor_ia/dominio.py` (novo) | `ChaveInvalida`, `ChaveChamado`, `Achado`, `Vereditos`, `Achados`, `DesfechoDaVerificacao`, `SaidaRevisao` |
| `revisor_ia/constantes.py` | novo `Veredito(StrEnum)` |
| `revisor_ia/modelos.py` | `Metricas` e `RegistroRevisao` frozen; `Metricas.__add__` no lugar de `somar`; `saida` passa a ser `SaidaRevisao` em `RevisaoAnterior` e `RegistroRevisao` |
| `revisor_ia/util.py` | saem `achados_de` e `rebaixado` |
| `revisor_ia/revisor.py` | `ResultadoRevisao.saida: SaidaRevisao`; saem `rebaixar_graves_sem_prova`, `_provado` e o `copy` |
| `revisor_ia/verificador.py` | recebe e devolve `SaidaRevisao`; saem `aplicar_vereditos`, `_rebaixar_graves` e o `copy` |
| `revisor_ia/banco.py` | `para_dict()` ao gravar, `SaidaRevisao.de_dict` ao ler `RevisaoAnterior` |
| `revisor_ia/prompt.py` | achados anteriores vêm de `Achados.verificaveis()` |
| `revisor_ia/ciclo.py` | `ChaveChamado.nome_do_agente`, soma de `Metricas` com `+`, `para_dict()` ao publicar |
| `revisor_ia/calibrar.py` | idem, e `para_dict()` ao conferir credenciais e gravar o JSON |
| `revisor_ia/publicador.py` | `_achados_de` privado no lugar de `util.achados_de` |
| `tests/test_dominio.py` (novo) | testes dos tipos novos |
| `tests/conftest.py` | `saida_revisao(...)` |
| `tests/test_util.py`, `test_revisor.py`, `test_verificador.py`, `test_banco.py`, `test_prompt.py`, `test_ciclo.py`, `test_calibrar.py`, `test_relatorio.py`, `test_vigia.py` | constroem e leem `SaidaRevisao` |
| `tests/test_calistenia.py` | `MODULOS_MIGRADOS` ganha `dominio.py`, `modelos.py`, `util.py`, `constantes.py` |

Ficam para fatias seguintes: `revisor.py` e `verificador.py` (fatia 2), `preparador.py` (3), `publicador.py` (4),
`banco.py` (5), `ciclo.py` e `calibrar.py` (6). `prompt.py` não está em nenhuma fatia da spec e já tem zero violações.
Nesta fatia esses arquivos mudam só no necessário para usar os tipos novos, e o código alterado neles segue as regras.

## Comandos

```bash
.venv/bin/ruff check .
.venv/bin/mypy
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest --collect-only -q | tail -1
```

Ponto de partida: `334 tests collected`, 20 erros do `mypy` em 7 arquivos, `ruff` limpo.

---

### Tarefa 1: caracterizar a volta da saída pelo banco

A tarefa 9 muda como a saída é gravada e lida. Hoje nenhum teste confere o JSON gravado nem a ordem das chaves.

**Arquivos:**
- Teste: `tests/test_banco.py`

- [ ] **Passo 1: escrever o teste contra o código atual**

No fim de `tests/test_banco.py`:

```python
def test_saida_gravada_volta_igual_e_na_mesma_ordem():
    banco = Banco(":memory:")
    gravada = saida([achado("grave", problema="g1"), achado("baixo")], faltando=["f1"])
    banco.registrar_revisao(RegistroRevisao("PROJ-1", "d1", "ok", commit="c1", saida=gravada))
    texto = banco.con.execute("SELECT saida_json FROM revisoes").fetchone()[0]
    assert texto == json.dumps(gravada, ensure_ascii=False)
    lida = banco.ultima_revisao_base("PROJ-1").saida
    assert lida == gravada and list(lida) == list(gravada)
```

No topo, acrescente `import json` se ainda não houver.

- [ ] **Passo 2: rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_banco.py -q`
Esperado: tudo passa. É caracterização: o teste fixa o comportamento atual e precisa passar logo de cara.

- [ ] **Passo 3: commit**

```bash
git add tests/test_banco.py
git commit -m "refatoração: teste fixa o JSON da saída gravado no banco e a ordem das chaves na leitura"
```

---

### Tarefa 2: `ChaveChamado`

**Arquivos:**
- Criar: `revisor_ia/dominio.py`
- Criar: `tests/test_dominio.py`

- [ ] **Passo 1: escrever os testes**

`tests/test_dominio.py`:

```python
import pytest

from revisor_ia.dominio import ChaveChamado, ChaveInvalida


def test_chave_valida_gera_o_nome_do_agente():
    assert ChaveChamado("PROJ-12").nome_do_agente(1700000000) == "revisor-agente-proj-12-1700000000"


def test_nome_do_agente_aceita_o_papel_antes_da_chave():
    assert ChaveChamado("PROJ-50").nome_do_agente(7, "calibragem-") == "revisor-agente-calibragem-proj-50-7"


@pytest.mark.parametrize("texto", ["proj-1", "AB_C-1", "PROJ", "../x", "PROJ-1 ", "P-1"])
def test_chave_fora_do_padrao_nao_nasce(texto):
    with pytest.raises(ChaveInvalida):
        ChaveChamado(texto)


def test_chave_vira_texto():
    assert str(ChaveChamado("PROJ-1")) == "PROJ-1"
```

- [ ] **Passo 2: rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_dominio.py -q`
Esperado: erro de coleta `ModuleNotFoundError: No module named 'revisor_ia.dominio'`.

- [ ] **Passo 3: implementar**

`revisor_ia/dominio.py`:

```python
"""Tipos do domínio da revisão: chave do chamado, achados, vereditos da verificação e saída do agente."""
from dataclasses import dataclass

from .config import PADRAO_CHAVE, PREFIXO_AGENTE


class ChaveInvalida(ValueError):
    pass


@dataclass(frozen=True)
class ChaveChamado:
    texto: str

    def __post_init__(self) -> None:
        if not PADRAO_CHAVE.fullmatch(self.texto):
            raise ChaveInvalida(self.texto)

    def nome_do_agente(self, carimbo: int, papel: str = "") -> str:
        return f"{PREFIXO_AGENTE}{papel}{self.texto.lower()}-{carimbo}"

    def __str__(self) -> str:
        return self.texto
```

`dominio` importa de `config`, e `config` não importa `dominio`. Não há ciclo.

- [ ] **Passo 4: rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_dominio.py -q`
Esperado: 9 passed.

- [ ] **Passo 5: commit**

```bash
git add revisor_ia/dominio.py tests/test_dominio.py
git commit -m "refatoração: ChaveChamado valida a chave ao nascer e gera o nome do container do agente"
```

---

### Tarefa 3: `Achado`

**Arquivos:**
- Modificar: `revisor_ia/dominio.py`
- Modificar: `tests/test_dominio.py`

- [ ] **Passo 1: escrever os testes**

Em `tests/test_dominio.py`, troque o import e acrescente os testes:

```python
from conftest import achado

from revisor_ia.constantes import Gravidade
from revisor_ia.dominio import Achado, ChaveChamado, ChaveInvalida


def test_achado_vai_e_volta_de_dict():
    dados = achado("grave", arquivo="src/B.java", linha=3, problema="p", cenario="c", sugestao="s")
    convertido = Achado.de_dict(dados)
    assert convertido.gravidade is Gravidade.GRAVE
    assert convertido.para_dict() == dados and list(convertido.para_dict()) == list(dados)


def test_achado_para_dict_escreve_a_gravidade_como_texto():
    assert type(Achado.de_dict(achado("medio")).para_dict()["gravidade"]) is str
```

- [ ] **Passo 2: rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_dominio.py -q`
Esperado: `ImportError: cannot import name 'Achado'`.

- [ ] **Passo 3: implementar**

Em `revisor_ia/dominio.py`, troque os imports e acrescente a classe no fim:

```python
from dataclasses import dataclass

from .config import PADRAO_CHAVE, PREFIXO_AGENTE
from .constantes import Gravidade
```

```python
@dataclass(frozen=True)
class Achado:
    gravidade: Gravidade
    arquivo: str
    linha: int
    problema: str
    cenario: str
    sugestao: str

    @classmethod
    def de_dict(cls, dados: dict) -> "Achado":
        return cls(Gravidade(dados["gravidade"]), dados["arquivo"], dados["linha"], dados["problema"],
                   dados["cenario"], dados["sugestao"])

    def para_dict(self) -> dict:
        return {"gravidade": self.gravidade.value, "arquivo": self.arquivo, "linha": self.linha,
                "problema": self.problema, "cenario": self.cenario, "sugestao": self.sugestao}
```

`Achado` é registro puro: 6 campos, só `de_dict` e `para_dict`. Comportamento nele quebraria a regra 8, por isso as
regras ficam em `Achados`.

- [ ] **Passo 4: rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_dominio.py -q`
Esperado: 11 passed.

- [ ] **Passo 5: commit**

```bash
git add revisor_ia/dominio.py tests/test_dominio.py
git commit -m "refatoração: Achado é o registro imutável de um achado do agente, com conversão de e para dict"
```

---

### Tarefa 4: `Achados` filtra e rebaixa

**Arquivos:**
- Modificar: `revisor_ia/dominio.py`
- Modificar: `tests/test_dominio.py`

- [ ] **Passo 1: escrever os testes**

Acrescente `Achados` ao import de `revisor_ia.dominio` e os testes:

```python
def gravidades(achados):
    return [item["gravidade"] for item in achados.para_lista()]


def test_achados_vao_e_voltam_de_lista():
    lista = [achado("grave", problema="a"), achado("baixo", problema="b")]
    achados = Achados.de_lista(lista)
    assert achados.para_lista() == lista and len(achados) == 2
    assert [item.problema for item in achados] == ["a", "b"]


def test_achados_de_filtra_pela_gravidade():
    achados = Achados.de_lista([achado("grave", problema="1"), achado("medio"), achado("grave", problema="2")])
    assert [item["problema"] for item in achados.de_gravidade(Gravidade.GRAVE).para_lista()] == ["1", "2"]


def test_com_graves_rebaixados_so_mexe_nos_graves():
    achados = Achados.de_lista([achado("grave"), achado("medio"), achado("baixo")])
    assert gravidades(achados.com_graves_rebaixados()) == ["medio", "medio", "baixo"]


def test_rebaixa_so_o_grave_sem_arquivo_linha_ou_cenario():
    achados = Achados.de_lista([achado("grave", linha=0), achado("grave", cenario=" "), achado("grave", arquivo=""),
                                achado("grave"), achado("baixo", linha=0)])
    assert gravidades(achados.com_graves_sem_prova_rebaixados()) == ["medio", "medio", "medio", "grave", "baixo"]


def test_alvos_da_verificacao_sao_as_posicoes_dos_graves_e_medios():
    achados = Achados.de_lista([achado("baixo"), achado("grave"), achado("baixo"), achado("medio")])
    assert achados.alvos_da_verificacao() == (1, 3)


def test_verificaveis_mantem_graves_e_medios_na_ordem():
    achados = Achados.de_lista([achado("medio", problema="m"), achado("baixo"), achado("grave", problema="g")])
    assert [item["problema"] for item in achados.verificaveis().para_lista()] == ["m", "g"]


def test_para_verificacao_numera_os_alvos_em_ordem():
    achados = Achados.de_lista([achado("baixo"), achado("grave", problema="g"), achado("medio", problema="m")])
    numerados = achados.para_verificacao((1, 2))
    assert [(numero, dados["problema"]) for numero, dados in numerados] == [(0, "g"), (1, "m")]


def test_achados_nao_mudam_quando_rebaixados():
    achados = Achados.de_lista([achado("grave")])
    achados.com_graves_rebaixados()
    assert gravidades(achados) == ["grave"]
```

`test_achados_de_filtra_pela_gravidade` é o caso de `tests/test_util.py` com o mesmo nome. A cópia de `test_util.py`
sai na tarefa 11, junto com `util.achados_de`.

- [ ] **Passo 2: rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_dominio.py -q`
Esperado: `ImportError: cannot import name 'Achados'`.

- [ ] **Passo 3: implementar**

Em `revisor_ia/dominio.py`, troque os imports:

```python
from dataclasses import dataclass, replace
from typing import Iterator

from .config import PADRAO_CHAVE, PREFIXO_AGENTE
from .constantes import GRAVIDADES_VERIFICADAS, Gravidade
```

E acrescente no fim:

```python
def _rebaixado(achado: Achado) -> Achado:
    return replace(achado, gravidade=Gravidade.MEDIO)


def _grave_sem_prova(achado: Achado) -> bool:
    provado = bool(achado.arquivo.strip() and achado.linha > 0 and achado.cenario.strip())
    return achado.gravidade == Gravidade.GRAVE and not provado


@dataclass(frozen=True)
class Achados:
    itens: tuple[Achado, ...] = ()

    @classmethod
    def de_lista(cls, dados: list[dict]) -> "Achados":
        return cls(tuple(Achado.de_dict(item) for item in dados))

    def para_lista(self) -> list[dict]:
        return [achado.para_dict() for achado in self.itens]

    def para_verificacao(self, alvos: tuple[int, ...]) -> list[tuple[int, dict]]:
        return [(numero, self.itens[posicao].para_dict()) for numero, posicao in enumerate(alvos)]

    def __len__(self) -> int:
        return len(self.itens)

    def __iter__(self) -> Iterator[Achado]:
        return iter(self.itens)

    def de_gravidade(self, gravidade: Gravidade) -> "Achados":
        return Achados(tuple(achado for achado in self.itens if achado.gravidade == gravidade))

    def verificaveis(self) -> "Achados":
        return Achados(tuple(achado for achado in self.itens if achado.gravidade in GRAVIDADES_VERIFICADAS))

    def alvos_da_verificacao(self) -> tuple[int, ...]:
        return tuple(posicao for posicao, achado in enumerate(self.itens)
                     if achado.gravidade in GRAVIDADES_VERIFICADAS)

    def com_graves_rebaixados(self) -> "Achados":
        return Achados(tuple(_rebaixado(a) if a.gravidade == Gravidade.GRAVE else a for a in self.itens))

    def com_graves_sem_prova_rebaixados(self) -> "Achados":
        return Achados(tuple(_rebaixado(a) if _grave_sem_prova(a) else a for a in self.itens))
```

A prova é a mesma de `revisor._provado`: arquivo e cenário não vazios depois do `strip()`, e linha maior que zero.

- [ ] **Passo 4: rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_dominio.py -q`
Esperado: 19 passed.

- [ ] **Passo 5: commit**

```bash
git add revisor_ia/dominio.py tests/test_dominio.py
git commit -m "refatoração: Achados filtra por gravidade, rebaixa graves e aponta os alvos da verificação"
```

---

### Tarefa 5: `Veredito` e `Vereditos`

**Arquivos:**
- Modificar: `revisor_ia/constantes.py`
- Modificar: `revisor_ia/dominio.py`
- Modificar: `tests/test_dominio.py`

- [ ] **Passo 1: escrever os testes**

Acrescente `Vereditos` ao import de `revisor_ia.dominio`, `Veredito` ao de `revisor_ia.constantes`, e os testes:

```python
def vereditos(*itens):
    return Vereditos.de_verificacoes([{"indice": indice, "veredito": veredito, "motivo": "src/A.java:10"}
                                      for indice, veredito in itens])


def test_veredito_do_alvo_e_o_do_agente():
    assert vereditos((0, "refutado")).do_alvo(0) is Veredito.REFUTADO


def test_alvo_sem_veredito_vale_plausivel():
    assert vereditos().do_alvo(0) is Veredito.PLAUSIVEL


def test_fora_dos_alvos_o_achado_fica_como_esta():
    assert vereditos((0, "refutado")).do_alvo(None) is Veredito.CONFIRMADO


@pytest.mark.parametrize("itens, esperado", [
    (((0, "refutado"), (0, "confirmado")), Veredito.PLAUSIVEL),
    (((0, "refutado"), (0, "refutado")), Veredito.REFUTADO),
    (((0, "plausivel"), (0, "confirmado"), (0, "confirmado")), Veredito.PLAUSIVEL),
])
def test_veredito_repetido(itens, esperado):
    assert vereditos(*itens).do_alvo(0) is esperado


def test_cobre_so_com_todos_os_indices_no_intervalo():
    assert vereditos((0, "refutado"), (1, "confirmado")).cobre(2)
    assert not vereditos((0, "refutado"), (2, "confirmado")).cobre(2)
    assert vereditos().cobre(0)
```

- [ ] **Passo 2: rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_dominio.py -q`
Esperado: `ImportError: cannot import name 'Veredito'`.

- [ ] **Passo 3: implementar**

Em `revisor_ia/constantes.py`, depois de `SituacaoVerificacao`:

```python
class Veredito(StrEnum):
    CONFIRMADO = "confirmado"
    PLAUSIVEL = "plausivel"
    REFUTADO = "refutado"
```

Em `revisor_ia/dominio.py`, acrescente `Veredito` ao import de `.constantes` e, entre `_grave_sem_prova` e `Achados`:

```python
class Vereditos:
    """Vereditos do agente por índice de alvo. Fora dos alvos, o achado fica como está."""

    def __init__(self, por_indice: dict[int, Veredito]):
        self._por_indice = dict(por_indice)

    @classmethod
    def de_verificacoes(cls, verificacoes: list[dict]) -> "Vereditos":
        por_indice: dict[int, Veredito] = {}
        for verificacao in verificacoes:
            indice = verificacao["indice"]
            por_indice[indice] = _combinado(por_indice.get(indice), Veredito(verificacao["veredito"]))
        return cls(por_indice)

    def cobre(self, quantidade: int) -> bool:
        return all(indice in range(quantidade) for indice in self._por_indice)

    def do_alvo(self, numero: int | None) -> Veredito:
        if numero is None:
            return Veredito.CONFIRMADO
        return self._por_indice.get(numero, Veredito.PLAUSIVEL)


def _combinado(anterior: Veredito | None, novo: Veredito) -> Veredito:
    return novo if anterior in (None, novo) else Veredito.PLAUSIVEL
```

`_combinado` repete a regra de `aplicar_vereditos`: `veredito if vereditos.get(indice, veredito) == veredito else
"plausivel"`. `cobre` repete `any(v["indice"] not in range(len(alvos)) ...)`, negado.

- [ ] **Passo 4: rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_dominio.py -q`
Esperado: 26 passed.

- [ ] **Passo 5: commit**

```bash
git add revisor_ia/constantes.py revisor_ia/dominio.py tests/test_dominio.py
git commit -m "refatoração: Vereditos junta os vereditos do agente por índice e resolve repetidos e ausentes"
```

---

### Tarefa 6: `Achados.aplicar` e `DesfechoDaVerificacao`

**Arquivos:**
- Modificar: `revisor_ia/dominio.py`
- Modificar: `tests/test_dominio.py`

- [ ] **Passo 1: escrever os testes**

Acrescente `DesfechoDaVerificacao` ao import de `revisor_ia.dominio` e os testes:

```python
def test_aplicar_descarta_refutado_rebaixa_grave_plausivel_e_mantem_o_resto():
    achados = Achados.de_lista([achado("grave", problema="g-confirmado"), achado("baixo", problema="b"),
                                achado("grave", problema="g-plausivel"), achado("medio", problema="m-refutado")])
    alvos = achados.alvos_da_verificacao()
    desfecho = achados.aplicar(vereditos((0, "confirmado"), (1, "plausivel"), (2, "refutado")), alvos)
    assert [(item.problema, item.gravidade) for item in desfecho.achados] == \
           [("g-confirmado", "grave"), ("b", "baixo"), ("g-plausivel", "medio")]
    assert (desfecho.descartados, desfecho.rebaixados) == (1, 1)


def test_aplicar_medio_plausivel_continua_medio_e_nao_conta_rebaixado():
    achados = Achados.de_lista([achado("medio")])
    desfecho = achados.aplicar(vereditos((0, "plausivel")), (0,))
    assert desfecho == DesfechoDaVerificacao(achados, 0, 0)


def test_aplicar_grave_refutado_conta_como_descartado():
    desfecho = Achados.de_lista([achado("grave")]).aplicar(vereditos((0, "refutado")), (0,))
    assert desfecho == DesfechoDaVerificacao(Achados(), 1, 0)
```

- [ ] **Passo 2: rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_dominio.py -q`
Esperado: `ImportError: cannot import name 'DesfechoDaVerificacao'`.

- [ ] **Passo 3: implementar**

No fim da classe `Achados`:

```python
    def aplicar(self, vereditos: Vereditos, alvos: tuple[int, ...]) -> "DesfechoDaVerificacao":
        numero_de = {posicao: numero for numero, posicao in enumerate(alvos)}
        julgados = [(achado, vereditos.do_alvo(numero_de.get(posicao))) for posicao, achado in enumerate(self.itens)]
        mantidos = [_julgado(achado, veredito) for achado, veredito in julgados if veredito != Veredito.REFUTADO]
        resultantes = Achados(tuple(achado for achado, _ in mantidos))
        rebaixados = sum(rebaixou for _, rebaixou in mantidos)
        return DesfechoDaVerificacao(resultantes, len(julgados) - len(mantidos), rebaixados)
```

Depois da classe `Achados`:

```python
def _julgado(achado: Achado, veredito: Veredito) -> tuple[Achado, bool]:
    rebaixa = veredito == Veredito.PLAUSIVEL and achado.gravidade == Gravidade.GRAVE
    return (_rebaixado(achado) if rebaixa else achado), rebaixa


@dataclass(frozen=True)
class DesfechoDaVerificacao:
    achados: Achados
    descartados: int
    rebaixados: int
```

- [ ] **Passo 4: rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_dominio.py -q`
Esperado: 29 passed.

- [ ] **Passo 5: commit**

```bash
git add revisor_ia/dominio.py tests/test_dominio.py
git commit -m "refatoração: Achados aplica os vereditos e devolve o desfecho com descartados e rebaixados"
```

---

### Tarefa 7: `SaidaRevisao`

**Arquivos:**
- Modificar: `revisor_ia/dominio.py`
- Modificar: `tests/test_dominio.py`

- [ ] **Passo 1: escrever os testes**

Acrescente `saida` ao import de `conftest`, `SaidaRevisao` ao de `revisor_ia.dominio`, e os testes:

```python
def test_saida_vai_e_volta_de_dict_na_mesma_ordem():
    dados = saida([achado("grave"), achado("baixo")], faltando=["f"], fora_do_escopo=["x"])
    convertida = SaidaRevisao.de_dict(dados)
    assert convertida.para_dict() == dados and list(convertida.para_dict()) == list(dados)


def test_saida_com_achados_na_primeira_chave_mantem_a_posicao():
    dados = {"achados": [achado("medio")], "resumo": "r"}
    assert list(SaidaRevisao.de_dict(dados).para_dict()) == ["achados", "resumo"]


def test_saida_sabe_se_tem_grave():
    assert SaidaRevisao.de_dict(saida([achado("medio"), achado("grave")])).tem_grave()
    assert not SaidaRevisao.de_dict(saida([achado("medio")])).tem_grave()


def test_com_achados_troca_so_os_achados():
    original = SaidaRevisao.de_dict(saida([achado("grave")], resumo="mantido"))
    nova = original.com_achados(Achados())
    assert nova.para_dict() == saida([], resumo="mantido")
    assert original.para_dict() == saida([achado("grave")], resumo="mantido")


def test_para_dict_devolve_objetos_novos_a_cada_chamada():
    convertida = SaidaRevisao.de_dict(saida([achado("grave")]))
    primeira = convertida.para_dict()
    primeira["achados"][0]["problema"] = "alterado"
    primeira["roteiro_qa"][0]["tela"] = "alterado"
    assert convertida.para_dict() == saida([achado("grave")])


def test_saidas_iguais_sao_iguais():
    assert SaidaRevisao.de_dict(saida([achado("grave")])) == SaidaRevisao.de_dict(saida([achado("grave")]))
```

- [ ] **Passo 2: rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_dominio.py -q`
Esperado: `ImportError: cannot import name 'SaidaRevisao'`.

- [ ] **Passo 3: implementar**

Em `revisor_ia/dominio.py`, acrescente `import json` no topo, antes de `from dataclasses ...`, e a classe no fim:

```python
@dataclass(frozen=True)
class SaidaRevisao:
    """Saída validada do agente. O resto do JSON fica como texto para ser imutável. A chave "achados" fica nele
    vazia, só para guardar a posição dela na ordem das chaves."""

    achados: Achados
    restante: str

    @classmethod
    def de_dict(cls, dados: dict) -> "SaidaRevisao":
        restante = json.dumps({**dados, "achados": []}, ensure_ascii=False)
        return cls(Achados.de_lista(dados["achados"]), restante)

    def para_dict(self) -> dict:
        dados: dict = json.loads(self.restante)
        dados["achados"] = self.achados.para_lista()
        return dados

    def tem_grave(self) -> bool:
        graves = self.achados.de_gravidade(Gravidade.GRAVE)
        return len(graves) > 0

    def com_achados(self, novos: Achados) -> "SaidaRevisao":
        return replace(self, achados=novos)
```

- [ ] **Passo 4: rodar e ver passar e conferir o módulo**

Run: `.venv/bin/python -m pytest tests/test_dominio.py -q && .venv/bin/ruff check revisor_ia/dominio.py && .venv/bin/mypy`
Esperado: 35 passed, `ruff` limpo, `mypy` sem nenhum erro em `revisor_ia/dominio.py` (os 20 antigos continuam).

- [ ] **Passo 5: commit**

```bash
git add revisor_ia/dominio.py tests/test_dominio.py
git commit -m "refatoração: SaidaRevisao guarda a saída do agente imutável e volta a dict na mesma ordem"
```

---

### Tarefa 8: `Metricas` e `RegistroRevisao` imutáveis

**Arquivos:**
- Modificar: `revisor_ia/modelos.py`
- Modificar: `revisor_ia/revisor.py:169-192` (`executar_agente`)
- Modificar: `revisor_ia/ciclo.py:167-168`
- Modificar: `revisor_ia/calibrar.py:75-76`
- Teste: `tests/test_dominio.py`

- [ ] **Passo 1: escrever os testes**

Em `tests/test_dominio.py`, acrescente `import dataclasses` no topo, `from revisor_ia.modelos import Metricas, RegistroRevisao`
e:

```python
def test_metricas_somam_campo_a_campo_sem_mudar_as_parcelas():
    primeira = Metricas(custo_usd=0.5, tokens_entrada=1, tokens_saida=2, cache_leitura=3, cache_gravacao=4, passos=5,
                        duracao_ms=6)
    segunda = Metricas(custo_usd=0.25, tokens_entrada=10, tokens_saida=20, cache_leitura=30, cache_gravacao=40,
                       passos=50, duracao_ms=60)
    assert primeira + segunda == Metricas(custo_usd=0.75, tokens_entrada=11, tokens_saida=22, cache_leitura=33,
                                          cache_gravacao=44, passos=55, duracao_ms=66)
    assert primeira.passos == 5


@pytest.mark.parametrize("objeto", [Metricas(), RegistroRevisao("PROJ-1", "d1", "ok")])
def test_metricas_e_registro_sao_imutaveis(objeto):
    with pytest.raises(dataclasses.FrozenInstanceError):
        objeto.resultado = "x"
```

- [ ] **Passo 2: rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_dominio.py -q`
Esperado: 3 falhas: `TypeError: unsupported operand type(s) for +` e duas `DID NOT RAISE FrozenInstanceError`.

- [ ] **Passo 3: implementar em `modelos.py`**

Troque `@dataclass` por `@dataclass(frozen=True)` em `Metricas` e em `RegistroRevisao`. Troque o método `somar` de
`Metricas` por:

```python
    def __add__(self, outra: "Metricas") -> "Metricas":
        return Metricas(
            custo_usd=self.custo_usd + outra.custo_usd,
            tokens_entrada=self.tokens_entrada + outra.tokens_entrada,
            tokens_saida=self.tokens_saida + outra.tokens_saida,
            cache_leitura=self.cache_leitura + outra.cache_leitura,
            cache_gravacao=self.cache_gravacao + outra.cache_gravacao,
            passos=self.passos + outra.passos,
            duracao_ms=self.duracao_ms + outra.duracao_ms,
        )
```

- [ ] **Passo 4: trocar quem chamava `somar`**

Em `revisor_ia/revisor.py`, `executar_agente`, as três somas:

```python
        except TetoPassos as erro:
            raise TetoPassos(total + erro.metricas) from None
        except FalhaRevisao as erro:
            total = total + erro.metricas
            motivo = str(erro)
```

```python
        return estruturada, total + metricas
```

(Some a linha `total.somar(metricas)` antes do `return`.)

Em `revisor_ia/ciclo.py`, `processar`, troque as duas linhas `contexto.metricas.somar(...)` por:

```python
        contexto.metricas = contexto.metricas + resultado.metricas + verificacao.metricas
```

Em `revisor_ia/calibrar.py`, `calibrar_chamado`, troque as duas linhas `metricas.somar(...)` por:

```python
            metricas = metricas + revisado.metricas + verificado.metricas
```

A ordem das parcelas é a mesma de hoje, começando do `Metricas()` zerado. A soma de `float` dá o mesmo valor.

- [ ] **Passo 5: conferir que ninguém mais muta**

Run: `grep -rn "\.somar(\|metricas\.[a-z_]* *[+-]\?= \|registro\.[a-z_]* *= " revisor_ia tests`
Esperado: nenhuma linha.

- [ ] **Passo 6: rodar a suíte inteira**

Run: `.venv/bin/python -m pytest -q`
Esperado: tudo passa, 376 testes ao todo: 334 de partida, 1 da tarefa 1 e 41 de `test_dominio.py` (38 do plano e 3
de borda pedidos pela revisão).

- [ ] **Passo 7: commit**

```bash
git add revisor_ia/modelos.py revisor_ia/revisor.py revisor_ia/ciclo.py revisor_ia/calibrar.py tests/test_dominio.py
git commit -m "refatoração: Metricas e RegistroRevisao ficam imutáveis e as métricas se somam com +

Metricas soma com __add__ em vez do somada(outra) da spec: com 7 campos, só um dunder mantém a isenção da regra 8."
```

---

### Tarefa 9: a saída circula como `SaidaRevisao`

Uma tarefa só, porque o tipo passa por todos os módulos: se `revisar` devolver `SaidaRevisao` e o `ciclo` não
converter, o publicador e o banco quebram. Os testes existentes são a rede: eles mudam só na construção e na leitura da
saída, nunca no caso conferido.

**Arquivos:**
- Modificar: `revisor_ia/modelos.py`, `revisor_ia/revisor.py`, `revisor_ia/verificador.py`, `revisor_ia/banco.py`,
  `revisor_ia/prompt.py`, `revisor_ia/ciclo.py`, `revisor_ia/calibrar.py`
- Modificar: `tests/conftest.py`, `tests/test_revisor.py`, `tests/test_verificador.py`, `tests/test_banco.py`,
  `tests/test_prompt.py`, `tests/test_ciclo.py`, `tests/test_calibrar.py`, `tests/test_relatorio.py`,
  `tests/test_vigia.py`

- [ ] **Passo 1: helper de teste**

Em `tests/conftest.py`, depois de `def saida(...)`:

```python
def saida_revisao(*args, **campos):
    return SaidaRevisao.de_dict(saida(*args, **campos))
```

E no topo: `from revisor_ia.dominio import SaidaRevisao`.

- [ ] **Passo 2: migrar os testes para o tipo novo (vermelho)**

Troque só a construção e a leitura da saída. Nenhum `assert` muda de caso.

`tests/test_revisor.py`, em `test_sucesso_devolve_metricas_e_rebaixa_grave_sem_prova`:

```python
    assert [a["gravidade"] for a in resultado.saida.para_dict()["achados"]] == ["medio", "medio", "medio", "grave"]
```

`tests/test_verificador.py`:
- import: `from revisor_ia.dominio import SaidaRevisao`;
- em `rodar`: `verificar(config_teste(), CHAMADO, PREPARO, SaidaRevisao.de_dict(resposta), "n", executar)`;
- depois de `rodar`, o helper:

  ```python
  def achados_do(resultado):
      return resultado.saida.para_dict()["achados"]
  ```

- troque todo `resultado.saida["achados"]` por `achados_do(resultado)` (9 ocorrências, nas linhas 37, 47, 60, 66, 77,
  84, 92, 108 e 113 de hoje). Confira com `grep -n 'saida\["achados"\]' tests/test_verificador.py`: sobra nenhuma;
- `test_saida_devolvida_nao_compartilha_dicionarios_com_a_recebida` fica:

  ```python
  def test_saida_devolvida_nao_compartilha_dicionarios_com_a_recebida():
      original = saida([achado("grave"), achado("baixo")])
      copia = copy.deepcopy(original)
      resultado, _ = rodar(original, resultado_cli(structured_output=vereditos((0, "confirmado"))))
      devolvida = resultado.saida.para_dict()
      devolvida["achados"][0]["problema"] = "alterado"
      devolvida["achados"][1]["problema"] = "alterado"
      devolvida["roteiro_qa"][0]["tela"] = "alterado"
      assert original == copia and resultado.saida.para_dict() != devolvida
  ```

`tests/test_banco.py`:
- import: `from conftest import achado, saida, saida_revisao`;
- em todo `RegistroRevisao(...)`, troque `saida=saida(` por `saida=saida_revisao(`, e o argumento posicional
  `saida([achado("medio")])` de `test_ultima_revisao_base_so_considera_as_que_rodaram` por
  `saida_revisao([achado("medio")])`;
- `assert anterior.saida["achados"][0]["gravidade"] == "medio"` vira
  `assert anterior.saida.para_dict()["achados"][0]["gravidade"] == "medio"`;
- no teste da tarefa 1, grave `saida=SaidaRevisao.de_dict(gravada)` (import de `revisor_ia.dominio`) e leia
  `lida = banco.ultima_revisao_base("PROJ-1").saida.para_dict()`. O resto do teste não muda.

`tests/test_relatorio.py` e `tests/test_vigia.py`: import de `saida_revisao` do `conftest` e, em todo
`RegistroRevisao(...)`, `saida=saida(` vira `saida=saida_revisao(`. Se `saida` deixar de ser usado no arquivo, tire-o do
import (o `ruff` acusa).

`tests/test_prompt.py`: nos três `RevisaoAnterior(...)` (linhas 46, 91 e 132 de hoje), o último argumento `saida(...)`
vira `saida_revisao(...)`. O `saida(...)` da linha 143, que valida o schema, fica como está.

`tests/test_ciclo.py`:
- import: `saida_revisao` do `conftest` e `from revisor_ia.dominio import SaidaRevisao`;
- `resultado_ok`:

  ```python
  def resultado_ok(resposta=None):
      return ResultadoRevisao(SaidaRevisao.de_dict(resposta or saida([achado("medio", problema="borda")])),
                              Metricas(custo_usd=0.5, passos=8))
  ```

- em `test_verificacao_que_refuta_o_grave_nao_devolve`: `ResultadoVerificacao(saida_revisao(), ...)` e
  `assert verificar.saidas_recebidas == [SaidaRevisao.de_dict(com_grave)]`.

`tests/test_calibrar.py`:
- import: `saida_revisao` do `conftest` e `from revisor_ia.dominio import SaidaRevisao`;
- todo `ResultadoRevisao(x, ...)` vira `ResultadoRevisao(SaidaRevisao.de_dict(x), ...)` (linhas 32, 89, 99, 112 e
  136 de hoje);
- `ResultadoVerificacao(saida(), ...)` da linha 33 vira `ResultadoVerificacao(saida_revisao(), ...)`;
- os `assert` que leem o JSON gravado (`gravado["saida_revisao"] == da_revisao` e afins) ficam como estão: o arquivo
  continua guardando `dict`.

Para achar o que sobrou: `grep -n "ResultadoRevisao(\|ResultadoVerificacao(\|RegistroRevisao(\|RevisaoAnterior(" tests/*.py`
e conferir se cada `saida` passada é `SaidaRevisao`.

- [ ] **Passo 3: rodar e ver falhar**

Run: `.venv/bin/python -m pytest -q`
Esperado: falhas como `TypeError: 'SaidaRevisao' object is not subscriptable` e `AttributeError: 'dict' object has no
attribute 'para_dict'`, em `test_revisor`, `test_verificador`, `test_banco`, `test_prompt`, `test_ciclo` e
`test_calibrar`.

- [ ] **Passo 4: `modelos.py`**

```python
from dataclasses import dataclass, field

from .dominio import SaidaRevisao
```

Em `RevisaoAnterior`: `saida: SaidaRevisao`. Em `RegistroRevisao`: `saida: SaidaRevisao | None = None`.

Confira que não há ciclo de import: `dominio` importa `config` e `constantes`, e nenhum dos dois importa `modelos`.

- [ ] **Passo 5: `banco.py`**

Import: `from .dominio import SaidaRevisao`.

Em `ultima_revisao_base`, o último argumento de `RevisaoAnterior(...)` vira
`SaidaRevisao.de_dict(json.loads(linha["saida_json"]))`.

Em `registrar_revisao`:

```python
        saida_json = None if registro.saida is None else json.dumps(registro.saida.para_dict(), ensure_ascii=False)
```

`graves()` lê o JSON cru e continua como está.

- [ ] **Passo 6: `revisor.py`**

- imports: sai `import copy`; `from .util import truncar` (sai `rebaixado`); `from .constantes import
  STATUS_HTTP_AUTENTICACAO, STATUS_HTTP_LIMITE` (sai `Gravidade`); entra `from .dominio import SaidaRevisao`;
- `ResultadoRevisao.saida: SaidaRevisao`;
- apague `rebaixar_graves_sem_prova` e `_provado`;
- `revisar` fica:

  ```python
  def revisar(config: Configuracao, prompt: str, nome: str, executar=executar_docker) -> ResultadoRevisao:
      estruturada, metricas = executar_agente(config, prompt, nome, SCHEMA_COMPACTO, VALIDADOR, executar)
      saida = SaidaRevisao.de_dict(estruturada)
      achados = saida.achados
      return ResultadoRevisao(saida.com_achados(achados.com_graves_sem_prova_rebaixados()), metricas)
  ```

- [ ] **Passo 7: `verificador.py`**

O arquivo inteiro fica:

```python
from dataclasses import dataclass

from .constantes import Gravidade, SituacaoVerificacao
from .dominio import SaidaRevisao, Vereditos
from .modelos import Chamado, Metricas
from .preparador import Preparo
from .prompt import montar_prompt_verificacao
from .revisor import FalhaRevisao, TetoPassos, carregar_schema, executar_agente, executar_docker

SCHEMA_VERIFICACAO_COMPACTO, VALIDADOR_VERIFICACAO = carregar_schema("schema_verificacao.json")


@dataclass
class ResultadoVerificacao:
    saida: SaidaRevisao
    metricas: Metricas
    situacao: str
    descartados: int = 0
    rebaixados: int = 0


def _falhou(saida: SaidaRevisao, metricas: Metricas) -> ResultadoVerificacao:
    achados = saida.achados
    graves = len(achados.de_gravidade(Gravidade.GRAVE))
    return ResultadoVerificacao(saida.com_achados(achados.com_graves_rebaixados()), metricas,
                                SituacaoVerificacao.FALHOU, rebaixados=graves)


def verificar(config, chamado: Chamado, preparo: Preparo, saida: SaidaRevisao, nome: str,
              executar=executar_docker) -> ResultadoVerificacao:
    achados = saida.achados
    quantidade = len(achados.verificaveis())
    if not quantidade:
        return ResultadoVerificacao(saida, Metricas(), SituacaoVerificacao.NAO_RODOU)
    prompt = montar_prompt_verificacao(chamado, preparo, achados.para_verificacao())
    try:
        estruturada, metricas = executar_agente(config, prompt, nome, SCHEMA_VERIFICACAO_COMPACTO,
                                                VALIDADOR_VERIFICACAO, executar)
    except (FalhaRevisao, TetoPassos) as erro:
        return _falhou(saida, erro.metricas)
    vereditos = Vereditos.de_verificacoes(estruturada["verificacoes"])
    if not vereditos.todos_no_intervalo(quantidade):
        return _falhou(saida, metricas)
    desfecho = achados.aplicar(vereditos)
    return ResultadoVerificacao(saida.com_achados(desfecho.achados), metricas, SituacaoVerificacao.OK,
                                desfecho.descartados, desfecho.rebaixados)
```

Somem `copy`, `aplicar_vereditos`, `_rebaixar_graves` e os imports `GRAVIDADES_VERIFICADAS`, `achados_de` e
`rebaixado`. `verificar` passa de 15 linhas, mas `verificador.py` só é migrado na fatia 2, quando `Verificador` vira
objeto.

- [ ] **Passo 8: `prompt.py`**

Em `montar_prompt`, troque a linha `achados = [a for a in anterior.saida.get(...) ...]` e o `partes.append(...)`
seguinte por:

```python
        achados = anterior.saida.achados
        verificaveis = achados.verificaveis()
        partes.append(INCREMENTAL.format(commit=commit_curto(preparo.base_incremento),
                                         achados=_neutralizar(json.dumps(verificaveis.para_lista(),
                                                                         ensure_ascii=False, indent=1))))
```

Se `GRAVIDADES_VERIFICADAS` deixar de ser usado em `prompt.py`, tire-o do import.

- [ ] **Passo 9: `ciclo.py`**

`_publicar` passa `dict` ao publicador e guarda o objeto no registro:

```python
    def _publicar(self, pendente, preparo, contexto, saida) -> None:
        try:
            resultado = publicador.publicar_revisao(self.jira, self.config, contexto, saida.para_dict())
```

O resto de `_publicar`, `_registrar` e `processar` já passa `saida` adiante sem olhar dentro. `anterior.saida`, no
caminho "nada mudou", agora é `SaidaRevisao`, como `verificacao.saida`.

- [ ] **Passo 10: `calibrar.py`**

Em `calibrar_chamado`, dentro do `with`:

```python
                revisado = revisar(config, prompt, nome)
                saida_revisao = revisado.saida.para_dict()
                if not _vazou(config, saida_revisao):
                    _gravar(dir_saida, arquivo, {
                        "chave": chave, "branch": preparo.branch, "commit": preparo.head,
                        "resultado": Resultado.PARCIAL, "saida_revisao": saida_revisao,
                        "metricas": vars(revisado.metricas)})
```

Depois do `with`, `extra = {"saida_revisao": saida_revisao, ...}` (o resto do `extra` não muda).

No fim da função:

```python
    saida_dict = None if saida is None else saida.para_dict()
    if saida_dict is not None and _vazou(config, saida_dict, extra["saida_revisao"]):
        resultado, saida, saida_dict = Resultado.CREDENCIAL, None, None
        extra["saida_revisao"] = None
    _registrar(banco, chave, preparo, resultado, saida, metricas)
    _gravar(dir_saida, arquivo, {"chave": chave, "branch": preparo.branch, "commit": preparo.head,
                                 "resultado": resultado, "saida": saida_dict, **extra, "metricas": vars(metricas)})
```

`vars()` funciona com dataclass frozen. `_registrar` recebe `SaidaRevisao | None`, e o banco converte.

- [ ] **Passo 11: rodar a suíte inteira e as ferramentas**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check . && .venv/bin/mypy`
Esperado: tudo passa; `ruff` limpo; `mypy` sem erro em `dominio.py`, `modelos.py`, `util.py` e `constantes.py`, e sem
erro novo nos demais (o de `verificador.py:34` some com `aplicar_vereditos`).

Se `test_saida_gravada_volta_igual_e_na_mesma_ordem` falhar, a conversão mudou o JSON gravado: corrija a conversão, não o
teste.

- [ ] **Passo 12: commit**

```bash
git add revisor_ia tests
git commit -m "refatoração: a saída do agente circula como SaidaRevisao e só vira dict no banco, no Jira e na calibragem

A conversão fica em revisor.revisar, não em interpretar, porque interpretar também lê a resposta da verificação.
Os deepcopy de revisor e verificador saem: SaidaRevisao é imutável e cada para_dict devolve objetos novos.
Achado.para_dict escreve as chaves na ordem do schema."
```

---

### Tarefa 10: nome do agente pela `ChaveChamado`

**Arquivos:**
- Modificar: `revisor_ia/ciclo.py:148`
- Modificar: `revisor_ia/calibrar.py:60`

Os testes já existem: `test_calibrar.py` confere `nomes[0].startswith(f"{PREFIXO_AGENTE}calibragem-proj-50-")` e
`RevisarQueQuebraNoPrimeiro`, em `test_ciclo.py`, depende de `"proj-1" in nome`. A tarefa é refatoração com rede.

- [ ] **Passo 1: `ciclo.py`**

```python
        nome = ChaveChamado(pendente.chave).nome_do_agente(int(time.time()))
```

Imports: `from .dominio import ChaveChamado`; tire `PREFIXO_AGENTE` do import de `.config`.

A chave já passou por `preparador.escolher_branch`, que recusa chave fora de `PADRAO_CHAVE` com `BranchNaoEncontrada`,
então `ChaveInvalida` não acontece aqui.

- [ ] **Passo 2: `calibrar.py`**

```python
        nome = ChaveChamado(chave).nome_do_agente(int(time.time()), "calibragem")
```

Imports: `from .dominio import ChaveChamado`; tire `PREFIXO_AGENTE` do import de `.config`. `head_da_branch`, na
primeira linha da função, já validou a chave pelo mesmo `escolher_branch`.

- [ ] **Passo 3: rodar**

Run: `.venv/bin/python -m pytest tests/test_ciclo.py tests/test_calibrar.py -q && .venv/bin/ruff check .`
Esperado: tudo passa; `ruff` limpo.

- [ ] **Passo 4: commit**

```bash
git add revisor_ia/ciclo.py revisor_ia/calibrar.py
git commit -m "refatoração: o nome do container do agente sai de ChaveChamado no ciclo e na calibragem

ChaveChamado.projeto() fica para a fatia 4: publicador.comentar recebe chaves não validadas, e criar ChaveChamado
ali recusaria a chave que hoje recebe o aviso de branch não encontrada."
```

---

### Tarefa 11: `util.py` perde `achados_de` e `rebaixado`

**Arquivos:**
- Modificar: `revisor_ia/util.py`
- Modificar: `revisor_ia/publicador.py`
- Modificar: `tests/test_util.py`

- [ ] **Passo 1: conferir quem ainda usa**

Run: `grep -rn "achados_de\|rebaixado" revisor_ia tests | grep -v "rebaixados\|_rebaixado"`
Esperado: só `revisor_ia/util.py`, `revisor_ia/publicador.py` e `tests/test_util.py`.

- [ ] **Passo 2: `publicador.py`**

Import: `from .util import commit_curto` (sai `achados_de`). Logo depois das constantes do módulo, antes de
`class FalhaComentario`:

```python
def _achados_de(saida: dict, gravidade: str) -> list[dict]:
    return [achado for achado in saida["achados"] if achado["gravidade"] == gravidade]
```

Troque as 4 chamadas `achados_de(` por `_achados_de(`. Confira com `grep -n "achados_de(" revisor_ia/publicador.py`:
sobram só as chamadas com `_`. O publicador recebe `dict` até a fatia 4, quando `ComentarioAdf` e `AnexoMarkdown`
passam a usar `Achados`.

- [ ] **Passo 3: `util.py`**

Apague `achados_de` e `rebaixado`. O import fica `from .constantes import LIMITE_MENSAGEM_ERRO, TAMANHO_COMMIT_CURTO`.

- [ ] **Passo 4: `tests/test_util.py`**

Apague `test_achados_de_filtra_pela_gravidade`, que agora existe em `tests/test_dominio.py` com o mesmo nome. Import:
`from revisor_ia.util import commit_curto, truncar`. `Gravidade` continua no import por causa de
`test_enums_valem_como_texto`.

- [ ] **Passo 5: rodar**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check .`
Esperado: tudo passa; `ruff` limpo.

- [ ] **Passo 6: commit**

```bash
git add revisor_ia/util.py revisor_ia/publicador.py tests/test_util.py
git commit -m "refatoração: util deixa de filtrar e rebaixar achados, que agora são regra de Achados

O filtro por gravidade fica privado no publicador até a fatia 4, que ainda recebe a saída como dict.
Teste movido: test_achados_de_filtra_pela_gravidade, de test_util.py para test_dominio.py."
```

---

### Tarefa 12: régua e fechamento da fatia

**Arquivos:**
- Modificar: `tests/test_calistenia.py:9`
- Modificar: `docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md` (seção "Estado")

- [ ] **Passo 1: pôr os módulos na régua**

```python
MODULOS_MIGRADOS = (
    "tests/calistenia.py",
    "revisor_ia/constantes.py",
    "revisor_ia/dominio.py",
    "revisor_ia/modelos.py",
    "revisor_ia/util.py",
)
```

- [ ] **Passo 2: rodar a régua**

Run: `.venv/bin/python -m pytest tests/test_calistenia.py -q`
Esperado: tudo passa. Se `dominio.py` ou `modelos.py` acusarem violação, corrija o código, não a lista.

- [ ] **Passo 3: verificação completa**

```bash
.venv/bin/ruff check .
.venv/bin/mypy
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest --collect-only -q | tail -1
grep -rn "deepcopy\|\.somar(\|achados_de\b\|rebaixar_graves\|aplicar_vereditos" revisor_ia
```

Esperado:
- `ruff` limpo;
- `mypy` sem erro em `constantes.py`, `dominio.py`, `modelos.py` e `util.py`, e no máximo os 19 erros antigos nos
  demais;
- `pytest` verde, com `375 tests collected`: 376 da tarefa 8, menos o teste movido de `test_util.py`;
- o `grep` não acha nada.

- [ ] **Passo 4: revisões da fatia**

Rode a revisão de conformidade contra a seção "Fatia 1" da spec e as "Decisões que ajustam a spec" deste plano, e a
revisão de qualidade com as regras 3, 5, 6 e 9 no código novo e no alterado. Corrija o que for achado, com teste, antes
do passo 5.

- [ ] **Passo 5: atualizar o estado na spec**

Na tabela "Estado" da spec, a linha da fatia 1 fica `| 1 | Domínio | feita e enviada ao GitHub | <hash do último
commit> | <contagem> |` e a da fatia 2 fica `próxima`. Atualize "Ponto de partida": `modelos.py` sai da tabela (0 e 0)
e o total de violações cai de 77 para 75. Na seção "Fatia 1: domínio", acrescente no início `Plano:
docs/superpowers/plans/2026-12-21-refatoracao-poo-fatia-1-dominio.md.` e as quatro decisões deste plano, uma linha cada.

- [ ] **Passo 6: commit e push**

```bash
git add tests/test_calistenia.py docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md
git commit -m "docs: spec registra a fatia 1 feita e os módulos de domínio entram na régua de calisthenics"
git push github refatoracao/poo-solid
```
