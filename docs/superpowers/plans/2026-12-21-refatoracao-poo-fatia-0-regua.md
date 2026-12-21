# Fatia 0: régua da refatoração. Plano de implementação

> **Para agentes:** SUB-SKILL OBRIGATÓRIA: use superpowers:subagent-driven-development (recomendado) ou
> superpowers:executing-plans para executar este plano tarefa por tarefa. Os passos usam caixas (`- [ ]`) para
> acompanhamento.

**Objetivo:** pôr no repositório a régua que as fatias 1 a 6 vão seguir: o `mypy.ini`, um verificador automático das
regras mecânicas de object calisthenics e o `CLAUDE.md` com TDD, as 9 regras e a fronteira de confiança.

**Arquitetura:** o verificador é um módulo de teste (`tests/calistenia.py`) que lê código com `ast` e devolve uma lista
de `Violacao`. O `tests/test_calistenia.py` testa o verificador com trechos de código e aplica ele aos módulos listados
em `MODULOS_MIGRADOS`. A lista começa só com o próprio verificador e cresce a cada fatia. Nenhum arquivo de
`revisor_ia/` muda nesta fatia.

**Tecnologias:** Python 3.12, `ast` da biblioteca padrão, pytest, ruff e mypy.

**Spec:** `docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md`, seções "Regras" e "Fatia 0".

---

## Contexto para quem executa

- Repositório: `/home/unika/repos/revisor-ia`, branch `refatoracao/poo-solid`. Rode tudo da raiz do repositório.
- Use sempre as ferramentas `Read`, `Edit` e `Write` para criar e alterar arquivos. Não escreva arquivos com `sed`,
  heredoc, `tee` ou `cat >`.
- `pytest.ini` tem `pythonpath = .` e `testpaths = tests`. `tests/` não tem `__init__.py`, então o pytest põe a pasta
  `tests/` no `sys.path` e um teste importa o verificador com `from calistenia import ...`, do mesmo jeito que os testes
  já usam o `conftest.py`.
- Antes desta fatia a suíte tem **290 testes** e o `ruff check .` passa limpo. Ao fim, a suíte tem **308**.
- Hoje `.venv/bin/mypy` sem argumentos falha com "Missing target". `.venv/bin/mypy revisor_ia` acusa 10 erros antigos
  em 7 arquivos. Esta fatia não corrige esses erros.
- Commits em português com acentos, no formato `<área>: <comportamento novo em uma frase>`. Áreas: `correção`,
  `refatoração`, `docs`, `ferramentas`. Todo commit termina com a linha
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Arquivos

| Arquivo | Ação | Responsabilidade |
|---|---|---|
| `mypy.ini` | criar | `.venv/bin/mypy` sem argumentos checa `revisor_ia` |
| `tests/calistenia.py` | criar | Verificador: código-fonte entra, lista de `Violacao` sai |
| `tests/test_calistenia.py` | criar | Testes do verificador e conferência dos módulos migrados |
| `CLAUDE.md` | criar | Régua para quem mexer no código: comandos, TDD, regras, convenções e fronteira de confiança |

## O que o verificador confere

| Regra da spec | Como confere | Limite |
|---|---|---|
| 7: tamanho de função | `end_lineno - lineno + 1` de cada `def`, da assinatura à última linha | até 15 linhas |
| 7: tamanho de classe | o mesmo cálculo para cada `class` | até 50 linhas |
| 2: sem `else` | `orelse` não vazio em `if`, `for`, `while` e `try`. `elif` conta como `else`; o ternário `a if c else b` não conta | nenhum |
| 1: um nível de indentação | profundidade de blocos (`if`, `for`, `while`, `with`, `try`, `match`) dentro de cada função. Uma função aninhada é conferida à parte | até 1 |
| 8: atributos de instância | nomes distintos atribuídos em `self.<nome>`, mais campos anotados no corpo da classe. Classe com `@dataclass(frozen=True)` fica de fora | até 2 |

As regras 3, 4, 5, 6 e 9 ficam para a revisão do PR.

---

### Tarefa 1: `mypy` roda sem argumentos

**Arquivos:**
- Criar: `mypy.ini`

- [ ] **Passo 1: confirmar o problema**

Rode: `.venv/bin/mypy`
Esperado: termina com `mypy: error: Missing target module, package, files, or command.`

- [ ] **Passo 2: criar `mypy.ini`**

```ini
[mypy]
python_version = 3.12
files = revisor_ia
warn_unused_ignores = True
warn_redundant_casts = True
warn_return_any = True
check_untyped_defs = True
```

- [ ] **Passo 3: conferir que o mypy roda**

Rode: `.venv/bin/mypy 2>&1 | tail -1`
Esperado: `Found 20 errors in 7 files (checked 17 source files)`. São os 10 erros antigos mais 10 `[no-any-return]`
que o `warn_return_any` passa a mostrar em `preparador.py`, `jira.py` e `publicador.py`. Ficam como estão: cada fatia
zera os do arquivo que tocar.

- [ ] **Passo 4: commit**

```bash
git add mypy.ini
git commit -m "ferramentas: o mypy roda sem argumentos e checa o pacote revisor_ia

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 2: o verificador acusa função e classe longas

**Arquivos:**
- Criar: `tests/test_calistenia.py`
- Criar: `tests/calistenia.py`

- [ ] **Passo 1: escrever os testes que falham**

Crie `tests/test_calistenia.py`:

```python
from calistenia import violacoes


def _funcao_de(linhas: int) -> str:
    return "def funcao():\n" + "    valor = 1\n" * (linhas - 1)


def _classe_de(linhas: int) -> str:
    return "class Classe:\n" + "    VALOR = 1\n" * (linhas - 1)


def _regras(codigo: str) -> list[str]:
    return [violacao.regra for violacao in violacoes(codigo)]


def test_funcao_de_15_linhas_passa():
    assert violacoes(_funcao_de(15)) == []


def test_funcao_de_16_linhas_acusa():
    assert _regras(_funcao_de(16)) == ["função funcao com 16 linhas"]


def test_classe_de_50_linhas_passa():
    assert violacoes(_classe_de(50)) == []


def test_classe_de_51_linhas_acusa():
    assert _regras(_classe_de(51)) == ["classe Classe com 51 linhas"]
```

- [ ] **Passo 2: rodar e ver falhar**

Rode: `.venv/bin/python -m pytest tests/test_calistenia.py -q`
Esperado: erro de coleta com `ModuleNotFoundError: No module named 'calistenia'`.

- [ ] **Passo 3: escrever o mínimo do verificador**

Crie `tests/calistenia.py`:

```python
"""Confere as regras mecânicas de object calisthenics: tamanho, indentação, else e atributos de instância."""
import ast
from dataclasses import dataclass
from pathlib import Path

LIMITE_LINHAS_DE_FUNCAO = 15
LIMITE_LINHAS_DE_CLASSE = 50
FUNCOES = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass(frozen=True)
class Violacao:
    linha: int
    regra: str


def violacoes(codigo: str) -> list[Violacao]:
    encontradas = []
    for no in ast.walk(ast.parse(codigo)):
        encontradas.extend(_violacoes_do_no(no))
    return sorted(encontradas, key=lambda violacao: violacao.linha)


def violacoes_do_arquivo(caminho: Path) -> list[Violacao]:
    return violacoes(caminho.read_text(encoding="utf-8"))


def _violacoes_do_no(no: ast.AST) -> list[Violacao]:
    if isinstance(no, FUNCOES):
        return _violacoes_da_funcao(no)
    if isinstance(no, ast.ClassDef):
        return _violacoes_da_classe(no)
    return []


def _violacoes_da_funcao(funcao: ast.FunctionDef | ast.AsyncFunctionDef) -> list[Violacao]:
    encontradas = []
    if _linhas(funcao) > LIMITE_LINHAS_DE_FUNCAO:
        encontradas.append(Violacao(funcao.lineno, f"função {funcao.name} com {_linhas(funcao)} linhas"))
    return encontradas


def _violacoes_da_classe(classe: ast.ClassDef) -> list[Violacao]:
    encontradas = []
    if _linhas(classe) > LIMITE_LINHAS_DE_CLASSE:
        encontradas.append(Violacao(classe.lineno, f"classe {classe.name} com {_linhas(classe)} linhas"))
    return encontradas


def _linhas(no: ast.stmt) -> int:
    return (no.end_lineno or no.lineno) - no.lineno + 1
```

- [ ] **Passo 4: rodar e ver passar**

Rode: `.venv/bin/python -m pytest tests/test_calistenia.py -q`
Esperado: `4 passed`.

- [ ] **Passo 5: lint e tipos**

Rode: `.venv/bin/ruff check tests/calistenia.py tests/test_calistenia.py && .venv/bin/mypy tests/calistenia.py`
Esperado: `All checks passed!` e `Success: no issues found in 1 source file`.

- [ ] **Passo 6: commit**

```bash
git add tests/calistenia.py tests/test_calistenia.py
git commit -m "ferramentas: o verificador de calisthenics acusa função acima de 15 linhas e classe acima de 50

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 3: o verificador acusa `else` e mais de um nível de indentação

**Arquivos:**
- Alterar: `tests/test_calistenia.py`
- Alterar: `tests/calistenia.py`

- [ ] **Passo 1: escrever os testes que falham**

Em `tests/test_calistenia.py`, troque a linha de import do topo:

```python
from calistenia import violacoes
```

por:

```python
import textwrap

import pytest

from calistenia import violacoes
```

Logo depois do import, antes de `def _funcao_de`, adicione:

```python
def _codigo(texto: str) -> str:
    return textwrap.dedent(texto)


```

No fim do arquivo, adicione:

```python
@pytest.mark.parametrize("bloco", [
    "if a:\n        pass\n    else:\n        pass",
    "if a:\n        pass\n    elif b:\n        pass",
    "for item in itens:\n        pass\n    else:\n        pass",
    "while a:\n        pass\n    else:\n        pass",
    "try:\n        pass\n    except Exception:\n        pass\n    else:\n        pass",
])
def test_else_acusa(bloco):
    assert "else" in _regras(f"def funcao():\n    {bloco}\n")


def test_ternario_nao_conta_como_else():
    assert violacoes("def funcao(a):\n    return 1 if a else 2\n") == []


def test_bloco_dentro_de_bloco_acusa():
    codigo = _codigo("""
        def funcao(itens):
            for item in itens:
                if item:
                    return item
    """)
    assert _regras(codigo) == ["função funcao com mais de um nível de indentação"]


def test_blocos_em_sequencia_passam():
    codigo = _codigo("""
        def funcao(a, b):
            if a:
                return 1
            with abrir() as arquivo:
                arquivo.ler()
            try:
                b()
            except ValueError:
                return 2
    """)
    assert violacoes(codigo) == []


def test_funcao_aninhada_conta_a_parte():
    codigo = _codigo("""
        def externa(itens):
            def interna(item):
                if item:
                    return item
            return [interna(item) for item in itens]
    """)
    assert violacoes(codigo) == []
```

- [ ] **Passo 2: rodar e ver falhar**

Rode: `.venv/bin/python -m pytest tests/test_calistenia.py -q`
Esperado: `6 failed, 7 passed`. Falham os 5 casos de `test_else_acusa` e o `test_bloco_dentro_de_bloco_acusa`,
porque o verificador ainda não olha `else` nem indentação.

- [ ] **Passo 3: implementar**

Em `tests/calistenia.py`, troque:

```python
FUNCOES = (ast.FunctionDef, ast.AsyncFunctionDef)
```

por:

```python
FUNCOES = (ast.FunctionDef, ast.AsyncFunctionDef)
COM_ELSE = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.TryStar)
BLOCOS = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, ast.TryStar, ast.Match)
```

Em `_violacoes_do_no`, troque:

```python
    if isinstance(no, ast.ClassDef):
        return _violacoes_da_classe(no)
    return []
```

por:

```python
    if isinstance(no, ast.ClassDef):
        return _violacoes_da_classe(no)
    if isinstance(no, COM_ELSE) and no.orelse:
        return [Violacao(no.lineno, "else")]
    return []
```

Em `_violacoes_da_funcao`, troque:

```python
        encontradas.append(Violacao(funcao.lineno, f"função {funcao.name} com {_linhas(funcao)} linhas"))
    return encontradas
```

por:

```python
        encontradas.append(Violacao(funcao.lineno, f"função {funcao.name} com {_linhas(funcao)} linhas"))
    if _profundidade(funcao.body) > 1:
        encontradas.append(Violacao(funcao.lineno, f"função {funcao.name} com mais de um nível de indentação"))
    return encontradas
```

No fim do arquivo, adicione:

```python
def _profundidade(corpo: list[ast.stmt]) -> int:
    return max((_profundidade_do_comando(comando) for comando in corpo), default=0)


def _profundidade_do_comando(comando: ast.stmt) -> int:
    if not isinstance(comando, BLOCOS):
        return 0
    return 1 + _profundidade(_corpos(comando))


def _corpos(bloco: ast.stmt) -> list[ast.stmt]:
    corpos = [*getattr(bloco, "body", []), *getattr(bloco, "finalbody", [])]
    for tratador in getattr(bloco, "handlers", []):
        corpos.extend(tratador.body)
    for caso in getattr(bloco, "cases", []):
        corpos.extend(caso.body)
    return corpos
```

O `orelse` fica de fora de `_corpos` de propósito. O `else` já é acusado pela própria regra, e contar o `elif` como
nível a mais acusaria a mesma linha duas vezes.

- [ ] **Passo 4: rodar e ver passar**

Rode: `.venv/bin/python -m pytest tests/test_calistenia.py -q`
Esperado: `13 passed`.

- [ ] **Passo 5: lint e tipos**

Rode: `.venv/bin/ruff check tests/calistenia.py tests/test_calistenia.py && .venv/bin/mypy tests/calistenia.py`
Esperado: `All checks passed!` e `Success: no issues found in 1 source file`.

- [ ] **Passo 6: commit**

```bash
git add tests/calistenia.py tests/test_calistenia.py
git commit -m "ferramentas: o verificador de calisthenics acusa else e mais de um nível de indentação

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 4: o verificador acusa mais de 2 atributos de instância

**Arquivos:**
- Alterar: `tests/test_calistenia.py`
- Alterar: `tests/calistenia.py`

- [ ] **Passo 1: escrever os testes que falham**

No fim de `tests/test_calistenia.py`, adicione:

```python
def test_tres_atributos_de_instancia_acusam():
    codigo = _codigo("""
        class Servico:
            def __init__(self, a, b, c):
                self.a = a
                self.b = b
                self.c = c
    """)
    assert _regras(codigo) == ["classe Servico com 3 atributos: a, b, c"]


def test_dois_atributos_de_instancia_passam():
    codigo = _codigo("""
        class Servico:
            def __init__(self, a, b):
                self.a = a
                self.b = b
    """)
    assert violacoes(codigo) == []


def test_dataclass_frozen_fica_fora_do_limite_de_atributos():
    codigo = _codigo("""
        @dataclass(frozen=True)
        class Registro:
            a: int
            b: int
            c: int
    """)
    assert violacoes(codigo) == []


def test_dataclass_mutavel_entra_no_limite_de_atributos():
    codigo = _codigo("""
        @dataclass
        class Registro:
            a: int
            b: int
            c: int
    """)
    assert _regras(codigo) == ["classe Registro com 3 atributos: a, b, c"]
```

- [ ] **Passo 2: rodar e ver falhar**

Rode: `.venv/bin/python -m pytest tests/test_calistenia.py -q`
Esperado: `2 failed, 15 passed`. Falham `test_tres_atributos_de_instancia_acusam` e
`test_dataclass_mutavel_entra_no_limite_de_atributos`.

- [ ] **Passo 3: implementar**

Em `tests/calistenia.py`, troque:

```python
from pathlib import Path

LIMITE_LINHAS_DE_FUNCAO = 15
LIMITE_LINHAS_DE_CLASSE = 50
```

por:

```python
from pathlib import Path
from typing import TypeGuard

LIMITE_LINHAS_DE_FUNCAO = 15
LIMITE_LINHAS_DE_CLASSE = 50
LIMITE_ATRIBUTOS_DE_INSTANCIA = 2
```

Em `_violacoes_da_classe`, troque:

```python
        encontradas.append(Violacao(classe.lineno, f"classe {classe.name} com {_linhas(classe)} linhas"))
    return encontradas
```

por:

```python
        encontradas.append(Violacao(classe.lineno, f"classe {classe.name} com {_linhas(classe)} linhas"))
    atributos = _atributos_de_instancia(classe)
    if len(atributos) > LIMITE_ATRIBUTOS_DE_INSTANCIA and not _registro_imutavel(classe):
        nomes = ", ".join(sorted(atributos))
        encontradas.append(Violacao(classe.lineno, f"classe {classe.name} com {len(atributos)} atributos: {nomes}"))
    return encontradas
```

No fim do arquivo, adicione:

```python
def _atributos_de_instancia(classe: ast.ClassDef) -> set[str]:
    em_self = {alvo.attr for no in ast.walk(classe) for alvo in _alvos(no) if _eh_de_self(alvo)}
    campos = {no.target.id for no in classe.body if isinstance(no, ast.AnnAssign) and isinstance(no.target, ast.Name)}
    return em_self | campos


def _alvos(no: ast.AST) -> list[ast.expr]:
    if isinstance(no, ast.Assign):
        return no.targets
    if isinstance(no, (ast.AnnAssign, ast.AugAssign)):
        return [no.target]
    return []


def _eh_de_self(alvo: ast.expr) -> TypeGuard[ast.Attribute]:
    return isinstance(alvo, ast.Attribute) and isinstance(alvo.value, ast.Name) and alvo.value.id == "self"


def _registro_imutavel(classe: ast.ClassDef) -> bool:
    return any(_eh_dataclass_frozen(decorador) for decorador in classe.decorator_list)


def _eh_dataclass_frozen(decorador: ast.expr) -> bool:
    if not isinstance(decorador, ast.Call) or _nome(decorador.func) != "dataclass":
        return False
    return any(_eh_frozen_verdadeiro(argumento) for argumento in decorador.keywords)


def _eh_frozen_verdadeiro(argumento: ast.keyword) -> bool:
    return argumento.arg == "frozen" and isinstance(argumento.value, ast.Constant) and argumento.value.value is True


def _nome(expressao: ast.expr) -> str:
    return getattr(expressao, "id", getattr(expressao, "attr", ""))
```

`_nome` aceita tanto `@dataclass(...)` quanto `@dataclasses.dataclass(...)`. O `TypeGuard` em `_eh_de_self` é o que
deixa o mypy aceitar `alvo.attr` na compreensão de `_atributos_de_instancia`.

- [ ] **Passo 4: rodar e ver passar**

Rode: `.venv/bin/python -m pytest tests/test_calistenia.py -q`
Esperado: `17 passed`.

- [ ] **Passo 5: lint e tipos**

Rode: `.venv/bin/ruff check tests/calistenia.py tests/test_calistenia.py && .venv/bin/mypy tests/calistenia.py`
Esperado: `All checks passed!` e `Success: no issues found in 1 source file`.

- [ ] **Passo 6: commit**

```bash
git add tests/calistenia.py tests/test_calistenia.py
git commit -m "ferramentas: o verificador de calisthenics acusa classe com mais de 2 atributos de instância

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 5: a suíte confere os módulos migrados

A lista começa com o próprio verificador, que foi escrito dentro das regras. Assim o teste já roda de verdade desde a
fatia 0. Cada fatia seguinte acrescenta os módulos de `revisor_ia/` que migrou.

**Arquivos:**
- Alterar: `tests/test_calistenia.py`

- [ ] **Passo 1: escrever o teste**

Em `tests/test_calistenia.py`, troque:

```python
import textwrap

import pytest

from calistenia import violacoes
```

por:

```python
import textwrap
from pathlib import Path

import pytest

from calistenia import violacoes, violacoes_do_arquivo

RAIZ = Path(__file__).resolve().parent.parent
MODULOS_MIGRADOS = ("tests/calistenia.py",)
```

No fim do arquivo, adicione:

```python
@pytest.mark.parametrize("modulo", MODULOS_MIGRADOS)
def test_modulo_migrado_segue_as_regras(modulo):
    assert violacoes_do_arquivo(RAIZ / modulo) == []
```

- [ ] **Passo 2: provar que o teste pega violação**

Acrescente temporariamente `"revisor_ia/ciclo.py"` a `MODULOS_MIGRADOS` e rode:
`.venv/bin/python -m pytest tests/test_calistenia.py -q -k modulo_migrado`
Esperado: `1 failed, 1 passed`. A falha de `ciclo.py` lista 8 violações (por exemplo, `Ciclo.__init__` com 10
atributos). Depois **tire** `"revisor_ia/ciclo.py"` da lista.

- [ ] **Passo 3: rodar e ver passar**

Rode: `.venv/bin/python -m pytest tests/test_calistenia.py -q`
Esperado: `18 passed`.

- [ ] **Passo 4: commit**

```bash
git add tests/test_calistenia.py
git commit -m "ferramentas: a suíte confere as regras de calisthenics nos módulos já migrados

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 6: `CLAUDE.md` com a régua

**Arquivos:**
- Criar: `CLAUDE.md`

- [ ] **Passo 1: criar o arquivo**

Crie `CLAUDE.md` na raiz:

````markdown
# revisor-ia

Serviço que revisa chamados do Jira com `claude -p`: vigia o Jira, prepara o diff da branch, roda o agente em container,
publica no chamado e decide a devolução. Operação, variáveis e comandos de uso: `README.md`.

## Antes de concluir uma mudança

```bash
.venv/bin/ruff check .
.venv/bin/mypy
.venv/bin/python -m pytest -q
```

O CI roda `ruff` e `pytest`. O `mypy` é só local e ainda acusa erros antigos: deixe sem erro os arquivos que você
alterar e não corrija os outros na mesma mudança.

## Refatoração em curso

O código está sendo convertido para objetos em fatias: `docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md`.
Cada fatia tem o próprio plano em `docs/superpowers/plans/`. Comportamento não muda numa fatia de refatoração.

## Como implementar

Toda implementação, correção ou refatoração segue **TDD** e **object calisthenics**.

### TDD

1. **Vermelho:** escreva primeiro o teste do comportamento e rode. Ele precisa falhar pelo motivo esperado.
2. **Verde:** escreva o mínimo de código que faz o teste passar.
3. **Refatorar:** com tudo verde, aplique as regras abaixo e rode a suíte inteira de novo.

Um ciclo, um comportamento. Para corrigir um bug, comece por um teste que o reproduz.

### Object calisthenics

Valem para todo código novo ou alterado:

1. Um nível de indentação por função ou método. O que passar disso vira outra função.
2. Sem `else`: use retorno antecipado, guarda ou polimorfismo.
3. Primitivo com significado de domínio (chave do chamado, gravidade) vira tipo próprio.
4. Coleção com comportamento vira classe de primeira classe.
5. Um ponto por linha: converse com o objeto vizinho, não com o vizinho dele (Lei de Demeter).
6. Nomes por extenso, sem abreviação.
7. Entidades pequenas: classe com até 50 linhas, função com até 15, módulo com uma responsabilidade.
8. No máximo duas variáveis de instância por classe com comportamento.
9. Sem getters e setters: peça ao objeto que faça a tarefa, em vez de pedir os dados dele.

As regras 8 e 9 não valem para registros de dados `dataclass(frozen=True)` sem comportamento. Se uma regra brigar com a
clareza, siga a regra e explique a troca no commit.

As regras 1, 2, 7 e 8 são conferidas por `tests/test_calistenia.py` nos módulos de `MODULOS_MIGRADOS`. Ao terminar a
migração de um módulo, acrescente o módulo à lista. As outras regras ficam na revisão do PR.

## Convenções

- Código, identificadores, mensagens, docstrings e commits em português, com acentos.
- Commit: `<área>: <o que muda, em uma frase>`. Áreas em uso: `correção`, `refatoração`, `docs`, `ferramentas`. A frase
  descreve o comportamento novo, não o arquivo editado.
- Planos e specs ficam em `docs/superpowers/plans/` e `docs/superpowers/specs/`, com nome `AAAA-MM-DD-<tema>.md`.

## Fronteira de confiança

A branch revisada e o texto do chamado são dados hostis. Toda mudança preserva:

- o agente só lê a worktree, sem credenciais do Jira ou do repositório (`agente/Dockerfile`,
  `agente/settings-agente.json`);
- configuração ausente ou inválida cai no mais seguro: desligado, sombra, sem devolução;
- nenhuma saída de agente é publicada sem passar pela conferência de credenciais (`credencial_vazada` em
  `publicador.py`).

`orquestrador/Dockerfile` é a imagem do serviço (tem o socket do Docker); `agente/Dockerfile`, a do `claude -p`.
````

- [ ] **Passo 2: commit**

```bash
git add CLAUDE.md
git commit -m "docs: CLAUDE.md registra TDD, as regras de calisthenics e a fronteira de confiança para a refatoração

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 7: verificação final e PR

- [ ] **Passo 1: suíte inteira**

Rode: `.venv/bin/ruff check . && .venv/bin/python -m pytest -q 2>&1 | tail -1`
Esperado: `All checks passed!` e `308 passed`.

- [ ] **Passo 2: mypy**

Rode: `.venv/bin/mypy 2>&1 | tail -1 && .venv/bin/mypy tests/calistenia.py`
Esperado: `Found 20 errors in 7 files (checked 17 source files)`, os mesmos da Tarefa 1, e
`Success: no issues found in 1 source file`.

- [ ] **Passo 3: nenhum arquivo de `revisor_ia/` mudou**

Rode: `git diff --stat main -- revisor_ia/`
Esperado: saída vazia.

- [ ] **Passo 4: enviar a branch e abrir o PR**

```bash
git push -u github refatoracao/poo-solid
gh pr create --base main --title "ferramentas: régua da refatoração para objetos (fatia 0)" --body "$(cat <<'EOF'
## O que muda

Fatia 0 da refatoração para objetos (spec em `docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md`).
Nenhum arquivo de `revisor_ia/` muda.

- `mypy.ini`: `.venv/bin/mypy` roda sem argumentos e checa `revisor_ia`.
- `tests/calistenia.py`: verificador com `ast` das regras 1, 2, 7 e 8 de object calisthenics.
- `tests/test_calistenia.py`: 17 testes do verificador e a conferência dos módulos em `MODULOS_MIGRADOS`, que começa só
  com o próprio verificador.
- `CLAUDE.md`: comandos, TDD, as 9 regras com a exceção para `dataclass(frozen=True)`, convenções e fronteira de
  confiança.
- Spec e plano da fatia 0.

## Verificação

- `ruff check .` limpo.
- `pytest -q`: 308 testes passando (eram 290).
- `mypy`: 20 erros antigos em 7 arquivos de `revisor_ia` (10 deles são `[no-any-return]`, que o `warn_return_any`
  passa a mostrar); `tests/calistenia.py` sem erro.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
EOF
)"
```

Esperado: o comando imprime a URL do PR.
