# Fatia 5 da refatoração POO: banco — plano de implementação

> **Para agentes:** sub-skill obrigatória: superpowers:executing-plans, tarefa por tarefa. Os passos usam caixas
> (`- [ ]`) para acompanhamento. Este plano fixa decisões, interfaces e casos de teste; o código fica nos commits.

**Objetivo:** dividir a classe `Banco` em objetos que compartilham a conexão do SQLite e deixar `banco.py`, `config.py` e
`vigia.py` sem violação da régua, sem mudar o que é gravado, lido ou decidido.

**Arquitetura:** `esquema.py` abre a conexão e cria as tabelas. Cada tabela com regra própria ganha um módulo e uma classe
que recebe a conexão pronta. `Banco` fica como ponte: guarda a conexão e repassa cada chamada em uma linha.

**Tecnologias:** Python 3.12, `sqlite3`, `pytest`, `ruff`, `mypy`, verificador `tests/calistenia.py`.

Spec: `docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md`.

---

## Ponto de partida

Medido em `c3293d2`: 582 testes, `ruff` limpo, `mypy` com 0 erros. Violações da régua: `banco.py` 3, `config.py` 2,
`vigia.py` 1. As de `ciclo.py` (8), `calibrar.py` (6) e `__main__.py` (4) não mudam nesta fatia.

## Decisões que ajustam a spec

1. **`Banco` fica como ponte até a fatia 6**, como `revisar` e `preparar`. O `Ciclo`, a calibragem, o relatório e o vigia
   recebem um objeto só. Quem passa a receber os objetos novos direto é a raiz de composição da fatia 6. Com isso, os
   testes do ciclo, da calibragem, do vigia e do relatório não mudam de caso e servem de rede.
2. **A classe das falhas por chamado se chama `TentativasDoChamado`**, porque `agente.py` já tem `Tentativas`, que soma as
   falhas do agente.
3. **Entram dois objetos além dos quatro da tabela:** `LimitesDeUso` e `ResumoDoMes`. Sem eles, `Revisoes` juntaria três
   tabelas.
4. **`agora_iso` vai para `util.py`**, porque as revisões, os limites e a calibragem o usam.
5. **`graves()` e `resumo_mes()` continuam devolvendo `dict`.** Quem os lê é o relatório, que é da fatia 6.
6. **`config.py` e `vigia.py` entram nesta fatia.** Estavam sem dono. O vigia lê o banco, e a configuração é pequena.
7. **`Configuracao` vira registro puro:** `credenciais()` passa a `para_credenciais()`, e `exigir_credenciais` vira função
   do módulo. Com 15 campos, a regra 8 não deixa a classe ter comportamento.
8. **A leitura das variáveis vira a classe `Ambiente`**, com um atributo. A ordem das conferências não muda: chave da API,
   depois `REVISOR_SO_CHAVES`, depois `REVISOR_PROJETO`.

## Interfaces

| Módulo | Interface |
|---|---|
| `esquema.py` | `abrir(caminho: str) -> sqlite3.Connection` |
| `historico.py` | `HistoricoDeCiclos(conexao)`: `ultimo_ok()`, `inicio_da_janela()`, `registrar(inicio, fim, ok)` |
| `revisoes.py` | `Revisoes(conexao)`: `ja_feita(chave, data_transicao)`, `ultima_base(chave)`, `registrar(registro) -> int` |
| `tentativas.py` | `TentativasDoChamado(conexao)`: `contar(chave, data_transicao, erro) -> int`, `quantidade(chave, data_transicao)` |
| `limites.py` | `LimitesDeUso(conexao)`: `registrar(chave, mensagem)` |
| `avaliacoes.py` | `Avaliacoes(conexao)`: `registrar(revisao_id, indice, certo)`, `graves() -> list[dict]` |
| `resumo.py` | `ResumoDoMes(conexao, ano_mes)`: `para_dict() -> dict` |
| `banco.py` | `Banco(caminho)`: os 12 métodos de hoje, cada um repassando para um objeto acima; `con` continua público |
| `config.py` | `Ambiente(variaveis)`, `carregar(ambiente=None)`, `exigir_credenciais(config)`, `Configuracao.para_credenciais()` |

## Tarefas

Cada tarefa termina com `ruff check .`, `mypy` e `pytest -q` limpos e um commit.

### Tarefa 1: caracterização

- [ ] Em `tests/test_banco.py`, escrever contra o código atual, que precisa passar logo de cara:
  - toda coluna de `revisoes` gravada a partir de um `RegistroRevisao` completo, e de um mínimo;
  - as linhas de `ciclos`, `limites` e `avaliacoes`, com a reavaliação substituindo a anterior;
  - o par repetido (chave, data) recusado com `IntegrityError`, sem deixar transação aberta;
  - `graves()` inteiro: índice, avaliação, calibragem de fora e registro sem saída;
  - `resumo_mes()` inteiro: somas, resultados, calibragem à parte, limites e outro mês de fora;
  - dados que sobrevivem ao reabrir o arquivo.
- [ ] Em `tests/test_config.py`: todos os campos lidos de um ambiente completo, os inteiros recusados em
  `REVISOR_MAX_TURNS`, a ordem dos erros e a mensagem completa de credenciais ausentes.
- [ ] Commit.

### Tarefa 2: objetos do banco

- [ ] Vermelho: um arquivo de teste por módulo novo (`test_historico.py`, `test_revisoes.py`, `test_tentativas.py`,
  `test_limites.py`, `test_avaliacoes.py`, `test_resumo.py`), que usa o objeto sobre `abrir(":memory:")`. Rodar e ver
  `ModuleNotFoundError`.
- [ ] Verde: criar os módulos da tabela de interfaces.
- [ ] Pôr os módulos em `MODULOS_MIGRADOS`. Commit.

### Tarefa 3: `Banco` vira ponte

- [ ] Trocar o corpo de `Banco` pelas chamadas aos objetos e apagar o código antigo.
- [ ] `test_registra_metricas_e_limites` passa a trocar o relógio em `revisoes` e `limites`. O caso não muda.
- [ ] Pôr `banco.py` em `MODULOS_MIGRADOS`. Commit.

### Tarefa 4: vigia

- [ ] Vermelho: `vigia.py` em `MODULOS_MIGRADOS` acusa o aninhamento de `pendentes`.
- [ ] Verde: extrair `_com_transicao(jira, chave)`. O changelog de cada chamado continua lido antes da consulta ao banco,
  um chamado por vez. Commit.

### Tarefa 5: configuração

- [ ] Vermelho: `config.py` em `MODULOS_MIGRADOS` e os testes com `para_credenciais()` e `exigir_credenciais(config)`.
- [ ] Verde: `Ambiente`, `carregar` curto e os chamadores (`publicador.py`, `calibrar.py`, `__main__.py`). Commit.

### Tarefa 6: fechamento

- [ ] Comparar `Banco` e `carregar` antigos (de `c3293d2`) com os novos em sequências aleatórias de operações.
- [ ] Revisão de conformidade e de qualidade.
- [ ] Atualizar a spec (estado, seção da fatia 5, ponto de partida da fatia 6). Commit.
- [ ] `git push github refatoracao/poo-solid`.
