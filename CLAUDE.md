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

As regras 8 e 9 não valem para registros de dados: `dataclass(frozen=True)` cujos métodos sejam só dunders ou conversões com nome `de_*` e `para_*`. Se uma regra brigar com a
clareza, siga a regra e explique a troca no commit.

As regras 1, 2, 7 e 8 são conferidas por `tests/test_calistenia.py` nos módulos de `MODULOS_MIGRADOS`. Ao terminar a
migração de um módulo, acrescente o módulo à lista. As outras regras ficam na revisão da mudança.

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
- nenhuma saída de agente é publicada sem passar pela conferência de credenciais (`ConferenciaDeCredenciais` em
  `credenciais.py`, chamada por `PublicacaoRevisao` e pela calibragem).

`orquestrador/Dockerfile` é a imagem do serviço (tem o socket do Docker); `agente/Dockerfile`, a do `claude -p`.
