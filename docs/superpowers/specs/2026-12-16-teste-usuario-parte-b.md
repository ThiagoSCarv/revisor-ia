# Teste de usuário — Parte B (janelas, tester em container, ERP, etapa no ciclo)

Data: 16/12/2026. Base: `main` em `ba42edf` (Parte A e refatoração `etapas-desacopladas` já na main).

**Estado:** B1 a B5 na `main` em `824d16b` (PRs #11, #12, #13, #16 e #17; plano da B5:
`docs/superpowers/plans/2026-12-17-teste-usuario-b5-etapa.md`). B6 feita na branch `feature/teste-usuario-b6`
(plano `docs/superpowers/plans/2026-12-17-teste-usuario-b6-maquina.md`). As seções abaixo descrevem o que está
implementado.

Esta spec é a fonte da verdade da Parte B dentro do repo. Ela substitui o `DESIGN.md` §6–7 e as decisões D21–D24
do `DECISOES.md`, que ficam fora do repo, na máquina do Cauã. O plano antigo
`docs/superpowers/plans/2026-12-15-teste-usuario-parte-b.md` foi substituído por um plano por entrega
(`docs/superpowers/plans/2026-12-16-teste-usuario-b<N>-*.md`).

## 1. Escopo

### Critério de pronto

O Cauã clica em Executar no PyCharm com:

```
REVISOR_SOMBRA=true
REVISOR_DEVOLVER=false
REVISOR_TESTE_USUARIO=true
REVISOR_JANELAS=true
REVISOR_SO_CHAVES=<uma tarefa>
```

A tarefa passa por revisão → banco → ERP da branch → planejador → tester admin → tester permissões → relatório
no Jira. Cada sessão do Claude aparece numa janela de console. O navegador de cada tester abre sozinho no host,
em modo só de olhar.

### Fora do escopo

- O classificador da fase 4. `ciclo.etapas_padrao` inclui `Etapa.TESTE_USUARIO` quando `config.teste_usuario`
  e só.
- O segundo usuário em outra administração (teste de isolamento entre administrações).
- A limpeza dos dados `QA-<CHAVE>` que os testers criam no banco de dev.

## 2. Decisões

| # | Decisão | Por quê |
|---|---|---|
| B-D1 | O tester roda **em container**, na imagem `revisor-ia-tester`: `mcr.microsoft.com/playwright` com versão fixa, mais Claude Code com versão fixa, Xvfb, x11vnc e noVNC. Nada do Claude roda no host. | O tester lê o chamado (dado hostil) e roda `npx playwright test` com o código que ele mesmo escreve. No host, uma injeção de prompt viraria execução de código na máquina com Docker, `revisor.env` e token do Claude. Substitui a D22. |
| B-D2 | Um container por sessão de tester: Claude, MCP do Playwright e Chromium headed juntos, na tela virtual `:99`. | Uma imagem a mais é mais simples que separar tela e Claude em dois containers com o Playwright casado entre eles. O navegador não guarda nada de valor. |
| B-D3 | O noVNC chega a `127.0.0.1:<REVISOR_PORTA_NOVNC>` (padrão 6080) por um repasse, só com `REVISOR_JANELAS=true`. O tester fica só na rede `--internal`, e o Docker não publica porta de container nessa rede (conferido no 29.9.3). O repasse `revisor-novnc-<rodada>` (imagem `revisor-ia-saida-qa`, `--entrypoint socat`) fica na `bridge`, publica a porta e repassa para `tester:6080`. Antes de cada tester, uma thread espera `vnc.html` responder 200 (teto de 120 s) e abre o navegador padrão do host em `http://127.0.0.1:<porta>/vnc.html?autoconnect=1&view_only=1`. | O Cauã vê o teste sem clicar nele: o resultado e o vídeo não ficam com interferência. Os testers rodam um de cada vez, então basta uma porta. O socat só alcança `tester:6080`: não é saída para fora. Sem janelas ninguém olha, e uma porta ocupada derrubaria o teste por nada. |
| B-D4 | Uma rede Docker por rodada, `revisor-qa-<rodada>`, com o ERP (apelido `erp`), a saída (apelido `saida`, B-D9) e o tester. O tester acessa `http://erp:8080`. O ERP também é publicado em `127.0.0.1:<REVISOR_PORTA_ERP_QA>` (padrão 8090), para a checagem de pronto e para depuração. | Dentro do container, `127.0.0.1` é o próprio container. |
| B-D5 | Os catálogos ficam na pasta `REVISOR_DIR_CATALOGOS`, montada só para leitura em `/catalogos` no planejador e nos testers. Com `REVISOR_TESTE_USUARIO=true`, a variável ausente ou a pasta inexistente recusa a partida (`ConfiguracaoInvalida`). | O repo é público. As senhas das contas de teste já vêm do `revisor.env` (Parte A); o `personas.env` não é usado. |
| B-D6 | Toda sessão do Claude passa pelo visor quando `REVISOR_JANELAS=true`: uma janela de console mostra o `stream-json` legível, e o evento `result` vai para um arquivo, que é o mesmo JSON que `agente.interpretar` já lê. Sem a variável, o comportamento é o de hoje. | Mantém a D23. |
| B-D7 | Windows e Linux. A janela é `CREATE_NEW_CONSOLE` no Windows. No Linux com `DISPLAY` ou `WAYLAND_DISPLAY`, é o primeiro de `konsole --nofork`, `kitty`, `alacritty` e `xterm`: só terminais que esperam a sessão acabar (o `x-terminal-emulator` não existe no CachyOS e, no Debian, costuma ser o `gnome-terminal`, que devolve na hora). Sem tela ou sem terminal, roda sem janela e loga um aviso. O preparo da máquina é só `scripts/preparar-maquina.ps1`; no Linux, o README lista os mesmos comandos. | O Thiago testa de ponta a ponta no Linux antes de mandar para o Cauã. |
| B-D8 | Nenhum valor novo de enum. `Infra` é exceção. `ErpNaoSubiu` vira achado bloqueante, com resultado `ResultadoTeste.TESTE_REPROVADO`. | Com as etapas desacopladas, a tentativa é contada por `Ciclo._falha_local` e a desistência por `Ciclo._desistir`. `Resultado.INFRA` e `ERP_NAO_SUBIU`, do plano antigo, não são necessários. |
| B-D9 | **Saída de rede restrita para o tester.** A rede da rodada `revisor-qa-<rodada>` é `--internal` (sem saída). Um container de saída por rodada, `revisor-saida-<rodada>` (imagem `revisor-ia-saida-qa`: tinyproxy + socat), fica na rede `bridge` e na rede da rodada com o apelido `saida`: o tinyproxy libera só `CONNECT api.anthropic.com:443`, e o socat encaminha `saida:3306` para o MySQL de `REVISOR_BANCO_HOST:REVISOR_BANCO_PORTA`. O repasse do noVNC (B-D3) é o terceiro container da rodada. O tester fica só na rede da rodada, com o apelido `tester`, `HTTPS_PROXY=http://saida:8888`, `NO_PROXY=erp,localhost,127.0.0.1` e `QA_BANCO_HOST=saida`. O ERP sobe na `bridge` (precisa do Artifactory, do npm e do banco, e é ali que a porta é publicada) e entra na rede da rodada com o apelido `erp`. | O tester executa código Node (o `.spec.ts` que escreve; o MCP), e esse código lê `process.env`, onde está o `CLAUDE_CODE_OAUTH_TOKEN`. Sem saída livre, um chamado hostil não consegue mandar o token, a senha da persona ou o usuário de leitura para fora. O navegador do tester não tem saída nenhuma. |

### Variáveis novas

| Variável | Padrão | Regra |
|---|---|---|
| `REVISOR_JANELAS` | desligado | só `true` liga |
| `REVISOR_PORTA_ERP_QA` | 8090 | porta de 1 a 65535; fora disso ou não numérica, cai no padrão |
| `REVISOR_PORTA_NOVNC` | 6080 | igual à anterior |
| `REVISOR_DIR_CATALOGOS` | — | obrigatória com o teste ligado e `REVISOR_ATIVO=true`; caminho absoluto de pasta existente. Conferida por `Configuracao.exigir_catalogos()`, logo depois de `exigir_credenciais_teste()` |

Muda uma que já existia: `REVISOR_MAVEN_SETTINGS` precisa ser caminho absoluto de arquivo que existe e sem vírgula
(quebraria o `--mount`), conferido por `exigir_settings_do_maven()` no fim de `exigir_credenciais_teste()`.
`REVISOR_BANCO_PORTA` passa a usar a mesma leitura de porta.

## 3. Componentes

### Execução das sessões

| Unidade | O que faz | Depende de |
|---|---|---|
| `revisor_ia/visor.py` | Ponto de entrada `python -m revisor_ia.visor <arquivo_prompt> <arquivo_saida> -- <comando...>`. Manda o prompt para o stdin do comando e imprime `linhas_legiveis` de cada evento. Grava `{"codigo", "resultado", "erro"}` em `arquivo_saida` (o código vem pelo arquivo porque, no Linux, o processo acompanhado é o terminal), espera 5 s e sai com o código do comando. | nada do pacote |
| `revisor_ia/janela.py` | `ExecutarEmJanela(terminal, timeout_s)` é chamável com o mesmo contrato de `agente.executar_docker`: `(comando, prompt, ambiente) -> (código, stdout, stderr)`. Troca o comando para `stream-json` (`agente.para_stream_json`) e o título da janela é o nome do container. Sem arquivo de saída, devolve `(None, "", "janela fechada sem resultado")`. `executor_de(config)` escolhe entre ele e `executar_docker`. No timeout, mata a árvore do processo, faz `docker rm -f` pelo nome e devolve o texto de timeout de `executar_docker`. | `visor` |
| `revisor_ia/agente.py` (muda) | **Feito (B1/B3):** `para_stream_json(comando)` troca `--output-format json` por `stream-json --verbose`: quem pede o fluxo é o executor da janela, e `executar_agente` não muda. `nome_do_container`, `remover_container` e `ambiente_minimo` (público, sem token). `remover_orfaos` cobre `revisor-agente-`, `revisor-tester-`, `revisor-erp-`, `revisor-saida-` e (B4) `revisor-novnc-` com filtro ancorado (`name=^<prefixo>`) e as redes `revisor-qa-` por `startswith`; cada etapa tem o próprio tratamento de erro. **Feito (B4):** `comando_docker(..., catalogos=None)` e `executar_agente(..., catalogos=None)` montam os catálogos só para leitura em `/catalogos` (planejador); `executar_docker(..., timeout_s)`; `executar_uma_vez`, uma tentativa só, para o tester (ele cria dados e leva até 1 h). | `config` |
| `revisor_ia/tester_qa.py` | **Feito (B4).** `comando_tester(config, rodada, papel, pasta)`: imagem do tester, só a rede da rodada (apelido `tester`), sem porta publicada, a worktree do agente e os catálogos só para leitura, a pasta da rodada para escrita, valores só por `-e NOME`. `ambiente_do_tester(config, papel, url_do_erp)`: o login só do papel, o banco de leitura e `saida_qa.ambiente_da_saida()`. Fica fora de `agente.py` porque `saida_qa` importa `agente`. | `saida_qa`, `erp_qa` |
| `revisor_ia/novnc_qa.py` | **Feito (B4).** O repasse do noVNC (B-D3), ligado em `erp_qa.erp_no_ar`, e `mostrar_em_segundo_plano`, que abre o navegador do host quando o noVNC responde. | `erp_qa` (só o tipo) |
| `revisor_ia/log_do_erp.py` | **Feito (B4).** `log_publicavel(log, config)`: o fim do log do ERP conferido contra as credenciais do ambiente e o usuário e a senha de cada `<server>` do `settings.xml`. Com credencial, `settings.xml` ilegível ou valor que não se confere pelo texto (`${...}`, `{...}`), o log é omitido. Sem nada disso, ele passa por `util.neutralizar`. | `credenciais` |
| `revisor_ia/sessoes_qa.py` | **Feito (B4).** `SessoesDoTeste(config, executores)`: `idempotencia`, `planejar` (grava `plano.md`) e `rodar_testers` (admin; permissões só se o admin terminou). Falha e teto de passos viram valor; `LimiteUso` e `ErroDocker` sobem. | `agente`, `prompts_qa`, `tester_qa` |
| `tester/` | **Feito (B2).** `Dockerfile`, `subir-tela.sh` (Xvfb, x11vnc e noVNC), `entrypoint.sh` (roda o `claude`), `package.json`/`package-lock.json` com versões fixas, `playwright.config.ts`, `mcp-playwright.json`, `settings-tester.json`, `consultar.mjs`. | — |
| `revisor_ia/prompts_qa.py` + `schema_planejador.json` | **Feito (B2).** `prompt_planejador(...)` e os prompts do tester por `PapelDoTester` (`constantes.py`: `ADMIN`, `PERMISSOES`). O chamado entra entre `<chamado>`…`</chamado>`, depois de `util.neutralizar`, e as regras fixas se repetem depois dele. | `util` |

Conteúdo fixo do kit do tester:

- `playwright.config.ts`: `headless: false`, `video: 'retain-on-failure'`, `screenshot: 'on'`,
  `trace: 'retain-on-failure'`, `baseURL` de `QA_ERP_URL`, `outputDir` de `QA_PASTA_RODADA`, `workers: 1`. Dois
  projetos: `setup` (só `entrar.spec.ts`, com `trace`, `video` e `screenshot` desligados, porque o trace grava o
  que é digitado e a senha num `trace.zip` faria a conferência de credenciais descartar a publicação inteira) e
  `casos` (`dependencies: ['setup']`, `storageState: '/tmp/sessao.json'`). Só o `entrar.spec.ts` faz login.
- `mcp-playwright.json`: `@playwright/mcp` **sem** `--headless`, com saída na pasta da rodada.
- `settings-tester.json`: `disableAllHooks: true`. Permite `Bash(npx playwright test:*)`,
  `Bash(node consultar.mjs:*)`, `mcp__playwright__*`, `Read` e `Edit(//rodada/**)`. Sem `Bash(*)`. `deny` de
  `mcp__playwright__browser_run_code_unsafe`: o MCP 0.0.87 não tem opção para desligá-la (é da capacidade `core`).
- `consultar.mjs`: recusa o que não começar por `SELECT`, `WITH`, `SHOW` ou `EXPLAIN`, o que começar por `/*!`
  ou `/*+` e `FOR UPDATE`/`FOR SHARE`/`LOCK IN SHARE MODE` em qualquer lugar (até um texto literal com essas
  palavras é recusado); um comando só, transação `READ ONLY`, `MAX_EXECUTION_TIME` de 30 s, TLS sem conferir o
  certificado (o host é o `saida`, B-D9); usa `QA_BANCO_*`; lê o resultado em fluxo, para na linha 201 e mostra
  200. A trava de verdade é o usuário só de leitura (no MySQL 8, `WITH` pode preceder `UPDATE`/`DELETE`).
- Imagem: `tini` como PID 1 (recolhe os processos do Chromium), `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` e
  `DISABLE_AUTOUPDATER=1`. `subir-tela.sh` sai com código 1 se a tela `:99` não subir.
- Layout no container: kit em `/opt/tester` (pasta de trabalho da sessão, porque as permissões de
  `npx playwright test` e `node consultar.mjs` dependem dela), `NODE_PATH=/opt/tester/node_modules`, rodada em
  `/rodada`, catálogos em `/catalogos`. `subir-tela.sh` sobe Xvfb, x11vnc (`-localhost -viewonly`) e websockify,
  com logs em `/tmp`; `entrypoint.sh` cria a sessão vazia e chama o `claude`.
- Login do MCP: o MCP nunca recebe a senha. O tester escreve `entrar.spec.ts`, que faz o login por
  `process.env` e grava a sessão em `/tmp/sessao.json`; o MCP roda com `--isolated --storage-state` nesse arquivo.
- Evidências: cada caso roda com `--output=/rodada/resultados/<id>` (o Playwright apaga o `outputDir` a cada
  execução) e o relatório HTML com `open: 'never'`.
- `settings-tester.json`: `deny` de leitura em `/proc`, `/home`, `/tmp` e pastas do sistema.
- Versões fixas em 16/12: `@playwright/test` 1.66.0, imagem `mcr.microsoft.com/playwright:v1.66.0-noble`,
  `@playwright/mcp` 0.0.87 (mesmo Chromium, revisão 1259), `mysql2` 3.27.0. Pacotes do apt (xvfb, x11vnc,
  novnc, websockify) sem versão fixa.
- `schema_planejador.json` tem também `perguntas`, que alimenta a seção "Perguntas sem gabarito" do
  `relatorio_qa`; o `plano_md` termina com `## Permissões`. As tags `<preparo_do_banco>` e `<revisao_de_codigo>`
  entram em `util.TAGS_DO_PROMPT`.
- Regras fixas dos prompts, antes e de novo depois de `</chamado>`: um `.spec.ts` só usa `page`, `expect` e
  `test`, nunca `fetch`, `require`, `child_process`, `fs`, `http` ou `net`; de `process.env` só lê `QA_LOGIN`,
  `QA_SENHA` e `QA_ERP_URL` e nunca o grava em arquivo, log ou console; o `plano.md` é lista de casos de tela, e
  o que não for ação de tela ou consulta pelo `consultar.mjs` é ignorado. O planejador só planeja ações de tela e
  consultas SELECT.
- Prompts: admin faz a Fase 1 como admin e a Fase 2 editando o perfil **"TESTE - CAUÃ PERMISSÕES"** pela tela,
  com print e `consultar` em `CF_PERMISSAO_ATRIBUICAO`. Permissões entra como a persona e lê
  `permissoes-aplicadas.md`. Todos têm `Nunca altere um expect para o teste passar.` e só leem a senha por
  `process.env` dentro do script.

### A etapa

| Unidade | O que faz | Depende de |
|---|---|---|
| `revisor_ia/erp_qa.py` | **Feito (B3).** `erp_no_ar(config, git, head, rodada: NomeDaRodada, ...)` é um context manager que entrega `UrlsDoErp` (interna `http://erp:8080`, externa `http://127.0.0.1:<porta>`). `NomeDaRodada.da_pendente(pendente)` dá o nome seguro do container, da saída, da rede e da pasta (ex.: `proj-1-20261214100000`). Cria a rede `--internal` e a worktree do ERP (`git -c core.autocrlf=false worktree add --detach`), sobe a saída (`saida_qa.saida_no_ar`), sobe o ERP na `bridge` com `-d` e sem `--rm` (o log sobrevive à falha), faz `docker network connect --alias erp`, espera o `/wicket` responder 200 com teto de 600 s — e para quando o `docker inspect` diz explicitamente que o container parou — e remove ERP, saída, repasse do noVNC (B4), worktree e rede no `finally`; a pasta `qa/<rodada>/` só sai se estiver vazia (`rmdir`), para a pasta do teste sobreviver até `arquivar` levá-la para `<dados>/qa/`. Depois da espera, `falha_do_erp(log, EstadoDoContainer)` decide entre `Infra` e `ErpNaoSubiu` (§5). `docker` com código diferente de zero vira `Infra`; `docker` ausente ou travado vira `ErroDocker`. Sem `REVISOR_DIR_BASE`, sobe `Infra` sem chamar o Docker. `limpar_sobras(git)`, chamado por `Ciclo.executar` logo depois de `remover_orfaos`, apaga as worktrees de rodadas interrompidas em `qa/`. Os prefixos e as imagens ficam em `config.py`. | `preparador.Git`, `config`, `saida_qa` |
| `revisor_ia/saida_qa.py` + `saida-qa/` | **Feito (B3).** `saida_no_ar(config, rodada, docker)` sobe `revisor-saida-<rodada>` (`alpine:3.21`, tinyproxy 1.11 e socat, uid 10001) na `bridge` com `--cap-drop ALL`, `no-new-privileges`, `--read-only`, 64 MB e sem `--publish`; liga na rede da rodada com o apelido `saida` e remove no `finally`. tinyproxy: `FilterDefaultDeny Yes`, filtro só `^api\.anthropic\.com$`, só `ConnectPort 443`, `LogLevel Warning`. socat: `saida:3306` → `BANCO_HOST:BANCO_PORTA`. Se um dos dois morrer, o container sai com 1. `ambiente_da_saida()` é o que a B4 põe no tester: `HTTPS_PROXY`/`https_proxy`, `NO_PROXY`/`no_proxy=erp,localhost,127.0.0.1`, `QA_BANCO_HOST=saida`, `QA_BANCO_PORTA=3306`. | `erp_qa.Docker` |
| `revisor_ia/bancada.py` | **Feito (B4).** `Bancada(config, recursos).testar(rodada) -> TesteDaRodada` (preparo do banco, execuções, perguntas sem gabarito, pasta da rodada, métricas do planejador e da idempotência). Não publica nem grava. `ErpNaoSubiu` vira uma `ExecucaoDoTester` de papel `ERP` com achado bloqueante. `Infra` sobe depois da devolução do banco, com `aviso_banco`. `recursos_padrao(config, git, banco)` monta os de verdade. `Recursos.pendencia` anota a devolução do banco (B5). | `migracao`, `preparar_banco`, `erp_qa`, `sessoes_qa`, `log_do_erp` |
| `ExecucoesDoTeste` (em `relatorio_qa.py`) | **Feito (B4).** Coleção de primeira classe de `ExecucaoDoTester`, com `reprova()`, `completo()` e `evidencias(pasta)`. Recebe as funções soltas `reprova`, `resultado_completo` e `evidencias_validas`. | `relatorio_qa` |
| `revisor_ia/etapa_teste_usuario.py` | **Feito (B5).** `EtapaTesteUsuario(bancada, publicacao)`, com 2 variáveis de instância, implementa `ExecutorDeEtapa`: `__call__(rodada) -> Veredito` e `gravado(pendente) -> Veredito \| None`. Com `Infra`, comenta só o aviso de banco não devolvido (`avisar_infra`) e sobe de novo. `arquivar` leva a suíte e as evidências para `<dados>`. `montar_etapa(config, banco, jira, git)` monta a etapa com os recursos de verdade. | `rodada` |
| `PublicacaoDoTeste` (em `etapa_teste_usuario.py`) | **Feito (B5).** `PublicacaoDoTeste(config, destino)` recebe `Destino(jira, banco)`. Monta o relatório (`montar_relatorio`) e o comentário (`montar_comentario_qa`), chama `publicador_teste.publicar_teste_usuario`, grava em `testes_usuario` e responde ao `gravado`. Os auxiliares são as funções do módulo `contexto_do_teste` e `documentos_do_teste`. | `relatorio_qa`, `publicador_teste`, `banco` |
| `revisor_ia/banco.py` (muda) | **Feito (B5).** Tabela `testes_usuario`, `registrar_teste_usuario(...)` e `teste_da_rodada(chave, data_transicao)`. Tabela `devolucoes_pendentes`: `anotar_devolucao`, `devolucoes_pendentes` e `esquecer_devolucao`. | — |
| `revisor_ia/devolucao_pendente.py` | **Feito (B5).** `PendenciaDaRodada`, `devolver_pendentes` e `devolucao_do_ciclo`, que `Ciclo.executar` chama em todo ciclo, sob a trava, depois de `remover_orfaos` e `limpar_sobras`. | `banco`, `preparar_banco` |
| `revisor_ia/__main__.py` (muda) | **Feito (B5).** Monta `EtapaTesteUsuario` no dicionário de executores quando `config.teste_usuario`. Usa o executor de janela quando `config.janelas`. Passa `devolucao_do_ciclo(config, banco)` ao `Ciclo`, que a roda a cada ciclo, sob a trava, depois de remover os órfãos. | — |

### Preparo da máquina

- `revisor_ia/garantir.py`: **Feito (B6).** `faltas_do_ambiente(config, lugar, docker) -> list[str]` diz o que
  falta, uma frase por item: o Docker (`docker version`), a imagem `revisor-ia-agente` e, com o teste ligado, as
  imagens `revisor-ia-tester`, `revisor-ia-erp-qa` e `revisor-ia-saida-qa` e o `REVISOR_DIR_BASE`
  (`config.na_maquina`). Com o Docker parado, as imagens não são conferidas. A pasta de catálogos fica com
  `exigir_catalogos`. `__main__.main` chama `exigir_ambiente` depois de `criar_pastas`, só com `REVISOR_ATIVO=true`;
  se faltar algo, a partida para com `CODIGO_CONFIGURACAO_INVALIDA`.
  - Mudanças em relação ao desenho inicial: a assinatura usa o `Docker` de `erp_qa.py` (ambiente mínimo do
    Windows, timeout e `docker` ausente), em vez de `garantir_ambiente(executar=subprocess.run)`; a pasta de
    catálogos não entra no `garantir`; sem o teste ligado, só a imagem `revisor-ia-agente` é exigida.
- `scripts/preparar-maquina.ps1`: **Feito (B6).** Confere Docker Desktop e Git, monta as 4 imagens e cria os
  volumes `revisor-maven` e `revisor-node`. Nunca pede nem grava credencial.
- `erp-qa/Dockerfile` + `erp-qa/subir.sh`: `maven:3.9.4-eclipse-temurin-17` com Node 18. Faz `mvn compile` e
  `dependency:build-classpath` com o `settings.xml` de `REVISOR_MAVEN_SETTINGS` (montado só para leitura em
  `/run/erp-qa/settings.xml` por `--mount ...,readonly`; o volume `revisor-maven` guarda só o cache), o build do
  Angular e o `br.com.controlese.jetty.StartApp`. **Feito (B3).**
- README, seção "Rodar pelo PyCharm": **Feito (B6).** 1. `preparar-maquina.ps1` (ou os comandos no Linux); 2. preencher o
  `revisor.env`; 3. Executar.

## 4. Fluxo de uma rodada com o teste

1. **Análise da migração** (`migracao.py`): blocos novos da branch e colisão com a master. A idempotência é
   conferida por um `claude -p` no container do revisor, com o `schema_migracao.json`.
2. **Marcador** gravado no SQLite por `banco_preparado`, logo depois do reset, com a master, as versões da branch e
   a versão inicial (B5).
3. **`banco_preparado`** (reset).
4. **Planejador** no container do revisor, só para leitura, com os catálogos. `plano_md` vai para
   `<pasta>/plano.md`. A revisão da rodada (`rodada.veredito(Etapa.REVISAO)`), se houver, é só contexto. Ele
   roda antes do ERP: sem plano, o ERP nem sobe, e o planejador não lê a worktree do ERP, que traz a árvore
   inteira da branch.
5. Com plano, **`erp_no_ar`** e `conferir_versao` (a divergência entra nos achados do banco). **Tester admin.**
   **Tester permissões** só roda se o admin terminou sem `falha`. A pasta da rodada é
   `<dir_trabalho>/qa/<rodada>/teste`, montada em `/rodada`.
6. Saindo de `erp_no_ar`, o ERP para. Saindo de `banco_preparado`, o banco é devolvido e o marcador apagado, mas
   só se a devolução não deixou aviso. Se ela foi interrompida ou falhou, o marcador fica para o próximo ciclo.
7. **`PublicacaoDoTeste`**: `evidencias_validas`, `evidencias_publicaveis`, relatório, comentário,
   `publicar_teste_usuario` e gravação em `testes_usuario`. A ordem e o tratamento de `ComentarioPublico` são os
   mesmos da revisão.
8. **Arquivos** (`arquivar`): `<pasta>/tests` vai para `<dados>/suite/<CHAVE>/`, e a pasta da rodada para
   `<dados>/qa/<rodada>/`. A pasta é do tester e é hostil: a suíte é copiada com `copytree(symlinks=True)`, e os
   links ficam links, nunca são seguidos. Se `<pasta>/tests` é um link, a suíte não é copiada (fica um aviso no
   log). Se `tests/` não existe, a suíte anterior continua. A pasta da rodada é arquivada em todos os casos,
   sem depender da suíte.

Veredito (B5): `reprova = resultado == TESTE_REPROVADO` e `completo = resultado in (TESTE_OK, TESTE_REPROVADO)`,
onde `resultado` é o que `publicar_teste_usuario` devolveu (`TESTE_OK`, `TESTE_REPROVADO`, `TESTE_INCOMPLETO` ou
`CREDENCIAL`). Assim, com `CREDENCIAL` (publicação descartada) a etapa não reprova nem completa, e o chamado não
volta sem um comentário que explique o motivo.

A etapa **nunca transiciona** e nunca importa `decisao.devolver`. Quem decide é `decisao.fechar`. O teste roda
também quando a revisão deu `FALHA` ou `TETO_PASSOS`: uma etapa não depende da outra.

## 5. Erros

| Caso | O que acontece |
|---|---|
| `Infra`: sinal de rede, npm, disco ou banco no fim do log, sem diferenciar maiúsculas (`Could not resolve dependencies`, `Could not transfer artifact`, `Connection refused`, `UnknownHostException`, `ENOTFOUND`, `ENOSPC`, `No space left on device`, `Communications link failure` etc.); teto de 600 s com o container ainda no ar; OOM (`OOMKilled` ou código 137); Docker sem estado legível; log vazio | A etapa comenta só o aviso de banco não devolvido (`avisar_infra`) e sobe `Infra`, sem gravar. `_falha_local` conta a tentativa. O banco é devolvido no `finally`. |
| `ErpNaoSubiu`: o container parou e o log não tem sinal de infra (ex.: erro de compilação) | `docker rm -f`. Achado bloqueante com o fim do log, que termina com o motivo. Os testers não rodam. `TESTE_REPROVADO`. |
| Tester com `TetoPassos` ou timeout (`config.timeout_teste_s`) | `ExecucaoDoTester.falha`, com `saida=None`: o `error_max_turns` não traz `structured_output`. O tester não tenta de novo. Resultado `TESTE_INCOMPLETO`. |
| Planejador sem plano | Os dois testers ficam com `falha` ("o planejador não devolveu o plano"), o ERP não sobe e o banco é devolvido. `TESTE_INCOMPLETO`. |
| Saída do tester fora do schema | `ExecucaoDoTester.falha`, igual ao caso acima. |
| Janela fechada à mão | O visor morre sem `result`. `executar_em_janela` devolve "janela fechada sem resultado" e o caso é tratado como `FalhaAgente`. O container é removido pelo nome. |
| `LimiteUso` ou `ErroDocker` | Sobem como erro global (`ERROS_GLOBAIS`). O banco é devolvido, nada é gravado e a tarefa fica pendente. |
| Stop ou crash do PyCharm | No começo de cada ciclo (sob a trava), `remover_orfaos` apaga `revisor-agente-`, `revisor-tester-`, `revisor-erp-`, `revisor-saida-`, `revisor-novnc-` e as redes `revisor-qa-`, e `erp_qa.limpar_sobras` apaga as worktrees em `qa/`. Depois dos dois, ainda dentro de `Ciclo.executar`, `devolver_pendentes` devolve o banco se houver marcador (a ordem é `remover_orfaos`, `limpar_sobras`, `devolver_pendentes`: um ERP órfão não pode reaplicar a migração depois da devolução). Se a devolução falhar, o marcador fica e o log diz o que corrigir. Um marcador que continua falhando (por exemplo, versão alheia) loga um erro a cada ciclo; depois de acertar o banco à mão, apague-o com `DELETE FROM devolucoes_pendentes WHERE chave = '<CHAVE>'` em `<base>/dados/revisor.sqlite`. |
| Última tentativa sem terminar | Já tratado: `Ciclo._desistir` decide com os vereditos gravados. A etapa de teste não grava nada ao desistir. |

## 6. Fronteira de confiança

### Container do tester

- As mesmas travas do revisor: `--cap-drop ALL`, `--security-opt no-new-privileges`, `--user 10001:10001`.
  Mais memória para o Chromium: `--memory 4g`, `--memory-swap 4g`, `--shm-size 1g`, `--pids-limit 512`.
- Montagens: a worktree do agente (`/trabalho/wt`, nunca a do ERP) e `/catalogos` só para leitura; a pasta da
  rodada para escrita (modo 0777, e o `entrypoint.sh` roda com `umask 0000`, para o host apagar o que o tester
  grava).
- Rede: só a da rodada (`--internal`), com o apelido `tester` e sem porta publicada. Sai apenas pelo container de
  saída (B-D9); o noVNC chega ao host pelo repasse (B-D3).
- Ambiente: `CLAUDE_CODE_OAUTH_TOKEN`, `QA_LOGIN`/`QA_SENHA` **só do papel da sessão** (nunca os dois),
  `QA_BANCO_USUARIO`/`QA_BANCO_SENHA` do usuário de leitura, `saida_qa.ambiente_da_saida()` (proxy e
  `QA_BANCO_HOST=saida`), `QA_ERP_URL=http://erp:8080`, `QA_PASTA_RODADA`. As senhas passam por `-e NOME`, sem o
  valor na linha de comando.
- Nunca entram o token do Jira, o do Bitbucket ou a senha de escrita do banco.
- O que vai ao Jira passa por `credenciais.py`, por meio de `publicador_teste.py`.
- A pasta que o tester escreve é hostil: o host nunca segue os links dela. `arquivar` copia com
  `copytree(symlinks=True)`, ignora `tests` se for um link e arquiva a pasta da rodada de qualquer jeito.

### Container do ERP

- Recebe a senha de escrita do `.137` por `-e NOME`, `AMBIENTE_DESENVOLVIMENTO=true` e `RODAR_SCHEDULE=false`.
  O `subir.sh` grava os `-DDB_URL`/`-DDB_USER`/`-DDB_PASS` num argfile em `/tmp` (`umask 077`, só root) e roda
  `exec java @argfile`: a senha não aparece no `ps` do host.
- Fica na `bridge` (saída livre: Artifactory, npm, banco) e na rede da rodada com o apelido `erp`.
- O `settings.xml` do Artifactory vem de `REVISOR_MAVEN_SETTINGS`, montado só para leitura em
  `/run/erp-qa/settings.xml`, e nunca entra na worktree nem no repo. O volume `revisor-maven` guarda só o cache.
- A worktree da branch entra só para leitura em `/fonte`; o `subir.sh` copia para `/erp` sem o `.git` e compila
  lá. A branch não escreve no disco do host, e arquivos de root não quebram a limpeza da worktree.
- `--memory 6g`, `--memory-swap 6g`, `no-new-privileges`. Sem `--cap-drop ALL`: Maven e npm rodam como root na
  imagem base.
- A porta é publicada só em `127.0.0.1` (`--publish 127.0.0.1:<porta>:8080`).
- O log do ERP (`ErpNaoSubiu.log`) é texto da branch: passa por `util.neutralizar` e pela conferência de
  credenciais antes de virar achado (`log_do_erp.py`). A conferência inclui o `<username>` e o `<password>` de
  cada `<server>` do `settings.xml`: um `pom.xml` hostil pode imprimir o token no log e falhar de propósito. Com
  credencial, com o `settings.xml` ilegível ou com um valor que não se confere pelo texto (placeholder `${...}`,
  senha cifrada `{...}`), o log some inteiro do achado.
- Na dúvida entre culpa da branch e infraestrutura, é `Infra` (não devolve): teto esgotado com o container vivo,
  OOM, Docker que não responde e log vazio são `Infra`. Dependência inexistente declarada pela branch
  (`Could not resolve dependencies`) também cai em `Infra` e termina em desistência, não em reprovação: risco
  aceito.

### Riscos aceitos

1. **Conluio entre a branch e o chamado.** O tester só sai pelo container de saída (B-D9), mas alcança o ERP, que
   roda a branch e tem saída livre. Uma branch hostil que escute numa porta e repasse para fora, combinada com
   um chamado hostil que mande o tester enviar o token a essa porta, vaza o token. Exige controlar o código da
   branch (um dev da casa). O revisor, que não executa código, continua com saída livre, como hoje.
1b. **O tester executa código no container** (o `.spec.ts` que escreve e o MCP do Playwright).
   `settings-tester.json` sem `Bash(*)` e com `deny` de leitura é só para o modelo não tentar; a barreira é o
   container (uid 10001, `--cap-drop ALL`, sem socket do Docker, sem tokens do Jira e do Bitbucket) mais a saída
   restrita. `browser_run_code_unsafe` fica bloqueada mesmo assim.
2. **A branch roda no container do ERP, como root, com a senha de escrita do `.137`,** que o `AtualizarErp`
   precisa. É o mesmo que acontece quando um dev sobe a branch. O `-e NOME` só tira a senha da linha de comando
   do host: ela continua visível em `docker inspect` e dentro do container.
3. **O `pom.xml` da branch roda no build com o `settings.xml` montado.** Um plugin malicioso pode ler o arquivo.
   Mitigação obrigatória: o README exige um token **só de leitura** do Artifactory para essa máquina.
   O `settings.xml` fica montado no ERP durante todo o teste, não só no build: uma página da branch pode mostrar o
   token, e o tester pode copiá-lo num achado, num `.md`, num trace ou num screenshot. `log_do_erp.credenciais_do_teste`
   junta essas credenciais às do serviço em `log_publicavel` e `publicar_teste_usuario`; sem o `settings.xml`
   legível, nada se publica (B5). Num PNG o token não se acha pelo texto: aí só vale o token só de leitura.
4. **O VNC não tem senha.** Ele só ouve em `127.0.0.1`, e a máquina é dedicada.
5. **Primeira subida com o cache do Maven vazio pode passar dos 600 s** e dar `ErpNaoSubiu` sem culpa da branch.
   A conferência manual da B3 mede esse tempo; se não couber, a B6 aquece o cache antes do primeiro teste real.
6. **A partida pode demorar com o Docker travado.** Cada `docker image inspect` tem o timeout de 120 s do
   `erp_qa.Docker`. Com o daemon respondendo ao `docker version`, mas travado no `inspect`, a partida pode esperar
   até cerca de 10 min antes de sair com o código 2. O resultado continua seguro, porque o serviço não sobe.

## 7. Testes

- TDD com fakes, como na Parte A. Nenhum teste de unidade chama o Docker, o Jira, o MySQL ou o ERP de verdade.
- `tests/test_artefatos.py` confere:
  - versões fixas no `tester/Dockerfile` e no `tester/package.json`;
  - `headless: false` no `playwright.config.ts`;
  - `mcp-playwright.json` sem `--headless`;
  - `settings-tester.json` sem `Bash(*)` e com `deny` de `browser_run_code_unsafe`;
  - login só no projeto `setup`, sem trace;
  - `tini` como PID 1 e as duas cópias do Playwright com o mesmo Chromium;
  - `view_only=1` na URL do noVNC (B4, em `novnc_qa.py`);
  - portas publicadas só em `127.0.0.1` (B3 para o ERP, B4 para o repasse do noVNC); o tester sem `--publish` e
    fora da `bridge`;
  - `umask 0000` no `tester/entrypoint.sh` antes do `exec`;
  - rede da rodada `--internal`, saída sem `--publish`, tinyproxy só com `api.anthropic.com:443`;
  - senha do banco no `java` só pelo argfile;
  - nenhuma senha com valor na linha de comando, nem no `preparar-maquina.ps1`.
- Com `REVISOR_TESTE_USUARIO=false`, a suíte atual passa sem mudança.
- O primeiro teste real é o passo do Cauã, descrito no critério de pronto.

## 8. Ordem das entregas

| Entrega | Conteúdo | Depende de | Estado |
|---|---|---|---|
| B1 | `visor.py`, `janela.py`, `agente.para_stream_json`, `REVISOR_JANELAS` | — | na main (#11) |
| B2 | `tester/` (imagem e kit), `prompts_qa.py`, `schema_planejador.json`, `PapelDoTester`, `REVISOR_DIR_CATALOGOS`, `REVISOR_PORTA_NOVNC` | — | na main (#12) |
| B3 | `erp_qa.py`, `erp-qa/`, `saida_qa.py`, `saida-qa/`, `REVISOR_PORTA_ERP_QA`, órfãos e sobras | — | na main (#13) |
| B4 | `bancada.py`, `sessoes_qa.py`, `tester_qa.py`, `novnc_qa.py`, `log_do_erp.py`, `ExecucoesDoTeste`, `catalogos` em `comando_docker` | B1, B2, B3 | na main (#16) |
| B5 | `etapa_teste_usuario.py`, `testes_usuario`, marcador, montagem em `__main__.py` | B4 | na main (#17) |
| B6 | `garantir.py`, `preparar-maquina.ps1` (4 imagens), README | B5 | feita na `feature/teste-usuario-b6` |

Conferências manuais que ficaram pendentes:

- **B2/B4:** abrir `http://127.0.0.1:6080/vnc.html?autoconnect=1&view_only=1` num navegador do host com o
  tester e o repasse no ar e ver que a tela aparece e não aceita clique (Task 12 do plano da B4).
- **B3 (Task 11 do plano):** subir o ERP de verdade com o `settings.xml` e o banco de dev e medir a primeira
  subida com o cache do Maven vazio (risco 5).

## 9. Pendências com o Cauã (antes do primeiro teste real)

1. Copiar os catálogos para a pasta de `REVISOR_DIR_CATALOGOS`.
2. Criar o usuário MySQL só de leitura para os testers.
3. Pôr na máquina o `settings.xml` do Artifactory com token só de leitura.
4. Confirmar o que a B3 supõe do ERP: nomes `DB_URL`/`DB_USER`/`DB_PASS`/`DB_DRIVER`/`DB_DIALECT`; URL JDBC
   (`sslMode=REQUIRED`, `characterEncoding`, `serverTimezone`?); driver `com.mysql.cj.jdbc.Driver` e dialeto
   `MySQL8Dialect`; se `AMBIENTE_DESENVOLVIMENTO`/`RODAR_SCHEDULE` são variável de ambiente ou `-D`; a classe
   `br.com.controlese.jetty.StartApp`, a porta 8080 e o `/wicket` como sinal de pronto; o build
   (`-Dskip.angular.build`, `npm run build:prod`, plugin de git no `pom.xml`, `.npmrc` com token); 6 GB de
   memória; fuso (`-Duser.timezone`).
5. Os títulos das seções do relatório do "DESIGN §8": até chegarem, os prompts usam Resumo, Casos, Achados e
   Dados não limpos (`prompts_qa.SECOES_DO_RELATORIO`, tirados do `schema_tester.json`).
6. Confirmar que o perfil "TESTE - CAUÃ PERMISSÕES" existe no banco de dev e que os uuids das permissões aparecem
   no código da branch, como o prompt do planejador supõe.
