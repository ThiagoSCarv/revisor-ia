# Correções do banco de dev (Plano 1) — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a preparação do banco de dev do ERP nunca derruba a rodada por erro no reset e nunca apaga, no fim,
uma linha de `CF_VERSAO_ERP` que não seja de uma versão da branch testada.

**Architecture:** `BancoErp.excluir_acima_de` ganha o parâmetro `permitidas`: lista e confere as linhas na mesma
transação do DELETE e sobe `VersaoAlheia` sem apagar nada se alguma for de outra versão. `preparar_banco._devolver`
passa `permitidas=set(analise.novas)` e transforma `VersaoAlheia` em aviso. Erro no reset vira achado. Sem a versão
do início, o fim não apaga.

**Tech Stack:** Python 3.12, PyMySQL (produção), sqlite3 e fakes (testes), pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-16-correcoes-revisao-teste-usuario.md`, seção "Plano 1: banco de dev".
O Plano 2 (fluxo e memória) é separado e não depende deste.

---

## Global Constraints

- Branch `feature/teste-usuario`. Commits no estilo do repo (`teste de usuário: ...`) e **sem** `Co-Authored-By`
  (regra das Partes A e B).
- `$TESTES` abaixo significa `.venv/bin/python -m pytest -q`. Sem Python na máquina, use a linha de Docker de
  `docs/teste-usuario/README.md`, seção "Como rodar os testes".
- No fim de cada task: `$TESTES tests` inteiro verde e `.venv/bin/ruff check .` limpo (limite de 120 colunas).
- Nada toca o banco de verdade: os testes usam `_BancoFalso` (`tests/test_preparar_banco.py`) e sqlite em memória
  (`tests/test_banco_erp.py`).
- Com `REVISOR_TESTE_USUARIO=false`, nada disto roda: o ciclo de `main` não muda.

## Arquivos

| Arquivo | Muda |
|---|---|
| `revisor_ia/banco_erp.py` | `VersaoAlheia`; `excluir_acima_de(versao, permitidas=None)` |
| `revisor_ia/preparar_banco.py` | `_resetar` (1.1), `_devolver` / `_alvo_da_devolucao` (1.2), `_sem_versao_inicial` (1.3), mensagens e docstring |
| `tests/test_banco_erp.py` | testes de `permitidas` |
| `tests/test_preparar_banco.py` | `_BancoFalso` com `permitidas`; testes de 1.1, 1.2 e 1.3 |
| `docs/teste-usuario/README.md` | "Decisão 1" e "Pendências conhecidas" |
| `docs/superpowers/plans/2026-12-15-teste-usuario-parte-b.md` | tira o item "Endurecer" (virou a Task 4 daqui) |

---

### Task 1: erro no reset vira achado (spec 1.1)

**Files:**
- Modify: `revisor_ia/preparar_banco.py:169-183` (`_resetar`) e constantes no topo
- Test: `tests/test_preparar_banco.py`

- [ ] **Step 1: Substituir o teste antigo pelos novos**

Em `tests/test_preparar_banco.py`, troque o import do topo:

```python
from revisor_ia.banco_erp import ExclusaoDivergente, LinhaVersao, SemLinhaDaMaster
```

Apague o teste `test_erro_no_reset_inicial_propaga_sem_devolver` inteiro: ele fixa o comportamento que esta task
corrige. No lugar dele, cole:

```python
@pytest.mark.parametrize("erro", [ConnectionError("sem rede"), ExclusaoDivergente("atingiria 3, listadas 2")])
def test_erro_no_reset_vira_achado_e_segue_sem_reset(erro):
    banco = _BancoFalso(["206.1"], erros=[erro])
    with banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo:
        assert preparo.resetou is False
        assert preparo.versao_inicial == "206.1" and preparo.blocos_rodam is True
        banco.acrescentar("206.2")
    assert any("reset" in achado and type(erro).__name__ in achado and "206.1" in achado
               for achado in preparo.achados)
    assert all("não foi resetado para a versão da master" in achado for achado in preparo.achados)
    assert [linha.versao for linha in preparo.excluidas_depois] == ["206.2"]
    assert banco.versao_atual() == "206.1"


def test_erro_no_reset_nao_encadeia_a_excecao_no_corpo():
    banco = _BancoFalso(["206.1"], erros=[ConnectionError("sem rede")])
    with pytest.raises(RuntimeError) as erro:
        with banco_preparado(_analise(), banco, IDEMPOTENTE):
            raise RuntimeError("ERP não subiu")
    assert erro.value.__context__ is None


def test_ctrl_c_no_reset_propaga_sem_seguir():
    banco = _BancoFalso(["206.1"], erros=[KeyboardInterrupt()])
    with pytest.raises(KeyboardInterrupt):
        with banco_preparado(_analise(), banco, IDEMPOTENTE):
            pytest.fail("o corpo não pode rodar depois de Ctrl-C no reset")
    assert banco.exclusoes == 1 and banco.leituras == 0
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `$TESTES tests/test_preparar_banco.py -k "reset"`
Expected: FAIL em `test_erro_no_reset_vira_achado_e_segue_sem_reset` (os dois parâmetros) e em
`test_erro_no_reset_nao_encadeia_a_excecao_no_corpo`, com `ConnectionError: sem rede` /
`ExclusaoDivergente` saindo do `with`. `test_ctrl_c_no_reset_propaga_sem_seguir` já passa.

- [ ] **Step 3: Implementar**

Em `revisor_ia/preparar_banco.py`, logo depois de `SEM_RESET = ...`, acrescente:

```python
MSG_RESET_FALHOU = ("O reset do banco do ERP para a versão da master ({master}) falhou ({erro}), por isso o banco "
                    "não foi resetado para a versão da master antes de subir a branch.")
```

Troque `_resetar` inteiro por:

```python
def _resetar(preparo: PreparoBanco, banco: BancoErp) -> None:
    """Erro no reset vira achado e a rodada segue sem ele; só Ctrl-C (BaseException) continua subindo.

    O excluir_acima_de faz rollback ao falhar: depois de um reset que falhou, o banco está como estava.
    """
    master = preparo.analise.versao_master
    falha = None
    try:
        preparo.excluidas_antes = banco.excluir_acima_de(master)
    except SemLinhaDaMaster:
        falha = (f"O banco não tem linha da versão da master ({master}) em {TABELA_VERSAO}, por isso não foi "
                 "resetado para a versão da master antes de subir a branch.")
    except Exception as erro:
        falha = MSG_RESET_FALHOU.format(master=master, erro=type(erro).__name__)
    if falha:  # fora do except: o erro do reset não fica encadeado numa exceção do corpo do with
        preparo.achados.append(falha)
        log.warning("%s", falha)
        return
    preparo.resetou = preparo.blocos_rodam = True
    preparo.versao_inicial = master
    log.info("Banco do ERP voltou à versão %s para a branch; linhas excluídas: %s", master,
             _versoes(preparo.excluidas_antes))
```

`banco_preparado` não muda: com `resetou=False`, ele já chama `_ler_versao_inicial` e o `finally` com `_devolver`.

- [ ] **Step 4: Rodar e ver passar**

Run: `$TESTES tests` e `.venv/bin/ruff check .`
Expected: tudo PASS (inclui `test_sem_linha_da_master_nao_reseta_e_vira_achado` e
`test_sem_linha_da_master_nao_encadeia_a_excecao_no_corpo`), ruff limpo.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/preparar_banco.py tests/test_preparar_banco.py
git commit -m "teste de usuário: erro no reset do banco vira achado e a rodada segue"
```

---

### Task 2: `excluir_acima_de` com versões permitidas (spec 1.2, parte do banco)

**Files:**
- Modify: `revisor_ia/banco_erp.py:25-84`
- Test: `tests/test_banco_erp.py`

- [ ] **Step 1: Escrever os testes**

Em `tests/test_banco_erp.py`, troque o import:

```python
from revisor_ia.banco_erp import (BancoErp, ExclusaoDivergente, LinhaVersao, SemLinhaDaMaster, VersaoAlheia,
                                  conectar_pymysql)
```

Cole depois de `test_delete_que_apagaria_linha_nao_listada_desfaz`:

```python
def test_excluir_com_permitidas_apaga_quando_todas_sao_da_branch():
    banco, con, conexao = _banco((10, "206.1"), (11, "206.2"), (12, "206.3"))

    excluidas = banco.excluir_acima_de("206.1", permitidas={"206.2", "206.3"})

    assert [linha.versao for linha in excluidas] == ["206.2", "206.3"]
    assert _ids(con) == [10]
    assert conexao.commits == 1


def test_excluir_com_versao_alheia_nao_apaga_nada_e_desfaz():
    banco, con, conexao = _banco((10, "206.1"), (11, "206.2"), (12, "207.3"), (13, "207.4"), (14, "207.3"))

    with pytest.raises(VersaoAlheia) as erro:
        banco.excluir_acima_de("206.1", permitidas={"206.2", "206.3"})

    assert erro.value.versoes == ["207.3", "207.4"]  # na ordem das linhas, sem repetir
    assert "207.3" in str(erro.value)
    assert _ids(con) == [10, 11, 12, 13, 14]
    assert conexao.sqls_delete == []
    assert conexao.rollbacks == 1 and conexao.commits == 0
    assert conexao.fechamentos == 1  # a conferência e o DELETE usam a mesma conexão
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `$TESTES tests/test_banco_erp.py`
Expected: FAIL na coleta com `ImportError: cannot import name 'VersaoAlheia'`.

- [ ] **Step 3: Implementar**

Em `revisor_ia/banco_erp.py`, depois de `class ExclusaoDivergente`, acrescente:

```python
class VersaoAlheia(Exception):
    """Acima da versão-alvo há linha de uma versão fora das permitidas: de outra branch ou de outra pessoa."""

    def __init__(self, versoes: list[str]):
        super().__init__(f"Há linhas de versões que não são desta branch acima da versão-alvo: {', '.join(versoes)}; "
                         "nada foi excluído")
        self.versoes = versoes
```

Troque a assinatura e o começo de `excluir_acima_de` (o resto do método fica igual):

```python
    def excluir_acima_de(self, versao: str, permitidas: set[str] | None = None) -> list[LinhaVersao]:
        """Apaga as linhas acima da última de `versao`.

        Com `permitidas`, só apaga se todas essas linhas forem de versões permitidas; senão sobe VersaoAlheia sem
        apagar nada. A lista, a conferência e o DELETE ficam na mesma conexão e transação, e uma linha gravada
        entre a lista e o DELETE ainda cai no ExclusaoDivergente.
        """
        con = self._conectar()
        try:
            cursor = con.cursor()
            id_master = self._id_da_master(cursor, versao)
            linhas = self._listar_acima(cursor, id_master)
            if permitidas is not None:
                alheias = list(dict.fromkeys(linha.versao for linha in linhas if linha.versao not in permitidas))
                if alheias:
                    raise VersaoAlheia(alheias)
            if linhas:
```

O `except BaseException` já existente faz o rollback e relança o `VersaoAlheia`.

- [ ] **Step 4: Rodar e ver passar**

Run: `$TESTES tests` e `.venv/bin/ruff check .`
Expected: tudo PASS, ruff limpo.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/banco_erp.py tests/test_banco_erp.py
git commit -m "teste de usuário: exclusão de versões só com as versões permitidas"
```

---

### Task 3: a devolução no fim só apaga versões da branch (spec 1.2)

**Files:**
- Modify: `revisor_ia/preparar_banco.py:16-17` (import), `:24-35` (mensagens), `:92-145` (`_alvo_da_devolucao`,
  `_da_rodada`, `_devolver`)
- Test: `tests/test_preparar_banco.py`

- [ ] **Step 1: Ensinar `permitidas` ao `_BancoFalso`**

Em `tests/test_preparar_banco.py`, troque o import:

```python
from revisor_ia.banco_erp import ExclusaoDivergente, LinhaVersao, SemLinhaDaMaster, VersaoAlheia
```

No `_BancoFalso`, em `__init__`, acrescente depois de `self.leituras = 0`:

```python
        self.permitidas = []  # o `permitidas` recebido em cada chamada de excluir_acima_de
```

Troque `excluir_acima_de` do fake por:

```python
    def excluir_acima_de(self, versao, permitidas=None):
        chamada = self.exclusoes
        self.exclusoes += 1
        self.permitidas.append(permitidas)
        if chamada < len(self.erros) and self.erros[chamada] is not None:
            raise self.erros[chamada]
        ids = [linha.id for linha in self.linhas if linha.versao == versao]
        if not ids:
            raise SemLinhaDaMaster(f"Não há linha da versão {versao}")
        acima = [linha for linha in self.linhas if linha.id > max(ids)]
        if permitidas is not None:
            alheias = list(dict.fromkeys(linha.versao for linha in acima if linha.versao not in permitidas))
            if alheias:
                raise VersaoAlheia(alheias)
        self.linhas = [linha for linha in self.linhas if linha.id <= max(ids)]
        return acima
```

- [ ] **Step 2: Escrever os testes**

Cole no fim dos testes de devolução (antes de `test_conferir_versao_aponta_a_ultima_nova`):

```python
def test_devolucao_so_permite_as_versoes_novas_e_o_reset_nao_restringe():
    banco = _BancoFalso(["206.1"])
    with banco_preparado(_analise(), banco, IDEMPOTENTE):
        banco.acrescentar("206.2")
    assert banco.permitidas == [None, {"206.2", "206.3"}]


def test_versao_de_outra_pessoa_durante_o_teste_nao_e_apagada():
    banco = _BancoFalso(["206.1", "206.5"])  # 206.5 é de outra branch e sai no reset, como hoje
    with banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo:
        assert preparo.resetou is True
        banco.acrescentar("206.2")
        banco.acrescentar("207.3")  # outro ERP ligado no mesmo banco migrou durante o teste
    assert [linha.versao for linha in banco.linhas] == ["206.1", "206.2", "207.3"]
    assert preparo.excluidas_depois == []
    assert preparo.devolucao_tentada is True
    assert "207.3" in preparo.falha_ao_devolver and "206.1" in preparo.falha_ao_devolver
    assert "206.2, 206.3" in preparo.falha_ao_devolver


def test_sem_reset_versao_de_outra_pessoa_durante_o_teste_nao_e_apagada():
    banco = _BancoFalso(["206.1"])
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        banco.acrescentar("206.2")
        banco.acrescentar("207.3")
    assert [linha.versao for linha in banco.linhas] == ["206.1", "206.2", "207.3"]
    assert "207.3" in preparo.falha_ao_devolver


def test_sobre_versao_de_outra_branch_versao_alheia_tambem_nao_e_apagada():
    banco = _BancoFalso(["206.1", "206.5"])
    with banco_preparado(_analise(novas=("206.6",), problema="sem equals da master"), banco, IDEMPOTENTE) as preparo:
        assert preparo.versao_inicial == "206.5"
        banco.acrescentar("206.6")
        banco.acrescentar("207.3")
    assert [linha.versao for linha in banco.linhas] == ["206.1", "206.5", "206.6", "207.3"]
    assert "207.3" in preparo.falha_ao_devolver and "206.5" in preparo.falha_ao_devolver
```

- [ ] **Step 3: Rodar e ver falhar**

Run: `$TESTES tests/test_preparar_banco.py`
Expected: FAIL nos 4 testes novos. Hoje o fim chama `excluir_acima_de(alvo)` sem `permitidas`: o primeiro vê
`[None, None]`, e os outros três veem as linhas apagadas e `falha_ao_devolver` `None`. Os testes antigos passam.

- [ ] **Step 4: Implementar**

Em `revisor_ia/preparar_banco.py`, troque o import:

```python
from .banco_erp import TABELA_VERSAO, BancoErp, LinhaVersao, SemLinhaDaMaster, VersaoAlheia
```

Depois de `MSG_BANCO_NAO_VOLTOU_AO_INICIO = (...)`, acrescente:

```python
MSG_VERSAO_ALHEIA = (
    "ATENÇÃO: o banco do ERP NÃO foi devolvido para a versão {alvo}: durante a rodada apareceram em "
    f"{TABELA_VERSAO} versões que não são desta branch ({{alheias}}), provavelmente de outro ERP ligado no mesmo "
    "banco. Nada foi apagado. Corrija à mão: apague só as linhas acima da última com VERSAO = '{alvo}' que tenham "
    "VERSAO desta branch ({novas}). Até isso ser feito, o ERP de outras branches sobe com as migrações desta."
)
```

Troque `_alvo_da_devolucao` e apague `_da_rodada` (a conferência de `permitidas` faz o papel dela agora):

```python
def _alvo_da_devolucao(preparo: PreparoBanco, atual: str) -> str | None:
    """Versão até onde o fim apaga, ou None se não há o que apagar.

    Banco que começou numa versão de outra branch volta só até ela; nos outros casos volta à master, se o fim
    passou dela. Quem garante que só linhas da branch saem é o `permitidas` do excluir_acima_de.
    """
    analise = preparo.analise
    if _de_outra_branch(preparo):
        inicio = preparo.versao_inicial
        return inicio if atual != inicio and (atual in analise.novas or acima_de(atual, inicio)) else None
    master = analise.versao_master
    return master if atual in analise.novas or acima_de(atual, master) else None
```

Em `_devolver`, troque a docstring, a linha do `excluir_acima_de` e acrescente o `except VersaoAlheia` **antes**
do `except BaseException`:

```python
def _devolver(preparo: PreparoBanco, banco: BancoErp) -> None:
    """Decide pelo estado do fim: só apaga linhas de versões da branch (analise.novas); nunca grava versão."""
    master = preparo.analise.versao_master
    alvo = preparo.versao_inicial if _de_outra_branch(preparo) else master
    try:
        atual = banco.versao_atual()
        alvo = _alvo_da_devolucao(preparo, atual)
        if alvo is None:
            log.info("Banco do ERP na versão %s no fim, fora das migrações da branch: nada a devolver",
                     atual or VERSAO_DESCONHECIDA)
            return
        preparo.devolucao_tentada = True
        preparo.excluidas_depois = banco.excluir_acima_de(alvo, permitidas=set(preparo.analise.novas))
        log.info("Banco do ERP devolvido à versão %s; linhas excluídas: %s", alvo,
                 _versoes(preparo.excluidas_depois))
    except VersaoAlheia as erro:
        preparo.falha_ao_devolver = MSG_VERSAO_ALHEIA.format(alvo=alvo, alheias=", ".join(erro.versoes),
                                                             novas=", ".join(preparo.analise.novas))
        log.warning("%s", preparo.falha_ao_devolver)
    except BaseException as erro:
```

O corpo do `except BaseException` fica igual.

- [ ] **Step 5: Rodar e ver passar**

Run: `$TESTES tests` e `.venv/bin/ruff check .`
Expected: tudo PASS, ruff limpo. Se algum teste antigo falhar, ele esperava apagar uma versão fora de `novas`:
pare e confira com a spec antes de mudar o teste.

- [ ] **Step 6: Commit**

```bash
git add revisor_ia/preparar_banco.py tests/test_preparar_banco.py
git commit -m "teste de usuário: devolução do banco só apaga versões da branch"
```

---

### Task 4: sem a versão do início, o fim não apaga (spec 1.3)

**Files:**
- Modify: `revisor_ia/preparar_banco.py:1-9` (docstring), mensagens, `_devolver`, `_ler_versao_inicial:147-157`
- Test: `tests/test_preparar_banco.py`

- [ ] **Step 1: Escrever os testes**

Cole depois de `test_sem_reset_com_leitura_falhando_vira_achado_e_aviso_de_nao_devolvido`:

```python
def test_leitura_inicial_falhando_e_fim_numa_versao_da_branch_nao_apaga_e_avisa():
    banco = _BancoFalso(["206.1"], falhar_leitura=True)
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        assert preparo.versao_inicial is None
        banco.falhar_leitura = False
        banco.acrescentar("206.2")
    assert banco.exclusoes == 0
    assert [linha.versao for linha in banco.linhas] == ["206.1", "206.2"]
    assert preparo.devolucao_tentada is False
    assert "206.2" in preparo.falha_ao_devolver and "não pôde ser lida" in preparo.falha_ao_devolver


def test_leitura_inicial_falhando_e_fim_na_master_nao_avisa():
    banco = _BancoFalso(["206.1"], falhar_leitura=True)
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        banco.falhar_leitura = False
    assert banco.exclusoes == 0
    assert preparo.falha_ao_devolver is None


def test_leitura_inicial_falhando_o_achado_nao_promete_devolver():
    banco = _BancoFalso(["206.1"], falhar_leitura=True)
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        pass
    (achado_da_leitura,) = [achado for achado in preparo.achados if "ler a versão" in achado]
    assert "não é devolvido" in achado_da_leitura
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `$TESTES tests/test_preparar_banco.py -k leitura_inicial`
Expected: FAIL em `..._fim_numa_versao_da_branch_nao_apaga_e_avisa` (hoje o fim apaga 206.2) e em
`..._o_achado_nao_promete_devolver` (o achado de hoje diz "é devolvido"). `..._fim_na_master_nao_avisa` já passa
e fica como guarda.

- [ ] **Step 3: Implementar**

Em `revisor_ia/preparar_banco.py`, depois de `MSG_VERSAO_ALHEIA = (...)`, acrescente:

```python
MSG_INICIO_DESCONHECIDO = (
    "ATENÇÃO: o banco do ERP NÃO foi devolvido: a versão dele antes da rodada não pôde ser lida, e no fim ele está "
    f"na versão {{atual}}. Sem saber até onde voltar, nada foi apagado. Corrija à mão: em {TABELA_VERSAO}, apague "
    "só as linhas acima da versão em que o banco estava antes da rodada que tenham VERSAO desta branch ({novas}). "
    "Até isso ser feito, o ERP de outras branches sobe com as migrações desta."
)
```

Acrescente antes de `_devolver`:

```python
def _sem_versao_inicial(preparo: PreparoBanco, banco: BancoErp) -> None:
    """Sem a versão do início não dá para saber até onde voltar: nunca apaga; avisa se o fim passou da master."""
    analise = preparo.analise
    try:
        atual = banco.versao_atual()
    except BaseException as erro:
        _avisar_sem_versao_inicial(preparo, VERSAO_DESCONHECIDA)
        if not isinstance(erro, Exception):  # Ctrl-C: avisa e continua subindo
            raise
        return
    if atual in analise.novas or acima_de(atual, analise.versao_master):
        _avisar_sem_versao_inicial(preparo, atual)


def _avisar_sem_versao_inicial(preparo: PreparoBanco, atual: str) -> None:
    preparo.falha_ao_devolver = MSG_INICIO_DESCONHECIDO.format(atual=atual, novas=", ".join(preparo.analise.novas))
    log.warning("%s", preparo.falha_ao_devolver)
```

No começo de `_devolver`, logo depois da docstring, acrescente:

```python
    if preparo.versao_inicial is None:  # só sem reset: o reset grava a master como versão inicial
        _sem_versao_inicial(preparo, banco)
        return
```

Em `_ler_versao_inicial`, troque o achado da leitura que falhou por:

```python
        preparo.achados.append(f"Não foi possível ler a versão do banco do ERP antes de subir a branch "
                               f"({type(erro).__name__}): não dá para saber se os blocos novos vão rodar nem até "
                               f"onde voltar, por isso no fim o banco não é devolvido à versão da master ({master}) "
                               "automaticamente.")
```

Troque a docstring do módulo (linhas 1 a 9) por:

```python
"""Prepara o banco do ERP para subir a branch e o devolve no fim.

Antes de subir o ERP da branch, as linhas de CF_VERSAO_ERP acima da versão da master são apagadas, para que os
blocos novos do AtualizarErp rodem. Se esse reset falhar, vira achado e a rodada segue sem ele. No fim (mesmo com
erro ou Ctrl-C), a versão do banco é lida de novo e ele volta à master, ou à versão de outra branch em que estava
antes da rodada. O fim só apaga linhas de versões desta branch (analise.novas): se acima do alvo houver linha de
outra versão, de outro ERP ligado no mesmo banco, nada é apagado. Sem a versão do início, nada é apagado.
Quando a devolução não acontece, vira aviso em falha_ao_devolver, nunca silêncio.
"""
```

- [ ] **Step 4: Rodar e ver passar**

Run: `$TESTES tests` e `.venv/bin/ruff check .`
Expected: tudo PASS (inclui `test_sem_reset_com_leitura_falhando_vira_achado_e_aviso_de_nao_devolvido`, que
agora recebe `MSG_INICIO_DESCONHECIDO` com "desconhecida"), ruff limpo.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/preparar_banco.py tests/test_preparar_banco.py
git commit -m "teste de usuário: sem a versão do início o banco não é apagado no fim"
```

---

### Task 5: documentação

**Files:**
- Modify: `docs/teste-usuario/README.md` ("Decisões tomadas" item 1 e "Pendências conhecidas")
- Modify: `docs/superpowers/plans/2026-12-15-teste-usuario-parte-b.md:193-195`

- [ ] **Step 1: README, Decisão 1**

Em `docs/teste-usuario/README.md`, troque o item 1 de "Decisões tomadas na implementação" (o que começa com
"**A devolução do banco no fim é decidida pela versão vista no fim:**") por:

```markdown
1. **A devolução do banco no fim só apaga linhas de versões da branch** (`analise.novas`). Se aparecer acima do
   alvo uma linha de outra versão (outro ERP ligado no mesmo banco), nada é apagado e o comentário avisa para
   corrigir à mão. Se a versão do início não pôde ser lida, nada é apagado. Se errada, o banco fica com linhas da
   branch e precisa de limpeza manual.
```

- [ ] **Step 2: README, Pendências**

Na mesma página, em "Pendências conhecidas", apague o item que começa com "**Endurecer na B5:**" (as duas
linhas dele). Ele foi feito na Task 4.

- [ ] **Step 3: Plano B**

Em `docs/superpowers/plans/2026-12-15-teste-usuario-parte-b.md`, apague as três linhas do item que começa com
"- Endurecer (resíduo da revisão final da Parte A):". **Atenção:** a terceira linha termina em
"... → nada apagado." e a linha seguinte (`` `Infra` → `Resultado.INFRA` ...``) é de outro assunto: ela fica.
Confira com `git diff` que só o item "Endurecer" saiu.

- [ ] **Step 4: Conferir e commitar**

Run: `$TESTES tests` e `.venv/bin/ruff check .`
Expected: tudo PASS, ruff limpo.

```bash
git add docs/teste-usuario/README.md docs/superpowers/plans/2026-12-15-teste-usuario-parte-b.md
git commit -m "docs: devolução do banco só apaga versões da branch"
```

---

## Pronto quando

- Nenhum erro do reset sai de `banco_preparado`, exceto Ctrl-C (Task 1).
- Nenhum caminho do fim apaga uma linha com versão fora de `analise.novas` (Tasks 2 e 3).
- Sem a versão do início, o fim não apaga e avisa quando o banco passou da master (Task 4).
- O README traz a regra nova, e o plano B não traz mais o item "Endurecer" (Task 5).
- `$TESTES tests` verde e `ruff check .` limpo.
