# revisor-ia

Revisão de código automática para chamados do Jira, feita pelo [Claude Code](https://docs.claude.com/en/docs/claude-code)
em modo não interativo.

Quando um chamado entra no status de teste, o serviço lê o diff da branch do chamado, roda uma revisão em um
container descartável e comenta o resultado no próprio chamado: se a mudança atende ao que foi pedido, um resumo,
um roteiro de QA e, num anexo `.md`, os achados técnicos com arquivo, linha, cenário e sugestão. Com achado grave
(e a devolução ligada), o chamado volta para desenvolvimento.

## Como funciona

1. **Vigia**: a cada 3 minutos consulta o Jira (JQL) pelos chamados que mudaram para o status de teste desde o
   último ciclo bem-sucedido. Nenhum chamado se perde se a máquina ou o Jira ficarem fora do ar: a janela só
   avança quando o ciclo termina sem erro.
2. **Preparador**: atualiza um clone do repositório, acha a branch `feature/`, `bugfix/` ou `hotfix/<CHAVE>`,
   calcula o diff contra a branch principal (ou só o incremento desde a revisão anterior) e monta uma worktree
   descartável. Na worktree, a configuração do Claude (`CLAUDE.md`, `.claude/`) é sempre a da branch principal:
   a branch revisada não controla hook, permissão nem prompt.
3. **Revisor**: roda `claude -p` num container próprio, só com ferramentas de leitura (`Read`, `Grep`, `Glob`),
   e exige a saída num schema JSON.
4. **Verificador**: um segundo `claude -p` tenta refutar cada achado grave ou médio lendo o código. O que é
   refutado sai; o grave só "plausível" vira médio.
5. **Publicador**: anexa os achados e comenta no chamado. Quem devolve o chamado, se alguma etapa reprovou, é
   `decisao.fechar`.

Tudo fica registrado num SQLite (custo equivalente, tokens, passos, achados), usado pela revisão incremental e
pelos relatórios.

## Segurança

O conteúdo da branch e o texto do chamado são tratados como não confiáveis.

- O container do agente só monta a worktree (somente leitura) e recebe só o token do Claude: sem tokens do Jira
  ou do repositório, sem socket do Docker. Roda sem root, com `--cap-drop ALL`, `no-new-privileges` e limites de
  memória e processos.
- O agente não lê fora da worktree (`permissions.deny` em `agente/settings-agente.json`) e roda com hooks e MCP
  desligados.
- O clone usa `core.symlinks false`; arquivos listados em `REVISOR_ARQUIVOS_SEGREDO` saem do diff e da worktree.
- Antes de publicar, a saída é conferida contra os valores das credenciais (puros e codificados); se aparecer
  algum, nada é publicado.
- Branch ambígua (mais de uma aberta com a mesma chave) não é revisada.

O orquestrador tem o socket do Docker e, por isso, controla a máquina: rode-o numa máquina dedicada, sem nada
exposto à internet.

## Requisitos

- Docker com Compose.
- Uma assinatura do Claude com token de longa duração (`claude setup-token`). A `ANTHROPIC_API_KEY` não pode
  estar definida: o serviço recusa subir com ela.
- Uma conta de serviço do Jira com permissão de comentar, anexar e transicionar.
- Um token de leitura do repositório (enviado ao git como `Authorization: Bearer`).

## Configuração

Copie `revisor.env.exemplo` para `revisor.env` (fora do git) e preencha:

| Variável | Para quê |
|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | token do Claude (`claude setup-token`) |
| `REVISOR_JIRA_URL`, `REVISOR_JIRA_EMAIL`, `REVISOR_JIRA_TOKEN` | acesso ao Jira |
| `REVISOR_PROJETO` | chave do projeto do Jira a vigiar |
| `REVISOR_REPO_URL`, `REVISOR_BITBUCKET_TOKEN` | repositório revisado e token de leitura |
| `REVISOR_ARQUIVOS_SEGREDO` | padrões (glob, separados por vírgula) de arquivos que nunca vão ao agente |
| `REVISOR_ATIVO` | `true` liga o serviço |
| `REVISOR_SOMBRA` | `true` (padrão) comenta com prefixo de teste e não devolve |
| `REVISOR_DEVOLVER` | `true` devolve o chamado com achado grave |
| `REVISOR_EFFORT`, `REVISOR_MAX_TURNS` | esforço do modelo e teto de passos por revisão |
| `REVISOR_SO_CHAVES` | opcional: restringe a revisão a estes chamados, para testar |
| `REVISOR_DIR_BASE` | opcional: pasta da máquina para rodar sem container (veja "Rodar pelo PyCharm") |

Variável ausente ou inválida vale o mais seguro: desligado, modo sombra e sem devolução.

Os nomes dos status ficam em `revisor_ia/config.py` (`STATUS_TESTE`, `STATUS_DEVOLUCAO`).

## Uso

```bash
docker build -t revisor-ia-agente:fase1 --build-arg CLAUDE_CODE_VERSAO=<versão> agente
docker compose up -d --build
docker compose logs -f orquestrador
```

Calibrar em chamados já fechados, sem publicar nada:

```bash
docker compose exec orquestrador python -m revisor_ia.calibrar PROJ-1 PROJ-2
```

Relatórios:

```bash
docker compose exec orquestrador python -m revisor_ia.relatorio graves
docker compose exec orquestrador python -m revisor_ia.relatorio avaliar <revisão> <índice> certo|errado
docker compose exec orquestrador python -m revisor_ia.relatorio mes 2026-12
```

No `mes`, "Revisões" conta o que a revisão achou (`ok`, `grave`, `falha`...). "Rodadas" conta a decisão de
cada rodada (`ok`, `devolvido`, `grave_sem_devolucao`, `sem_branch`...). Antes da separação em etapas, a
revisão gravava a decisão no próprio resultado. Por isso os meses antigos mostram `devolvido` em "Revisões".

Se o serviço gravar `/dados/BLOQUEADO` (um comentário saiu público num projeto service desk), ele para de
comentar até alguém corrigir a causa e apagar o arquivo. Rodando pelo PyCharm, o arquivo fica em
`<REVISOR_DIR_BASE>\dados\BLOQUEADO`.

## Rodar pelo PyCharm

Para rodar direto na máquina (Windows ou Linux), sem o `docker compose` para o orquestrador. O teste de usuário
só roda deste jeito.

1. **Preparar a máquina** (uma vez, e de novo depois de atualizar o repositório). Com o Docker Desktop aberto, numa
   janela do PowerShell na pasta do projeto:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\preparar-maquina.ps1
   ```

   O script confere o Git e o Docker, monta as imagens `revisor-ia-agente`, `revisor-ia-tester`,
   `revisor-ia-erp-qa` e `revisor-ia-saida-qa` e cria os volumes `revisor-maven` e `revisor-node`. Ele não pede
   nem grava credencial. No Linux, os mesmos passos, na pasta do projeto:

   ```bash
   docker build -t revisor-ia-agente:fase1 --build-arg CLAUDE_CODE_VERSAO=2.1.346 agente
   docker build -t revisor-ia-tester:fase1 --build-arg CLAUDE_CODE_VERSAO=2.1.346 tester
   docker build -t revisor-ia-erp-qa:fase1 erp-qa
   docker build -t revisor-ia-saida-qa:fase1 saida-qa
   docker volume create revisor-maven
   docker volume create revisor-node
   ```

   Com `REVISOR_JANELAS=true` no Linux, instale um destes terminais: `konsole`, `kitty`, `alacritty` ou `xterm`.

2. **Preencher o `revisor.env`.** Abra a pasta do projeto no PyCharm, configure um interpretador Python 3.12 e
   rode `pip install -r requirements.txt`. Copie `revisor.env.exemplo` para `revisor.env` (fica fora do git),
   preencha e salve em UTF-8. Defina `REVISOR_DIR_BASE` com um caminho absoluto da máquina, por exemplo
   `REVISOR_DIR_BASE=C:\revisor-ia-dados`: o clone, as worktrees, a pasta do teste e o SQLite ficam nela, e as
   pastas são criadas na primeira execução. Para caminhos longos do repositório no Windows, rode uma vez, como
   administrador, `git config --system core.longpaths true`.

3. **Executar** a configuração `revisor-ia` (já vem em `.run/`). Ela lê o `revisor.env` da pasta do projeto. Na
   partida, o serviço confere o Docker, as imagens e, com o teste ligado, o `REVISOR_DIR_BASE`. Se faltar algo, ele
   não sobe e o log diz o que falta. Depois, o vigia consulta o Jira a cada 3 minutos.

Para o primeiro teste de usuário, use uma tarefa só e nada de devolução:

```
REVISOR_ATIVO=true
REVISOR_SOMBRA=true
REVISOR_DEVOLVER=false
REVISOR_TESTE_USUARIO=true
REVISOR_JANELAS=true
REVISOR_SO_CHAVES=<uma tarefa>
```

A rodada passa por revisão, banco, ERP da branch, planejador, tester admin, tester permissões e relatório no
chamado. Cada sessão do Claude abre numa janela de console, e o navegador de cada tester abre sozinho, só para
olhar.

Com `REVISOR_DIR_BASE` vazio, valem os caminhos do container (`/repo`, `/trabalho`, `/dados`). No
`docker compose`, ela é sempre ignorada.

## Teste de usuário

Na mesma rodada da revisão, o revisor vai preparar o banco de dev e subir o ERP da branch. Depois, testar a
tarefa como um usuário real (Playwright visível no monitor) e publicar um relatório só, com prints e vídeo. A
decisão de devolver fica para o fim.

- **Parte A** (orquestrador: banco, migração, anexos, relatório, PyCharm): pronta.
- **Parte B** (janelas, ERP em container, planejador e testers, ligação no ciclo, preparo da máquina): pronta. Com
  `REVISOR_TESTE_USUARIO=false`, o revisor funciona como antes. Antes do primeiro teste real, veja as pendências
  da seção 9 da spec (`docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md`).

**`settings.xml` do Artifactory (`REVISOR_MAVEN_SETTINGS`): use um token só de leitura, criado para esta
máquina.** O `pom.xml` da branch revisada roda no build do ERP com esse arquivo montado, e um plugin malicioso
pode lê-lo. O arquivo fica fora do repositório e nunca é copiado para a worktree. O valor é o caminho absoluto
do arquivo no host, sem vírgula; o serviço não sobe com o teste ligado se o arquivo não existir.

A rede da rodada não tem saída: o tester só alcança o ERP, `api.anthropic.com` e o MySQL, esses dois pelo
container de saída (`saida-qa/`, construído como `docker build -t revisor-ia-saida-qa:fase1 saida-qa`).

Estado, perguntas em aberto e decisões tomadas: [`docs/teste-usuario/README.md`](docs/teste-usuario/README.md).
Spec da Parte B: `docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md`. Planos: `docs/superpowers/plans/`.

## Testes

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

Os testes não usam rede: Jira, Docker e Claude são substituídos por fakes, e o git roda em repositórios
temporários.

## CI/CD

O workflow `.github/workflows/ci.yml` roda em todo push e pull request para `main`:

1. **testes:** `ruff check .` e `pytest` no Python 3.12.
2. **imagens:** constrói as imagens do orquestrador e do agente, com cache.

Numa tag `v*` (por exemplo `git tag v1.0.0 && git push --tags`), as imagens também são publicadas no GitHub
Container Registry:

- `ghcr.io/thiagoscarv/revisor-ia-orquestrador:<versão>`
- `ghcr.io/thiagoscarv/revisor-ia-agente:<versão>`

A versão do Claude Code instalada na imagem do agente vem da variável do repositório `CLAUDE_CODE_VERSAO`
(Settings > Secrets and variables > Actions > Variables); sem ela, vale a versão fixada no workflow. O Dependabot
abre pull requests semanais para as actions, as dependências Python e as imagens base.
