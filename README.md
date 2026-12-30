# revisor-ia

Revisão de código automática para chamados do Jira, feita pelo [Claude Code](https://docs.claude.com/en/docs/claude-code)
em modo não interativo.

Quando um chamado entra no status de teste, o serviço lê o diff da branch do chamado, roda uma revisão em um
container descartável e comenta o resultado no próprio chamado: se a mudança atende ao que foi pedido, um resumo,
um roteiro de QA e, num anexo `.md`, os achados técnicos com arquivo, linha, cenário e sugestão. Com `REVISOR_PDF=true`,
a revisão inteira vai num PDF e o comentário vira um resumo curto. Com achado grave (e a devolução ligada), o chamado
volta para desenvolvimento.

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
5. **Publicador**: anexa os achados, comenta no chamado e, se houver grave, devolve o chamado.

Tudo fica registrado num SQLite (custo equivalente, tokens, passos, achados), usado pela revisão incremental e
pelos relatórios.

### PDF da revisão

Com `REVISOR_PDF=true`, toda revisão publicada anexa `revisao-ia-<CHAVE>-<commit>.pdf`, no lugar do `.md`: resultado,
resumo, falta do chamado, fora do escopo, achados, roteiro de testes e risco de regressão. O comentário tem três
partes: título, resultado com a branch e o cartão do PDF. Sem o cartão, sai o nome do arquivo com link para o anexo.
Ressalvas, atendimento ao chamado e achados ficam no PDF.

- O roteiro e a regressão aparecem também com achado grave.
- Se o desenho do PDF falhar, o log registra o erro e saem o comentário completo e o anexo `.md`.
- Em projeto service desk vale o comentário completo com o `.md`, mesmo com a variável ligada.
- No modo sombra, o arquivo se chama `teste-revisao-ia-<CHAVE>-<commit>.pdf`.

### PDF para o cliente

Também com `REVISOR_PDF=true`, o chamado que sai de "Em Teste" ou "VALIDAÇÃO" para "Para Lançar em Produção" ganha o anexo
`alteracoes-<CHAVE>.pdf`: uma página, em linguagem de usuário, com o que mudou, onde fica e o que passa a ser feito de
diferente. O texto vem de uma chamada própria ao Claude, com o mesmo isolamento da revisão, e é gerado depois das
revisões do ciclo.

A página traz o logo e as cores da Unika Sistemas (`revisor_ia/marca/logo-unika.png`), a chave do chamado e a data da
ida para produção; o PDF da revisão usa o mesmo visual. O logo tem letras brancas, por
isso fica sobre a faixa escura: um logo novo precisa funcionar nesse fundo.

- Depois do anexo sai um comentário no mesmo formato, com o resultado da última revisão gravada e a branch descrita. Se só o
  comentário falhar, o log registra e o PDF não é gerado de novo; se ele sair público, o serviço é bloqueado.
- O serviço não envia nada ao cliente: **leia o PDF antes de enviar**.
- Texto com credencial, nome de arquivo ou trecho de código não é anexado: sai um aviso no chamado.
- Branch já mesclada por fast-forward não tem diff a descrever: sai um aviso e não há PDF.
- Em projeto service desk este PDF não é gerado, porque o cliente o veria no portal antes do time.
- No modo sombra, o arquivo se chama `teste-alteracoes-<CHAVE>.pdf`.
- O resultado e o custo ficam na tabela `pdfs`; o relatório `mes` ainda não soma esse custo.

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
- Um token do Bitbucket, de repositório ou de conta, com leitura do repositório (`read:repository:bitbucket`). Vai
  ao git como `Authorization: Basic`, com o usuário fixo `x-token-auth` e o token como senha.

## Configuração

Copie `revisor.env.exemplo` para `revisor.env` (fora do git) e preencha:

| Variável | Para quê |
|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | token do Claude (`claude setup-token`) |
| `REVISOR_JIRA_URL`, `REVISOR_JIRA_EMAIL`, `REVISOR_JIRA_TOKEN` | acesso ao Jira |
| `REVISOR_PROJETO` | chave do projeto do Jira a vigiar |
| `REVISOR_SOFTWARE` | valor do campo **Software** do Jira a vigiar (por exemplo `SafeERP`); chamado com outro valor ou sem o campo não é revisado, e sem a variável o serviço não sobe |
| `REVISOR_REPO_URL`, `REVISOR_BITBUCKET_TOKEN` | repositório revisado e token de leitura |
| `REVISOR_ARQUIVOS_SEGREDO` | padrões (glob, separados por vírgula) de arquivos que nunca vão ao agente |
| `REVISOR_ATIVO` | `true` liga o serviço |
| `REVISOR_SOMBRA` | `true` (padrão) comenta com prefixo de teste e não devolve |
| `REVISOR_DEVOLVER` | `true` devolve o chamado com achado grave |
| `REVISOR_PDF` | `true` anexa a revisão em PDF, com comentário curto, e o PDF para o cliente na ida para produção |
| `REVISOR_EFFORT`, `REVISOR_MAX_TURNS` | esforço do modelo e teto de passos por revisão |
| `REVISOR_SO_CHAVES` | opcional: restringe a revisão a estes chamados, para testar |

Variável ausente ou inválida vale o mais seguro: desligado, modo sombra, sem devolução e sem PDF.

Os nomes dos status ficam em `revisor_ia/config.py` (`STATUS_TESTE`, `STATUS_DEVOLUCAO`, `STATUS_PRODUCAO` e
`STATUS_ANTES_DA_PRODUCAO`).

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

Se o serviço gravar `/dados/BLOQUEADO` (um comentário saiu público num projeto service desk), ele para de
comentar até alguém corrigir a causa e apagar o arquivo.

## Painel

Página com o consumo estimado do limite semanal, as issues por gravidade e a lista de revisões. Só lê o banco, não usa
nada do serviço e só abre na própria máquina.

1. Copie `painel/painel.env.exemplo` para `painel/painel.env` (fora do git) e preencha.
2. Na raiz do repositório, com o [uv](https://docs.astral.sh/uv/) instalado:

   ```bash
   uv run --no-project --python 3.12 --env-file painel/painel.env --with-requirements painel/requirements.txt python -m painel
   ```

3. Abra `http://127.0.0.1:8090`.

| Variável | Padrão | Para quê |
|---|---|---|
| `PAINEL_FONTE` | `postgres` | banco lido: `postgres` ou `sqlite` |
| `REVISOR_DB_HOST`, `REVISOR_DB_PORTA`, `REVISOR_DB_BANCO`, `REVISOR_DB_USUARIO`, `REVISOR_DB_SENHA` | sem padrão | conexão do PostgreSQL; use um usuário que só lê |
| `PAINEL_SQLITE` | `/dados/revisor.sqlite` | arquivo do SQLite |
| `PAINEL_LER_LIMITE` | `false` | `true` mostra o total da semana já gasto pela conta |
| `PAINEL_PORTA` | `8090` | porta da página |
| `PAINEL_DOLARES_POR_PONTO` | `20` | dólares de custo que valem 1% do limite semanal |
| `PAINEL_ZERA_EM` | `2026-12-27T18:00:00+00:00` | um horário em que o limite zera; as semanas são contadas a partir dele |

**Trocar para o SQLite:** mude `PAINEL_FONTE` para `sqlite`, aponte `PAINEL_SQLITE` para o arquivo e suba de novo. As
variáveis `REVISOR_DB_*` deixam de ser usadas.

O gasto do revisor é estimativa. O total da conta é medido, com `PAINEL_LER_LIMITE=true`: a cada 10 minutos, só com a
página aberta, o painel faz uma chamada mínima ao `claude` instalado na máquina (cerca de US$ 0,0001 cada). O total é o da
conta logada nele, ou a do `CLAUDE_CODE_OAUTH_TOKEN`; precisa ser a mesma conta do revisor. As semanas passadas ficam sem
total, porque o painel não grava nada.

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
