# Dashboard, fatia 1: coleta — plano de implementação

> **Para agentes:** sub-skill obrigatória: superpowers:executing-plans, tarefa por tarefa. Os passos usam caixas
> (`- [ ]`). Este plano fixa decisões, interfaces e casos de teste; o código fica nos commits.

**Objetivo:** gravar, a cada execução do agente, o percentual do limite semanal do Claude e, a cada revisão, o resumo do
chamado.

**Arquitetura:** dois envoltórios, sem mudar as classes que já existem. Um fica em volta do `executar` do `AgenteDocker`,
lê o limite na saída e grava. O outro fica em volta do `Levantamento` e grava o resumo. Cada um tem a própria tabela.

**Tecnologias:** Python 3.12, `sqlite3`, `pytest`, `ruff`, `mypy`, verificador `tests/calistenia.py`.

**Spec:** `docs/superpowers/specs/2026-12-22-dashboard-design.md`

## Restrições

- TDD e object calisthenics do `CLAUDE.md`. Todo módulo novo entra em `MODULOS_MIGRADOS`.
- Tabelas novas com `CREATE TABLE IF NOT EXISTS`; nenhuma tabela atual muda. Nenhuma dependência nova.
- A coleta nunca derruba uma revisão: leitura ausente ou inválida vira `None`, e `sqlite3.Error` vira aviso no log.
- O log não leva a saída do agente nem o texto do chamado.
- O repositório é público: testes só com `PROJ-1` e textos fictícios.
- Commit no padrão `<área>: <frase>`, sem rodapé de atribuição, com os arquivos adicionados pelo nome. Sem push.

## Ponto de partida

Medido em `d16f0aa`, no Windows com Python 3.12: `ruff` limpo; 629 testes passam. Falham 8, de symlink e permissão
(`test_worktree` 5, `test_git` 2, `test_preparador` 1). `test_calibrar`, `test_ciclo`, `test_main` e `test_trava` não
carregam, porque `trava.py` usa `fcntl`, que só existe no Linux. O `mypy` acusa 3 erros, todos em `trava.py`, pelo mesmo
motivo. A suíte inteira só roda no Linux (CI ou container).

## Riscos cobertos por teste

1. `--verbose` transforma a saída em lista de eventos: a revisão continua lendo o resultado (tarefa 2).
2. Revisão que falha ou bate no limite também traz leitura, e ela é gravada (tarefa 2).
3. Evento com formato diferente do esperado: sem leitura e sem erro (tarefa 1).
4. Banco travado durante a gravação: a revisão termina (tarefas 2 e 3).
5. Resumo editado no Jira entre duas revisões: vale o último (tarefa 3).

---

### Tarefa 1: leitura do limite semanal

**Arquivos:** criar `revisor_ia/limite_semanal.py` e `tests/test_limite_semanal.py`; alterar `revisor_ia/esquema.py` e
`tests/test_calistenia.py`.

**Interfaces que produz:**
- `LeituraSemanal(utilizacao: float, zera_em: str)`, `dataclass(frozen=True)`. `utilizacao` de 0 a 1; `zera_em` em ISO UTC.
- `leitura_da_saida(saida_padrao: str) -> LeituraSemanal | None`
- `LeiturasDoLimite(conexao: sqlite3.Connection).registrar(leitura: LeituraSemanal) -> None`
- Tabela `leituras_limite (id INTEGER PRIMARY KEY, quando TEXT NOT NULL, utilizacao REAL NOT NULL, zera_em TEXT NOT NULL)`

- [ ] **Passo 1: testes que falham.** Evento de base:

```python
EVENTO = {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "unifiedWindows": {
    "seven_day": {"utilization": 0.38, "resetsAt": 1798394400}}}}
```

| Teste | Espera |
|---|---|
| `test_leitura_vem_do_evento_de_limite` | `LeituraSemanal(0.38, "2026-12-27T18:00:00+00:00")` |
| `test_vale_a_ultima_leitura_valida` | eventos 0.38, 0.39 e um sem `seven_day`: 0.39 |
| `test_utilizacao_acima_de_um_e_aceita` | 1.09 continua 1.09 |
| `test_saida_sem_leitura` (parametrizado) | `None` para: `""`, `"lixo"`, `"{}"`, `"[]"`, `"[1, null]"`, evento sem `rate_limit_info`, com `unifiedWindows` nulo, `utilization` ausente, `"0.38"`, `true`, `-0.1` ou `NaN`, e `resetsAt` ausente, `"x"`, `true` ou `10**20` |
| `test_registrar_grava_instante_utilizacao_e_quando_zera` | uma linha, com `revisor_ia.limite_semanal.agora_iso` trocado como em `test_limites.py` |

- [ ] **Passo 2:** `python -m pytest -q tests/test_limite_semanal.py` falha com `ModuleNotFoundError`.
- [ ] **Passo 3: implementar.** Só vale evento do primeiro nível da lista com `type == "rate_limit_event"`. Incluir o
  módulo em `MODULOS_MIGRADOS`.
- [ ] **Passo 4:** `python -m pytest -q tests/test_limite_semanal.py tests/test_banco.py tests/test_calistenia.py` passa;
  `ruff check .` limpo; `mypy` sem erro novo.
- [ ] **Passo 5: commit** `dashboard: o serviço sabe ler e guardar o percentual do limite semanal do Claude`

### Tarefa 2: gravar a leitura em cada execução do agente

**Arquivos:** alterar `revisor_ia/agente.py`, `revisor_ia/limite_semanal.py`, `revisor_ia/composicao.py`,
`tests/test_agente.py`, `tests/test_revisor.py`, `tests/test_limite_semanal.py` e `tests/test_composicao.py`.

**Usa:** `leitura_da_saida` e `LeiturasDoLimite`, da tarefa 1; `Executar`, de `agente.py`.

**Produz:** `ExecucaoComLeitura(executar: Executar, leituras: LeiturasDoLimite)`, em `limite_semanal.py`, com
`__call__(comando: list[str], prompt: str, ambiente: dict[str, str]) -> tuple[int | None, str, str]`. Devolve o que o
`executar` devolveu, sem mudança.

- [ ] **Passo 1: testes que falham.**

| Arquivo | Teste | Espera |
|---|---|---|
| `test_agente.py` | `test_comando_docker_isola_o_agente` | o comando contém `--output-format json --verbose` |
| `test_revisor.py` | comando completo (linha 144) | `"--verbose"` logo depois de `"json"` |
| `test_agente.py` | `test_saida_em_lista_de_eventos_devolve_a_revisao` | lista com `EVENTO` e o resultado de `resultado_cli()`: mesma saída e custo 0.5 |
| `test_limite_semanal.py` | `test_execucao_grava_a_leitura_e_devolve_a_mesma_resposta` | resposta idêntica e uma linha gravada |
| `test_limite_semanal.py` | `test_execucao_sem_leitura_nao_grava` | nenhuma linha |
| `test_limite_semanal.py` | `test_execucao_que_falhou_tambem_grava` | código 1 com `EVENTO` na saída: uma linha |
| `test_limite_semanal.py` | `test_erro_do_banco_vira_aviso_e_nao_derruba` | conexão fechada: resposta devolvida e um `WARNING` sem o texto da saída |
| `test_composicao.py` | `test_execucao_do_agente_grava_o_limite_semanal` | `reais.revisor.revisar("p", "n")` com a lista de eventos: uma linha em `leituras_limite` de `reais.conexao` |

- [ ] **Passo 2:** os testes acima falham pelo motivo esperado.
- [ ] **Passo 3: implementar.** `_comando` ganha `"--verbose"`. `adaptadores_de` abre a conexão uma vez e monta
  `AgenteDocker(config, ExecucaoComLeitura(ContainerDocker().executar, LeiturasDoLimite(conexao)))`. O serviço e a
  calibragem passam por ali, então os dois gravam.
- [ ] **Passo 4:** `python -m pytest -q tests/test_agente.py tests/test_revisor.py tests/test_verificador.py
  tests/test_limite_semanal.py tests/test_composicao.py tests/test_calistenia.py` passa; `ruff` e `mypy` como na tarefa 1.
- [ ] **Passo 5: commit** `dashboard: cada execução do agente grava quanto do limite semanal já foi gasto`

### Tarefa 3: guardar o resumo do chamado

**Arquivos:** criar `revisor_ia/chamados.py` e `tests/test_chamados.py`; alterar `revisor_ia/esquema.py`,
`revisor_ia/revisao_do_chamado.py`, `revisor_ia/composicao.py`, `tests/test_ciclo.py` e `tests/test_calistenia.py`.

**Produz:**
- Tabela `chamados (chave TEXT PRIMARY KEY, resumo TEXT NOT NULL)`
- `ChamadosVistos(conexao: sqlite3.Connection).anotar(chamado: Chamado) -> None`, em `chamados.py`. Grava ou troca o resumo.
  `sqlite3.Error` vira aviso no log, só com a chave.
- `LevantamentoAnotado(levantamento: Levantamento, chamados: ChamadosVistos)`, em `revisao_do_chamado.py`, com
  `levantar(passagem: Passagem) -> Mudanca`. `EtapasDaRevisao` passa a recebê-lo.

- [ ] **Passo 1: testes que falham.**

| Arquivo | Teste | Espera |
|---|---|---|
| `test_chamados.py` | `test_anotar_guarda_o_resumo` | `("PROJ-1", "Resumo")` |
| `test_chamados.py` | `test_anotar_de_novo_troca_o_resumo` | uma linha, com o resumo novo |
| `test_chamados.py` | `test_resumo_hostil_e_gravado_como_texto` | `"'); DROP TABLE revisoes;--<script>"` volta igual |
| `test_chamados.py` | `test_erro_do_banco_vira_aviso_e_nao_derruba` | conexão fechada: nenhum erro e um `WARNING` com a chave, sem o resumo |
| `test_chamados.py` | `test_levantamento_anotado_devolve_a_mesma_mudanca` | o mesmo objeto do dublê, e o resumo gravado |
| `test_ciclo.py` | `test_revisao_guarda_o_resumo_do_chamado` | depois de um ciclo com revisão, o resumo está em `chamados` |

- [ ] **Passo 2:** falham com `ModuleNotFoundError`. O de `test_ciclo.py` só roda no Linux.
- [ ] **Passo 3: implementar** e incluir `revisor_ia/chamados.py` em `MODULOS_MIGRADOS`.
- [ ] **Passo 4:** `python -m pytest -q tests/test_chamados.py tests/test_banco.py tests/test_calistenia.py` passa; `ruff` e
  `mypy` como na tarefa 1.
- [ ] **Passo 5: commit** `dashboard: a revisão guarda o resumo do chamado para o painel mostrar`

Chamado sem branch ou com diff vazio termina antes de o resumo ser anotado, e revisão antiga não tem resumo. O painel
mostra só a chave nesses casos.

### Tarefa 4: conferência final

- [ ] Suíte inteira no Linux, sem falha: `docker run --rm -v "<repo>:/repo:ro" -w /repo python:3.12 sh -c "pip install -q -r
  requirements-dev.txt && python -m pytest -q -p no:cacheprovider"`. Sem Docker, registrar que falta e deixar para o CI.
- [ ] Na spec, marcar a fatia 1 como feita e dizer o que foi e o que não foi testado.
- [ ] Commit `docs: spec do dashboard registra a coleta feita`

**Falta depois do deploy, na máquina do revisor:** conferir que a primeira revisão gravou linha em `leituras_limite`. É o
que prova a leitura com o token do serviço e com a versão do Claude Code da imagem.
