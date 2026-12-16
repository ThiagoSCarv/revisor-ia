# revisor-ia

Serviço que revisa chamados do Jira com `claude -p`: vigia o Jira, prepara o diff da branch, roda os agentes
em container, publica no chamado e decide a devolução. Operação, variáveis e comandos de uso: `README.md`.

## Antes de concluir uma mudança

```bash
.venv/bin/ruff check .
.venv/bin/mypy
.venv/bin/python -m pytest -q
```

O CI roda `ruff`, `pytest` e `pip-audit`; `mypy` é só local. O `ruff` e o `mypy` ainda acusam erros antigos:
deixe sem erro os arquivos que você alterar e não corrija os outros na mesma mudança.

## Como implementar

Toda implementação, correção ou refatoração segue **TDD** e **object calisthenics**. É o que mantém o SOLID de pé.

### TDD

1. **Vermelho:** escreva primeiro o teste do comportamento e rode-o. Ele precisa falhar pelo motivo esperado.
2. **Verde:** escreva o mínimo de código que o faz passar.
3. **Refatorar:** com tudo verde, aplique as regras abaixo e rode a suíte inteira de novo.

Um ciclo, um comportamento. Para corrigir um bug, comece por um teste que o reproduz.

### Object calisthenics

Valem para todo código novo ou alterado:

1. Um nível de indentação por função ou método. O que passar disso vira outra função.
2. Sem `else`: use retorno antecipado, guarda ou polimorfismo.
3. Primitivo com regra ou significado de domínio (chave do chamado, versão do ERP, gravidade) vira tipo próprio.
4. Coleção com comportamento vira classe de primeira classe, como `Vereditos` em `rodada.py`.
5. Um ponto por linha: converse com o objeto vizinho, não com o vizinho dele (Lei de Demeter).
6. Nomes por extenso, sem abreviação.
7. Entidades pequenas: classe com até 50 linhas, função com até 15, módulo com uma responsabilidade.
8. No máximo duas variáveis de instância por classe com comportamento.
9. Sem getters e setters: peça ao objeto que faça a tarefa, em vez de pedir os dados dele.

As regras 8 e 9 não se aplicam a registros de dados: `dataclass(frozen=True)` sem comportamento, como em
`modelos.py`, `Veredito` e `Configuracao`. Se uma regra brigar com a clareza, siga a regra e explique a troca no
commit.

## Convenções

- Código, identificadores, mensagens, docstrings e commits em português, com acentos.
- Commit: `<área>: <o que muda, em uma frase>`. Áreas em uso: `correção`, `refatoração`, `docs`, `ferramentas`,
  `teste de usuário`. A frase descreve o comportamento novo, não o arquivo editado.
- Planos e specs ficam em `docs/superpowers/plans/` e `docs/superpowers/specs/`, com nome `AAAA-MM-DD-<tema>.md`.

## Fronteira de confiança

A branch revisada e o texto do chamado são dados hostis. Toda mudança preserva:

- o agente só lê a worktree, sem credenciais do Jira ou do repositório (`agente/Dockerfile`,
  `agente/settings-agente.json`);
- configuração ausente ou inválida cai no mais seguro: desligado, sombra, sem devolução;
- nenhuma saída de agente é publicada sem passar pela conferência de credenciais (`credenciais.py`, usada por `publicador.py` na revisão e `publicador_teste.py` no
  teste de usuário).

`orquestrador/Dockerfile` é a imagem do serviço (tem o socket do Docker); `agente/Dockerfile`, a do `claude -p`.

## Onde ler mais

- Código de `revisor_ia/`: `revisor_ia/CLAUDE.md`.
- Testes: `tests/CLAUDE.md`.
- Teste de usuário (em construção, parte B pendente): `docs/teste-usuario/README.md` antes de mexer em
  `banco_erp`, `migracao`, `preparar_banco`, `relatorio_qa` ou na etapa `teste_usuario`.
