# Fatia 3 da refatoração POO: preparo — plano de implementação

> **Para agentes:** sub-skill obrigatória: superpowers:subagent-driven-development (recomendada) ou
> superpowers:executing-plans, tarefa por tarefa. Os passos usam caixas (`- [ ]`) para acompanhamento.

**Objetivo:** trocar as funções soltas de `preparador.py` por `EscolhaDeBranch`, `DiffDaBranch`, `Worktree` e
`Preparador`, levar as exceções de branch para `erros.py` e deixar `preparador.py` sem violação da régua e sem erro do
`mypy`, sem mudar comportamento.

**Arquitetura:** `preparador.py` faz hoje cinco coisas. Cada uma vai para um módulo próprio:

- `git.py`: o `git` do clone (`Git`, `ErroGit`, `ambiente_git`, `garantir_clone`, `buscar`);
- `segredos.py`: os padrões de segredo (`Segredos`);
- `branch.py`: a escolha da branch (`EscolhaDeBranch`, `BranchEscolhida`, `Candidata`);
- `diff.py`: a leitura, o filtro, o corte e o mapa do diff (`DiffDaBranch`, `ArquivosDoDiff`, `ArquivoDiff`,
  `FiltroDaRevisao`, `Corte`);
- `worktree.py`: a worktree do agente (`Worktree`).

`preparador.py` fica só com o `Preparo` e o `Preparador`, que junta as quatro peças. A função `preparar` vira uma ponte
de uma linha até a fatia 6, porque o `test_ciclo.py` a substitui para simular um erro do git.

**Tecnologias:** Python 3.12, `dataclasses`, `subprocess`, `git`, `pytest`, `ruff`, `mypy`, verificador
`tests/calistenia.py`.

Spec: `docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md`, tabela "Fatias" e seção "Política de erros".

---

## Ponto de partida

Medido em `b3239d2`:

| Módulo | Violações da régua | Erros do `mypy` |
|---|---|---|
| `preparador.py` | 14: `ArquivoDiff` com 4 atributos, `Preparo` com 11, `escolher_branch` (2), `arquivos_do_diff` (2), o `else` de `arquivos_do_diff`, `cortar`, `preparar` com 18 linhas, `base_de_branch_mesclada`, o `else` de `_remover_config`, `limpar_config_da_branch`, `copiar_config_do_master` e `remover_segredos` | 5: 4 em `Git` (`run` com `**opcoes` e três `no-any-return`) e o `blocos` sem tipo em `arquivos_do_diff` |

`pytest --collect-only -q`: 420 testes. O `mypy` acusa 11 erros: os 5 acima e 6 antigos em `jira.py`. Os de `jira.py`
continuam lá no fim da fatia.

As violações de `ciclo.py` (8), `calibrar.py` (6) e `__main__.py` (4) não mudam: esta fatia só troca os imports e as
chamadas deles.

O código final desta fatia foi montado numa cópia do repositório antes de o plano ser escrito: 460 testes verdes,
`ruff` limpo, só os 6 erros de `jira.py` no `mypy` e os 6 módulos novos ou migrados sem violação. Depois, o plano foi
seguido ao pé da letra numa segunda cópia, a partir de `b3239d2`. Cada tarefa bateu com a contagem e o `mypy` da tabela
abaixo, e o resultado da Tarefa 8 ficou igual ao código final.

## Decisões que ajustam a spec

A spec manda seguir a regra e explicar a troca. Cada decisão entra no commit da tarefa em que aparece.

1. **`preparar` fica como ponte de uma linha até a fatia 6.** O `test_erro_do_git_num_chamado_nao_trava_o_seguinte`
   troca `preparador.preparar` com `monkeypatch`, e o `Ciclo` chama a função pelo módulo. A spec diz que o
   `test_ciclo.py` só muda no construtor do `Ciclo` na fatia 6. A ponte recebe `(git, chave, anterior, segredos)` e
   chama `Preparador(git, Segredos(segredos)).preparar(chave, anterior)`. As outras funções públicas somem, e o
   `Ciclo`, o `calibrar` e o `__main__` passam a usar os objetos.
2. **Cinco módulos novos em vez de um.** `preparador.py` tem cinco responsabilidades, e a regra 7 pede uma por
   módulo. Os quatro objetos da spec continuam sendo os de fora. Entram mais seis porque, sem eles, as classes da spec
   passariam de 2 atributos ou de 50 linhas:
   - `Segredos` (regra 4): a tupla de padrões com o `cobre(caminho)`;
   - `FiltroDaRevisao`: decide o que fica fora da revisão;
   - `ArquivosDoDiff` (regra 4): a lista de arquivos com o corte e o mapa;
   - `Corte`, `BranchEscolhida` e `Candidata`: registros que trocam as tuplas de hoje (regra 3).
3. **`DiffVazio` fica para a fatia 6.** Hoje ninguém levantaria a exceção: o `Ciclo` confere `preparo.vazio` e
   `preparo.modo`, e o `calibrar` grava `DIFF_VAZIO` com os campos do `Preparo`. Levantá-la no `Preparador` mudaria
   o fluxo dos dois, e quem decide o aviso é o `RevisaoDoChamado` da fatia 6. Criar a classe agora deixaria código
   morto.
4. **`BranchNaoEncontrada` e `BranchAmbigua` entram em `DesfechoSemRevisao` com `Metricas()` zeradas.** A mensagem não
   muda: `str(erro)` continua sendo a chave ou as branches separadas por vírgula. O `resultado` e a `mensagem()` ficam
   para a fatia 6, como em `TetoPassos` e `FalhaRevisao`.
5. **`Preparo` fica `frozen`, e `vazio` vira campo calculado no `__post_init__`.** Com isso, o `Preparo` vira registro
   isento da regra 8. Um `@property` tiraria a isenção. O campo tem `init=False, repr=False, compare=False`: quem monta
   um `Preparo` (`test_prompt.py`, `test_verificador.py`) passa os mesmos 11 argumentos de hoje. `campos_do_registro()`
   vira `para_registro()`, nome de conversão.
6. **`ArquivoDiff` vira registro puro.** `binario` e `fora_da_revisao(segredos)` vão para
   `FiltroDaRevisao.deixa_de_fora(arquivo)`. Com 4 campos, a regra 8 não deixa o `ArquivoDiff` ter comportamento.
7. **`ambiente_git`, `garantir_clone` e `buscar` continuam funções, agora em `git.py`.** São a montagem do clone,
   chamada pelo `__main__` e pelo `calibrar`, e não acusam violação. Viram objeto, se for o caso, na raiz de composição
   da fatia 6.
8. **`base_de_branch_mesclada` vira `Preparador.base_mesclada(head)`.** O `calibrar` monta a calibragem como hoje:
   escolhe a branch, acha a base e chama `preparar` com `base_forcada`. A branch continua sendo escolhida duas vezes,
   como no código atual.

Diferenças sem efeito no resultado:

- `cortados` soma o tamanho do que já cabe a cada arquivo, em vez de guardar um total.
- `fora` sai dos caminhos que não couberam. Os caminhos de um diff são únicos.
- `base_mesclada` usa `next` sobre um gerador e para no primeiro merge, como o `for` de hoje.
- `_remover_segredos` lista os segredos antes de apagar.

Os comandos `git` rodam na mesma ordem e com os mesmos argumentos.

## Mapa dos arquivos

| Arquivo | O que muda |
|---|---|
| `revisor_ia/erros.py` | ganha `BranchNaoEncontrada` e `BranchAmbigua` |
| `revisor_ia/git.py` | novo: `ErroGit`, `Git`, `ambiente_git`, `garantir_clone`, `buscar` |
| `revisor_ia/segredos.py` | novo: `Segredos`, `SEM_SEGREDOS` |
| `revisor_ia/branch.py` | novo: `Candidata`, `BranchEscolhida`, `EscolhaDeBranch` |
| `revisor_ia/diff.py` | novo: `ArquivoDiff`, `Corte`, `FiltroDaRevisao`, `ArquivosDoDiff`, `DiffDaBranch` |
| `revisor_ia/worktree.py` | novo: `Worktree` |
| `revisor_ia/preparador.py` | reescrito: `Preparo` frozen, `Preparador`, ponte `preparar` |
| `revisor_ia/ciclo.py`, `revisor_ia/calibrar.py`, `revisor_ia/__main__.py` | só imports e chamadas |
| `tests/test_git.py`, `tests/test_segredos.py`, `tests/test_branch.py`, `tests/test_diff.py`, `tests/test_worktree.py` | novos |
| `tests/test_preparador.py` | ganha a caracterização; perde 20 testes para os arquivos novos; o resto passa a usar o `Preparador` |
| `tests/test_erros.py` | ganha 2 testes |
| `tests/conftest.py` | importa `Git` de `git.py`; recebe `com_branch` e `branch_revisada` |
| `tests/test_calibrar.py`, `tests/test_ciclo.py` | só imports e alvos de `monkeypatch` |
| `tests/test_calistenia.py` | `MODULOS_MIGRADOS` ganha os 6 módulos |

## Contagem de testes esperada

| Depois da tarefa | Testes | De onde vem |
|---|---|---|
| início | 420 | |
| 1 | 434 | 14 de caracterização |
| 2 | 436 | 2 em `test_erros.py` |
| 3 | 437 | 6 testes movidos para `test_git.py`; `git.py` na régua |
| 4 | 438 | 6 casos movidos para `test_segredos.py`; `segredos.py` na régua |
| 5 | 442 | 3 em `test_branch.py`; `branch.py` na régua |
| 6 | 458 | 17 em `test_diff.py`, 2 deles movidos; `diff.py` na régua |
| 7 | 459 | 11 movidos para `test_worktree.py`; `worktree.py` na régua |
| 8 | 460 | `preparador.py` na régua |

O número nunca cai. Teste movido sai de `test_preparador.py` no mesmo passo em que entra no arquivo novo, com o mesmo
nome.

Os comandos de checagem rodam da raiz do repositório:

```bash
.venv/bin/ruff check .
.venv/bin/mypy
.venv/bin/python -m pytest -q
```

---

### Tarefa 1: caracterizar o preparo

Cerca de 15 minutos. Os testes fixam o comportamento atual que nenhum teste fixa hoje:

- o erro do `git` que falha;
- a quebra de linha universal do texto lido do `git`;
- o cabeçalho do token;
- o diff descasado do numstat;
- o corte no limite exato;
- o `vazio` e os campos do registro;
- os segredos passados à ponte `preparar`;
- a revisão anterior sem commit;
- a config executável e o symlink do master na worktree.

Eles passam logo de cara. Se algum falhar, o teste está errado, não o código.

**Arquivos:**
- Modificar: `tests/test_preparador.py`

- [ ] **Passo 1: acrescentar os testes no fim de `tests/test_preparador.py`**

```python


def test_git_que_falha_vira_erro_git_com_o_comando_e_o_stderr(tmp_path):
    git = preparador.Git(str(tmp_path))
    with pytest.raises(preparador.ErroGit, match=r"^git rev-parse --verify falhou: fatal: "):
        git("rev-parse", "--verify", "nada")
    with pytest.raises(preparador.ErroGit, match=r"^git cat-file blob falhou: fatal: "):
        git.bytes("cat-file", "blob", "nada")
    assert git.codigo("rev-parse", "--verify", "nada") != 0


def test_git_le_texto_com_quebra_de_linha_universal_e_bytes_sem_mexer(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.escrever_bytes("crlf.txt", b"um\r\ndois\r\n")
    repo.commit("crlf")
    repo.buscar()
    assert repo.git("show", "origin/master:crlf.txt") == "um\ndois\n"
    assert repo.git.bytes("show", "origin/master:crlf.txt") == b"um\r\ndois\r\n"


def test_ambiente_git_leva_o_token_no_cabecalho():
    assert preparador.ambiente_git("t0k3n") == {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.extraHeader",
                                                "GIT_CONFIG_VALUE_0": "Authorization: Bearer t0k3n"}


class GitDescasado:
    def __call__(self, *args):
        return "1\t0\tsrc/A.java\0" if "--numstat" in args else ""


def test_diff_e_numstat_descasados_viram_erro_git():
    with pytest.raises(preparador.ErroGit, match=r"^diff com 0 arquivos e numstat com 1 em a\.\.b$"):
        preparador.arquivos_do_diff(GitDescasado(), "a..b")


def test_corte_no_limite_exato_ainda_cabe():
    arquivo = preparador.ArquivoDiff("a", "1", "0", "x" * 10)
    assert preparador.cortar([arquivo], 10) == ("x" * 10, ["a"], [])


def preparo_teste(**campos):
    base = dict(branch="feature/PROJ-1", ignoradas=[], head="h" * 40, merge_base="m" * 40, modo="completa",
                base_incremento=None, diff="", enviados=[], fora=[], removidos=[], mapa="")
    base.update(campos)
    return preparador.Preparo(**base)


@pytest.mark.parametrize("campos, vazio", [
    ({}, True), ({"enviados": ["src/A.java"]}, False), ({"fora": ["src/A.java"]}, False),
    ({"removidos": ["package-lock.json"]}, True)])
def test_preparo_vazio_e_sem_enviados_e_sem_fora(campos, vazio):
    assert preparo_teste(**campos).vazio is vazio


def test_registro_leva_branch_commit_merge_base_e_modo():
    assert preparo_teste().campos_do_registro() == {"branch": "feature/PROJ-1", "commit": "h" * 40,
                                                    "merge_base": "m" * 40, "modo": "completa"}


def test_ponte_preparar_usa_os_segredos(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-65", {"config/app.properties": "x=1\n", "src/B.java": "class B {}\n"})
    preparo = preparador.preparar(repo.git, "PROJ-65", None, segredos=SEGREDOS)
    assert (preparo.enviados, preparo.removidos) == (["src/B.java"], ["config/app.properties"])


def test_anterior_sem_commit_volta_a_completa(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    anterior = RevisaoAnterior(1, "ok", primeira.branch, "", primeira.merge_base, saida_revisao())
    segunda = preparador.preparar(repo.git, "PROJ-20", anterior)
    assert (segunda.modo, segunda.base_incremento) == ("completa", None)


def test_worktree_copia_a_config_executavel_do_master_com_permissao_de_execucao(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.escrever(".claude/gancho.sh", "#!/bin/sh\n")
    os.chmod(repo.origem / ".claude/gancho.sh", 0o755)
    repo.commit("gancho")
    repo.buscar()
    caminho = tmp_path / "wt"
    with preparador.worktree(repo.git, repo.head("master"), str(caminho)):
        assert os.stat(caminho / ".claude/gancho.sh").st_mode & 0o777 == 0o755
        assert os.stat(caminho / ".claude/settings.json").st_mode & 0o111 == 0


def test_worktree_nao_copia_symlink_da_config_do_master(tmp_path):
    repo = RepoTeste(tmp_path)
    os.symlink("settings.json", repo.origem / ".claude/atalho.json")
    repo.commit("atalho")
    repo.buscar()
    caminho = tmp_path / "wt"
    with preparador.worktree(repo.git, repo.head("master"), str(caminho)):
        assert not os.path.lexists(caminho / ".claude/atalho.json")
        assert (caminho / ".claude/settings.json").exists()
```

- [ ] **Passo 2: rodar os testes novos**

Rode `.venv/bin/python -m pytest -q tests/test_preparador.py`.
Esperado: `63 passed`.

- [ ] **Passo 3: rodar as checagens**

Esperado: `ruff` limpo, `434 passed`.

- [ ] **Passo 4: commit**

```bash
git add tests/test_preparador.py
git commit -m "refatoração: testes fixam o erro do git, o corte no limite, o registro do preparo e a config do master na worktree" \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 2: exceções de branch em `erros.py`

Cerca de 10 minutos.

**Arquivos:**
- Modificar: `revisor_ia/erros.py`, `revisor_ia/preparador.py`, `revisor_ia/ciclo.py`, `revisor_ia/calibrar.py`
- Testes: `tests/test_erros.py`, `tests/test_calibrar.py`

- [ ] **Passo 1: escrever os testes**

Em `tests/test_erros.py`, troque o import

```python
from revisor_ia.erros import DesfechoSemRevisao, ErroDocker, FalhaRevisao, InterrompeCiclo, LimiteUso, TetoPassos
```

por

```python
from revisor_ia.erros import (BranchAmbigua, BranchNaoEncontrada, DesfechoSemRevisao, ErroDocker, FalhaRevisao,
                              InterrompeCiclo, LimiteUso, TetoPassos)
```

e acrescente no fim do arquivo:

```python


def test_branch_nao_encontrada_leva_a_chave_e_metricas_zeradas():
    erro = BranchNaoEncontrada("PROJ-1")
    assert isinstance(erro, DesfechoSemRevisao) and not isinstance(erro, InterrompeCiclo)
    assert (str(erro), erro.metricas) == ("PROJ-1", Metricas())


def test_branch_ambigua_leva_as_branches_e_as_junta_na_mensagem():
    erro = BranchAmbigua(["feature/PROJ-1", "bugfix/PROJ-1-x"])
    assert isinstance(erro, DesfechoSemRevisao) and not isinstance(erro, InterrompeCiclo)
    assert erro.branches == ["feature/PROJ-1", "bugfix/PROJ-1-x"]
    assert (str(erro), erro.metricas) == ("feature/PROJ-1, bugfix/PROJ-1-x", Metricas())
```

- [ ] **Passo 2: ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_erros.py`.
Esperado: erro de coleta, `ImportError: cannot import name 'BranchAmbigua' from 'revisor_ia.erros'`.

- [ ] **Passo 3: criar as exceções**

No fim de `revisor_ia/erros.py`, acrescente:

```python


class BranchNaoEncontrada(DesfechoSemRevisao):
    def __init__(self, chave: str):
        super().__init__(chave, Metricas())


class BranchAmbigua(DesfechoSemRevisao):
    def __init__(self, branches: list[str]):
        super().__init__(", ".join(branches), Metricas())
        self.branches = branches
```

- [ ] **Passo 4: tirar as classes antigas de `preparador.py`**

Em `revisor_ia/preparador.py`, apague as duas classes (com as linhas em branco depois delas):

```python
class BranchNaoEncontrada(Exception):
    pass


class BranchAmbigua(Exception):
    def __init__(self, branches: list[str]):
        super().__init__(", ".join(branches))
        self.branches = branches
```

e, logo abaixo da linha `from .config import DIR_WORKTREE, LIMITE_DIFF_CARACTERES, PADRAO_CHAVE`, acrescente

```python
from .erros import BranchAmbigua, BranchNaoEncontrada
```

- [ ] **Passo 5: chamadores usam `erros.py`**

Em `revisor_ia/ciclo.py`:
- troque `from .erros import ErroDocker, FalhaRevisao, LimiteUso, TetoPassos` por
  `from .erros import BranchAmbigua, BranchNaoEncontrada, ErroDocker, FalhaRevisao, LimiteUso, TetoPassos`;
- troque `except preparador.BranchNaoEncontrada:` por `except BranchNaoEncontrada:`;
- troque `except preparador.BranchAmbigua as erro:` por `except BranchAmbigua as erro:`.

Em `revisor_ia/calibrar.py`, faça as mesmas três trocas.

Em `tests/test_calibrar.py`, troque

```python
from revisor_ia.preparador import BranchAmbigua, BranchNaoEncontrada, ErroGit
```

por

```python
from revisor_ia.erros import BranchAmbigua, BranchNaoEncontrada
from revisor_ia.preparador import ErroGit
```

Em `tests/test_preparador.py`:
- abaixo de `from revisor_ia import preparador`, acrescente
  `from revisor_ia.erros import BranchAmbigua, BranchNaoEncontrada`;
- troque as 4 ocorrências de `preparador.BranchNaoEncontrada` por `BranchNaoEncontrada`;
- troque a ocorrência de `preparador.BranchAmbigua` por `BranchAmbigua`.

Sem isso, os 5 testes quebram na Tarefa 5, quando `preparador.py` deixa de importar as exceções.

- [ ] **Passo 6: rodar as checagens**

Esperado: `ruff` limpo, o `mypy` com os mesmos 11 erros, `436 passed`.

- [ ] **Passo 7: commit**

```bash
git add revisor_ia/erros.py revisor_ia/preparador.py revisor_ia/ciclo.py revisor_ia/calibrar.py \
  tests/test_erros.py tests/test_calibrar.py tests/test_preparador.py
git commit -m "refatoração: branch não encontrada e ambígua viram desfechos sem revisão em erros.py" \
  -m "Entram em DesfechoSemRevisao com Metricas() zeradas; a mensagem não muda. O resultado e a mensagem() ficam para a fatia 6, como em TetoPassos." \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 3: `git.py`

Cerca de 25 minutos. Esta tarefa zera os 4 erros do `mypy` em `Git`.

**Arquivos:**
- Criar: `revisor_ia/git.py`, `tests/test_git.py`
- Modificar: `revisor_ia/preparador.py`, `revisor_ia/ciclo.py`, `revisor_ia/calibrar.py`, `revisor_ia/__main__.py`
- Testes: `tests/test_preparador.py`, `tests/conftest.py`, `tests/test_calibrar.py`, `tests/test_ciclo.py`,
  `tests/test_calistenia.py`

- [ ] **Passo 1: criar `tests/test_git.py`**

Os 6 testes vêm de `tests/test_preparador.py`, com o mesmo nome. O de `garantir_clone` com worktree continua usando
`preparador.worktree` até a Tarefa 7.

```python
import os
import subprocess

import pytest

from conftest import RepoTeste
from revisor_ia import preparador
from revisor_ia.git import ErroGit, Git, ambiente_git, garantir_clone


def test_git_que_passa_do_timeout_vira_erro_git(tmp_path, monkeypatch):
    def estourar(*args, **kwargs):
        raise subprocess.TimeoutExpired("git", 1)

    monkeypatch.setattr(subprocess, "run", estourar)
    git = Git(str(tmp_path))
    with pytest.raises(ErroGit, match="passou de"):
        git("fetch", "--prune", "origin")
    with pytest.raises(ErroGit):
        git.codigo("merge-base", "a", "b")


def test_git_que_falha_vira_erro_git_com_o_comando_e_o_stderr(tmp_path):
    git = Git(str(tmp_path))
    with pytest.raises(ErroGit, match=r"^git rev-parse --verify falhou: fatal: "):
        git("rev-parse", "--verify", "nada")
    with pytest.raises(ErroGit, match=r"^git cat-file blob falhou: fatal: "):
        git.bytes("cat-file", "blob", "nada")
    assert git.codigo("rev-parse", "--verify", "nada") != 0


def test_git_le_texto_com_quebra_de_linha_universal_e_bytes_sem_mexer(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.escrever_bytes("crlf.txt", b"um\r\ndois\r\n")
    repo.commit("crlf")
    repo.buscar()
    assert repo.git("show", "origin/master:crlf.txt") == "um\ndois\n"
    assert repo.git.bytes("show", "origin/master:crlf.txt") == b"um\r\ndois\r\n"


def test_ambiente_git_leva_o_token_no_cabecalho():
    assert ambiente_git("t0k3n") == {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.extraHeader",
                                     "GIT_CONFIG_VALUE_0": "Authorization: Bearer t0k3n"}


def test_garantir_clone_desliga_symlinks_e_a_branch_vira_arquivo_de_texto(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-34")
    os.symlink("/etc/hostname", repo.origem / "src/a.txt")
    repo.commit("symlink")
    clone = tmp_path / "novo"
    garantir_clone(str(clone), str(repo.origem), {})
    git = Git(str(clone))
    caminho = tmp_path / "wt"
    with preparador.worktree(git, git("rev-parse", "origin/feature/PROJ-34").strip(), str(caminho)):
        assert not os.path.islink(caminho / "src/a.txt")
        assert (caminho / "src/a.txt").read_text(encoding="utf-8").strip() == "/etc/hostname"


def test_garantir_clone_em_clone_existente_desliga_symlinks_de_novo(tmp_path):
    repo = RepoTeste(tmp_path)
    assert repo.git.codigo("config", "--get", "core.symlinks") == 1
    garantir_clone(str(repo.clone), str(repo.origem), {})
    garantir_clone(str(repo.clone), str(repo.origem), {})
    assert repo.git("config", "--get", "core.symlinks").strip() == "false"
```

- [ ] **Passo 2: tirar os 6 testes de `tests/test_preparador.py`**

Apague de `tests/test_preparador.py` estes testes:

- `test_git_que_passa_do_timeout_vira_erro_git`;
- `test_garantir_clone_desliga_symlinks_e_a_branch_vira_arquivo_de_texto`;
- `test_garantir_clone_em_clone_existente_desliga_symlinks_de_novo`;
- `test_git_que_falha_vira_erro_git_com_o_comando_e_o_stderr`;
- `test_git_le_texto_com_quebra_de_linha_universal_e_bytes_sem_mexer`;
- `test_ambiente_git_leva_o_token_no_cabecalho`.

Apague também a linha `import subprocess`, que fica sem uso.

- [ ] **Passo 3: ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_git.py`.
Esperado: erro de coleta, `ModuleNotFoundError: No module named 'revisor_ia.git'`.

- [ ] **Passo 4: criar `revisor_ia/git.py`**

`_rodar` passa `encoding` e `errors` com `None` no modo binário, que é o mesmo que não passar. Com isso, o `mypy`
acha a sobrecarga de `subprocess.run`. O `cast` em `__call__` e `bytes` diz o tipo que o modo garante.

```python
"""O `git` do clone do serviço: roda os comandos e prepara o clone."""
import os
import subprocess
from collections.abc import Sequence
from typing import Any, cast

from .constantes import TIMEOUT_GIT_S
from .util import truncar


class ErroGit(Exception):
    pass


class Git:
    def __init__(self, diretorio: str, ambiente_extra: dict[str, str] | None = None):
        self.diretorio = diretorio
        self.ambiente = {**os.environ, "GIT_TERMINAL_PROMPT": "0", **(ambiente_extra or {})}

    def _rodar(self, args: Sequence[str], texto: bool = True) -> subprocess.CompletedProcess[Any]:
        codificacao, tratamento = ("utf-8", "replace") if texto else (None, None)
        try:
            return subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=self.diretorio,
                                  env=self.ambiente, capture_output=True, timeout=TIMEOUT_GIT_S,
                                  encoding=codificacao, errors=tratamento)
        except subprocess.TimeoutExpired:
            raise ErroGit(f"git {' '.join(args[:2])} passou de {TIMEOUT_GIT_S} s") from None

    def _exigir(self, args: Sequence[str], texto: bool = True) -> Any:
        resultado = self._rodar(args, texto)
        if resultado.returncode != 0:
            erro = resultado.stderr if texto else resultado.stderr.decode("utf-8", "replace")
            raise ErroGit(f"git {' '.join(args[:2])} falhou: {truncar(erro)}")
        return resultado.stdout

    def __call__(self, *args: str) -> str:
        return cast(str, self._exigir(args))

    def bytes(self, *args: str) -> bytes:
        return cast(bytes, self._exigir(args, texto=False))

    def codigo(self, *args: str) -> int:
        return self._rodar(args).returncode


def ambiente_git(token_bitbucket: str) -> dict[str, str]:
    return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.extraHeader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Bearer {token_bitbucket}"}


def garantir_clone(diretorio: str, url: str, ambiente_extra: dict[str, str]) -> None:
    if not os.path.isdir(os.path.join(diretorio, ".git")):
        Git("/", ambiente_extra)("clone", "--no-checkout", url, diretorio)
    Git(diretorio, ambiente_extra)("config", "core.symlinks", "false")


def buscar(git: Git) -> None:
    git("fetch", "--prune", "origin")
```

- [ ] **Passo 5: `preparador.py` importa de `git.py`**

Em `revisor_ia/preparador.py`, substitua o trecho que vai do início do arquivo até o fim de `def buscar` por:

```python
import fnmatch
import os
import re
import shutil
from contextlib import contextmanager
from dataclasses import dataclass

from .config import DIR_WORKTREE, LIMITE_DIFF_CARACTERES, PADRAO_CHAVE
from .erros import BranchAmbigua, BranchNaoEncontrada
from .git import ErroGit, Git
from .modelos import RevisaoAnterior
from .constantes import Modo

PREFIXOS = ("feature", "bugfix", "hotfix")
NOMES_FORA_DA_REVISAO = {"package-lock.json", "bun.lock", "cidades.txt"}
EXTENSOES_FORA_DA_REVISAO = (".jasper",)
OPCOES_DIFF = ("--no-renames", "--no-ext-diff", "--no-color")
MARCA_FORA = "  [fora do diff enviado: leia com Read]"
MARCA_FORA_DA_REVISAO = " [fora da revisão: binário ou gerado]"
ARQUIVOS_CONFIG_AGENTE = {"CLAUDE.md", "CLAUDE.local.md", ".mcp.json", "AGENTS.md"}
PASTA_CONFIG_AGENTE = ".claude"


def eh_segredo(caminho: str, padroes: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatchcase(caminho, padrao) for padrao in padroes)
```

Saem `ErroGit`, `Git`, `ambiente_git`, `garantir_clone`, `buscar` e os imports de `subprocess`, `truncar` e
`TIMEOUT_GIT_S`. O resto do arquivo, de `@dataclass(frozen=True)` / `class ArquivoDiff` até o fim, fica igual.

- [ ] **Passo 6: chamadores usam `git.py`**

Em `revisor_ia/ciclo.py`:
- abaixo da linha de `from .erros import ...`, acrescente `from .git import buscar`;
- troque `preparador.buscar(self.git)` por `buscar(self.git)`.

Em `revisor_ia/calibrar.py`:
- abaixo da linha de `from .erros import ...`, acrescente
  `from .git import ErroGit, Git, ambiente_git, buscar, garantir_clone`;
- troque `except (ErroJira, preparador.ErroGit) as erro:` por `except (ErroJira, ErroGit) as erro:`;
- troque `ambiente = preparador.ambiente_git(config.bitbucket_token)` por
  `ambiente = ambiente_git(config.bitbucket_token)`;
- troque `git = preparador.Git(DIR_CLONE, ambiente)` por `git = Git(DIR_CLONE, ambiente)`;
- troque `preparador.garantir_clone(DIR_CLONE, config.repo_url, ambiente)` por
  `garantir_clone(DIR_CLONE, config.repo_url, ambiente)`;
- troque `preparador.buscar(git)` por `buscar(git)`.

Em `revisor_ia/__main__.py`:
- apague `from . import preparador`;
- abaixo do import de `.config`, acrescente `from .git import Git, ambiente_git, garantir_clone`;
- troque `preparador.ambiente_git(` por `ambiente_git(`;
- troque `preparador.Git(DIR_CLONE, ambiente)` por `Git(DIR_CLONE, ambiente)`;
- troque `preparador.garantir_clone(` por `garantir_clone(`.

Em `tests/conftest.py`, troque `from revisor_ia.preparador import Git` por `from revisor_ia.git import Git`.

Em `tests/test_calibrar.py`:
- troque `from revisor_ia.preparador import ErroGit` por `from revisor_ia.git import ErroGit`;
- troque as três ocorrências de `monkeypatch.setattr(calibrar.preparador, ` por `monkeypatch.setattr(calibrar, `.

Em `tests/test_ciclo.py`, no `test_erro_do_git_num_chamado_nao_trava_o_seguinte`:
- abaixo de `from revisor_ia import preparador`, acrescente `from revisor_ia.git import ErroGit`;
- troque `raise preparador.ErroGit("git quebrou")` por `raise ErroGit("git quebrou")`;
- troque `with pytest.raises(preparador.ErroGit):` por `with pytest.raises(ErroGit):`.

- [ ] **Passo 7: `git.py` entra na régua**

Em `tests/test_calistenia.py`, acrescente `"revisor_ia/git.py",` no fim de `MODULOS_MIGRADOS`.

- [ ] **Passo 8: rodar as checagens**

Esperado: `ruff` limpo, `437 passed`, e o `mypy` com 7 erros: os 6 de `jira.py` e
`revisor_ia/preparador.py: error: Need type annotation for "blocos"`.

- [ ] **Passo 9: commit**

```bash
git add revisor_ia/git.py revisor_ia/preparador.py revisor_ia/ciclo.py revisor_ia/calibrar.py revisor_ia/__main__.py \
  tests/test_git.py tests/test_preparador.py tests/conftest.py tests/test_calibrar.py tests/test_ciclo.py \
  tests/test_calistenia.py
git commit -m "refatoração: o git do clone sai do preparador para git.py, com os tipos que o mypy pede" \
  -m "ambiente_git, garantir_clone e buscar continuam funções: são a montagem do clone e viram objeto, se for o caso, na raiz de composição da fatia 6." \
  -m "Testes movidos de test_preparador.py para test_git.py, com o mesmo nome: test_git_que_passa_do_timeout_vira_erro_git, test_git_que_falha_vira_erro_git_com_o_comando_e_o_stderr, test_git_le_texto_com_quebra_de_linha_universal_e_bytes_sem_mexer, test_ambiente_git_leva_o_token_no_cabecalho, test_garantir_clone_desliga_symlinks_e_a_branch_vira_arquivo_de_texto, test_garantir_clone_em_clone_existente_desliga_symlinks_de_novo." \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 4: `Segredos`

Cerca de 10 minutos.

**Arquivos:**
- Criar: `revisor_ia/segredos.py`, `tests/test_segredos.py`
- Modificar: `revisor_ia/preparador.py`
- Testes: `tests/test_preparador.py`, `tests/test_calistenia.py`

- [ ] **Passo 1: criar `tests/test_segredos.py`**

Os 3 testes vêm de `tests/test_preparador.py`, com o mesmo nome, reescritos contra `Segredos.cobre`.

```python
import pytest

from revisor_ia.segredos import SEM_SEGREDOS, Segredos

SEGREDOS = Segredos(("config/app.properties", "deploy/*/secret.yaml", "docs/senhas.txt"))


@pytest.mark.parametrize("caminho", ["deploy/prod/secret.yaml", "config/app.properties", "docs/senhas.txt"])
def test_eh_segredo(caminho):
    assert SEGREDOS.cobre(caminho)


@pytest.mark.parametrize("caminho", ["src/A.java", "config/outro.properties"])
def test_nao_eh_segredo(caminho):
    assert not SEGREDOS.cobre(caminho)


def test_sem_padroes_nada_eh_segredo():
    assert not SEM_SEGREDOS.cobre("config/app.properties")
```

- [ ] **Passo 2: tirar os 3 testes de `tests/test_preparador.py`**

Apague `test_eh_segredo`, `test_nao_eh_segredo` e `test_sem_padroes_nada_eh_segredo`, com os decoradores.

- [ ] **Passo 3: ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_segredos.py`.
Esperado: erro de coleta, `ModuleNotFoundError: No module named 'revisor_ia.segredos'`.

- [ ] **Passo 4: criar `revisor_ia/segredos.py`**

`SEM_SEGREDOS` existe porque o `ruff` (regra `B008`) não aceita chamada em valor padrão de parâmetro.

```python
"""Os padrões de arquivo de segredo, que ficam fora do diff e da worktree do agente."""
import fnmatch
from dataclasses import dataclass


@dataclass(frozen=True)
class Segredos:
    padroes: tuple[str, ...] = ()

    def cobre(self, caminho: str) -> bool:
        return any(fnmatch.fnmatchcase(caminho, padrao) for padrao in self.padroes)


SEM_SEGREDOS = Segredos()
```

- [ ] **Passo 5: `preparador.py` usa `Segredos`**

Em `revisor_ia/preparador.py`:
- apague a linha `import fnmatch`;
- apague a função `eh_segredo` (as duas linhas e as linhas em branco depois dela);
- abaixo de `from .modelos import RevisaoAnterior`, acrescente `from .segredos import Segredos`;
- em `ArquivoDiff.fora_da_revisao`, troque `eh_segredo(self.caminho, segredos)` por
  `Segredos(segredos).cobre(self.caminho)`;
- em `remover_segredos`, troque
  `if eh_segredo(os.path.relpath(destino, caminho).replace(os.sep, "/"), segredos):` por
  `if Segredos(segredos).cobre(os.path.relpath(destino, caminho).replace(os.sep, "/")):`.

- [ ] **Passo 6: `segredos.py` entra na régua**

Em `tests/test_calistenia.py`, acrescente `"revisor_ia/segredos.py",` no fim de `MODULOS_MIGRADOS`.

- [ ] **Passo 7: rodar as checagens**

Esperado: `ruff` limpo, o `mypy` com os mesmos 7 erros, `438 passed`.

- [ ] **Passo 8: commit**

```bash
git add revisor_ia/segredos.py revisor_ia/preparador.py tests/test_segredos.py tests/test_preparador.py \
  tests/test_calistenia.py
git commit -m "refatoração: os padrões de segredo viram a coleção Segredos, que diz se cobre um caminho" \
  -m "Testes movidos de test_preparador.py para test_segredos.py, com o mesmo nome: test_eh_segredo, test_nao_eh_segredo, test_sem_padroes_nada_eh_segredo." \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 5: `EscolhaDeBranch`

Cerca de 20 minutos.

**Arquivos:**
- Criar: `revisor_ia/branch.py`, `tests/test_branch.py`
- Modificar: `revisor_ia/preparador.py`, `revisor_ia/calibrar.py`
- Testes: `tests/conftest.py`, `tests/test_preparador.py`, `tests/test_calistenia.py`

- [ ] **Passo 1: `com_branch` vai para o `conftest.py`**

Em `tests/conftest.py`, logo depois do método `head` de `RepoTeste` (o fim da classe), acrescente:

```python


def com_branch(tmp_path, nome, arquivos, data=None):
    repo = RepoTeste(tmp_path)
    repo.branch(nome)
    for caminho, texto in arquivos.items():
        repo.escrever(caminho, texto)
    repo.commit(nome, data=data)
    repo.master()
    repo.buscar()
    return repo
```

Em `tests/test_preparador.py`, apague a função `com_branch` e troque
`from conftest import RepoTeste, _git, saida_revisao` por
`from conftest import RepoTeste, _git, com_branch, saida_revisao`.

- [ ] **Passo 2: criar `tests/test_branch.py`**

```python
import pytest

from conftest import RepoTeste, com_branch
from revisor_ia.branch import BranchEscolhida, EscolhaDeBranch
from revisor_ia.erros import BranchNaoEncontrada


def test_escolha_devolve_a_branch_sem_o_remoto_e_o_head(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-10", {"src/B.java": "class B {}\n"})
    assert EscolhaDeBranch(repo.git).escolher("PROJ-10") == BranchEscolhida(
        "feature/PROJ-10", [], repo.head("feature/PROJ-10"))


def test_escolha_lista_as_ignoradas_sem_o_remoto(tmp_path):
    repo = RepoTeste(tmp_path)
    for nome, data in (("hotfix/PROJ-11", "2026-12-10T10:00:00"), ("feature/PROJ-11", "2026-12-01T10:00:00")):
        repo.branch(nome)
        repo.escrever(f"src/{nome.split('/')[0]}.java", "x\n")
        repo.commit(nome, data=data)
        repo.master()
        repo.mesclar(nome)
    repo.buscar()
    escolhida = EscolhaDeBranch(repo.git).escolher("PROJ-11")
    assert (escolhida.branch, escolhida.ignoradas) == ("hotfix/PROJ-11", ["feature/PROJ-11"])


def test_branch_de_outro_prefixo_nao_conta(tmp_path):
    repo = com_branch(tmp_path, "release/PROJ-12", {"src/B.java": "class B {}\n"})
    with pytest.raises(BranchNaoEncontrada, match="^PROJ-12$"):
        EscolhaDeBranch(repo.git).escolher("PROJ-12")
```

- [ ] **Passo 3: ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_branch.py`.
Esperado: erro de coleta, `ModuleNotFoundError: No module named 'revisor_ia.branch'`.

- [ ] **Passo 4: criar `revisor_ia/branch.py`**

`Candidata` com `order=True` ordena pelos três campos na ordem em que estão, igual à tupla
`(-data, índice do prefixo, nome)` de hoje. `_candidata` devolve `None` para a linha que não casa, e o `filter(None, ...)`
a descarta.

```python
"""Escolhe, entre as branches remotas, a do chamado."""
import re
from dataclasses import dataclass

from .config import PADRAO_CHAVE
from .erros import BranchAmbigua, BranchNaoEncontrada
from .git import Git

PREFIXOS = ("feature", "bugfix", "hotfix")


@dataclass(frozen=True, order=True)
class Candidata:
    antiguidade: int
    prioridade: int
    nome: str


@dataclass(frozen=True)
class BranchEscolhida:
    branch: str
    ignoradas: list[str]
    head: str


class EscolhaDeBranch:
    def __init__(self, git: Git):
        self._git = git

    def escolher(self, chave: str) -> BranchEscolhida:
        candidatas = self._candidatas(chave)
        abertas = [candidata for candidata in candidatas if self._aberta(candidata)]
        if len(abertas) > 1:
            raise BranchAmbigua([_curto(candidata) for candidata in abertas])
        escolhida = abertas[0] if abertas else candidatas[0]
        ignoradas = [_curto(candidata) for candidata in candidatas if candidata is not escolhida]
        head = self._git("rev-parse", f"refs/remotes/{escolhida.nome}")
        return BranchEscolhida(_curto(escolhida), ignoradas, head.strip())

    def _candidatas(self, chave: str) -> list[Candidata]:
        if not PADRAO_CHAVE.fullmatch(chave):
            raise BranchNaoEncontrada(chave)
        padrao = re.compile(rf"^origin/({'|'.join(PREFIXOS)})/{re.escape(chave)}(?![0-9])")
        saida = self._git("for-each-ref", "--format=%(refname:lstrip=2)%09%(committerdate:unix)",
                          *(f"refs/remotes/origin/{prefixo}/" for prefixo in PREFIXOS))
        candidatas = sorted(filter(None, (_candidata(padrao, linha) for linha in saida.splitlines())))
        if not candidatas:
            raise BranchNaoEncontrada(chave)
        return candidatas

    def _aberta(self, candidata: Candidata) -> bool:
        return self._git.codigo("merge-base", "--is-ancestor", f"refs/remotes/{candidata.nome}",
                                "origin/master") != 0


def _candidata(padrao: re.Pattern[str], linha: str) -> Candidata | None:
    nome, _, data = linha.partition("\t")
    achado = padrao.match(nome)
    if not achado:
        return None
    return Candidata(-int(data), PREFIXOS.index(achado.group(1)), nome)


def _curto(candidata: Candidata) -> str:
    return candidata.nome.removeprefix("origin/")
```

- [ ] **Passo 5: `preparador.py` usa `EscolhaDeBranch`**

Em `revisor_ia/preparador.py`:
- troque `from .config import DIR_WORKTREE, LIMITE_DIFF_CARACTERES, PADRAO_CHAVE` por
  `from .config import DIR_WORKTREE, LIMITE_DIFF_CARACTERES`;
- troque `from .erros import BranchAmbigua, BranchNaoEncontrada` por `from .branch import EscolhaDeBranch`, e mova a
  linha para logo acima do import de `.config`;
- apague a linha `PREFIXOS = ("feature", "bugfix", "hotfix")`;
- apague as funções `escolher_branch` e `head_da_branch`, com as linhas em branco depois delas;
- em `preparar`, troque `    ref, ignoradas, head = head_da_branch(git, chave)` por

```python
    escolhida = EscolhaDeBranch(git).escolher(chave)
    head = escolhida.head
```

- no `return Preparo(` de `preparar`, troque as duas linhas

```python
        branch=ref.removeprefix("origin/"),
        ignoradas=[nome.removeprefix("origin/") for nome in ignoradas],
```

por

```python
        branch=escolhida.branch,
        ignoradas=escolhida.ignoradas,
```

O `import re` continua, porque `arquivos_do_diff` ainda o usa.

- [ ] **Passo 6: `calibrar.py` usa `EscolhaDeBranch`**

Em `revisor_ia/calibrar.py`:
- abaixo de `from .banco import Banco, agora_iso`, acrescente `from .branch import EscolhaDeBranch`;
- troque `    _, _, head = preparador.head_da_branch(git, chave)` por
  `    head = EscolhaDeBranch(git).escolher(chave).head`.

- [ ] **Passo 7: `branch.py` entra na régua**

Em `tests/test_calistenia.py`, acrescente `"revisor_ia/branch.py",` no fim de `MODULOS_MIGRADOS`.

- [ ] **Passo 8: rodar as checagens**

Esperado: `ruff` limpo, o `mypy` com os mesmos 7 erros, `442 passed`.

- [ ] **Passo 9: commit**

```bash
git add revisor_ia/branch.py revisor_ia/preparador.py revisor_ia/calibrar.py tests/test_branch.py tests/conftest.py \
  tests/test_preparador.py tests/test_calistenia.py
git commit -m "refatoração: EscolhaDeBranch escolhe a branch do chamado e devolve o nome curto, as ignoradas e o head" \
  -m "Candidata e BranchEscolhida trocam as tuplas de escolher_branch e head_da_branch (regra 3). com_branch vai para o conftest, porque test_branch e test_diff também a usam." \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 6: `DiffDaBranch` e `ArquivosDoDiff`

Cerca de 30 minutos. Esta tarefa zera o último erro do `mypy` em `preparador.py`.

**Arquivos:**
- Criar: `revisor_ia/diff.py`, `tests/test_diff.py`
- Modificar: `revisor_ia/preparador.py`
- Testes: `tests/test_preparador.py`, `tests/test_calistenia.py`

- [ ] **Passo 1: criar `tests/test_diff.py`**

`test_corte_no_limite_exato_ainda_cabe` e `test_diff_e_numstat_descasados_viram_erro_git` vêm de
`tests/test_preparador.py`, com o mesmo nome. Os outros 15 casos são novos.

```python
import pytest

from conftest import RepoTeste, com_branch
from revisor_ia.diff import (MARCA_FORA, MARCA_FORA_DA_REVISAO, ArquivoDiff, ArquivosDoDiff, Corte, DiffDaBranch,
                             FiltroDaRevisao)
from revisor_ia.git import ErroGit
from revisor_ia.segredos import SEM_SEGREDOS, Segredos

FILTRO = FiltroDaRevisao(Segredos(("config/*.properties",)))


def arquivo(caminho, texto="x", adicionadas="1", removidas="0"):
    return ArquivoDiff(caminho, adicionadas, removidas, texto)


@pytest.mark.parametrize("fora", [
    arquivo("img/logo.png", adicionadas="-", removidas="-"),
    arquivo("config/app.properties"),
    arquivo("src/angular/package-lock.json"),
    arquivo("bun.lock"),
    arquivo("dados/cidades.txt"),
    arquivo("relatorios/vendas.jasper"),
])
def test_filtro_deixa_de_fora_binario_segredo_e_gerado(fora):
    assert FILTRO.deixa_de_fora(fora)


@pytest.mark.parametrize("dentro", [arquivo("src/A.java"), arquivo("config/app.yaml"), arquivo("src/cidades.java")])
def test_filtro_mantem_o_codigo(dentro):
    assert not FILTRO.deixa_de_fora(dentro)


def test_sem_segredos_o_filtro_mantem_o_arquivo_de_segredo():
    assert not FiltroDaRevisao(SEM_SEGREDOS).deixa_de_fora(arquivo("config/app.properties"))


def test_arquivos_separam_os_removidos_dos_revisaveis():
    arquivos = ArquivosDoDiff((arquivo("src/A.java"), arquivo("package-lock.json"), arquivo("src/B.java")))
    assert arquivos.removidos(FILTRO) == ["package-lock.json"]
    assert arquivos.revisaveis(FILTRO) == ArquivosDoDiff((arquivo("src/A.java"), arquivo("src/B.java")))


def test_corte_guloso_pula_o_que_nao_cabe_e_segue_a_ordem():
    arquivos = ArquivosDoDiff((arquivo("a", "x" * 6), arquivo("b", "y" * 5), arquivo("c", "z" * 4)))
    assert arquivos.cortados(10) == Corte("x" * 6 + "z" * 4, ["a", "c"], ["b"])


def test_corte_no_limite_exato_ainda_cabe():
    arquivos = ArquivosDoDiff((arquivo("a", "x" * 10),))
    assert arquivos.cortados(10) == Corte("x" * 10, ["a"], [])


def test_mapa_marca_o_corte_e_o_que_ficou_fora_da_revisao():
    arquivos = ArquivosDoDiff((arquivo("src/A.java", adicionadas="3", removidas="1"), arquivo("src/B.java"),
                               arquivo("bun.lock")))
    assert arquivos.mapa(["src/B.java"], FILTRO).splitlines() == [
        "src/A.java | +3 -1", f"src/B.java | +1 -0{MARCA_FORA}", f"bun.lock | +1 -0{MARCA_FORA_DA_REVISAO}"]


def test_diff_da_branch_le_cada_arquivo_com_o_seu_bloco(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-1", {"src/B.java": "class B {}\n", "src/C.java": "class C {}\n"})
    head = repo.head("feature/PROJ-1")
    arquivos = DiffDaBranch(repo.git).arquivos(f"{repo.head('master')}..{head}")
    assert [(item.caminho, item.adicionadas, item.removidas) for item in arquivos.itens] == [
        ("src/B.java", "1", "0"), ("src/C.java", "1", "0")]
    assert arquivos.itens[0].texto.startswith("diff --git a/src/B.java b/src/B.java\n")
    assert arquivos.itens[0].texto.endswith("+class B {}\n")


class GitDescasado:
    def __call__(self, *args):
        return "1\t0\tsrc/A.java\0" if "--numstat" in args else ""


def test_diff_e_numstat_descasados_viram_erro_git():
    with pytest.raises(ErroGit, match=r"^diff com 0 arquivos e numstat com 1 em a\.\.b$"):
        DiffDaBranch(GitDescasado()).arquivos("a..b")


def test_diff_sem_mudanca_nao_tem_arquivos(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.buscar()
    assert DiffDaBranch(repo.git).arquivos("origin/master..origin/master") == ArquivosDoDiff(())
```

- [ ] **Passo 2: tirar os 2 testes de `tests/test_preparador.py`**

Apague de `tests/test_preparador.py` a classe `GitDescasado`, o `test_diff_e_numstat_descasados_viram_erro_git` e o
`test_corte_no_limite_exato_ainda_cabe`.

Troque as 4 ocorrências de `preparador.MARCA_FORA_DA_REVISAO` por `MARCA_FORA_DA_REVISAO` e, abaixo de
`from revisor_ia import preparador`, acrescente `from revisor_ia.diff import MARCA_FORA_DA_REVISAO`.

- [ ] **Passo 3: ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_diff.py`.
Esperado: erro de coleta, `ModuleNotFoundError: No module named 'revisor_ia.diff'`.

- [ ] **Passo 4: criar `revisor_ia/diff.py`**

O `for` com `if` de `cortar` e de `arquivos_do_diff` passaria de um nível de indentação. O teste de cada arquivo vai
para `_se_couber` e `_juntar`.

```python
"""O diff da branch: lê os arquivos do `git diff`, separa os que ficam fora, corta no limite e faz o mapa."""
import os
import re
from dataclasses import dataclass

from .git import ErroGit, Git
from .segredos import Segredos

NOMES_FORA_DA_REVISAO = {"package-lock.json", "bun.lock", "cidades.txt"}
EXTENSOES_FORA_DA_REVISAO = (".jasper",)
OPCOES_DIFF = ("--no-renames", "--no-ext-diff", "--no-color")
MARCA_BINARIO = "-"
MARCA_FORA = "  [fora do diff enviado: leia com Read]"
MARCA_FORA_DA_REVISAO = " [fora da revisão: binário ou gerado]"


@dataclass(frozen=True)
class ArquivoDiff:
    caminho: str
    adicionadas: str
    removidas: str
    texto: str


@dataclass(frozen=True)
class Corte:
    diff: str
    enviados: list[str]
    fora: list[str]


class FiltroDaRevisao:
    def __init__(self, segredos: Segredos):
        self._segredos = segredos

    def deixa_de_fora(self, arquivo: ArquivoDiff) -> bool:
        nome = os.path.basename(arquivo.caminho)
        return (arquivo.adicionadas == MARCA_BINARIO or self._segredos.cobre(arquivo.caminho)
                or nome in NOMES_FORA_DA_REVISAO or nome.endswith(EXTENSOES_FORA_DA_REVISAO))


@dataclass(frozen=True)
class ArquivosDoDiff:
    itens: tuple[ArquivoDiff, ...]

    def removidos(self, filtro: FiltroDaRevisao) -> list[str]:
        return [arquivo.caminho for arquivo in self.itens if filtro.deixa_de_fora(arquivo)]

    def revisaveis(self, filtro: FiltroDaRevisao) -> "ArquivosDoDiff":
        return ArquivosDoDiff(tuple(arquivo for arquivo in self.itens if not filtro.deixa_de_fora(arquivo)))

    def cortados(self, limite: int) -> Corte:
        cabem: list[ArquivoDiff] = []
        for arquivo in self.itens:
            cabem.extend(_se_couber(arquivo, cabem, limite))
        enviados = [arquivo.caminho for arquivo in cabem]
        fora = [arquivo.caminho for arquivo in self.itens if arquivo.caminho not in enviados]
        return Corte("".join(arquivo.texto for arquivo in cabem), enviados, fora)

    def mapa(self, fora: list[str], filtro: FiltroDaRevisao) -> str:
        de_fora = set(fora)
        return "\n".join(f"{arquivo.caminho} | +{arquivo.adicionadas} -{arquivo.removidas}"
                         f"{_marca(arquivo, de_fora, filtro)}" for arquivo in self.itens)


class DiffDaBranch:
    def __init__(self, git: Git):
        self._git = git

    def arquivos(self, intervalo: str) -> ArquivosDoDiff:
        numstat = self._git("diff", *OPCOES_DIFF, "--numstat", "-z", intervalo)
        estatisticas = [estatistica for estatistica in numstat.split("\0") if estatistica]
        blocos = _blocos(self._git("diff", *OPCOES_DIFF, intervalo))
        if len(blocos) != len(estatisticas):
            raise ErroGit(f"diff com {len(blocos)} arquivos e numstat com {len(estatisticas)} em {intervalo}")
        return ArquivosDoDiff(tuple(_arquivo(estatistica, bloco)
                                    for estatistica, bloco in zip(estatisticas, blocos, strict=True)))


def _se_couber(arquivo: ArquivoDiff, cabem: list[ArquivoDiff], limite: int) -> list[ArquivoDiff]:
    ocupado = sum(len(cabe.texto) for cabe in cabem)
    return [arquivo] if ocupado + len(arquivo.texto) <= limite else []


def _marca(arquivo: ArquivoDiff, de_fora: set[str], filtro: FiltroDaRevisao) -> str:
    if filtro.deixa_de_fora(arquivo):
        return MARCA_FORA_DA_REVISAO
    return MARCA_FORA if arquivo.caminho in de_fora else ""


def _blocos(texto: str) -> list[str]:
    blocos: list[str] = []
    for bloco in filter(None, re.split(r"(?m)^(?=diff --git )", texto)):
        _juntar(blocos, bloco)
    return blocos


def _juntar(blocos: list[str], bloco: str) -> None:
    if blocos and _cabecalho(blocos[-1]) == _cabecalho(bloco):
        blocos[-1] += bloco
        return
    blocos.append(bloco)


def _cabecalho(bloco: str) -> str:
    return bloco.partition("\n")[0]


def _arquivo(estatistica: str, bloco: str) -> ArquivoDiff:
    adicionadas, removidas, caminho = estatistica.split("\t", 2)
    return ArquivoDiff(caminho, adicionadas, removidas, bloco)
```

- [ ] **Passo 5: `preparador.py` usa o diff novo**

Em `revisor_ia/preparador.py`, substitua o trecho que vai do início do arquivo até o fim de `def base_de_branch_mesclada`
por o bloco abaixo. O resto, de `def limpar_worktree` até o fim, fica igual.

```python
import os
import shutil
from contextlib import contextmanager
from dataclasses import dataclass

from .branch import EscolhaDeBranch
from .config import DIR_WORKTREE, LIMITE_DIFF_CARACTERES
from .diff import DiffDaBranch, FiltroDaRevisao
from .git import Git
from .modelos import RevisaoAnterior
from .segredos import Segredos
from .constantes import Modo

ARQUIVOS_CONFIG_AGENTE = {"CLAUDE.md", "CLAUDE.local.md", ".mcp.json", "AGENTS.md"}
PASTA_CONFIG_AGENTE = ".claude"


@dataclass
class Preparo:
    branch: str
    ignoradas: list[str]
    head: str
    merge_base: str
    modo: str
    base_incremento: str | None
    diff: str
    enviados: list[str]
    fora: list[str]
    removidos: list[str]
    mapa: str

    @property
    def vazio(self) -> bool:
        return not self.enviados and not self.fora

    def campos_do_registro(self) -> dict:
        return {"branch": self.branch, "commit": self.head, "merge_base": self.merge_base, "modo": self.modo}


def _incremento_valido(git: Git, anterior: RevisaoAnterior, head: str, merge_base: str) -> bool:
    return (bool(anterior.commit) and anterior.merge_base == merge_base
            and git.codigo("merge-base", "--is-ancestor", anterior.commit, head) == 0)


def preparar(git: Git, chave: str, anterior: RevisaoAnterior | None, limite: int = LIMITE_DIFF_CARACTERES,
             base_forcada: str | None = None, segredos: tuple[str, ...] = ()) -> Preparo:
    filtro = FiltroDaRevisao(Segredos(segredos))
    escolhida = EscolhaDeBranch(git).escolher(chave)
    head = escolhida.head
    merge_base = base_forcada or git("merge-base", "origin/master", head).strip()
    diff = DiffDaBranch(git)
    branch_inteira = diff.arquivos(f"{merge_base}..{head}")
    modo, base_incremento, revisados = Modo.COMPLETA, None, branch_inteira
    if anterior is not None and _incremento_valido(git, anterior, head, merge_base):
        modo, base_incremento = Modo.INCREMENTAL, anterior.commit
        revisados = diff.arquivos(f"{anterior.commit}..{head}")
    corte = revisados.revisaveis(filtro).cortados(limite)
    return Preparo(
        branch=escolhida.branch, ignoradas=escolhida.ignoradas,
        head=head, merge_base=merge_base, modo=modo, base_incremento=base_incremento,
        diff=corte.diff, enviados=corte.enviados, fora=corte.fora, removidos=revisados.removidos(filtro),
        mapa=branch_inteira.mapa(corte.fora, filtro),
    )


def base_de_branch_mesclada(git: Git, head: str) -> str | None:
    merges = git("rev-list", "--ancestry-path", "--merges", f"{head}..origin/master").split()
    for merge in reversed(merges):
        if git.codigo("merge-base", "--is-ancestor", head, f"{merge}^1") != 0:
            return git("merge-base", f"{merge}^1", head).strip()
    return None
```

- [ ] **Passo 6: `diff.py` entra na régua**

Em `tests/test_calistenia.py`, acrescente `"revisor_ia/diff.py",` no fim de `MODULOS_MIGRADOS`.

- [ ] **Passo 7: rodar as checagens**

Esperado: `ruff` limpo, o `mypy` só com os 6 erros de `jira.py`, `458 passed`.

- [ ] **Passo 8: commit**

```bash
git add revisor_ia/diff.py revisor_ia/preparador.py tests/test_diff.py tests/test_preparador.py tests/test_calistenia.py
git commit -m "refatoração: DiffDaBranch lê o diff, e ArquivosDoDiff separa, corta e faz o mapa dos arquivos" \
  -m "ArquivoDiff vira registro puro: o binário e o fora da revisão passam para FiltroDaRevisao, porque com 4 campos a regra 8 não deixa o registro ter comportamento. Corte troca a tupla de cortar (regra 3)." \
  -m "Testes movidos de test_preparador.py para test_diff.py, com o mesmo nome: test_diff_e_numstat_descasados_viram_erro_git, test_corte_no_limite_exato_ainda_cabe." \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 7: `Worktree`

Cerca de 25 minutos.

**Arquivos:**
- Criar: `revisor_ia/worktree.py`, `tests/test_worktree.py`
- Modificar: `revisor_ia/preparador.py`, `revisor_ia/ciclo.py`, `revisor_ia/calibrar.py`
- Testes: `tests/conftest.py`, `tests/test_preparador.py`, `tests/test_git.py`, `tests/test_calistenia.py`

- [ ] **Passo 1: `branch_revisada` vai para o `conftest.py`**

Em `tests/conftest.py`, abaixo de `from revisor_ia.git import Git`, acrescente
`from revisor_ia.preparador import preparar`. Logo depois de `com_branch`, acrescente:

```python


def branch_revisada(tmp_path, chave="PROJ-20"):
    repo = RepoTeste(tmp_path)
    repo.branch(f"feature/{chave}")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("b")
    repo.buscar()
    return repo, preparar(repo.git, chave, None)
```

Em `tests/test_preparador.py`, apague a função `branch_revisada` e troque
`from conftest import RepoTeste, _git, com_branch, saida_revisao` por
`from conftest import RepoTeste, _git, branch_revisada, com_branch, saida_revisao`.

- [ ] **Passo 2: criar `tests/test_worktree.py`**

Os 11 testes vêm de `tests/test_preparador.py`, com o mesmo nome, reescritos contra `Worktree.aberta`. Até a Tarefa 8,
o `Preparo` sai da ponte `preparar`.

```python
import os

import pytest

from conftest import RepoTeste, _git, branch_revisada, com_branch
from revisor_ia.preparador import preparar
from revisor_ia.segredos import Segredos
from revisor_ia.worktree import Worktree

SEGREDOS = Segredos(("config/app.properties", "deploy/*/secret.yaml", "docs/senhas.txt"))


def test_worktree_nao_tem_arquivo_de_segredo(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-64", {
        "config/app.properties": "x=1\n",
        "docs/senhas.txt": "senha\n",
        "deploy/teste/secret.yaml": "token: x\n"})
    preparo = preparar(repo.git, "PROJ-64", None, segredos=SEGREDOS.padroes)
    caminho = tmp_path / "wt"
    with Worktree(repo.git, SEGREDOS).aberta(preparo.head, str(caminho)):
        for segredo in ("config/app.properties", "docs/senhas.txt", "deploy/teste/secret.yaml"):
            assert not (caminho / segredo).exists(), segredo
        assert (caminho / "src/A.java").exists()


def test_worktree_usa_a_config_do_master_e_some_no_fim(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-30")
    repo.escrever("CLAUDE.md", "regras da branch\n")
    repo.escrever(".claude/settings.json", '{"hooks": "da branch"}\n')
    repo.escrever(".claude/rules/nova.md", "regra da branch\n")
    repo.escrever(".mcp.json", "{}\n")
    repo.escrever("CLAUDE.local.md", "local\n")
    repo.escrever("src/modulo/CLAUDE.md", "aninhado\n")
    repo.escrever("src/modulo/.claude/settings.json", "{}\n")
    repo.commit("config")
    repo.buscar()
    preparo = preparar(repo.git, "PROJ-30", None)
    assert {".claude/settings.json", ".claude/rules/nova.md", ".mcp.json", "CLAUDE.md"} <= set(preparo.enviados)
    caminho = tmp_path / "wt"
    with Worktree(repo.git).aberta(preparo.head, str(caminho)):
        assert (caminho / "CLAUDE.md").read_text(encoding="utf-8") == "regras do master\n"
        assert (caminho / ".claude/settings.json").read_text(encoding="utf-8") == "{}\n"
        for sobra in (".claude/rules/nova.md", ".mcp.json", "CLAUDE.local.md", "src/modulo/CLAUDE.md",
                      "src/modulo/.claude"):
            assert not (caminho / sobra).exists(), sobra
        assert (caminho / "src/A.java").exists()
    assert not caminho.exists()


def test_worktree_some_mesmo_com_erro(tmp_path):
    repo, preparo = branch_revisada(tmp_path)
    caminho = tmp_path / "wt"
    with pytest.raises(RuntimeError):
        with Worktree(repo.git).aberta(preparo.head, str(caminho)):
            raise RuntimeError("falhou no meio")
    assert not caminho.exists()
    assert str(caminho) not in repo.git("worktree", "list")


def test_worktree_remove_sobra_de_execucao_interrompida(tmp_path):
    repo, preparo = branch_revisada(tmp_path)
    caminho = tmp_path / "wt"
    caminho.mkdir()
    (caminho / "lixo").write_text("x", encoding="utf-8")
    with Worktree(repo.git).aberta(preparo.head, str(caminho)):
        assert not (caminho / "lixo").exists()
        assert (caminho / "src/B.java").exists()


def test_worktree_remove_config_aninhada_de_todos_os_tipos(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-31")
    repo.escrever("AGENTS.md", "raiz\n")
    repo.escrever("src/modulo/AGENTS.md", "aninhado\n")
    repo.escrever("src/modulo/CLAUDE.local.md", "local aninhado\n")
    repo.escrever("src/modulo/.mcp.json", "{}\n")
    repo.commit("config")
    repo.buscar()
    preparo = preparar(repo.git, "PROJ-31", None)
    caminho = tmp_path / "wt"
    with Worktree(repo.git).aberta(preparo.head, str(caminho)):
        for sobra in ("AGENTS.md", "src/modulo/AGENTS.md", "src/modulo/CLAUDE.local.md", "src/modulo/.mcp.json"):
            assert not (caminho / sobra).exists(), sobra
        assert (caminho / "CLAUDE.md").exists()


def test_worktree_com_claude_symlink_na_raiz_e_aninhado(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-32")
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "dado.txt").write_text("intacto\n", encoding="utf-8")
    repo.escrever("src/mal/alvo.txt", "alvo\n")
    os.remove(repo.origem / ".claude/settings.json")
    os.rmdir(repo.origem / ".claude")
    os.symlink("src/mal", repo.origem / ".claude")
    repo.escrever("src/x/B.java", "class B {}\n")
    os.symlink(str(fora), repo.origem / "src/x/.claude")
    repo.commit("symlinks")
    repo.buscar()
    preparo = preparar(repo.git, "PROJ-32", None)
    caminho = tmp_path / "wt"
    with Worktree(repo.git).aberta(preparo.head, str(caminho)):
        assert not (caminho / ".claude").is_symlink()
        assert (caminho / ".claude/settings.json").read_text(encoding="utf-8") == "{}\n"
        assert not os.path.lexists(caminho / "src/x/.claude")
        assert (caminho / "src/x/B.java").exists()
        assert (caminho / "src/mal/alvo.txt").read_text(encoding="utf-8") == "alvo\n"
    assert (fora / "dado.txt").read_text(encoding="utf-8") == "intacto\n"
    assert not (fora / "settings.json").exists()


def test_worktree_ignora_gitattributes_da_branch_na_config_do_master(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-33")
    repo.escrever(".gitattributes",
                  "CLAUDE.md working-tree-encoding=UTF-16\n.claude/** working-tree-encoding=UTF-16\n")
    _git(repo.origem, "add", ".gitattributes")
    _git(repo.origem, "commit", "-m", "attributes")
    repo.buscar()
    preparo = preparar(repo.git, "PROJ-33", None)
    caminho = tmp_path / "wt"
    with Worktree(repo.git).aberta(preparo.head, str(caminho)):
        assert (caminho / "CLAUDE.md").read_bytes() == b"regras do master\n"
        assert (caminho / ".claude/settings.json").read_bytes() == b"{}\n"


@pytest.mark.parametrize("criar", ["arquivo", "symlink_quebrado"])
def test_worktree_com_claude_que_nao_e_diretorio_recebe_a_config_do_master(tmp_path, criar):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-35")
    os.remove(repo.origem / ".claude/settings.json")
    os.rmdir(repo.origem / ".claude")
    if criar == "arquivo":
        repo.escrever(".claude", "sou arquivo\n")
    else:
        os.symlink("nao/existe", repo.origem / ".claude")
    repo.commit("claude estranho")
    repo.buscar()
    preparo = preparar(repo.git, "PROJ-35", None)
    caminho = tmp_path / "wt"
    with Worktree(repo.git).aberta(preparo.head, str(caminho)):
        assert (caminho / ".claude").is_dir() and not (caminho / ".claude").is_symlink()
        assert (caminho / ".claude/settings.json").read_text(encoding="utf-8") == "{}\n"


def test_worktree_copia_a_config_executavel_do_master_com_permissao_de_execucao(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.escrever(".claude/gancho.sh", "#!/bin/sh\n")
    os.chmod(repo.origem / ".claude/gancho.sh", 0o755)
    repo.commit("gancho")
    repo.buscar()
    caminho = tmp_path / "wt"
    with Worktree(repo.git).aberta(repo.head("master"), str(caminho)):
        assert os.stat(caminho / ".claude/gancho.sh").st_mode & 0o777 == 0o755
        assert os.stat(caminho / ".claude/settings.json").st_mode & 0o111 == 0


def test_worktree_nao_copia_symlink_da_config_do_master(tmp_path):
    repo = RepoTeste(tmp_path)
    os.symlink("settings.json", repo.origem / ".claude/atalho.json")
    repo.commit("atalho")
    repo.buscar()
    caminho = tmp_path / "wt"
    with Worktree(repo.git).aberta(repo.head("master"), str(caminho)):
        assert not os.path.lexists(caminho / ".claude/atalho.json")
        assert (caminho / ".claude/settings.json").exists()
```

- [ ] **Passo 3: tirar os 11 testes de `tests/test_preparador.py`**

Apague de `tests/test_preparador.py`:

- `test_worktree_nao_tem_arquivo_de_segredo`;
- `test_worktree_usa_a_config_do_master_e_some_no_fim`;
- `test_worktree_some_mesmo_com_erro`;
- `test_worktree_remove_sobra_de_execucao_interrompida`;
- `test_worktree_remove_config_aninhada_de_todos_os_tipos`;
- `test_worktree_com_claude_symlink_na_raiz_e_aninhado`;
- `test_worktree_ignora_gitattributes_da_branch_na_config_do_master`;
- `test_worktree_com_claude_que_nao_e_diretorio_recebe_a_config_do_master`, com o decorador;
- `test_worktree_copia_a_config_executavel_do_master_com_permissao_de_execucao`;
- `test_worktree_nao_copia_symlink_da_config_do_master`.

São 10 funções e 11 testes, porque uma é parametrizada.

- [ ] **Passo 4: ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_worktree.py`.
Esperado: erro de coleta, `ModuleNotFoundError: No module named 'revisor_ia.worktree'`.

- [ ] **Passo 5: criar `revisor_ia/worktree.py`**

Os laços aninhados de hoje passariam de um nível de indentação. O filtro de cada laço vira compreensão de lista. A
caminhada pela árvore fica em `_arquivos_da_arvore`.

```python
"""A worktree que o agente lê: sem a config de agente da branch, com a do master e sem os segredos."""
import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager

from .config import DIR_WORKTREE
from .git import Git
from .segredos import SEM_SEGREDOS, Segredos

ARQUIVOS_CONFIG_AGENTE = {"CLAUDE.md", "CLAUDE.local.md", ".mcp.json", "AGENTS.md"}
PASTA_CONFIG_AGENTE = ".claude"
MODOS_DE_ARQUIVO = ("100644", "100755")
MODO_EXECUTAVEL = "100755"


class Worktree:
    def __init__(self, git: Git, segredos: Segredos = SEM_SEGREDOS):
        self._git = git
        self._segredos = segredos

    @contextmanager
    def aberta(self, head: str, caminho: str = DIR_WORKTREE) -> Iterator[str]:
        self._limpar(caminho)
        self._git("worktree", "add", "--detach", caminho, head)
        try:
            self._preparar_para_o_agente(caminho)
            yield caminho
        finally:
            self._limpar(caminho)

    def _limpar(self, caminho: str) -> None:
        if os.path.exists(caminho):
            self._git.codigo("worktree", "remove", "--force", caminho)
            shutil.rmtree(caminho, ignore_errors=True)
        self._git("worktree", "prune")

    def _preparar_para_o_agente(self, caminho: str) -> None:
        _limpar_config_da_branch(caminho)
        self._copiar_config_do_master(caminho)
        _remover_segredos(caminho, self._segredos)

    def _copiar_config_do_master(self, caminho: str) -> None:
        entradas = self._git("ls-tree", "-r", "-z", "origin/master", "--", "CLAUDE.md", PASTA_CONFIG_AGENTE)
        for entrada in filter(None, entradas.split("\0")):
            self._copiar_entrada(caminho, entrada)

    def _copiar_entrada(self, caminho: str, entrada: str) -> None:
        meta, _, relativo = entrada.partition("\t")
        modo, _, sha = meta.split()
        if modo not in MODOS_DE_ARQUIVO:
            return
        destino = os.path.join(caminho, relativo)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino, "wb") as arquivo:
            arquivo.write(self._git.bytes("cat-file", "blob", sha))
        if modo == MODO_EXECUTAVEL:
            os.chmod(destino, 0o755)


def _eh_config(nome: str) -> bool:
    return nome in ARQUIVOS_CONFIG_AGENTE or nome == PASTA_CONFIG_AGENTE


def _limpar_config_da_branch(caminho: str) -> None:
    for raiz, pastas, arquivos in os.walk(caminho):
        _limpar_config_da_pasta(raiz, pastas, arquivos)


def _limpar_config_da_pasta(raiz: str, pastas: list[str], arquivos: list[str]) -> None:
    for nome in [pasta for pasta in pastas if _eh_config(pasta)]:
        _remover_config(os.path.join(raiz, nome))
        pastas.remove(nome)
    for nome in [arquivo for arquivo in arquivos if _eh_config(arquivo)]:
        _remover_config(os.path.join(raiz, nome))


def _remover_config(destino: str) -> None:
    if os.path.islink(destino) or not os.path.isdir(destino):
        os.unlink(destino)
        return
    shutil.rmtree(destino)


def _remover_segredos(caminho: str, segredos: Segredos) -> None:
    for destino in _segredos_da_arvore(caminho, segredos):
        os.unlink(destino)


def _segredos_da_arvore(caminho: str, segredos: Segredos) -> list[str]:
    return [destino for destino in _arquivos_da_arvore(caminho) if segredos.cobre(_relativo(destino, caminho))]


def _arquivos_da_arvore(caminho: str) -> Iterator[str]:
    for raiz, _, arquivos in os.walk(caminho):
        yield from (os.path.join(raiz, nome) for nome in arquivos)


def _relativo(destino: str, caminho: str) -> str:
    return os.path.relpath(destino, caminho).replace(os.sep, "/")
```

`_limpar_config_da_pasta` recebe a lista `pastas` do `os.walk` e tira dela as pastas apagadas, para o `os.walk` não
descer nelas, como hoje.

- [ ] **Passo 6: tirar a worktree de `preparador.py`**

Substitua o conteúdo de `revisor_ia/preparador.py` por:

```python
from dataclasses import dataclass

from .branch import EscolhaDeBranch
from .config import LIMITE_DIFF_CARACTERES
from .diff import DiffDaBranch, FiltroDaRevisao
from .git import Git
from .modelos import RevisaoAnterior
from .segredos import Segredos
from .constantes import Modo


@dataclass
class Preparo:
    branch: str
    ignoradas: list[str]
    head: str
    merge_base: str
    modo: str
    base_incremento: str | None
    diff: str
    enviados: list[str]
    fora: list[str]
    removidos: list[str]
    mapa: str

    @property
    def vazio(self) -> bool:
        return not self.enviados and not self.fora

    def campos_do_registro(self) -> dict:
        return {"branch": self.branch, "commit": self.head, "merge_base": self.merge_base, "modo": self.modo}


def _incremento_valido(git: Git, anterior: RevisaoAnterior, head: str, merge_base: str) -> bool:
    return (bool(anterior.commit) and anterior.merge_base == merge_base
            and git.codigo("merge-base", "--is-ancestor", anterior.commit, head) == 0)


def preparar(git: Git, chave: str, anterior: RevisaoAnterior | None, limite: int = LIMITE_DIFF_CARACTERES,
             base_forcada: str | None = None, segredos: tuple[str, ...] = ()) -> Preparo:
    filtro = FiltroDaRevisao(Segredos(segredos))
    escolhida = EscolhaDeBranch(git).escolher(chave)
    head = escolhida.head
    merge_base = base_forcada or git("merge-base", "origin/master", head).strip()
    diff = DiffDaBranch(git)
    branch_inteira = diff.arquivos(f"{merge_base}..{head}")
    modo, base_incremento, revisados = Modo.COMPLETA, None, branch_inteira
    if anterior is not None and _incremento_valido(git, anterior, head, merge_base):
        modo, base_incremento = Modo.INCREMENTAL, anterior.commit
        revisados = diff.arquivos(f"{anterior.commit}..{head}")
    corte = revisados.revisaveis(filtro).cortados(limite)
    return Preparo(
        branch=escolhida.branch, ignoradas=escolhida.ignoradas,
        head=head, merge_base=merge_base, modo=modo, base_incremento=base_incremento,
        diff=corte.diff, enviados=corte.enviados, fora=corte.fora, removidos=revisados.removidos(filtro),
        mapa=branch_inteira.mapa(corte.fora, filtro),
    )


def base_de_branch_mesclada(git: Git, head: str) -> str | None:
    merges = git("rev-list", "--ancestry-path", "--merges", f"{head}..origin/master").split()
    for merge in reversed(merges):
        if git.codigo("merge-base", "--is-ancestor", head, f"{merge}^1") != 0:
            return git("merge-base", f"{merge}^1", head).strip()
    return None
```

- [ ] **Passo 7: chamadores usam `Worktree`**

Em `revisor_ia/ciclo.py`:
- abaixo de `from .revisor import revisar`, acrescente `from .segredos import Segredos`;
- abaixo de `from .verificador import verificar`, acrescente `from .worktree import Worktree`;
- troque

```python
            with preparador.worktree(self.git, preparo.head, self.caminho_worktree,
                                        self.config.arquivos_segredo):
```

por

```python
            worktree = Worktree(self.git, Segredos(self.config.arquivos_segredo))
            with worktree.aberta(preparo.head, self.caminho_worktree):
```

Em `revisor_ia/calibrar.py`:
- abaixo de `from .revisor import revisar`, acrescente `from .segredos import Segredos`;
- abaixo de `from .verificador import verificar`, acrescente `from .worktree import Worktree`;
- troque `            with preparador.worktree(git, preparo.head, caminho_worktree, config.arquivos_segredo):` por
  `            with Worktree(git, Segredos(config.arquivos_segredo)).aberta(preparo.head, caminho_worktree):`.

Em `tests/test_git.py`:
- troque `from revisor_ia import preparador` por `from revisor_ia.worktree import Worktree` e mova a linha para
  depois do import de `revisor_ia.git`;
- troque
  `    with preparador.worktree(git, git("rev-parse", "origin/feature/PROJ-34").strip(), str(caminho)):` por
  `    with Worktree(git).aberta(git("rev-parse", "origin/feature/PROJ-34").strip(), str(caminho)):`.

- [ ] **Passo 8: `worktree.py` entra na régua**

Em `tests/test_calistenia.py`, acrescente `"revisor_ia/worktree.py",` no fim de `MODULOS_MIGRADOS`.

- [ ] **Passo 9: rodar as checagens**

Esperado: `ruff` limpo, o `mypy` só com os 6 erros de `jira.py`, `459 passed`.

- [ ] **Passo 10: commit**

```bash
git add revisor_ia/worktree.py revisor_ia/preparador.py revisor_ia/ciclo.py revisor_ia/calibrar.py \
  tests/test_worktree.py tests/test_preparador.py tests/test_git.py tests/conftest.py tests/test_calistenia.py
git commit -m "refatoração: Worktree abre a worktree do agente com a config do master e sem segredos, e a remove no fim" \
  -m "branch_revisada vai para o conftest, porque test_worktree também a usa." \
  -m "Testes movidos de test_preparador.py para test_worktree.py, com o mesmo nome: test_worktree_nao_tem_arquivo_de_segredo, test_worktree_usa_a_config_do_master_e_some_no_fim, test_worktree_some_mesmo_com_erro, test_worktree_remove_sobra_de_execucao_interrompida, test_worktree_remove_config_aninhada_de_todos_os_tipos, test_worktree_com_claude_symlink_na_raiz_e_aninhado, test_worktree_ignora_gitattributes_da_branch_na_config_do_master, test_worktree_com_claude_que_nao_e_diretorio_recebe_a_config_do_master, test_worktree_copia_a_config_executavel_do_master_com_permissao_de_execucao, test_worktree_nao_copia_symlink_da_config_do_master." \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 8: `Preparador` e `Preparo` imutável

Cerca de 30 minutos.

**Arquivos:**
- Modificar: `revisor_ia/preparador.py`, `revisor_ia/ciclo.py`, `revisor_ia/calibrar.py`
- Testes: `tests/test_preparador.py`, `tests/conftest.py`, `tests/test_worktree.py`, `tests/test_calistenia.py`

- [ ] **Passo 1: reescrever `tests/test_preparador.py` contra o `Preparador`**

Os testes são os mesmos, com o mesmo nome. Mudam a chamada (`Preparador(git, segredos).preparar(chave, anterior)`),
a base (`Preparador(git).base_mesclada(head)`), os segredos (`Segredos`) e o registro (`para_registro()`). A ponte
`preparar` continua coberta por `test_ponte_preparar_usa_os_segredos`.

Substitua o conteúdo do arquivo por:

```python
import os

import pytest

from conftest import RepoTeste, _git, branch_revisada, com_branch, saida_revisao
from revisor_ia.diff import MARCA_FORA_DA_REVISAO
from revisor_ia.erros import BranchAmbigua, BranchNaoEncontrada
from revisor_ia.modelos import RevisaoAnterior
from revisor_ia.preparador import Preparador, Preparo, preparar
from revisor_ia.segredos import Segredos

SEGREDOS = Segredos(("config/app.properties", "deploy/*/secret.yaml", "docs/senhas.txt"))


def preparo_teste(**campos):
    base = dict(branch="feature/PROJ-1", ignoradas=[], head="h" * 40, merge_base="m" * 40, modo="completa",
                base_incremento=None, diff="", enviados=[], fora=[], removidos=[], mapa="")
    base.update(campos)
    return Preparo(**base)


@pytest.mark.parametrize("campos, vazio", [
    ({}, True), ({"enviados": ["src/A.java"]}, False), ({"fora": ["src/A.java"]}, False),
    ({"removidos": ["package-lock.json"]}, True)])
def test_preparo_vazio_e_sem_enviados_e_sem_fora(campos, vazio):
    assert preparo_teste(**campos).vazio is vazio


def test_registro_leva_branch_commit_merge_base_e_modo():
    assert preparo_teste().para_registro() == {"branch": "feature/PROJ-1", "commit": "h" * 40,
                                               "merge_base": "m" * 40, "modo": "completa"}


def test_ponte_preparar_usa_os_segredos(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-65", {"config/app.properties": "x=1\n", "src/B.java": "class B {}\n"})
    preparo = preparar(repo.git, "PROJ-65", None, segredos=SEGREDOS.padroes)
    assert (preparo.enviados, preparo.removidos) == (["src/B.java"], ["config/app.properties"])


@pytest.mark.parametrize("prefixo", ["feature", "bugfix", "hotfix"])
def test_acha_a_branch_dos_tres_prefixos(tmp_path, prefixo):
    repo = com_branch(tmp_path, f"{prefixo}/PROJ-10", {"src/B.java": "class B {}\n"})
    preparo = Preparador(repo.git).preparar("PROJ-10", None)
    assert preparo.branch == f"{prefixo}/PROJ-10"
    assert preparo.enviados == ["src/B.java"]
    assert "+class B {}" in preparo.diff
    assert preparo.modo == "completa"
    assert preparo.head == repo.head(f"{prefixo}/PROJ-10")


def test_branch_inexistente(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.buscar()
    with pytest.raises(BranchNaoEncontrada):
        Preparador(repo.git).preparar("PROJ-10", None)


def test_chave_nao_casa_com_chave_mais_longa(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-100", {"src/B.java": "class B {}\n"})
    with pytest.raises(BranchNaoEncontrada):
        Preparador(repo.git).preparar("PROJ-10", None)


def test_duas_branches_escolhe_a_de_commit_mais_recente(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("hotfix/PROJ-11")
    repo.escrever("src/H.java", "class H {}\n")
    repo.commit("h", data="2026-12-10T10:00:00")
    repo.master()
    repo.branch("feature/PROJ-11")
    repo.escrever("src/F.java", "class F {}\n")
    repo.commit("f", data="2026-12-01T10:00:00")
    repo.master()
    repo.mesclar("hotfix/PROJ-11")
    repo.mesclar("feature/PROJ-11")
    repo.buscar()
    preparo = Preparador(repo.git).preparar("PROJ-11", None)
    assert preparo.branch == "hotfix/PROJ-11"
    assert preparo.ignoradas == ["feature/PROJ-11"]


def test_empate_de_data_segue_feature_bugfix_hotfix(tmp_path):
    repo = RepoTeste(tmp_path)
    for nome in ("hotfix/PROJ-12", "bugfix/PROJ-12"):
        repo.branch(nome)
        repo.escrever(f"src/{nome.split('/')[0]}.java", "x\n")
        repo.commit(nome, data="2026-12-10T10:00:00")
        repo.master()
    repo.mesclar("hotfix/PROJ-12")
    repo.mesclar("bugfix/PROJ-12")
    repo.buscar()
    preparo = Preparador(repo.git).preparar("PROJ-12", None)
    assert preparo.branch == "bugfix/PROJ-12"
    assert preparo.ignoradas == ["hotfix/PROJ-12"]


def test_branch_ja_mesclada_no_master_nao_conta_como_candidata(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-60")
    repo.escrever("src/F.java", "class F {}\n")
    repo.commit("f", data="2026-12-10T10:00:00")
    repo.master()
    repo.mesclar("feature/PROJ-60")
    repo.branch("bugfix/PROJ-60-2")
    repo.escrever("src/G.java", "class G {}\n")
    repo.commit("g", data="2026-12-01T10:00:00")
    repo.master()
    repo.buscar()
    preparo = Preparador(repo.git).preparar("PROJ-60", None)
    assert preparo.branch == "bugfix/PROJ-60-2"
    assert preparo.ignoradas == ["feature/PROJ-60"]


def test_duas_branches_nao_mescladas_levantam_branch_ambigua(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-61")
    repo.escrever("src/F.java", "class F {}\n")
    repo.commit("f", data="2026-12-01T10:00:00")
    repo.master()
    repo.branch("bugfix/PROJ-61-x")
    repo.escrever("src/G.java", "class G {}\n")
    repo.commit("g", data="2099-01-01T10:00:00")
    repo.master()
    repo.buscar()
    with pytest.raises(BranchAmbigua) as erro:
        Preparador(repo.git).preparar("PROJ-61", None)
    assert sorted(erro.value.branches) == ["bugfix/PROJ-61-x", "feature/PROJ-61"]


def test_todas_mescladas_usa_a_de_commit_mais_recente(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-62")
    repo.escrever("src/F.java", "class F {}\n")
    repo.commit("f", data="2026-12-01T10:00:00")
    repo.master()
    repo.branch("hotfix/PROJ-62")
    repo.escrever("src/H.java", "class H {}\n")
    repo.commit("h", data="2026-12-10T10:00:00")
    repo.master()
    repo.mesclar("feature/PROJ-62")
    repo.mesclar("hotfix/PROJ-62")
    repo.buscar()
    preparo = Preparador(repo.git).preparar("PROJ-62", None)
    assert preparo.branch == "hotfix/PROJ-62"
    assert preparo.ignoradas == ["feature/PROJ-62"]
    assert preparo.vazio


def test_filtro_tira_lock_jasper_cidades_e_binario(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-13")
    repo.escrever("src/A.java", "class A { int x; }\n")
    repo.escrever("src/angular/package-lock.json", "{}\n")
    repo.escrever("src/angular/bun.lock", "lock\n")
    repo.escrever("relatorios/vendas.jasper", "compilado\n")
    repo.escrever("dados/cidades.txt", "Curitiba\n")
    repo.escrever_bytes("img/logo.png", b"\x89PNG\x00\x01\x02")
    repo.commit("vários")
    repo.master()
    repo.buscar()
    preparo = Preparador(repo.git).preparar("PROJ-13", None)
    assert preparo.enviados == ["src/A.java"]
    assert sorted(preparo.removidos) == ["dados/cidades.txt", "img/logo.png", "relatorios/vendas.jasper",
                                         "src/angular/bun.lock", "src/angular/package-lock.json"]
    assert "package-lock" not in preparo.diff
    assert f"src/angular/package-lock.json | +1 -0{MARCA_FORA_DA_REVISAO}" in preparo.mapa


def test_arquivo_de_segredo_sai_do_diff(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-63", {
        "config/app.properties": "senha=valor-secreto\n",
        "deploy/teste/secret.yaml": "token: valor-secreto\n",
        "src/A.java": "class A { int x; }\n"})
    preparo = Preparador(repo.git, SEGREDOS).preparar("PROJ-63", None)
    assert "valor-secreto" not in preparo.diff
    assert sorted(preparo.removidos) == ["config/app.properties", "deploy/teste/secret.yaml"]
    assert preparo.enviados == ["src/A.java"]
    assert f"config/app.properties | +1 -0{MARCA_FORA_DA_REVISAO}" in preparo.mapa
    assert f"deploy/teste/secret.yaml | +1 -0{MARCA_FORA_DA_REVISAO}" in preparo.mapa


def test_diff_so_com_arquivos_fora_da_revisao_fica_vazio(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-14", {"package-lock.json": "{}\n"})
    preparo = Preparador(repo.git).preparar("PROJ-14", None)
    assert preparo.vazio
    assert preparo.removidos == ["package-lock.json"]


def test_corte_em_fronteira_de_arquivo_lista_os_de_fora(tmp_path):
    texto = "".join(f"linha {i:03d} " + "x" * 40 + "\n" for i in range(100))
    repo = com_branch(tmp_path, "feature/PROJ-15",
                      {"src/F1.java": texto, "src/F2.java": texto, "src/F3.java": texto})
    preparo = Preparador(repo.git).preparar("PROJ-15", None, limite=8000)
    assert preparo.enviados == ["src/F1.java"]
    assert preparo.fora == ["src/F2.java", "src/F3.java"]
    assert preparo.diff.count("diff --git ") == 1
    assert preparo.diff.endswith("x" * 40 + "\n")
    assert "src/F2.java | +100 -0  [fora do diff enviado: leia com Read]" in preparo.mapa
    assert "src/F1.java | +100 -0" in preparo.mapa


def test_troca_de_arquivo_por_symlink_aparece_uma_vez(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("base com B")
    repo.branch("feature/PROJ-16")
    (repo.origem / "src" / "A.java").unlink()
    os.symlink("B.java", repo.origem / "src" / "A.java")
    repo.commit("symlink")
    repo.master()
    repo.buscar()
    preparo = Preparador(repo.git).preparar("PROJ-16", None)
    assert preparo.enviados == ["src/A.java"]
    assert preparo.mapa.count("src/A.java") == 1


def test_corte_guloso_continua_com_os_arquivos_que_cabem(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-17",
                      {"a/Grande.java": "x" * 9000 + "\n", "b/P.java": "class P {}\n"})
    preparo = Preparador(repo.git).preparar("PROJ-17", None, limite=5000)
    assert preparo.enviados == ["b/P.java"]
    assert preparo.fora == ["a/Grande.java"]


def test_mapa_mostra_arquivo_fora_da_revisao_com_marca_propria(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-18", {"src/B.java": "class B {}\n", "package-lock.json": "{}\n"})
    preparo = Preparador(repo.git).preparar("PROJ-18", None)
    assert f"package-lock.json | +1 -0{MARCA_FORA_DA_REVISAO}" in preparo.mapa
    assert "src/B.java | +1 -0" in preparo.mapa.splitlines()


def test_tag_com_nome_de_branch_remota_nao_atrapalha(tmp_path):
    repo = com_branch(tmp_path, "feature/PROJ-19", {"src/B.java": "class B {}\n"})
    _git(repo.origem, "tag", "origin/feature/PROJ-19", "master")
    repo.buscar()
    preparo = Preparador(repo.git).preparar("PROJ-19", None)
    assert preparo.branch == "feature/PROJ-19"
    assert preparo.head == repo.git("rev-parse", "refs/remotes/origin/feature/PROJ-19").strip()
    assert preparo.enviados == ["src/B.java"]


@pytest.mark.parametrize("chave", ["", "PROJ"])
def test_chave_invalida_nao_acha_branch(tmp_path, chave):
    repo = com_branch(tmp_path, "feature/PROJ-20", {"src/B.java": "class B {}\n"})
    with pytest.raises(BranchNaoEncontrada):
        Preparador(repo.git).preparar(chave, None)


def anterior_de(preparo):
    return RevisaoAnterior(1, "ok", preparo.branch, preparo.head, preparo.merge_base, saida_revisao())


def test_incremental_quando_a_revisao_anterior_e_ancestral(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    repo.escrever("src/C.java", "class C {}\n")
    repo.commit("c")
    repo.buscar()
    segunda = Preparador(repo.git).preparar("PROJ-20", anterior_de(primeira))
    assert (segunda.modo, segunda.base_incremento) == ("incremental", primeira.head)
    assert segunda.enviados == ["src/C.java"]
    assert "src/B.java" in segunda.mapa and "src/C.java" in segunda.mapa


def test_rebase_ou_push_forcado_volta_a_completa(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    repo.escrever("src/B.java", "class B2 {}\n")
    repo.corrigir_ultimo_commit()
    repo.buscar()
    segunda = Preparador(repo.git).preparar("PROJ-20", anterior_de(primeira))
    assert segunda.modo == "completa"
    assert segunda.enviados == ["src/B.java"]


def test_master_mesclado_na_branch_volta_a_completa(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    repo.master()
    repo.escrever("src/M.java", "class M {}\n")
    repo.commit("m")
    repo.ir("feature/PROJ-20")
    repo.mesclar("master")
    repo.buscar()
    segunda = Preparador(repo.git).preparar("PROJ-20", anterior_de(primeira))
    assert segunda.modo == "completa"
    assert "src/M.java" not in segunda.enviados


def test_sem_mudanca_desde_a_anterior_fica_vazio_e_incremental(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    segunda = Preparador(repo.git).preparar("PROJ-20", anterior_de(primeira))
    assert segunda.modo == "incremental" and segunda.vazio


def test_anterior_sem_commit_volta_a_completa(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    anterior = RevisaoAnterior(1, "ok", primeira.branch, "", primeira.merge_base, saida_revisao())
    segunda = Preparador(repo.git).preparar("PROJ-20", anterior)
    assert (segunda.modo, segunda.base_incremento) == ("completa", None)


def test_base_de_branch_ja_mesclada_no_master(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-40")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("b")
    repo.master()
    repo.escrever("src/M.java", "class M {}\n")
    repo.commit("m")
    repo.mesclar("feature/PROJ-40")
    repo.buscar()
    preparador = Preparador(repo.git)
    base = preparador.base_mesclada(repo.head("feature/PROJ-40"))
    preparo = preparador.preparar("PROJ-40", None, base_forcada=base)
    assert preparo.enviados == ["src/B.java"]


def test_base_de_branch_nao_mesclada_e_none(tmp_path):
    repo, _ = branch_revisada(tmp_path)
    assert Preparador(repo.git).base_mesclada(repo.head("feature/PROJ-20")) is None


def test_base_de_branch_mesclada_na_sprint_e_a_sprint_no_master(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.buscar()
    ponto_de_saida = repo.head("master")
    repo.branch("feature/PROJ-30")
    repo.escrever("src/F.java", "class F {}\n")
    repo.commit("f")
    repo.branch("release/sprint1")
    repo.mesclar("feature/PROJ-30")
    repo.master()
    repo.escrever("src/M.java", "class M {}\n")
    repo.commit("m")
    repo.mesclar("release/sprint1")
    repo.buscar()
    preparador = Preparador(repo.git)
    base = preparador.base_mesclada(repo.head("feature/PROJ-30"))
    assert base == ponto_de_saida
    preparo = preparador.preparar("PROJ-30", None, base_forcada=base)
    assert preparo.enviados == ["src/F.java"]


def test_base_com_dois_merges_diretos_no_master_usa_o_mais_antigo(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.buscar()
    ponto_de_saida = repo.head("master")
    repo.branch("feature/PROJ-31")
    repo.escrever("src/F1.java", "class F1 {}\n")
    repo.commit("f1")
    repo.branch("feature/PROJ-32")
    repo.escrever("src/F2.java", "class F2 {}\n")
    repo.commit("f2")
    repo.master()
    repo.mesclar("feature/PROJ-31")
    repo.mesclar("feature/PROJ-32")
    repo.buscar()
    preparador = Preparador(repo.git)
    base = preparador.base_mesclada(repo.head("feature/PROJ-31"))
    assert base == ponto_de_saida
    preparo = preparador.preparar("PROJ-31", None, base_forcada=base)
    assert preparo.enviados == ["src/F1.java"]


def test_base_com_master_mesclado_na_branch_antes_de_entrar_no_master(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-33")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("b")
    repo.master()
    repo.escrever("src/M.java", "class M {}\n")
    repo.commit("m")
    repo.buscar()
    absorvido = repo.head("master")
    repo.ir("feature/PROJ-33")
    repo.mesclar("master")
    repo.master()
    repo.mesclar("feature/PROJ-33")
    repo.buscar()
    preparador = Preparador(repo.git)
    base = preparador.base_mesclada(repo.head("feature/PROJ-33"))
    assert base == absorvido
    preparo = preparador.preparar("PROJ-33", None, base_forcada=base)
    assert preparo.enviados == ["src/B.java"]


def test_base_de_fast_forward_e_none(tmp_path):
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-34")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("b")
    repo.master()
    _git(repo.origem, "merge", "--ff-only", "feature/PROJ-34")
    repo.buscar()
    assert Preparador(repo.git).base_mesclada(repo.head("feature/PROJ-34")) is None


def test_incremental_com_master_avancado_sem_merge_na_branch(tmp_path):
    repo, primeira = branch_revisada(tmp_path)
    repo.master()
    repo.escrever("src/M.java", "class M {}\n")
    repo.commit("m")
    repo.ir("feature/PROJ-20")
    repo.escrever("src/C.java", "class C {}\n")
    repo.commit("c")
    repo.buscar()
    segunda = Preparador(repo.git).preparar("PROJ-20", anterior_de(primeira))
    assert segunda.modo == "incremental"
    assert segunda.enviados == ["src/C.java"]
```

- [ ] **Passo 2: ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_preparador.py`.
Esperado: erro de coleta, `ImportError: cannot import name 'Preparador' from 'revisor_ia.preparador'`.

- [ ] **Passo 3: reescrever `revisor_ia/preparador.py`**

`preparar` cabe em 15 linhas porque o modo sai da base do incremento: há incremento quando a revisão anterior tem
commit, a mesma base e é ancestral do head. A ordem dos comandos `git` não muda:

1. `for-each-ref`;
2. os `--is-ancestor` das candidatas;
3. `rev-parse`;
4. `merge-base`;
5. o diff da branch inteira;
6. o `--is-ancestor` da anterior;
7. o diff do incremento.

Substitua o conteúdo do arquivo por:

```python
"""Prepara a revisão de um chamado: a branch, o modo e o diff que o agente recebe."""
from dataclasses import dataclass, field

from .branch import EscolhaDeBranch
from .config import LIMITE_DIFF_CARACTERES
from .constantes import Modo
from .diff import DiffDaBranch, FiltroDaRevisao
from .git import Git
from .modelos import RevisaoAnterior
from .segredos import SEM_SEGREDOS, Segredos


@dataclass(frozen=True)
class Preparo:
    branch: str
    ignoradas: list[str]
    head: str
    merge_base: str
    modo: str
    base_incremento: str | None
    diff: str
    enviados: list[str]
    fora: list[str]
    removidos: list[str]
    mapa: str
    vazio: bool = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "vazio", not self.enviados and not self.fora)

    def para_registro(self) -> dict:
        return {"branch": self.branch, "commit": self.head, "merge_base": self.merge_base, "modo": self.modo}


class Preparador:
    def __init__(self, git: Git, segredos: Segredos = SEM_SEGREDOS):
        self._git = git
        self._filtro = FiltroDaRevisao(segredos)

    def preparar(self, chave: str, anterior: RevisaoAnterior | None, limite: int = LIMITE_DIFF_CARACTERES,
                 base_forcada: str | None = None) -> Preparo:
        escolhida = EscolhaDeBranch(self._git).escolher(chave)
        merge_base = base_forcada or self._git("merge-base", "origin/master", escolhida.head).strip()
        diff = DiffDaBranch(self._git)
        branch_inteira = diff.arquivos(f"{merge_base}..{escolhida.head}")
        base_incremento = self._base_incremento(anterior, escolhida.head, merge_base)
        revisados = diff.arquivos(f"{base_incremento}..{escolhida.head}") if base_incremento else branch_inteira
        corte = revisados.revisaveis(self._filtro).cortados(limite)
        return Preparo(branch=escolhida.branch, ignoradas=escolhida.ignoradas, head=escolhida.head,
                       merge_base=merge_base, modo=Modo.INCREMENTAL if base_incremento else Modo.COMPLETA,
                       base_incremento=base_incremento, diff=corte.diff, enviados=corte.enviados, fora=corte.fora,
                       removidos=revisados.removidos(self._filtro), mapa=branch_inteira.mapa(corte.fora, self._filtro))

    def base_mesclada(self, head: str) -> str | None:
        merges = self._git("rev-list", "--ancestry-path", "--merges", f"{head}..origin/master").split()
        entrada = next((merge for merge in reversed(merges) if self._fora_do_pai(head, merge)), None)
        return None if entrada is None else self._git("merge-base", f"{entrada}^1", head).strip()

    def _base_incremento(self, anterior: RevisaoAnterior | None, head: str, merge_base: str) -> str | None:
        if anterior is None or not anterior.commit or anterior.merge_base != merge_base:
            return None
        ancestral = self._git.codigo("merge-base", "--is-ancestor", anterior.commit, head) == 0
        return anterior.commit if ancestral else None

    def _fora_do_pai(self, head: str, merge: str) -> bool:
        return self._git.codigo("merge-base", "--is-ancestor", head, f"{merge}^1") != 0


def preparar(git: Git, chave: str, anterior: RevisaoAnterior | None, segredos: tuple[str, ...] = ()) -> Preparo:
    """Ponte para o `Ciclo` até a fatia 6: o `test_ciclo.py` troca esta função para simular um erro do git."""
    return Preparador(git, Segredos(segredos)).preparar(chave, anterior)
```

- [ ] **Passo 4: chamadores e testes usam o `Preparador`**

Em `revisor_ia/ciclo.py`, troque `campos = preparo.campos_do_registro() if preparo else {}` por
`campos = preparo.para_registro() if preparo else {}`. O `Ciclo` continua chamando a ponte `preparador.preparar`.

Em `revisor_ia/calibrar.py`:
- apague `from . import preparador`;
- abaixo da linha de `from .git import ...`, acrescente `from .preparador import Preparador`;
- troque `campos = {**preparo.campos_do_registro(), "modo": Modo.CALIBRAGEM}` por
  `campos = {**preparo.para_registro(), "modo": Modo.CALIBRAGEM}`;
- troque as três linhas

```python
    head = EscolhaDeBranch(git).escolher(chave).head
    preparo = preparador.preparar(git, chave, None, base_forcada=preparador.base_de_branch_mesclada(git, head),
                                  segredos=config.arquivos_segredo)
```

por

```python
    preparador = Preparador(git, Segredos(config.arquivos_segredo))
    head = EscolhaDeBranch(git).escolher(chave).head
    preparo = preparador.preparar(chave, None, base_forcada=preparador.base_mesclada(head))
```

Em `tests/conftest.py`:
- troque `from revisor_ia.preparador import preparar` por `from revisor_ia.preparador import Preparador`;
- em `branch_revisada`, troque `return repo, preparar(repo.git, chave, None)` por
  `return repo, Preparador(repo.git).preparar(chave, None)`.

Em `tests/test_worktree.py`:
- troque `from revisor_ia.preparador import preparar` por `from revisor_ia.preparador import Preparador`;
- troque `preparo = preparar(repo.git, "PROJ-64", None, segredos=SEGREDOS.padroes)` por
  `preparo = Preparador(repo.git, SEGREDOS).preparar("PROJ-64", None)`;
- troque as 5 ocorrências restantes de `preparar(repo.git, "` por `Preparador(repo.git).preparar("`.

- [ ] **Passo 5: `preparador.py` entra na régua**

Em `tests/test_calistenia.py`, acrescente `"revisor_ia/preparador.py",` no fim de `MODULOS_MIGRADOS`.

- [ ] **Passo 6: rodar as checagens**

Esperado: `ruff` limpo, o `mypy` só com os 6 erros de `jira.py`, `460 passed`.

- [ ] **Passo 7: commit**

```bash
git add revisor_ia/preparador.py revisor_ia/ciclo.py revisor_ia/calibrar.py tests/test_preparador.py \
  tests/conftest.py tests/test_worktree.py tests/test_calistenia.py
git commit -m "refatoração: Preparador monta o Preparo imutável a partir da branch, do diff e da revisão anterior" \
  -m "preparar fica como ponte de uma linha até a fatia 6, porque test_ciclo.py a troca com monkeypatch. vazio vira campo calculado no __post_init__ e campos_do_registro vira para_registro, para o Preparo seguir isento da regra 8. base_de_branch_mesclada vira Preparador.base_mesclada." \
  -m "Testes renomeados: nenhum. Os de test_preparador.py passam a chamar o Preparador com o mesmo nome e o mesmo caso." \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 9: fechar a fatia

Cerca de 30 minutos, mais o tempo da revisão.

**Arquivos:**
- Modificar: `docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md`

- [ ] **Passo 1: conferir a régua nos módulos migrados**

```bash
.venv/bin/python -c "
import sys; sys.path.insert(0, 'tests')
from pathlib import Path
from calistenia import violacoes_do_arquivo
for modulo in ('git', 'segredos', 'branch', 'diff', 'worktree', 'preparador', 'erros'):
    print(modulo, violacoes_do_arquivo(Path(f'revisor_ia/{modulo}.py')))
for modulo in ('ciclo', 'calibrar', '__main__'):
    print(modulo, len(violacoes_do_arquivo(Path(f'revisor_ia/{modulo}.py'))))"
```

Esperado: as 7 primeiras linhas terminam em `[]`; depois `ciclo 8`, `calibrar 6` e `__main__ 4`, como no início.

- [ ] **Passo 2: conferir a contagem e o `mypy`**

Rode `.venv/bin/python -m pytest --collect-only -q | tail -1` e `.venv/bin/mypy | tail -1`.
Esperado: `460 tests collected` e `Found 6 errors in 1 file`, todos em `jira.py`.

- [ ] **Passo 3: revisão de conformidade e de qualidade**

Use a skill superpowers:requesting-code-review sobre `git diff b3239d2..HEAD`. A revisão confere:

- que o comportamento não mudou. Os testes de caracterização da Tarefa 1 mudaram só de arquivo e de API, nunca de
  caso. Os comandos `git` saem na mesma ordem e com os mesmos argumentos.
- as regras 3, 5, 6 e 9, que a régua não confere;
- a fronteira de confiança: a worktree do agente continua sem a config de agente da branch (`CLAUDE.md`,
  `CLAUDE.local.md`, `.mcp.json`, `AGENTS.md`, `.claude`, em qualquer nível, inclusive como symlink), recebe só os
  arquivos comuns e executáveis da config do master e não tem os arquivos de `REVISOR_ARQUIVOS_SEGREDO`. O diff
  enviado também não tem esses arquivos.

Corrija o que a revisão achar, cada correção no próprio commit, e rode as três checagens de novo.

- [ ] **Passo 4: atualizar a spec**

Em `docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md`:

1. Na tabela "Estado", troque a linha da fatia 3 por
   `| 3 | Preparo | feita e enviada ao GitHub | <hash do último commit de código> | 460 |` e a linha seguinte por
   `| 4 | Publicação | próxima | — | — |` mais `| 5 e 6 | Banco, Ciclo | pendentes | — | — |`.
2. Troque "Ponto de partida das fatias 3 a 6, medido no fim da fatia 2" por "Ponto de partida das fatias 4 a 6, medido
   no fim da fatia 3". Na tabela, tire a linha de `preparador.py`. O total passa de 65 para 51 violações e de 11 para
   6 erros do `mypy`. Antes de escrever, confirme os números rodando o verificador e o `mypy` nos módulos que faltam.
3. Depois da seção "Fatia 2: agente (feita)", acrescente a seção "Fatia 3: preparo (feita)". Ela leva:
   - o caminho deste plano;
   - os 5 módulos novos;
   - as 8 decisões de "Decisões que ajustam a spec", em uma linha cada;
   - a lista dos testes movidos: 6 para `tests/test_git.py`, 3 para `tests/test_segredos.py`, 2 para
     `tests/test_diff.py` e 10 funções para `tests/test_worktree.py`, todos com o mesmo nome e nenhum renomeado.
4. Na seção "Política de erros", no parágrafo "Cada exceção nasce na fatia...", troque "as de branch e `DiffVazio` na
   3" por "as de branch na 3, `DiffVazio` na 6".

- [ ] **Passo 5: commit da spec**

```bash
git add docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md
git commit -m "docs: spec registra a fatia 3 feita, as trocas em relação ao texto e o ponto de partida da fatia 4" \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Passo 6: enviar a cópia de segurança**

Rode `git push github refatoracao/poo-solid`.
Esperado: o push aceito, sem PR. O PR único para a `main` sai só ao fim da fatia 6.
