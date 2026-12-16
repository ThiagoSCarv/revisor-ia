# Teste de usuário — Parte B (janelas, tester em container, ERP, etapa no ciclo)

Data: 16/12/2026. Base: `main` em `ba42edf` (Parte A e refatoração `etapas-desacopladas` já na main).

Esta spec é a fonte da verdade da Parte B dentro do repo. Ela substitui o `DESIGN.md` §6–7 e as decisões D21–D24
do `DECISOES.md`, que ficam fora do repo, na máquina do Cauã. O plano
`docs/superpowers/plans/2026-12-15-teste-usuario-parte-b.md` é reescrito a partir dela.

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
| B-D3 | O noVNC é publicado em `127.0.0.1:<REVISOR_PORTA_NOVNC>` (padrão 6080). Antes de cada tester, o orquestrador abre o navegador padrão do host em `http://127.0.0.1:<porta>/vnc.html?autoconnect=1&view_only=1`. | O Cauã vê o teste sem clicar nele: o resultado e o vídeo não ficam com interferência. Os testers rodam um de cada vez, então basta uma porta. |
| B-D4 | Uma rede Docker por rodada, `revisor-qa-<rodada>`, com o ERP (apelido `erp`) e o tester. O tester acessa `http://erp:8080`. O ERP também é publicado em `127.0.0.1:<REVISOR_PORTA_ERP_QA>` (padrão 8090), para a checagem de pronto e para depuração. | Dentro do container, `127.0.0.1` é o próprio container. |
| B-D5 | Os catálogos ficam na pasta `REVISOR_DIR_CATALOGOS`, montada só para leitura em `/catalogos` no planejador e nos testers. Com `REVISOR_TESTE_USUARIO=true`, a variável ausente ou a pasta inexistente recusa a partida (`ConfiguracaoInvalida`). | O repo é público. As senhas das contas de teste já vêm do `revisor.env` (Parte A); o `personas.env` não é usado. |
| B-D6 | Toda sessão do Claude passa pelo visor quando `REVISOR_JANELAS=true`: uma janela de console mostra o `stream-json` legível, e o evento `result` vai para um arquivo, que é o mesmo JSON que `agente.interpretar` já lê. Sem a variável, o comportamento é o de hoje. | Mantém a D23. |
| B-D7 | Windows e Linux. A janela é `CREATE_NEW_CONSOLE` no Windows. No Linux com `DISPLAY` ou `WAYLAND_DISPLAY`, é o primeiro de `konsole --nofork`, `kitty`, `alacritty` e `xterm`: só terminais que esperam a sessão acabar (o `x-terminal-emulator` não existe no CachyOS e, no Debian, costuma ser o `gnome-terminal`, que devolve na hora). Sem tela ou sem terminal, roda sem janela e loga um aviso. O preparo da máquina é só `scripts/preparar-maquina.ps1`; no Linux, o README lista os mesmos comandos. | O Thiago testa de ponta a ponta no Linux antes de mandar para o Cauã. |
| B-D8 | Nenhum valor novo de enum. `Infra` é exceção. `ErpNaoSubiu` vira achado bloqueante, com resultado `ResultadoTeste.TESTE_REPROVADO`. | Com as etapas desacopladas, a tentativa é contada por `Ciclo._falha_local` e a desistência por `Ciclo._desistir`. `Resultado.INFRA` e `ERP_NAO_SUBIU`, do plano antigo, não são necessários. |

| B-D9 | **Saída de rede restrita para o tester.** A rede da rodada `revisor-qa-<rodada>` é `--internal` (sem saída). Um container de saída por rodada, `revisor-saida-<rodada>` (imagem `revisor-ia-saida-qa`: tinyproxy + socat), fica na rede `bridge` e na rede da rodada com o apelido `saida`: o tinyproxy libera só `CONNECT api.anthropic.com:443`, e o socat encaminha `saida:3306` para o MySQL de `REVISOR_BANCO_HOST:REVISOR_BANCO_PORTA`. O tester fica só na rede da rodada, com `HTTPS_PROXY=http://saida:8888`, `NO_PROXY=erp,localhost,127.0.0.1` e `QA_BANCO_HOST=saida`. O ERP sobe na `bridge` (precisa do Artifactory, do npm e do banco, e é ali que a porta é publicada) e entra na rede da rodada com o apelido `erp`. | O tester executa código Node (o `.spec.ts` que escreve; o MCP), e esse código lê `process.env`, onde está o `CLAUDE_CODE_OAUTH_TOKEN`. Sem saída livre, um chamado hostil não consegue mandar o token, a senha da persona ou o usuário de leitura para fora. O navegador do tester não tem saída nenhuma. |

### Variáveis novas

| Variável | Padrão | Regra |
|---|---|---|
| `REVISOR_JANELAS` | desligado | só `true` liga |
| `REVISOR_PORTA_ERP_QA` | 8090 | inteiro positivo |
| `REVISOR_PORTA_NOVNC` | 6080 | inteiro positivo; inválido cai no padrão, como as outras portas |
| `REVISOR_DIR_CATALOGOS` | — | obrigatória com o teste ligado e `REVISOR_ATIVO=true`; caminho absoluto de pasta existente. Conferida por `Configuracao.exigir_catalogos()`, logo depois de `exigir_credenciais_teste()` |

## 3. Componentes

### Execução das sessões

| Unidade | O que faz | Depende de |
|---|---|---|
| `revisor_ia/visor.py` | Ponto de entrada `python -m revisor_ia.visor <arquivo_prompt> <arquivo_saida> -- <comando...>`. Manda o prompt para o stdin do comando e imprime `linhas_legiveis` de cada evento. Grava `{"codigo", "resultado", "erro"}` em `arquivo_saida` (o código vem pelo arquivo porque, no Linux, o processo acompanhado é o terminal), espera 5 s e sai com o código do comando. | nada do pacote |
| `revisor_ia/janela.py` | `ExecutarEmJanela(terminal, timeout_s)` é chamável com o mesmo contrato de `agente.executar_docker`: `(comando, prompt, ambiente) -> (código, stdout, stderr)`. Troca o comando para `stream-json` (`agente.para_stream_json`) e o título da janela é o nome do container. Sem arquivo de saída, devolve `(None, "", "janela fechada sem resultado")`. `executor_de(config)` escolhe entre ele e `executar_docker`. No timeout, mata a árvore do processo, faz `docker rm -f` pelo nome e devolve o texto de timeout de `executar_docker`. | `visor` |
| `revisor_ia/agente.py` (muda) | `para_stream_json(comando)` troca `--output-format json` por `stream-json --verbose`: quem pede o fluxo é o executor da janela, e `executar_agente` não muda. `comando_docker(..., catalogos=None)` monta, com `catalogos`, a pasta só para leitura em `/catalogos` (usado pelo planejador, B4). Ganha `comando_tester(...)`, com a imagem do tester, a rede da rodada, a porta do noVNC, os catálogos e a pasta da rodada. `remover_orfaos` passa a cobrir `revisor-tester-`, `revisor-erp-` e as redes `revisor-qa-`. | `config` |
| `tester/` | `Dockerfile`, entrypoint (sobe Xvfb, x11vnc e noVNC; depois roda o `claude`), `package.json` com versões fixas de `@playwright/test` e `@playwright/mcp`, `playwright.config.ts`, `mcp-playwright.json`, `settings-tester.json`, `consultar.mjs`. | — |
| `revisor_ia/prompts_qa.py` + `schema_planejador.json` | `prompt_planejador(...)`, `prompt_tester_admin(chamado)` e `prompt_tester_permissoes(chamado)`. O chamado entra entre `<chamado>`…`</chamado>`, depois de `util.neutralizar`. | `util` |

Conteúdo fixo do kit do tester:

- `playwright.config.ts`: `headless: false`, `video: 'retain-on-failure'`, `screenshot: 'on'`,
  `trace: 'retain-on-failure'`, `baseURL` de `QA_ERP_URL`, `outputDir` de `QA_PASTA_RODADA`.
- `mcp-playwright.json`: `@playwright/mcp` **sem** `--headless`, com saída na pasta da rodada.
- `settings-tester.json`: `disableAllHooks: true`. Permite `Bash(npx playwright test:*)`,
  `Bash(node consultar.mjs:*)`, `mcp__playwright__*` e `Read`/`Write`/`Edit`. Sem `Bash(*)`.
- `consultar.mjs`: recusa o que não começar por `SELECT`, `WITH`, `SHOW` ou `EXPLAIN` e o que começar por `/*!`
  ou `/*+`; um comando só, transação `READ ONLY`, `MAX_EXECUTION_TIME` de 30 s, TLS obrigatório; usa
  `QA_BANCO_*`; devolve no máximo 200 linhas. A trava de verdade é o usuário só de leitura (no MySQL 8, `WITH`
  pode preceder `UPDATE`/`DELETE`).
- Layout no container: kit em `/opt/tester` (pasta de trabalho da sessão, porque as permissões de
  `npx playwright test` e `node consultar.mjs` dependem dela), `NODE_PATH=/opt/tester/node_modules`, rodada em
  `/rodada`, catálogos em `/catalogos`. `subir-tela.sh` sobe Xvfb, x11vnc (`-localhost -viewonly`) e websockify,
  com logs em `/tmp`; `entrypoint.sh` cria a sessão vazia e chama o `claude`.
- Login do MCP: o MCP nunca recebe a senha. O tester escreve `entrar.spec.ts`, que faz o login por
  `process.env` e grava a sessão em `/tmp/sessao.json`; o MCP roda com `--isolated --storage-state` nesse arquivo.
- Evidências: cada caso roda com `--output=/rodada/resultados/<id>` (o Playwright apaga o `outputDir` a cada
  execução) e o relatório HTML com `open: 'never'`.
- `settings-tester.json`: escrita liberada só por `Edit(//rodada/**)`; `deny` de leitura em `/proc`, `/home`,
  `/tmp` e pastas do sistema.
- Versões fixas em 16/12: `@playwright/test` 1.66.0, imagem `mcr.microsoft.com/playwright:v1.66.0-noble`,
  `@playwright/mcp` 0.0.87 (mesmo Chromium, revisão 1259), `mysql2` 3.27.0. Pacotes do apt (xvfb, x11vnc,
  novnc, websockify) sem versão fixa.
- `schema_planejador.json` tem também `perguntas`, que alimenta a seção "Perguntas sem gabarito" do
  `relatorio_qa`; o `plano_md` termina com `## Permissões`. As tags `<preparo_do_banco>` e `<revisao_de_codigo>`
  entram em `util.TAGS_DO_PROMPT`.
- Prompts: admin faz a Fase 1 como admin e a Fase 2 editando o perfil **"TESTE - CAUÃ PERMISSÕES"** pela tela,
  com print e `consultar` em `CF_PERMISSAO_ATRIBUICAO`. Permissões entra como a persona e lê
  `permissoes-aplicadas.md`. Todos têm `Nunca altere um expect para o teste passar.` e só leem a senha por
  `process.env` dentro do script.

### A etapa

| Unidade | O que faz | Depende de |
|---|---|---|
| `revisor_ia/erp_qa.py` | `erp_no_ar(config, git, head, rodada: NomeDaRodada, ...)` é um context manager que entrega `UrlsDoErp` (interna `http://erp:8080`, externa `http://127.0.0.1:<porta>`). `NomeDaRodada.da_pendente(pendente)` dá o nome seguro do container, da rede e da pasta (ex.: `proj-1-20261214100000`). Cria a rede e a worktree do ERP (`git worktree add --detach`), sobe o container com `-d` e sem `--rm` (o log sobrevive à falha), espera o `/wicket` responder 200 com teto de 600 s — e para na hora se o container morrer (`docker inspect`) — e remove container, worktree e rede no `finally`. `classificar_falha(docker logs --tail 200)` decide entre `Infra` e `ErpNaoSubiu`. `docker` com código diferente de zero vira `Infra`; `docker` ausente ou travado vira `ErroDocker`. Sem `REVISOR_DIR_BASE`, sobe `Infra` sem chamar o Docker. Os prefixos (`revisor-erp-`, `revisor-qa-`, `revisor-tester-`) e a imagem ficam em `config.py`. | `preparador.Git`, `config` |
| `revisor_ia/bancada.py` | `Bancada.testar(rodada) -> ExecucoesDoTeste`. Faz análise da migração, marcador, `banco_preparado`, `erp_no_ar`, `conferir_versao`, planejador, admin e permissões. Abre o noVNC antes de cada tester. | `migracao`, `preparar_banco`, `erp_qa`, `agente`, `prompts_qa` |
| `ExecucoesDoTeste` (em `relatorio_qa.py`) | Coleção de primeira classe de `ExecucaoDoTester`, com `reprova()`, `completo()` e `evidencias(pasta)`. Recebe as funções soltas `reprova`, `resultado_completo` e `evidencias_validas`. | `relatorio_qa` |
| `revisor_ia/etapa_teste_usuario.py` | `EtapaTesteUsuario(bancada, publicacao)`, com 2 variáveis de instância, implementa `ExecutorDeEtapa`: `__call__(rodada) -> Veredito` e `gravado(pendente) -> Veredito \| None`. | `rodada` |
| `PublicacaoDoTeste` (em `etapa_teste_usuario.py`) | Monta o relatório (`montar_relatorio`) e o comentário (`montar_comentario_qa`), chama `publicador_teste.publicar_teste_usuario`, grava em `testes_usuario` e responde ao `gravado`. | `relatorio_qa`, `publicador_teste`, `banco` |
| `revisor_ia/banco.py` (muda) | Tabela `testes_usuario`, `registrar_teste_usuario(...)` e `teste_da_rodada(chave, data_transicao)`. Também o marcador "reset pendente": gravar, ler e apagar. | — |
| `revisor_ia/__main__.py` (muda) | Monta `EtapaTesteUsuario` no dicionário de executores quando `config.teste_usuario`. Usa o executor de janela quando `config.janelas`. Antes do primeiro ciclo, roda `remover_orfaos` e a devolução pendente do `.137`. | — |

### Preparo da máquina

- `revisor_ia/garantir.py`: `garantir_ambiente(executar=subprocess.run) -> list[str]` diz o que falta (Docker,
  as imagens `revisor-ia-agente`, `revisor-ia-tester` e `revisor-ia-erp-qa`, a pasta de catálogos e, com o teste
  ligado, `REVISOR_DIR_BASE`). Se faltar
  algo, a partida para com `CODIGO_CONFIGURACAO_INVALIDA`.
- `scripts/preparar-maquina.ps1`: confere Docker Desktop e Git, monta as 3 imagens e cria os volumes
  `revisor-maven` e `revisor-node`. Nunca pede nem grava credencial.
- `erp-qa/Dockerfile` + `erp-qa/subir.sh`: `maven:3.9.4-eclipse-temurin-17` com Node 18. Faz `mvn compile` e
  `dependency:build-classpath` com o `settings.xml` de `REVISOR_MAVEN_SETTINGS` (montado só para leitura em
  `/run/erp-qa/settings.xml`; o volume `revisor-maven` guarda só o cache), o build do Angular e o
  `br.com.controlese.jetty.StartApp`.
- README, seção "Rodar pelo PyCharm": 1. `preparar-maquina.ps1` (ou os comandos no Linux); 2. preencher o
  `revisor.env`; 3. Executar.

## 4. Fluxo de uma rodada com o teste

1. **Análise da migração** (`migracao.py`): blocos novos da branch e colisão com a master. A idempotência é
   conferida por um `claude -p` no container do revisor, com o `schema_migracao.json`.
2. **Marcador "reset pendente"** gravado no SQLite.
3. **`banco_preparado`** (reset), e dentro dele **`erp_no_ar`**, depois `conferir_versao`.
4. **Planejador** no container do revisor, só para leitura. `plano_md` vai para `<pasta>/plano.md`. A revisão
   da rodada (`rodada.veredito(Etapa.REVISAO)`), se houver, é só contexto.
5. **Tester admin.** **Tester permissões** só roda se o admin terminou sem `falha`.
6. Saindo de `erp_no_ar`, o ERP para. Saindo de `banco_preparado`, o banco é devolvido. Depois o marcador é
   apagado.
7. **`PublicacaoDoTeste`**: `evidencias_validas`, `evidencias_publicaveis`, relatório, comentário,
   `publicar_teste_usuario` e gravação em `testes_usuario`. A ordem e o tratamento de `ComentarioPublico` são os
   mesmos da revisão.
8. **Arquivos:** `<pasta>/tests` vai para `<dados>/suite/<CHAVE>/`, e a pasta da rodada para
   `<dados>/qa/<rodada>/`.

Veredito: `reprova = execucoes.reprova()`, `completo = execucoes.completo()`, e `resultado` é o que
`publicar_teste_usuario` devolveu (`TESTE_OK`, `TESTE_REPROVADO`, `TESTE_INCOMPLETO` ou `CREDENCIAL`).

A etapa **nunca transiciona** e nunca importa `decisao.devolver`. Quem decide é `decisao.fechar`. O teste roda
também quando a revisão deu `FALHA` ou `TETO_PASSOS`: uma etapa não depende da outra.

## 5. Erros

| Caso | O que acontece |
|---|---|
| `Infra` no build: `Could not resolve dependencies`, `Could not transfer artifact`, `Connection refused`, `UnknownHostException`, `No space left on device` | A etapa sobe `Infra` sem publicar e sem gravar. `_falha_local` conta a tentativa. O banco é devolvido no `finally`. Se `falha_ao_devolver` estiver preenchido, sai `comentario_aviso` mesmo assim. |
| `ErpNaoSubiu`: erro de compilação ou nenhuma resposta em 600 s | `docker rm -f`. Achado bloqueante com o fim do log. Os testers não rodam. `TESTE_REPROVADO`. |
| Tester com `TetoPassos` ou timeout (`config.timeout_teste_s`) | `ExecucaoDoTester.falha`. A saída parcial só entra se passar no `schema_tester.json`; senão, `saida=None`. Resultado `TESTE_INCOMPLETO`. |
| Saída do tester fora do schema | `ExecucaoDoTester.falha`, igual ao caso acima. |
| Janela fechada à mão | O visor morre sem `result`. `executar_em_janela` devolve "janela fechada sem resultado" e o caso é tratado como `FalhaAgente`. O container é removido pelo nome. |
| `LimiteUso` ou `ErroDocker` | Sobem como erro global (`ERROS_GLOBAIS`). O banco é devolvido, nada é gravado e a tarefa fica pendente. |
| Stop ou crash do PyCharm | No começo de cada ciclo (sob a trava), `remover_orfaos` apaga `revisor-agente-`, `revisor-tester-`, `revisor-erp-` e as redes `revisor-qa-`. Se houver o marcador, a devolução do `.137` roda antes do primeiro ciclo. |
| Última tentativa sem terminar | Já tratado: `Ciclo._desistir` decide com os vereditos gravados. A etapa de teste não grava nada ao desistir. |

## 6. Fronteira de confiança

### Container do tester

- As mesmas travas do revisor: `--cap-drop ALL`, `--security-opt no-new-privileges`, `--user 10001:10001`.
  Mais memória para o Chromium: `--memory 4g`, `--memory-swap 4g`, `--shm-size 1g`, `--pids-limit 512`.
- Montagens: a worktree e `/catalogos` só para leitura; a pasta da rodada para escrita.
- Ambiente: `CLAUDE_CODE_OAUTH_TOKEN`, `QA_LOGIN`/`QA_SENHA` **só do papel da sessão** (nunca os dois),
  `QA_BANCO_*` do usuário de leitura, `QA_ERP_URL=http://erp:8080`, `QA_PASTA_RODADA`. As senhas passam por
  `-e NOME`, sem o valor na linha de comando.
- Nunca entram o token do Jira, o do Bitbucket ou a senha de escrita do banco.
- O que vai ao Jira passa por `credenciais.py`, por meio de `publicador_teste.py`.

### Container do ERP

- Recebe a senha de escrita do `.137` (`-DDB_*`, com as senhas por `-e`), `AMBIENTE_DESENVOLVIMENTO=true` e
  `RODAR_SCHEDULE=false`.
- O `settings.xml` do Artifactory vem de `REVISOR_MAVEN_SETTINGS`, montado só para leitura em
  `/run/erp-qa/settings.xml`, e nunca entra na worktree nem no repo. O volume `revisor-maven` guarda só o cache.
- A worktree da branch entra só para leitura em `/fonte`; o `subir.sh` copia para `/erp` sem o `.git` e compila
  lá. A branch não escreve no disco do host, e arquivos de root não quebram a limpeza da worktree.
- `--memory 6g`, `--memory-swap 6g`, `no-new-privileges`. Sem `--cap-drop ALL`: Maven e npm rodam como root na
  imagem base.
- A porta é publicada só em `127.0.0.1` (`--publish 127.0.0.1:<porta>:8080`).
- O log do ERP (`ErpNaoSubiu.log`) é texto da branch: passa por `util.neutralizar` e pela conferência de
  credenciais antes de virar achado (B4/B5). A conferência inclui o `<username>` e o `<password>` de cada
  `<server>` do `settings.xml`: um `pom.xml` hostil pode imprimir o token no log e falhar de propósito.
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
4. **O VNC não tem senha.** Ele só ouve em `127.0.0.1`, e a máquina é dedicada.
5. **Primeira subida com o cache do Maven vazio pode passar dos 600 s** e dar `ErpNaoSubiu` sem culpa da branch.
   A conferência manual da B3 mede esse tempo; se não couber, a B6 aquece o cache antes do primeiro teste real.

## 7. Testes

- TDD com fakes, como na Parte A. Nenhum teste de unidade chama o Docker, o Jira, o MySQL ou o ERP de verdade.
- `tests/test_artefatos.py` confere:
  - versões fixas no `tester/Dockerfile` e no `tester/package.json`;
  - `headless: false` no `playwright.config.ts`;
  - `mcp-playwright.json` sem `--headless`;
  - `settings-tester.json` sem `Bash(*)`;
  - `view_only=1` na URL do noVNC (B4, junto com `comando_tester`);
  - portas publicadas só em `127.0.0.1` (B3 para o ERP, B4 para o tester);
  - nenhuma senha com valor na linha de comando, nem no `preparar-maquina.ps1`.
- Com `REVISOR_TESTE_USUARIO=false`, a suíte atual passa sem mudança.
- O primeiro teste real é o passo do Cauã, descrito no critério de pronto.

## 8. Ordem das entregas

| Entrega | Conteúdo | Depende de |
|---|---|---|
| B1 | `visor.py`, `janela.py`, `formato` em `comando_docker`, `REVISOR_JANELAS` | — |
| B2 | `tester/` (imagem e kit), `prompts_qa.py`, `schema_planejador.json`, `REVISOR_DIR_CATALOGOS`, `REVISOR_PORTA_NOVNC` | — |
| B3 | `erp_qa.py`, `erp-qa/`, `REVISOR_PORTA_ERP_QA`, órfãos `revisor-erp-` e redes | — |
| B4 | `bancada.py`, `ExecucoesDoTeste`, `comando_tester` | B1, B2, B3 |
| B5 | `etapa_teste_usuario.py`, `testes_usuario`, marcador, montagem em `__main__.py` | B4 |
| B6 | `garantir.py`, `preparar-maquina.ps1`, README | B5 |

B1, B2 e B3 não dependem uma da outra e podem ir para sub-agentes em paralelo.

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
