# Correções da refatoração de etapas desacopladas: plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Corrigir os dois bugs latentes da branch `refactor/etapas-desacopladas` (aparecem quando o teste de usuário
entrar na rodada) e alinhar o código novo a SOLID e Object Calisthenics, sem mudar o comportamento da rodada só de
revisão que roda hoje.

**Architecture:** A rodada (`Rodada`, `Veredito`, coleção `Vereditos` e o contrato `ExecutorDeEtapa`) sai de
`decisao.py` para `rodada.py`. O `Ciclo` deixa de montar a `EtapaRevisao` e passa a receber os executores já montados
em `__main__.py`. A desistência e o aviso antecipado passam a decidir pelo mesmo método
(`_decidir_com_gravados`). `publicador.py` é dividido em revisão, credenciais e teste de usuário.

**Tech Stack:** Python 3, pytest, ruff, sqlite3.

**Comandos (sempre a partir da raiz do repositório):**
- Testes: `.venv/bin/python -m pytest -q`
- Um teste: `.venv/bin/python -m pytest -q tests/ARQUIVO.py::NOME`
- Lint: `.venv/bin/ruff check .`

**Regra do repositório:** altere arquivos só com as ferramentas Edit/Write. Nada de `sed -i`, heredoc ou `cat >`.

**Linha de base:** 556 testes passando e ruff limpo em `3e6f4e8`.

| Task | O quê | Tempo |
|---|---|---|
| 1 | Bug: comentário da decisão que falha aborta o ciclo | 15 min |
| 2 | `sombra` sai dos parâmetros de `decisao` (fonte única: `config`) | 20 min |
| 3 | `rodada.py`: `Vereditos` como coleção e contrato `ExecutorDeEtapa` | 30 min |
| 4 | `_decidir_com_gravados` + bug: retomada sem branch ignora o grave | 30 min |
| 5 | `Ciclo` recebe os executores (DIP/OCP) | 30 min |
| 6 | `Contexto.aplicar_verificacao` (tell, don't ask) | 15 min |
| 7 | Migração traduz os resultados antigos para o vocabulário das rodadas | 15 min |
| 8 | Cosmética: `prompt.py` e indentação de `publicador.py` | 15 min |
| 9 | Divide `publicador.py` em `credenciais.py` e `publicador_teste.py` | 45 min |

---

### Task 1: comentário da decisão que falha não aborta mais o ciclo

**Problema:** `decisao._comentar_decisao` não trata `FalhaComentario`. Na desistência (`Ciclo._falha_local`, chamado
de dentro do `except` de `executar`), essa exceção escapa: os chamados seguintes do ciclo não rodam e a rodada nunca
fecha, de novo a cada ciclo. Correção: o comentário da decisão passa a ser de melhor esforço (cada etapa já publicou o
que achou), e a devolução acontece mesmo assim. `ComentarioPublico` e `ErroJira` indisponível continuam subindo.

**Files:**
- Modify: `revisor_ia/decisao.py` (`_comentar_decisao`)
- Test: `tests/test_decisao.py`, `tests/test_ciclo.py`

- [ ] **Step 1: Escrever os testes que falham**

Em `tests/test_decisao.py`, no fim do arquivo:

```python
def test_comentario_da_decisao_que_falha_nao_impede_a_devolucao():
    jira = FakeJira()
    jira.falhas_comentario = {0}
    assert fechar(jira, config_teste(devolver=True), "PROJ-1", False,
                  [revisao(reprova=True), do_teste()]) == Resultado.DEVOLVIDO
    assert jira.transicionados == [("PROJ-1", "31")] and jira.comentarios == []
```

Em `tests/test_ciclo.py`, no fim do arquivo:

```python
def test_comentario_da_decisao_recusado_nao_impede_a_devolucao(cenario):
    _, jira, banco, _ = cenario
    jira.falhas_comentario = {1}  # 0 é o comentário da revisão; 1, o da decisão
    revisar = RevisarFalso(resultado_ok(saida([achado("grave")])))
    ciclo(cenario, revisar, etapas=(Etapa.REVISAO, Etapa.TESTE_USUARIO), testar_usuario=EtapaTesteFalsa(),
          devolver=True).executar()
    assert jira.transicionados == [("PROJ-1", "31")] and decisao_da_rodada(banco) == "devolvido"
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest -q tests/test_decisao.py::test_comentario_da_decisao_que_falha_nao_impede_a_devolucao tests/test_ciclo.py::test_comentario_da_decisao_recusado_nao_impede_a_devolucao`
Expected: os 2 FALHAM com `FalhaComentario`.

- [ ] **Step 3: Implementar**

Em `revisor_ia/decisao.py`, depois dos imports:

```python
import logging
```

(junto dos outros imports da biblioteca padrão) e, depois das constantes `MSG_*`:

```python
log = logging.getLogger("revisor_ia")
```

Troque `_comentar_decisao` por:

```python
def _comentar_decisao(jira, config: Configuracao, chave: str, sombra: bool, reprovam: list[Veredito]) -> None:
    """Melhor esforço: o comentário de cada etapa já mostra o que ela achou. Perder este não pode impedir a
    devolução nem travar a desistência da rodada; comentário público e Jira fora do ar continuam subindo."""
    etapas = " e ".join(NOMES_DAS_ETAPAS.get(v.etapa, v.etapa) for v in reprovam)
    try:
        comentar(jira, chave, comentario_aviso(sombra, MSG_DECISAO.format(etapas=etapas),
                                               aviso_de_devolucao(config, sombra, True)))
    except FalhaComentario:
        log.warning("comentário da decisão de %s não saiu", chave)
```

- [ ] **Step 4: Rodar a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check .`
Expected: 558 passed; `All checks passed!`

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/decisao.py tests/test_decisao.py tests/test_ciclo.py
git commit -m "correção: comentário da decisão que falha não aborta o ciclo nem impede a devolução

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: `sombra` sai dos parâmetros de `decisao`

**Por quê:** em produção, `sombra` é sempre `config.sombra`. Passar as duas coisas cria duas fontes da mesma
verdade. `Contexto.sombra` continua existindo, porque decide o prefixo do comentário. O teste
`test_a_sombra_do_contexto_decide_a_devolucao` só documenta essa fonte dupla e sai.

**Files:**
- Modify: `revisor_ia/decisao.py`, `revisor_ia/ciclo.py`, `revisor_ia/etapa_revisao.py`
- Test: `tests/test_decisao.py`, `tests/test_publicador.py`

- [ ] **Step 1: Atualizar os testes para a assinatura nova**

`tests/test_decisao.py`:
- Em toda chamada `fechar(jira, CONFIG, "PROJ-1", False, VEREDITOS)`, remova o argumento `False, ` (são 9 chamadas,
  incluindo a da Task 1).
- No teste parametrizado `test_reprovado_com_devolucao_desligada_ou_na_sombra_nao_transiciona`, troque
  `fechar(jira, config_teste(devolver=devolver), "PROJ-1", sombra, [...])` por
  `fechar(jira, config_teste(devolver=devolver, sombra=sombra), "PROJ-1", [...])`.
- Em `test_aviso_de_devolucao`, troque a última linha por:

```python
    assert decisao.aviso_de_devolucao(config_teste(devolver=devolver, sombra=sombra), decide_agora) == esperado
```

`tests/test_publicador.py`:
- Em `rodada_so_de_revisao`, troque as duas linhas que chamam `decisao` por:

```python
    resultado = publicar_revisao(jira, config, ctx, resposta, decisao.aviso_de_devolucao(config, True))
    veredito = decisao.Veredito(Etapa.REVISAO, resultado, reprova=resultado == Resultado.GRAVE)
    return decisao.fechar(jira, config, ctx.chave, [veredito]) if veredito.reprova else resultado
```

- Apague `test_a_sombra_do_contexto_decide_a_devolucao` inteiro.
- Em `test_com_outras_etapas_na_rodada_a_revisao_diz_que_decide_no_fim`:
  `decisao.aviso_de_devolucao(config_teste(devolver=True), decide_agora=False)`.
- Em `test_na_sombra_nao_promete_devolucao_mesmo_com_outras_etapas`:
  `decisao.aviso_de_devolucao(config_teste(devolver=True, sombra=True), decide_agora=False)`.

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest -q tests/test_decisao.py tests/test_publicador.py`
Expected: FALHA com `TypeError` (argumento posicional faltando ou sobrando).

- [ ] **Step 3: Implementar em `revisor_ia/decisao.py`**

Troque as funções abaixo (o corpo do `_comentar_decisao` é o da Task 1, só sem `sombra`):

```python
def devolucao_ligada(config: Configuracao) -> bool:
    return config.devolver and not config.sombra


def aviso_de_devolucao(config: Configuracao, decide_agora: bool) -> str:
    """O que o comentário de uma etapa que reprovou diz sobre a devolução. `decide_agora` é falso quando outras
    etapas ainda vão rodar na mesma rodada: aí quem fala da devolução é o comentário da decisão."""
    if config.sombra:
        return MSG_SOMBRA
    if not config.devolver:
        return MSG_DESLIGADA
    return MSG_SERA_DEVOLVIDO if decide_agora else MSG_DECISAO_NO_FIM


def _devolver_ou_avisar(jira, config: Configuracao, chave: str) -> str:
    try:
        devolver(jira, chave)
        return Resultado.DEVOLVIDO
    except (ErroJira, TransicaoInexistente):
        try:
            comentar(jira, chave, comentario_aviso(config.sombra, MSG_DEVOLUCAO_FALHOU))
        except (FalhaComentario, ErroJira):
            pass
        except ComentarioPublico as erro:
            raise ComentarioPublico(str(erro), Resultado.DEVOLUCAO_FALHOU) from None
        return Resultado.DEVOLUCAO_FALHOU


def _comentar_decisao(jira, config: Configuracao, chave: str, reprovam: list[Veredito]) -> None:
    """Melhor esforço: o comentário de cada etapa já mostra o que ela achou. Perder este não pode impedir a
    devolução nem travar a desistência da rodada; comentário público e Jira fora do ar continuam subindo."""
    etapas = " e ".join(NOMES_DAS_ETAPAS.get(v.etapa, v.etapa) for v in reprovam)
    try:
        comentar(jira, chave, comentario_aviso(config.sombra, MSG_DECISAO.format(etapas=etapas),
                                               aviso_de_devolucao(config, True)))
    except FalhaComentario:
        log.warning("comentário da decisão de %s não saiu", chave)


def fechar(jira, config: Configuracao, chave: str, vereditos: list[Veredito]) -> str:
    """Resultado da rodada. Com mais de uma etapa, a reprovação ganha um comentário próprio com a decisão (os das
    etapas disseram `MSG_DECISAO_NO_FIM`); com uma só, o comentário da etapa já disse o que acontece."""
    reprovam = [v for v in vereditos if v.reprova]
    if not reprovam:
        return Resultado.OK if all(v.completo for v in vereditos) else Resultado.INCOMPLETO
    if len(vereditos) > 1:
        _comentar_decisao(jira, config, chave, reprovam)
    if not devolucao_ligada(config):
        return Resultado.REPROVADO_SEM_DEVOLUCAO
    return _devolver_ou_avisar(jira, config, chave)
```

- [ ] **Step 4: Atualizar quem chama**

`revisor_ia/ciclo.py`:
- `decisao.fechar(self.jira, self.config, pendente.chave, self.config.sombra, gravados)` →
  `decisao.fechar(self.jira, self.config, pendente.chave, gravados)`
- `decisao.aviso_de_devolucao(self.config, self.config.sombra, True)` → `decisao.aviso_de_devolucao(self.config, True)`
- `decisao.fechar(self.jira, self.config, pendente.chave, self.config.sombra, rodada.vereditos)` →
  `decisao.fechar(self.jira, self.config, pendente.chave, rodada.vereditos)`

`revisor_ia/etapa_revisao.py`, em `_publicar`:
- `aviso_de_devolucao(self.config, contexto.sombra, rodada.decide_agora)` →
  `aviso_de_devolucao(self.config, rodada.decide_agora)`

- [ ] **Step 5: Rodar a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check .`
Expected: 557 passed (um teste apagado); `All checks passed!`

- [ ] **Step 6: Commit**

```bash
git add revisor_ia/decisao.py revisor_ia/ciclo.py revisor_ia/etapa_revisao.py tests/test_decisao.py tests/test_publicador.py
git commit -m "refatoração: decisão lê a sombra da configuração, fonte única

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: `rodada.py` com a coleção `Vereditos` e o contrato `ExecutorDeEtapa`

**Por quê:** `decisao.py` mistura o modelo da rodada com a decisão (S). `rodada.vereditos` é uma `list` solta, e quem
decide recalcula reprovados e completos (calisthenics: coleção como objeto próprio). O contrato da etapa existe só
na docstring, e `Ciclo._gravados` usa `hasattr` (L). Com um `Protocol`, `gravado` vira parte obrigatória do contrato.

**Files:**
- Create: `revisor_ia/rodada.py`, `tests/test_rodada.py`
- Modify: `revisor_ia/decisao.py`, `revisor_ia/etapa_revisao.py`, `revisor_ia/ciclo.py`
- Test: `tests/test_decisao.py`, `tests/test_ciclo.py`, `tests/test_publicador.py`

- [ ] **Step 1: Escrever o teste da coleção**

Crie `tests/test_rodada.py`:

```python
from revisor_ia.constantes import Etapa, Resultado
from revisor_ia.rodada import Veredito, Vereditos


def test_vereditos_respondem_o_que_a_decisao_pergunta():
    revisao = Veredito(Etapa.REVISAO, Resultado.GRAVE, reprova=True)
    teste = Veredito(Etapa.TESTE_USUARIO, Resultado.TESTE_INCOMPLETO, reprova=False, completo=False)
    vereditos = Vereditos([revisao, teste])
    assert vereditos.reprovados() == [revisao] and not vereditos.completos()
    assert vereditos.etapas() == (Etapa.REVISAO, Etapa.TESTE_USUARIO) and len(vereditos) == 2
    assert vereditos.da_etapa(Etapa.TESTE_USUARIO) is teste and list(vereditos) == [revisao, teste]


def test_vereditos_vazios():
    vazios = Vereditos()
    assert vazios.reprovados() == [] and vazios.completos() and vazios.etapas() == () and len(vazios) == 0
    assert vazios.da_etapa(Etapa.REVISAO) is None


def test_adicionar_guarda_na_ordem():
    vereditos = Vereditos()
    vereditos.adicionar(Veredito(Etapa.REVISAO, Resultado.OK, reprova=False))
    assert vereditos.etapas() == (Etapa.REVISAO,)
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest -q tests/test_rodada.py`
Expected: FALHA com `ModuleNotFoundError: No module named 'revisor_ia.rodada'`.

- [ ] **Step 3: Criar `revisor_ia/rodada.py`**

```python
"""Uma rodada: o par chamado + data da transição, as etapas que o classificador escolheu e o veredito de cada uma.

O contrato de uma etapa (`ExecutorDeEtapa`) fica aqui; quem decide a rodada é `decisao.fechar`.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Protocol

from .modelos import Chamado, RevisaoAnterior
from .preparador import Preparo
from .vigia import Pendente


@dataclass(frozen=True)
class Veredito:
    """O que uma etapa decidiu. `resultado` é o da etapa (gravado por ela); `completo` falso quando ela não chegou
    a um resultado (falha, teto de passos, credencial na saída): sem reprovação, a rodada fica INCOMPLETO."""
    etapa: str
    resultado: str
    reprova: bool
    completo: bool = True
    saida: dict | None = None


@dataclass
class Vereditos:
    """Os vereditos das etapas que já rodaram, na ordem em que rodaram."""
    itens: list[Veredito] = field(default_factory=list)

    def adicionar(self, veredito: Veredito) -> None:
        self.itens.append(veredito)

    def da_etapa(self, etapa: str) -> Veredito | None:
        return next((v for v in self.itens if v.etapa == etapa), None)

    def reprovados(self) -> list[Veredito]:
        return [v for v in self.itens if v.reprova]

    def completos(self) -> bool:
        return all(v.completo for v in self.itens)

    def etapas(self) -> tuple[str, ...]:
        return tuple(v.etapa for v in self.itens)

    def __iter__(self) -> Iterator[Veredito]:
        return iter(self.itens)

    def __len__(self) -> int:
        return len(self.itens)


@dataclass
class Rodada:
    """O que toda etapa recebe. `etapas` é a escolha do classificador; `vereditos` guarda os das etapas que já
    rodaram nesta rodada (uma etapa pode usá-los como contexto, nunca como pré-requisito)."""
    pendente: Pendente
    chamado: Chamado
    preparo: Preparo
    anterior: RevisaoAnterior | None
    etapas: tuple[str, ...]
    vereditos: Vereditos = field(default_factory=Vereditos)

    @property
    def decide_agora(self) -> bool:
        """Só uma etapa na rodada: o comentário dela já diz o que acontece com o chamado."""
        return len(self.etapas) == 1

    def veredito(self, etapa: str) -> Veredito | None:
        return self.vereditos.da_etapa(etapa)


class ExecutorDeEtapa(Protocol):
    """Uma etapa da rodada: publica o que achou e grava o próprio resultado, sem transicionar o chamado."""

    def __call__(self, rodada: Rodada) -> Veredito:
        """Roda a etapa e devolve o veredito dela."""

    def gravado(self, pendente: Pendente) -> Veredito | None:
        """O veredito que a etapa já gravou nesta rodada (retomada e desistência), ou None."""
```

- [ ] **Step 4: Tirar o modelo de `decisao.py`**

Em `revisor_ia/decisao.py`:
- Apague as classes `Veredito` e `Rodada`.
- Apague os imports `from dataclasses import dataclass, field`, `from .modelos import Chamado, RevisaoAnterior`,
  `from .preparador import Preparo` e `from .vigia import Pendente`.
- Adicione `from .rodada import Veredito, Vereditos`.
- Na docstring do módulo, troque a última frase por: "Cada etapa só publica o que achou e devolve um `Veredito`
  (`rodada.py`); assim cada uma roda sozinha, e o classificador escolhe quais entram na rodada."
- Troque `fechar` por:

```python
def fechar(jira, config: Configuracao, chave: str, vereditos: Vereditos) -> str:
    """Resultado da rodada. Com mais de uma etapa, a reprovação ganha um comentário próprio com a decisão (os das
    etapas disseram `MSG_DECISAO_NO_FIM`); com uma só, o comentário da etapa já disse o que acontece."""
    reprovam = vereditos.reprovados()
    if not reprovam:
        return Resultado.OK if vereditos.completos() else Resultado.INCOMPLETO
    if len(vereditos) > 1:
        _comentar_decisao(jira, config, chave, reprovam)
    if not devolucao_ligada(config):
        return Resultado.REPROVADO_SEM_DEVOLUCAO
    return _devolver_ou_avisar(jira, config, chave)
```

- [ ] **Step 5: Atualizar quem usa o modelo**

`revisor_ia/etapa_revisao.py`: troque `from .decisao import Rodada, Veredito, aviso_de_devolucao` por

```python
from .decisao import aviso_de_devolucao
from .rodada import Rodada, Veredito
```

`revisor_ia/ciclo.py`:
- Troque `from .decisao import Rodada` por `from .rodada import Rodada, Vereditos`.
- Em `processar`, troque `rodada.vereditos.append(self.executores[etapa](rodada))` por
  `rodada.vereditos.adicionar(self.executores[etapa](rodada))`.
- Troque `_gravados` por (sem `hasattr`: `gravado` é parte do contrato):

```python
    def _gravados(self, pendente: vigia.Pendente) -> Vereditos:
        """Vereditos das etapas que já terminaram nesta rodada."""
        gravados = (executor.gravado(pendente) for executor in self.executores.values())
        return Vereditos([veredito for veredito in gravados if veredito])
```

O resto de `_falha_local` continua funcionando com `Vereditos`: `if gravados`, `any(...)`, `len(...)` e `tuple(...)`
usam `__len__` e `__iter__`.

- [ ] **Step 6: Atualizar os testes**

`tests/test_decisao.py`:
- Troque `from revisor_ia.decisao import Veredito, fechar` por

```python
from revisor_ia.decisao import fechar
from revisor_ia.rodada import Veredito, Vereditos
```

- Em toda chamada `fechar(...)`, embrulhe a lista: `[revisao(), do_teste()]` → `Vereditos([revisao(), do_teste()])`
  (vale também para listas montadas em variável, como `vereditos` no teste parametrizado).

`tests/test_publicador.py`, em `rodada_so_de_revisao`:

```python
    veredito = Veredito(Etapa.REVISAO, resultado, reprova=resultado == Resultado.GRAVE)
    return decisao.fechar(jira, config, ctx.chave, Vereditos([veredito])) if veredito.reprova else resultado
```

com `from revisor_ia.rodada import Veredito, Vereditos` nos imports.

`tests/test_ciclo.py`:
- Troque `from revisor_ia.decisao import MSG_DECISAO_NO_FIM, Veredito` por

```python
from revisor_ia.decisao import MSG_DECISAO_NO_FIM
from revisor_ia.rodada import Veredito
```

- Em `EtapaTesteFalsa`, depois de `__call__`, adicione:

```python
    def gravado(self, pendente):
        return None
```

- [ ] **Step 7: Rodar a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check .`
Expected: 560 passed; `All checks passed!`

- [ ] **Step 8: Commit**

```bash
git add revisor_ia/rodada.py revisor_ia/decisao.py revisor_ia/etapa_revisao.py revisor_ia/ciclo.py tests/test_rodada.py tests/test_decisao.py tests/test_publicador.py tests/test_ciclo.py
git commit -m "refatoração: rodada, vereditos e contrato da etapa saem da decisão

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: desistência e aviso antecipado decidem pelo mesmo método (bug da retomada sem branch)

**Problema:** numa rodada retomada (revisão já gravou um grave e o teste falhou), se a branch some (merge) ou fica
ambígua, `_avisar` fecha a rodada como `SEM_BRANCH`/`BRANCH_AMBIGUA` e o grave gravado é ignorado: o chamado não
volta. Além disso, `_falha_local` tem três níveis de aninhamento (calisthenics). Correção: extrair
`_decidir_com_gravados` e usá-lo em `_desistir` e em `_avisar`.

**Comportamento preservado:** sem nada gravado, `_avisar` e a desistência fazem exatamente o que fazem hoje.

**Files:**
- Modify: `revisor_ia/ciclo.py` (`_falha_local`, `_avisar`; novos `_desistir`, `_decidir_com_gravados`)
- Test: `tests/test_ciclo.py`

- [ ] **Step 1: Escrever o teste que falha**

Em `tests/test_ciclo.py`, no fim:

```python
def test_retomada_sem_branch_com_grave_gravado_ainda_devolve(cenario, monkeypatch):
    from revisor_ia import preparador
    _, jira, banco, _ = cenario
    revisar = RevisarFalso(resultado_ok(saida([achado("grave")])))
    testar = EtapaTesteFalsa(erro=RuntimeError("ERP não subiu"))
    executor = ciclo(cenario, revisar, etapas=(Etapa.REVISAO, Etapa.TESTE_USUARIO), testar_usuario=testar,
                     devolver=True)
    with pytest.raises(RuntimeError):
        executor.executar()

    def sem_branch(*_args, **_opcoes):
        raise preparador.BranchNaoEncontrada()

    monkeypatch.setattr(preparador, "preparar", sem_branch)
    executor.executar()
    assert jira.transicionados == [("PROJ-1", "31")] and decisao_da_rodada(banco) == "devolvido"
    aviso = textos_dos_comentarios(jira)[-1]
    assert "branch não encontrada" in aviso and "será devolvido" in aviso
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest -q tests/test_ciclo.py::test_retomada_sem_branch_com_grave_gravado_ainda_devolve`
Expected: FALHA em `jira.transicionados == [...]` (lista vazia; a decisão gravada é `sem_branch`).

- [ ] **Step 3: Implementar em `revisor_ia/ciclo.py`**

Troque `_falha_local` inteiro por:

```python
    def _falha_local(self, pendente: vigia.Pendente, erro: Exception) -> None:
        log.exception("rodada de %s falhou", pendente.chave)
        tentativas = self.banco.contar_tentativa(pendente.chave, pendente.data_transicao, type(erro).__name__)
        if tentativas < TENTATIVAS_POR_CHAMADO:
            return
        try:
            self._desistir(pendente, type(erro).__name__)
        except publicador.ComentarioPublico as publico:
            self._bloquear(pendente, publico)
            raise

    def _desistir(self, pendente: vigia.Pendente, nome_do_erro: str) -> None:
        """Última tentativa: decide com as etapas que terminaram, grava e só então avisa (um aviso que não sai não
        reabre a rodada)."""
        gravados = self._gravados(pendente)
        mensagem = MSG_RODADA_NAO_TERMINOU.format(erro=nome_do_erro) if gravados else MSG_ERRO_REPETIDO
        resultado, destaque = self._decidir_com_gravados(pendente, gravados, Resultado.ERRO_REPETIDO)
        self._encerrar(pendente, gravados.etapas(), resultado)
        try:
            publicador.comentar(self.jira, pendente.chave,
                                publicador.comentario_aviso(self.config.sombra, mensagem, destaque))
        except publicador.FalhaComentario:
            log.warning("aviso de erro repetido de %s não saiu", pendente.chave)

    def _decidir_com_gravados(self, pendente: vigia.Pendente, gravados: Vereditos,
                              sem_reprovacao: str) -> tuple[str, str | None]:
        """(resultado, destaque do aviso) de uma rodada que termina sem rodar as etapas que faltam. Sem reprovação
        gravada, nada é decidido e o resultado é `sem_reprovacao`. Com uma etapa gravada só, `fechar` não comenta:
        o destaque do aviso diz o que acontece com o chamado."""
        if not gravados.reprovados():
            return sem_reprovacao, None
        try:
            resultado = decisao.fechar(self.jira, self.config, pendente.chave, gravados)
        except publicador.ComentarioPublico as publico:
            self._encerrar(pendente, gravados.etapas(), publico.resultado or sem_reprovacao)
            raise
        if len(gravados) > 1 or resultado == Resultado.DEVOLUCAO_FALHOU:
            return resultado, None
        return resultado, decisao.aviso_de_devolucao(self.config, True)
```

Troque `_avisar` por:

```python
    def _avisar(self, pendente, resultado, mensagem) -> None:
        """A rodada termina antes de rodar etapa nova (sem branch, diff vazio...). Numa retomada, o que as etapas já
        gravaram ainda decide: um grave gravado devolve o chamado."""
        gravados = self._gravados(pendente)
        resultado, destaque = self._decidir_com_gravados(pendente, gravados, resultado)
        publicador.comentar(self.jira, pendente.chave,
                            publicador.comentario_aviso(self.config.sombra, mensagem, destaque))
        self._encerrar(pendente, gravados.etapas(), resultado)
```

**Risco aceito (registrar no PR):** em `_avisar` com grave gravado, se a devolução sai e o aviso falha
(`FalhaComentario`), a rodada fica sem linha em `rodadas`. O chamado já saiu do status de teste e não volta à fila,
então o efeito é só a falta da linha no relatório.

- [ ] **Step 4: Rodar a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check .`
Expected: 561 passed; `All checks passed!`. Os testes de desistência (`test_teste_que_nunca_termina_*`) e de
`ComentarioPublico` (`test_comentario_publico_*`) precisam continuar verdes sem alteração.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/ciclo.py tests/test_ciclo.py
git commit -m "correção: rodada retomada que termina sem branch ainda decide com o grave gravado

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: `Ciclo` recebe os executores já montados

**Por quê:** hoje o `Ciclo` instancia `EtapaRevisao` por dentro (D) e ganha um kwarg por etapa nova (O). Os executores
passam a ser montados em `__main__.py` (raiz de composição) e entregues como `dict[Etapa, ExecutorDeEtapa]`.

**Files:**
- Modify: `revisor_ia/ciclo.py` (`__init__`, imports), `revisor_ia/__main__.py`
- Test: `tests/test_ciclo.py`

- [ ] **Step 1: Atualizar os testes para a assinatura nova**

Em `tests/test_ciclo.py`, adicione `from revisor_ia.etapa_revisao import EtapaRevisao` aos imports e troque o helper
`ciclo` por:

```python
def ciclo(cenario, revisar, verificar=None, agora=None, remover_orfaos=lambda: None, etapas=None,
          testar_usuario=None, **config):
    repo, jira, banco, caminho = cenario
    configuracao = config_teste(**config)
    executores = {Etapa.REVISAO: EtapaRevisao(configuracao, banco, jira, repo.git, revisar,
                                              verificar or VerificarFalso(), caminho)}
    if testar_usuario is not None:
        executores[Etapa.TESTE_USUARIO] = testar_usuario
    extra = {"agora": agora} if agora else {}
    if etapas is not None:
        extra["classificar"] = lambda *_: etapas
    return Ciclo(configuracao, banco, jira, repo.git, executores, arquivo_bloqueio=caminho + ".bloqueado",
                 remover_orfaos=remover_orfaos, **extra)
```

Em `test_janela_usa_o_horario_depois_do_fetch`, troque a construção do `executor` por:

```python
    git = GitLento()
    revisao = EtapaRevisao(config_teste(), banco, jira, git, RevisarFalso(resultado_ok()), VerificarFalso(),
                           cenario[3])
    executor = Ciclo(config_teste(), banco, jira, git, {Etapa.REVISAO: revisao},
                     arquivo_bloqueio=cenario[3] + ".bloqueado", remover_orfaos=lambda: None,
                     agora=lambda: relogio[0])
```

Troque os dois testes de caminhos padrão por:

```python
def test_ciclo_sem_caminhos_usa_os_locais_da_base(monkeypatch, tmp_path):
    monkeypatch.setenv("REVISOR_DIR_BASE", str(tmp_path))
    revisao = EtapaRevisao(config_teste(), Banco(":memory:"), FakeJira(), None)
    executor = Ciclo(config_teste(), Banco(":memory:"), FakeJira(), None, {Etapa.REVISAO: revisao})
    assert revisao.caminho_worktree == os.path.join(str(tmp_path), "trabalho", "wt")
    assert executor.arquivo_bloqueio == os.path.join(str(tmp_path), "dados", "BLOQUEADO")


def test_ciclo_sem_base_usa_os_caminhos_do_container():
    revisao = EtapaRevisao(config_teste(), Banco(":memory:"), FakeJira(), None)
    executor = Ciclo(config_teste(), Banco(":memory:"), FakeJira(), None, {Etapa.REVISAO: revisao})
    assert (revisao.caminho_worktree, executor.arquivo_bloqueio) == ("/trabalho/wt", "/dados/BLOQUEADO")
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest -q tests/test_ciclo.py`
Expected: FALHA com `TypeError` no `Ciclo(...)` (o quinto argumento posicional cai em `revisar`) ou em asserts.

- [ ] **Step 3: Implementar em `revisor_ia/ciclo.py`**

Imports: apague `from .etapa_revisao import EtapaRevisao`, `from .revisor import revisar` e
`from .verificador import verificar`; adicione `from collections.abc import Mapping` (biblioteca padrão) e troque
`from .rodada import Rodada, Vereditos` por `from .rodada import ExecutorDeEtapa, Rodada, Vereditos`.

Troque `__init__` por:

```python
class Ciclo:
    def __init__(self, config, banco, jira, git, executores: Mapping[str, ExecutorDeEtapa], agora=agora_utc,
                 arquivo_bloqueio=None, remover_orfaos=remover_orfaos, classificar=etapas_padrao):
        """`executores` liga cada `Etapa` ao executor dela (contrato em `rodada.ExecutorDeEtapa`), montados por quem
        cria o ciclo. `classificar(config, chamado, preparo)` escolhe quais etapas rodam na rodada."""
        self.config = config
        self.banco = banco
        self.jira = jira
        self.git = git
        self.executores = dict(executores)
        self.agora = agora
        self.arquivo_bloqueio = arquivo_bloqueio or locais().arquivo_bloqueio
        self.remover_orfaos = remover_orfaos
        self.classificar = classificar
```

Na docstring de `etapas_padrao`, troque a segunda frase por: "O teste de usuário entra aqui quando o executor dele
for montado em `__main__.py` (B5)."

- [ ] **Step 4: Montar os executores em `revisor_ia/__main__.py`**

Adicione aos imports `from .constantes import Etapa` e `from .etapa_revisao import EtapaRevisao`, e troque a linha
`ciclo = Ciclo(config, Banco(lugar.arquivo_banco), jira, preparador.Git(lugar.dir_clone, ambiente))` por:

```python
    banco = Banco(lugar.arquivo_banco)
    git = preparador.Git(lugar.dir_clone, ambiente)
    ciclo = Ciclo(config, banco, jira, git, {Etapa.REVISAO: EtapaRevisao(config, banco, jira, git)})
```

- [ ] **Step 5: Rodar a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check . && .venv/bin/python -c "import revisor_ia.__main__"`
Expected: 561 passed; `All checks passed!`; o import não imprime nada.

- [ ] **Step 6: Commit**

```bash
git add revisor_ia/ciclo.py revisor_ia/__main__.py tests/test_ciclo.py
git commit -m "refatoração: ciclo recebe os executores das etapas montados por fora

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: `Contexto.aplicar_verificacao` (tell, don't ask)

**Por quê:** `EtapaRevisao.__call__` altera o `Contexto` campo a campo (`metricas`, `verificacao`, `descartados`,
`rebaixados`, `sem_mudanca`). Quem sabe juntar a verificação é o `Contexto`.

**Files:**
- Modify: `revisor_ia/publicador.py` (`Contexto`), `revisor_ia/etapa_revisao.py` (`__call__`)
- Test: `tests/test_publicador.py`

- [ ] **Step 1: Escrever o teste que falha**

Em `tests/test_publicador.py`, adicione aos imports `from revisor_ia.constantes import SituacaoVerificacao` (junto do
import existente de `constantes`) e `from revisor_ia.verificador import ResultadoVerificacao`; no fim do arquivo:

```python
def test_aplicar_verificacao_soma_os_custos_e_guarda_o_que_mudou():
    ctx = contexto(metricas=Metricas())
    verificacao = ResultadoVerificacao(saida(), Metricas(custo_usd=0.25, passos=3), SituacaoVerificacao.OK,
                                       descartados=2, rebaixados=1)
    ctx.aplicar_verificacao(Metricas(custo_usd=0.5, passos=8), verificacao)
    assert (ctx.metricas.custo_usd, ctx.metricas.passos) == (0.75, 11)
    assert (ctx.verificacao, ctx.descartados, ctx.rebaixados) == (SituacaoVerificacao.OK, 2, 1)
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest -q tests/test_publicador.py::test_aplicar_verificacao_soma_os_custos_e_guarda_o_que_mudou`
Expected: FALHA com `AttributeError: 'Contexto' object has no attribute 'aplicar_verificacao'`.

- [ ] **Step 3: Implementar**

Em `revisor_ia/publicador.py`, adicione aos imports:

```python
from typing import TYPE_CHECKING
```

e, depois dos imports do pacote:

```python
if TYPE_CHECKING:
    from .verificador import ResultadoVerificacao
```

Dentro de `class Contexto`, depois do último campo:

```python
    def aplicar_verificacao(self, metricas_da_revisao: Metricas, verificacao: "ResultadoVerificacao") -> None:
        """Junta o custo da revisão e o da verificação, e o que a verificação mudou nos achados."""
        self.metricas.somar(metricas_da_revisao)
        self.metricas.somar(verificacao.metricas)
        self.verificacao = verificacao.situacao
        self.descartados = verificacao.descartados
        self.rebaixados = verificacao.rebaixados
```

Em `revisor_ia/etapa_revisao.py`, em `__call__`:
- Na construção do `contexto`, acrescente `sem_mudanca=preparo.vazio` como último argumento.
- Troque

```python
        if preparo.vazio:
            contexto.sem_mudanca = True
            return self._publicar(rodada, contexto, anterior.saida)
```

por

```python
        if preparo.vazio:
            return self._publicar(rodada, contexto, anterior.saida)
```

- Troque as cinco linhas `contexto.metricas.somar(...)` … `contexto.rebaixados = ...` por

```python
        contexto.aplicar_verificacao(resultado.metricas, verificacao)
```

- [ ] **Step 4: Rodar a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check .`
Expected: 562 passed; `All checks passed!`

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/publicador.py revisor_ia/etapa_revisao.py tests/test_publicador.py
git commit -m "refatoração: contexto da revisão junta a verificação ele mesmo

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: migração traduz os resultados antigos para o vocabulário das rodadas

**Por quê:** a migração copia `revisoes.resultado` tal qual para `rodadas.decisao`. Linhas antigas ficam com `falha`,
`teto_passos` e `credencial`, que hoje viram `incompleto`, e com etapas `revisao` mesmo quando nenhuma etapa rodou
(`sem_branch`, `diff_vazio`, `branch_ambigua`, `erro_repetido`, que hoje gravam etapas vazias). O relatório mensal
mistura os dois vocabulários.

**Pré-condição:** a migração v1 ainda não pode ter rodado em produção. Confira no banco do serviço:
`sqlite3 CAMINHO_DO_BANCO "PRAGMA user_version"` deve dar `0`. Se der `1`, **pare e avise**: aí o certo é uma
migração v2 com `UPDATE`, não editar a v1.

**Files:**
- Modify: `revisor_ia/banco.py` (`MIGRACAO_RODADAS`)
- Test: `tests/test_banco.py`

- [ ] **Step 1: Escrever o teste que falha**

Em `tests/test_banco.py`, depois de `test_migracao_fecha_as_rodadas_das_revisoes_antigas_uma_vez_so`:

```python
def test_migracao_traduz_os_resultados_antigos_para_o_vocabulario_das_rodadas(tmp_path):
    caminho = str(tmp_path / "revisor.sqlite")
    antigo = Banco(caminho)
    antigo.con.execute("PRAGMA user_version = 0")
    for chave, resultado in (("PROJ-1", "falha"), ("PROJ-2", "teto_passos"), ("PROJ-3", "credencial"),
                             ("PROJ-4", "sem_branch"), ("PROJ-5", "devolvido")):
        antigo.registrar_revisao(RegistroRevisao(chave, "d1", resultado))
    antigo.con.close()
    linhas = Banco(caminho).con.execute("SELECT chave, etapas, decisao FROM rodadas ORDER BY chave").fetchall()
    assert [tuple(linha) for linha in linhas] == [
        ("PROJ-1", "revisao", "incompleto"), ("PROJ-2", "revisao", "incompleto"),
        ("PROJ-3", "revisao", "incompleto"), ("PROJ-4", "", "sem_branch"), ("PROJ-5", "revisao", "devolvido")]
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest -q tests/test_banco.py::test_migracao_traduz_os_resultados_antigos_para_o_vocabulario_das_rodadas`
Expected: FALHA no assert (`("PROJ-1", "revisao", "falha")` em vez de `incompleto`).

- [ ] **Step 3: Implementar em `revisor_ia/banco.py`**

Troque o comentário e a constante `MIGRACAO_RODADAS` por:

```python
# Antes das rodadas, a linha em revisoes já tirava o chamado da fila: cada uma vira uma rodada fechada, uma vez só,
# no vocabulário de hoje: sem resultado da revisão é INCOMPLETO, e quem parou antes da revisão não tem etapa.
MIGRACAO_RODADAS = """
INSERT OR IGNORE INTO rodadas (chave, data_transicao, etapas, decisao, criado_em)
SELECT chave, data_transicao,
       CASE WHEN resultado IN ('sem_branch', 'diff_vazio', 'branch_ambigua', 'erro_repetido') THEN ''
            ELSE 'revisao' END,
       CASE WHEN resultado IN ('falha', 'teto_passos', 'credencial') THEN 'incompleto' ELSE resultado END,
       criado_em
FROM revisoes WHERE COALESCE(modo, '') != 'calibragem';
"""
```

- [ ] **Step 4: Rodar a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check .`
Expected: 563 passed; `All checks passed!`

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/banco.py tests/test_banco.py
git commit -m "correção: migração grava as rodadas antigas no vocabulário de hoje

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: cosmética de `prompt.py` e `publicador.py`

Sem teste novo: a suíte existente cobre os textos. Só formatação e imports.

**Files:**
- Modify: `revisor_ia/prompt.py`, `revisor_ia/publicador.py`

- [ ] **Step 1: `prompt.py`: imports sem alias**

Troque as três linhas

```python
from .util import bloco as _bloco
from .util import commit_curto
from .util import neutralizar as _neutralizar
```

por `from .util import bloco, commit_curto, neutralizar` e, no arquivo inteiro, troque as chamadas `_bloco(` por
`bloco(` e `_neutralizar(` por `neutralizar(` (são 7 ocorrências).

- [ ] **Step 2: `prompt.py`: desfazer a reformatação sem relação com a refatoração**

Volte estes quatro trechos ao formato da `main` (conferir com `git show main:revisor_ia/prompt.py`):

```python
CORTE = ("O diff passou de {limite} caracteres e foi cortado em fronteira de arquivo: {quantos} arquivo(s) ficaram "
         "fora dele e estão marcados no mapa da branch. Leia-os com Read. "
         "Sem o diff desses arquivos, só aponte o que tiver certeza de ser código novo da branch.")

INCREMENTO_VERIFICACAO = ("O diff abaixo é só o incremento desde a revisão anterior; a mudança a julgar é a branch "
                          "inteira (os arquivos do mapa). Um achado em código da branch fora deste diff não está "
                          "refutado por isso.")
```

```python
def _chamado(chamado: Chamado) -> str:
    return (f'<chamado chave="{chamado.chave}">\nResumo: {neutralizar(chamado.resumo)}\n\n'
            f"Descrição:\n{neutralizar(chamado.descricao)}\n</chamado>")
```

(com exatamente duas linhas em branco depois, não três)

```python
        partes.append(INCREMENTAL.format(commit=commit_curto(preparo.base_incremento),
                                         achados=neutralizar(json.dumps(achados, ensure_ascii=False, indent=1))))
```

```python
def montar_prompt_verificacao(chamado: Chamado, preparo: Preparo, achados: list[tuple[int, dict]],
                              limite: int = LIMITE_DIFF_CARACTERES) -> str:
```

Confira: `git diff main -- revisor_ia/prompt.py` deve mostrar só a troca dos imports, a remoção de
`TAGS_DO_PROMPT`/`PADRAO_TAG`/`_neutralizar`/`_bloco` e as chamadas sem `_`.

- [ ] **Step 3: `publicador.py`: alinhar as continuações ao parêntese aberto**

```python
def _passo_qa(item: dict) -> dict:
    return adf.paragrafo(adf.texto(item["tela"], negrito=True),
                         adf.texto(f" — {'; '.join(item['passos'])}. Esperado: {item['esperado']}"))
```

Em `_blocos_do_anexo`:

```python
        blocos.append(adf.paragrafo(adf.texto(f"Achados técnicos ({contagem[Gravidade.GRAVE]} grave(s), "
                                              f"{contagem[Gravidade.MEDIO]} médio(s), "
                                              f"{contagem[Gravidade.BAIXO]} baixo(s)) no anexo "),
                                    adf.texto(nome_do_anexo(ctx), negrito=True), adf.texto(".")))
```

Em `_blocos_do_cabecalho`, os três trechos:

```python
        adf.paragrafo(adf.texto(f"Tokens: {m.tokens_entrada} de entrada, {m.tokens_saida} de saída, "
                                f"{m.cache_leitura} lidos do cache · custo equivalente US$ {m.custo_usd:.2f} · "
                                f"{m.passos} passos")),
```

```python
        blocos.append(adf.paragrafo(adf.texto(f"O diff passou do limite e foi cortado: {ctx.arquivos_fora} "
                                              "arquivo(s) ficaram fora do diff enviado e foram lidos sob demanda.")))
```

```python
    blocos.append(adf.paragrafo(adf.texto("Atende ao chamado:", negrito=True),
                                adf.texto(" sim" if saida["atende_chamado"] else " não")))
```

Em `_blocos_de_qa`:

```python
        blocos.append(adf.paragrafo(adf.texto(f"{roteiro_omitido} passo(s) do roteiro omitido(s) pelo limite do "
                                              "comentário.")))
```

- [ ] **Step 4: Rodar a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check .`
Expected: 563 passed; `All checks passed!`

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/prompt.py revisor_ia/publicador.py
git commit -m "estilo: imports sem alias no prompt e continuações alinhadas no publicador

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: dividir `publicador.py` (cerca de 500 linhas) em três módulos

**Por quê (S):** `publicador.py` junta o comentário da revisão, a busca de credenciais e a publicação do teste de
usuário com evidências. É uma mudança só de lugar: nenhum corpo de função muda, só nomes de imports e dois helpers
que passam a ser públicos.

**Divisão (por símbolo, não por número de linha):**

| Vai para | Símbolos |
|---|---|
| `revisor_ia/credenciais.py` (novo) | `TAMANHO_MINIMO_CREDENCIAL`, `TAMANHO_MINIMO_MIOLO`, `_textos` → `textos`, `_variantes_da_credencial`, `_alvos_da_conferencia` → `alvos_da_conferencia`, `_procurar_credencial` → `procurar_credencial`, `credencial_vazada` |
| `revisor_ia/publicador_teste.py` (novo) | `MSG_CREDENCIAL_TESTE`, `MSG_EVIDENCIAS_RECUSADAS`, `LIMITE_ANEXO_BYTES`, `LIMITE_ZIP_DESCOMPACTADO`, `TIPOS_DE_EVIDENCIA`, `SEPARADOR_NO_NOME`, `nome_da_evidencia`, `_nome_no_jira`, `_dentro_da_pasta`, `separar_evidencias`, `anexar_evidencias`, `nome_do_relatorio_qa`, `SUFIXOS_SEM_TEXTO`, `_credencial_no_zip`, `_credencial_na_evidencia`, `_conferir_evidencias`, `evidencias_publicaveis`, `publicar_teste_usuario` |
| fica em `revisor_ia/publicador.py` | o resto (revisão, `comentar`, `anexar`, `comentario_aviso`, `Contexto`, exceções); `_recusa_vira_falha_comentario` → `recusa_vira_falha_comentario` (o teste de usuário também usa) |

**Files:**
- Create: `revisor_ia/credenciais.py`, `revisor_ia/publicador_teste.py`
- Modify: `revisor_ia/publicador.py`, `revisor_ia/relatorio_qa.py`, `revisor_ia/calibrar.py`
- Test: `tests/test_publicador.py`

- [ ] **Step 1: Criar `revisor_ia/credenciais.py`**

Cabeçalho:

```python
"""Procura credenciais na saída de um agente ou num texto, inclusive codificadas (URL, hex, base64, JSON, HTML)."""

import base64
import html
import json
import math
import re
import urllib.parse
```

Recorte de `publicador.py` e cole aqui os símbolos da tabela, **sem mudar os corpos**. Dentro do novo módulo, renomeie
`_textos` → `textos`, `_alvos_da_conferencia` → `alvos_da_conferencia` e `_procurar_credencial` → `procurar_credencial`,
nas definições e em todas as chamadas.

- [ ] **Step 2: Criar `revisor_ia/publicador_teste.py`**

Cabeçalho:

```python
"""Publicação do teste de usuário: evidências, relatório e comentário, sem transicionar (quem devolve é
`decisao.fechar`)."""

import posixpath
import zipfile
from pathlib import Path

from . import adf
from .config import Configuracao
from .constantes import Resultado
from .credenciais import alvos_da_conferencia, procurar_credencial, textos
from .publicador import Contexto, anexar, comentar, comentario_aviso, recusa_vira_falha_comentario
```

Recorte de `publicador.py` e cole aqui os símbolos da tabela, sem mudar os corpos. Troque as chamadas
`_alvos_da_conferencia(`, `_procurar_credencial(`, `_textos(` e `_recusa_vira_falha_comentario(` pelos nomes sem `_`.
Se o ruff acusar um import que sobrou ou que falta (`F401`/`F821`), ajuste só a lista de imports.

- [ ] **Step 3: Limpar `revisor_ia/publicador.py`**

- Renomeie `_recusa_vira_falha_comentario` → `recusa_vira_falha_comentario` (definição e usos em `comentar` e
  `anexar`).
- Adicione `from .credenciais import credencial_vazada` (usado em `publicar_revisao`).
- Apague os imports que ficaram sem uso: rode `.venv/bin/ruff check revisor_ia/publicador.py` e remova o que vier
  em `F401` (provavelmente `base64`, `html`, `math`, `posixpath`, `re`, `urllib.parse`, `zipfile` e `Path`).

- [ ] **Step 4: Atualizar quem importa**

- `revisor_ia/relatorio_qa.py`:

```python
from .publicador import GRAVIDADES_DO_ANEXO, Contexto
from .publicador_teste import nome_da_evidencia, nome_do_relatorio_qa
```

- `revisor_ia/calibrar.py`: `from .publicador import credencial_vazada` → `from .credenciais import credencial_vazada`.
- `tests/test_publicador.py`: troque o import grande por

```python
from revisor_ia import decisao, publicador_teste
from revisor_ia.credenciais import credencial_vazada
from revisor_ia.publicador import (ComentarioPublico, Contexto, FalhaComentario, comentario_aviso, montar_comentario,
                                   publicar_revisao)
from revisor_ia.publicador_teste import (LIMITE_ANEXO_BYTES, anexar_evidencias, evidencias_publicaveis,
                                         nome_da_evidencia, publicar_teste_usuario, separar_evidencias)
```

  (apague `publicador` de `from revisor_ia import decisao, publicador` se ele não for mais usado) e troque
  `monkeypatch.setattr(publicador, "LIMITE_ANEXO_BYTES", 10)` → `monkeypatch.setattr(publicador_teste, ...)`,
  `monkeypatch.setattr(publicador.zipfile, "ZipFile", ...)` → `monkeypatch.setattr(publicador_teste.zipfile, ...)`,
  `monkeypatch.setattr(publicador, "LIMITE_ZIP_DESCOMPACTADO", ...)` → `monkeypatch.setattr(publicador_teste, ...)`.
- Procure o que sobrou: `grep -rn "publicador\.\(nome_d\|evidenc\|anexar_ev\|separar_ev\|publicar_teste\|credencial_vazada\|LIMITE_ANEXO\|LIMITE_ZIP\|MSG_CREDENCIAL_TESTE\|MSG_EVIDENCIAS\)\|_alvos_da_conferencia\|_procurar_credencial" revisor_ia tests docs/teste-usuario`
  Expected: nenhuma linha. Se aparecer em `docs/superpowers/plans/`, deixe: plano antigo é histórico.

- [ ] **Step 5: Rodar a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check . && wc -l revisor_ia/publicador.py revisor_ia/credenciais.py revisor_ia/publicador_teste.py`
Expected: 563 passed; `All checks passed!`; `publicador.py` com cerca de 300 linhas.

- [ ] **Step 6: Commit**

```bash
git add revisor_ia/credenciais.py revisor_ia/publicador_teste.py revisor_ia/publicador.py revisor_ia/relatorio_qa.py revisor_ia/calibrar.py tests/test_publicador.py
git commit -m "refatoração: credenciais e publicação do teste de usuário saem do publicador

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

> Tasks 10 (ruff limpo nas regras I/UP/SIM/PT) e 11 (mypy limpo) foram acrescentadas durante a execução, depois do
> commit `893371b`, e estão em `a0a509a`, `d2a9768` e `6142c32`. As tasks abaixo saíram da revisão final da branch.
> Portões de todas: `.venv/bin/python -m pytest -q`, `.venv/bin/ruff check .` e `.venv/bin/mypy` limpos.

### Task 12: bug do `ComentarioPublico` na decisão com gravados, testes que faltam e docs

**12a. Bug (`ciclo.py`, `_decidir_com_gravados`).** Um `ComentarioPublico` sem `resultado` (o comentário da decisão
saiu público, com 2+ etapas gravadas) fecha a rodada como `sem_reprovacao` (`SEM_BRANCH`, `ERRO_REPETIDO`), embora
uma etapa tenha reprovado e a devolução não tenha acontecido. Em `processar`, o mesmo caso deixa a rodada aberta.
Correção: fechar a rodada só quando `publico.resultado` existir, como `processar` faz.

- [ ] Em `tests/test_ciclo.py`, `EtapaTesteFalsa` ganha o parâmetro `gravado=None` (guardado em
  `self.veredito_gravado`) e `gravado()` passa a devolvê-lo. Teste novo:

```python
def test_decisao_com_gravados_que_sai_publica_deixa_a_rodada_aberta_e_bloqueia(cenario, monkeypatch):
    from revisor_ia import preparador
    _, jira, banco, caminho = cenario
    revisar = RevisarFalso(resultado_ok(saida([achado("grave")])))
    testar = EtapaTesteFalsa(erro=RuntimeError("ERP não subiu"))
    executor = ciclo(cenario, revisar, etapas=(Etapa.REVISAO, Etapa.TESTE_USUARIO), testar_usuario=testar,
                     devolver=True)
    with pytest.raises(RuntimeError):
        executor.executar()
    testar.veredito_gravado = Veredito(Etapa.TESTE_USUARIO, Resultado.TESTE_REPROVADO, reprova=True)

    def sem_branch(*_args, **_opcoes):
        raise preparador.BranchNaoEncontrada()

    monkeypatch.setattr(preparador, "preparar", sem_branch)
    jira.publico = True
    with pytest.raises(ComentarioPublico):
        executor.executar()
    assert not banco.rodada_fechada("PROJ-1", D1) and jira.transicionados == []
    assert os.path.exists(caminho + ".bloqueado")
```

- [ ] Rodar e ver falhar (`rodada_fechada` verdadeiro, decisão `sem_branch`).
- [ ] Em `_decidir_com_gravados`, o `except publicador.ComentarioPublico` vira:

```python
        except publicador.ComentarioPublico as publico:
            if publico.resultado:  # devolução que falhou com aviso público: a decisão existe
                self._encerrar(pendente, gravados.etapas(), publico.resultado)
            raise
```

  e a docstring diz: "Comentário público sem resultado deixa a rodada aberta (o serviço fica bloqueado)."
- [ ] Portões; commit `correção: decisão com gravados cujo comentário sai público não fecha a rodada`.

**12b. Testes dos caminhos sem cobertura.**

- [ ] `tests/test_etapa_revisao.py` (novo, um arquivo por módulo, como pede `tests/CLAUDE.md`). Monte a `Rodada`
  como o ciclo monta: `RepoTeste(tmp_path)` com a branch `feature/PROJ-1` (igual à fixture `cenario` de
  `test_ciclo.py`), `preparador.preparar(repo.git, "PROJ-1", None, segredos=())`, `Chamado` de `FakeJira().chamado`,
  `Rodada(Pendente("PROJ-1", D1), chamado, preparo, None, (Etapa.REVISAO,))`. Testes:
  1. `RevisarFalso(FalhaAgente("saída inválida", Metricas(passos=3)))`: devolve `Veredito` com
     `resultado == Resultado.FALHA`, `reprova` falso e `completo` falso; comenta `MSG_FALHA`; grava em `revisoes`
     com `resultado = "falha"` e sem saída; não transiciona.
  2. Retomada: com uma revisão já gravada para o par (`banco.registrar_revisao(...)` com `"grave"`), a etapa devolve
     o veredito gravado sem chamar `revisar` (`revisar.prompts == []`) e sem comentar.
- [ ] Em `tests/test_ciclo.py`:
  1. `ComentarioPublico` no aviso da desistência: três ciclos com `preparador.preparar` levantando
     `preparador.ErroGit` (padrão de `test_erro_do_git_num_chamado_nao_trava_o_seguinte`); antes do terceiro,
     `jira.publico = True`. Esperado: o terceiro levanta `ComentarioPublico`, a rodada fica fechada como
     `erro_repetido` (a gravação vem antes do aviso) e o arquivo `.bloqueado` existe.
  2. Desistência com grave gravado e devolução que falha: como `test_teste_que_nunca_termina_com_grave_na_revisao_
     devolve_na_ultima_tentativa`, com `jira.erro_transicao = True`. Esperado: decisão `devolucao_falhou`,
     `jira.transicionados == []` e o último comentário (aviso da rodada) sem "será devolvido".
- [ ] Portões; commit `teste de usuário: testes da etapa de revisão e da desistência que faltavam` (área
  `refatoração` se preferir; a frase descreve o que passa a ser coberto).

**12c. Docs desatualizadas.**

- [ ] `rodada.py`, docstring de `ExecutorDeEtapa.__call__`: acrescentar "Numa rodada retomada, a etapa que já gravou
  devolve o veredito gravado sem publicar de novo."
- [ ] `README.md:24`: o publicador publica; quem devolve o chamado é `decisao.fechar`.
- [ ] `docs/teste-usuario/README.md:119-128`: `Rodada`/`Veredito` estão em `rodada.py`; a etapa é um
  `ExecutorDeEtapa` (com `gravado` obrigatório) montado em `__main__.py`.
- [ ] `docs/superpowers/plans/2026-12-15-teste-usuario-parte-b.md` (:191, :195, :201, :221): `rodada.Rodada` /
  `rodada.Veredito`; a desistência está em `Ciclo._desistir`; os executores são o `dict` passado ao `Ciclo` em
  `__main__.py`; a assinatura é `decisao.aviso_de_devolucao(config, decide_agora)`. Leia o trecho inteiro em volta de
  cada linha e corrija o código de exemplo junto.
- [ ] `CLAUDE.md:61` e `revisor_ia/CLAUDE.md` (invariante "O que vai ao Jira..."): a conferência de credenciais é
  `credenciais.py`, usada por `publicador.py` (revisão) e `publicador_teste.py` (teste de usuário). Na tabela "Onde
  fica cada coisa", acrescentar `rodada.py` (rodada, vereditos, contrato da etapa), `credenciais.py`,
  `publicador_teste.py` e `etapa_revisao.py`.
- [ ] Commit `docs: documentação acompanha rodada.py, credenciais.py e a montagem das etapas`.

### Task 13: enums com um domínio cada e etapa tipada

**Por quê:** `Resultado` tem 19 valores de quatro domínios, e nada impede gravar o resultado de uma revisão como
decisão da rodada. Os enums dos schemas JSON se repetem sem teste que os mantenha iguais. A etapa é `str` onde
deveria ser `Etapa`.

**Regra de compatibilidade:** os **valores** em string não mudam (estão no banco), só os nomes das classes.

- [ ] **13a. Teste de sincronia dos schemas (TDD).** `tests/test_constantes.py` (novo): o `enum` de `gravidade` em
  `schema_saida.json` é `{g.value for g in Gravidade}`; em `schema_tester.json`, o de `status` é `StatusCaso` e o de
  `gravidade` é `GravidadeTeste`. Leia os JSON para achar os caminhos. Deve passar já (é guarda contra divergência);
  confira que falha ao tirar um valor do enum, e devolva o valor.
- [ ] **13b. Dividir `Resultado` em `constantes.py`**, por seções comentadas:
  - `ResultadoRevisao`: `OK`, `GRAVE`, `CREDENCIAL`, `TETO_PASSOS`, `FALHA` (o que `revisoes.resultado` guarda no
    serviço).
  - `ResultadoCalibragem`: `CALIBRAGEM`, `PARCIAL`, `CREDENCIAL`, `TETO_PASSOS`, `FALHA` (o que `calibrar.py`
    grava; confira lá a lista exata).
  - `ResultadoTeste`: `TESTE_OK`, `TESTE_REPROVADO`, `TESTE_INCOMPLETO`, `CREDENCIAL`.
  - `Decisao`: `OK`, `INCOMPLETO`, `DEVOLVIDO`, `REPROVADO_SEM_DEVOLUCAO` (valor `"grave_sem_devolucao"`),
    `DEVOLUCAO_FALHOU`, `SEM_BRANCH`, `DIFF_VAZIO`, `BRANCH_AMBIGUA`, `ERRO_REPETIDO` (o que `rodadas.decisao`
    guarda).
  - Apague `Resultado`. Troque cada uso pelo enum do domínio (`grep -rn "Resultado" revisor_ia tests`).
  - Tipos: `Veredito.resultado: ResultadoRevisao | ResultadoTeste`; `decisao.fechar(...) -> Decisao`;
    `Banco.registrar_rodada(..., decisao: Decisao)`; `ComentarioPublico.resultado: Decisao | None`;
    `publicar_revisao -> ResultadoRevisao`; `publicar_teste_usuario -> ResultadoTeste`;
    `RESULTADOS_BASE` (banco.py) com `ResultadoRevisao.OK/GRAVE` e os três valores antigos de decisão
    (`Decisao.DEVOLVIDO`, `Decisao.REPROVADO_SEM_DEVOLUCAO`, `Decisao.DEVOLUCAO_FALHOU`) mantendo o comentário de que
    vêm das linhas antigas. Se algum valor não couber num domínio só, pare e reporte.
- [ ] **13c. Etapa tipada:** `Veredito.etapa: Etapa`, `Rodada.etapas: tuple[Etapa, ...]`,
  `Vereditos.etapas() -> tuple[Etapa, ...]`, `decisao.NOMES_DAS_ETAPAS: dict[Etapa, str]`,
  `Ciclo(executores: Mapping[Etapa, ExecutorDeEtapa])`, `etapas_padrao(...) -> tuple[Etapa, ...]`,
  `Banco.registrar_rodada(etapas: tuple[Etapa, ...])`.
- [ ] **13d. Sobras:** apague o alias `banco.MODO_CALIBRAGEM` e use `Modo.CALIBRAGEM`. Em `revisor_ia/CLAUDE.md`,
  a linha dos enums da tabela passa a citar os novos nomes.
- [ ] Portões (o mypy tem que pegar o que antes passava como `str`); dois commits:
  `refatoração: resultado da revisão, do teste, da calibragem e decisão da rodada viram enums separados` (13b, 13d)
  e `refatoração: etapa tipada como Etapa nos vereditos, na rodada e no ciclo` (13c); o 13a em
  `ferramentas: teste mantém os enums dos schemas iguais aos de constantes.py`.

---

## Fora deste plano (de propósito)

- Atributos por classe (`Ciclo`, `EtapaRevisao`) e `chave`/`data_transicao` soltos na API do `Banco`: em Python, com
  injeção de dependência, o custo de mudar supera o ganho.
- O executor real do teste de usuário (B5): segue o `docs/superpowers/plans/2026-12-15-teste-usuario-parte-b.md`, que
  precisa citar `rodada.ExecutorDeEtapa` (com `gravado` obrigatório), `publicador_teste.publicar_teste_usuario` e a
  montagem em `__main__.py`.
