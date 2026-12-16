# Teste de usuário — Parte B (janelas, ERP, testers, ligação no ciclo) — Plano de implementação

> **Substituído em 16/12.** A fonte da verdade é a spec `docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md`
> (tester em container com noVNC, catálogos em `REVISOR_DIR_CATALOGOS`, sem enum novo). Cada entrega tem o próprio
> plano: `2026-12-16-teste-usuario-b1-visor.md` e os seguintes. Este arquivo fica como histórico; **não implementar
> a partir dele**.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Com um clique em Executar no PyCharm, o vigia roda e cada tarefa em Para Lançar em Teste passa por
revisão → banco → ERP da branch → planejador → tester admin → tester permissões → relatório, com **cada sessão
do Claude numa janela de terminal visível** e o **navegador do teste aberto no monitor**.

**Architecture:** O orquestrador roda no host (Parte A, Task 8). Revisor, verificador e planejador continuam em
container só-leitura; os testers rodam **no host** (o navegador headed precisa da tela, D22). Toda sessão do
Claude passa por um "visor" que abre uma janela de console, mostra o fluxo `stream-json` legível e grava o
evento final `result` num arquivo — o mesmo JSON que `revisor.interpretar` já lê (D23). O ERP da branch roda
num container publicado só em `127.0.0.1`.

**Tech Stack:** Python 3.12 (Windows e Linux), Docker Desktop, `maven:3.9.4-eclipse-temurin-17` + Node 18,
Node 18 + `@playwright/test` + `@playwright/mcp` no host, Claude Code CLI no host (assinatura).

**Spec:** `C:\workspace\erp\doc-individual\QA-AGENTE\DESIGN.md` + `DECISOES.md` (D21–D24 mudam o DESIGN §6–7:
valem estas). Esses dois ficam fora deste repo (público), na máquina do Cauã; o resumo do que vale está em
`docs/teste-usuario/README.md`. **Pré-requisito:** Parte A inteira (pronta em 16/12).

## Global Constraints

- Tudo da Parte A vale aqui (branch, commits sem `Co-Authored-By`, `$TESTES`, senhas, banco, nada roda de verdade).
- Janelas: `REVISOR_JANELAS=true` liga; ausente/outro valor = modo de hoje (sem janela, `--output-format json`).
- ERP de teste: container `revisor-erp-<rodada>`, `-p 127.0.0.1:<REVISOR_PORTA_ERP_QA>:8080` (padrão **8090**);
  `-DDB_URL -DDB_USER -DDB_PASS -DDB_DRIVER -DDB_DIALECT`, `-Dfile.encoding=UTF-8`,
  `AMBIENTE_DESENVOLVIMENTO=true`, `RODAR_SCHEDULE=false`. Senhas por `-e`, nunca na linha de comando.
- O `settings.xml` do Artifactory nunca entra na worktree nem no repo: volume `revisor-maven` (`/root/.m2`).
- Tester no host: ambiente **mínimo** (só `CLAUDE_CODE_OAUTH_TOKEN`, `QA_*`, e `PATH`/`SYSTEMROOT`/`TEMP`/
  `USERPROFILE`/`APPDATA`/`LOCALAPPDATA` do sistema) — nunca os tokens do Jira/Bitbucket nem a senha de escrita do banco.
- Tester: usuário MySQL só-leitura; escreve só na pasta da rodada. Healer: só seletor/espera, **nunca** `expect`.
- Dados de teste com prefixo `QA-<CHAVE>`.

## Review Focus

1. Erro de rede/dependência no build (Artifactory, `safesincronizador` ausente) classificado como erro da
   branch → devolução falsa. Tem de ser `Resultado.INFRA` e repetir no próximo ciclo. (Task B3)
2. Janela fechada à mão pelo Cauã no meio da sessão → o orquestrador trata como falha do agente (sem
   `result`), não trava esperando. (Task B1)
3. ERP que nunca responde → teto de 10 min, `docker rm -f`, achado bloqueante com o log. (Task B3)
4. Tester admin falha → tester permissões **não roda** (perfil 51 pela metade), relatório diz isso. (Task B5)
5. PyCharm parado (Stop) no meio → próxima execução remove containers `revisor-erp-`/`revisor-agente-` órfãos e,
   se houver o marcador "reset pendente" no SQLite (gravado antes do reset, apagado depois do `_devolver`), faz a
   devolução do .137 (D20) antes de qualquer coisa. `erp_no_ar` fica DENTRO de `banco_preparado` e o container para
   antes do `_devolver`. (Task B5)
   a versão do .137 é devolvida no `finally` quando possível. (Task B5)
6. Revisão com grave e o teste nunca termina → na última tentativa a tarefa é devolvida pela revisão. Não pode
   ficar presa em teste nem ser devolvida antes da última tentativa. Já coberto pelo ciclo depois da refatoração
   (`Ciclo._desistir` decide com os vereditos gravados); a B5 só confere que `EtapaTesteUsuario` não grava nada quando
   desiste. (Task B5)
7. Etapa que transiciona sozinha → devolução dupla ou antes da hora. Só `decisao.fechar` chama `devolver`; a etapa
   de teste nunca importa `decisao.devolver`. (Task B5)

---

### Task 1 (B1): Visor — cada sessão do Claude numa janela

**Files:**
- Create: `revisor_ia/visor.py` (ponto de entrada `python -m revisor_ia.visor`), `revisor_ia/janela.py`
- Modify: `revisor_ia/agente.py` (`comando_docker` aceita `formato="json"|"stream-json"`; `executar_agente`
  recebe o executor), `revisor_ia/config.py` (`janelas: bool` de `REVISOR_JANELAS`)
- Test: `tests/test_visor.py`, `tests/test_janela.py`, `tests/test_revisor.py`

**Interfaces:**
- Produces: `visor.linha_legivel(evento: dict) -> str | None` (assistant texto → o texto; `tool_use` →
  `▶ <nome> <entrada resumida em 120 chars>`; `tool_result` com erro → `✖ <120 chars>`; `result` →
  `■ fim: <subtype>, <num_turns> passos, US$ <total_cost_usd>`; resto → None);
  `visor.main(argv) -> int` (`visor <arquivo_prompt> <arquivo_saida> -- <comando...>`: roda o comando com o prompt
  no stdin, imprime `linha_legivel` de cada linha JSON do stdout, grava o evento `result` em `arquivo_saida`,
  stderr vai para a tela; ao fim espera 5 s e sai com o código do comando).
- Produces: `janela.executar_em_janela(comando: list[str], prompt: str, ambiente: dict[str, str], titulo: str,
  timeout_s: int, abrir=subprocess.Popen) -> tuple[int | None, str, str]` — mesma assinatura de retorno de
  `executar_docker`; Windows: `creationflags=CREATE_NEW_CONSOLE` e título pela linha `title`; Linux com
  `DISPLAY`: `x-terminal-emulator -T <titulo> -e`; sem tela: roda sem janela. Lê `arquivo_saida` no fim;
  sem `result` → `(código, "", "janela fechada sem resultado")`. Timeout → mata a árvore do processo e
  devolve o mesmo texto de timeout do `executar_docker`.
- `comando_docker(..., formato="stream-json")` adiciona `--verbose`.

- [ ] **Step 1:** Testes que falham: `linha_legivel` para os 4 tipos; `visor.main` com um comando falso
  (`python -c` imprimindo 3 eventos) grava só o `result` e devolve o código; `executar_em_janela` com `abrir`
  falso monta a flag de console nova no Windows (`monkeypatch` de `os.name`) e devolve o conteúdo do arquivo;
  sem arquivo de saída → mensagem "janela fechada sem resultado"; `comando_docker` com stream-json tem `--verbose`.
- [ ] **Step 2:** `$TESTES tests/test_visor.py tests/test_janela.py tests/test_revisor.py` → FAIL.
- [ ] **Step 3:** Implementar. Confirmar no Context7/doc do Claude Code que o último evento do `stream-json` é o
  mesmo objeto do `--output-format json` (`type: "result"`, `structured_output`, `usage`, `total_cost_usd`).
- [ ] **Step 4:** `$TESTES tests` → PASS. **Step 5:** commit `teste de usuário: cada sessão do Claude numa janela`.

### Task 2 (B2): Catálogos, prompts e kit do tester no host

**Files:**
- Create: `catalogos/catalogo-01-criacao.md`, `catalogos/catalogo-05-permissao-empresa.md` (cópia de
  `C:\workspace\erp\doc-individual\QA-AGENTE\`; **nunca** `personas.env`) — **só se o repo for privado**;
  se público, `catalogos/` fica no `.gitignore` e o README diz de onde copiar.
- Create: `revisor_ia/prompts_qa.py`, `revisor_ia/schema_planejador.json`
- Create: `tester/package.json` (versões fixas de `@playwright/test` e `@playwright/mcp`),
  `tester/playwright.config.ts`, `tester/mcp-playwright.json`, `tester/settings-tester.json`, `tester/consultar.mjs`
- Test: `tests/test_prompts_qa.py`, `tests/test_artefatos.py`

**Interfaces:**
- Produces: `schema_planejador.json` = `{classificacao: "tela_inteira"|"pontual", blocos: [str], plano_md: str,
  permissoes: [{uuid: str, nome: str, ligar: bool}]}`;
  `prompt_planejador(chamado, diff, preparo_banco, dir_catalogos: str, saida_revisao: dict | None = None) -> str`
  (o plano sai do chamado e do diff; os achados da revisão entram só como contexto, quando a revisão rodou antes
  na mesma rodada: o teste roda sem ela);
  `prompt_tester_admin(chamado) -> str`; `prompt_tester_permissoes(chamado) -> str`.
- Frases obrigatórias (testadas): chamado entre `<chamado>`…`</chamado>` como DADOS (mesma neutralização de
  `prompt.py`); admin: Fase 1 como admin, Fase 2 edita o perfil **"TESTE - CAUÃ PERMISSÕES"** pela tela com
  print e `consultar` em `CF_PERMISSAO_ATRIBUICAO`; permissões: entra como a persona e lê
  `permissoes-aplicadas.md`; todos: títulos do DESIGN §8; `Nunca altere um expect para o teste passar.`;
  senha só por `process.env` dentro do script.
- `playwright.config.ts`: `headless: false`, `video: 'retain-on-failure'`, `screenshot: 'on'`,
  `trace: 'retain-on-failure'`, `baseURL` de `QA_ERP_URL`, `outputDir` de `QA_PASTA_RODADA`.
- `mcp-playwright.json`: `@playwright/mcp` **sem** `--headless` (navegador visível), saída na pasta da rodada.
- `settings-tester.json`: `disableAllHooks: true`; allow `Bash(npx playwright test:*)`,
  `Bash(node consultar.mjs:*)`, `mcp__playwright__*`, `Read`/`Write`/`Edit`; sem `Bash(*)`.
- `consultar.mjs`: recusa o que não começar por `SELECT`/`WITH`/`SHOW`/`EXPLAIN`; `QA_BANCO_*`; máx. 200 linhas.

- [ ] **Step 0:** O `revisor-ia` é **público** (conferido em 16/12). Os catálogos (`catalogo-*.md`) e o
  `personas.env` ficam fora do repo, com o Cauã. Combinar com ele onde ficam (repo privado à parte ou pasta
  da máquina apontada por variável, ex.: `REVISOR_DIR_CATALOGOS`) antes de escrever o `catalogos/`.
- [ ] **Step 1:** Testes que falham (frases dos prompts; artefatos: `headless: false`, sem `--headless`, sem
  `Bash(*)`, checagem do primeiro token no `consultar.mjs`, versões fixas no `package.json`).
- [ ] **Step 2–4:** FAIL → implementar → `$TESTES tests` PASS.
- [ ] **Step 5:** commit `teste de usuário: prompts, catálogos e kit do tester`.

### Task 3 (B3): ERP da branch em container

**Files:**
- Create: `erp-qa/Dockerfile`, `erp-qa/subir.sh`, `revisor_ia/erp_qa.py`
- Modify: `revisor_ia/agente.py` (`remover_orfaos` cobre `revisor-erp-`), `revisor_ia/config.py`
  (`porta_erp_qa: int` de `REVISOR_PORTA_ERP_QA`, padrão 8090)
- Test: `tests/test_erp_qa.py`, `tests/test_artefatos.py`

**Interfaces:**
- Produces: `PREFIXO_ERP = "revisor-erp-"`, `TETO_BOOT_S = 600`; `class ErpNaoSubiu(Exception)` (`.log`);
  `class Infra(Exception)`; `classificar_falha(log: str) -> type[Exception]` (`Infra` para `Could not resolve
  dependencies`, `Could not transfer artifact`, `Connection refused`, `UnknownHostException`,
  `No space left on device`; senão `ErpNaoSubiu`);
  `@contextmanager erp_no_ar(config, git, head: str, rodada: str, executar=subprocess.run,
  esperar=aguardar_pronto) -> Iterator[str]` → `http://127.0.0.1:<porta>`;
  `aguardar_pronto(url, teto_s, abrir=urllib.request.urlopen) -> bool` (200 em `/wicket`).
- Cópia da worktree: `git worktree add --detach <locais().dir_trabalho>/qa/<rodada>/erp <head>`, montada por
  bind no container; removida no `finally` com `docker rm -f`.
- `subir.sh`: `mvn -B -q compile dependency:build-classpath -Dmdep.outputFile=cp.txt -DskipTests
  -Dskip.angular.build=true -s /root/.m2/settings.xml` → `cd src/angular && npm ci && npm run build:prod` →
  `java … -cp target/classes:$(cat cp.txt) br.com.controlese.jetty.StartApp` (cwd na raiz).
  Volumes `revisor-maven` (`/root/.m2`) e `revisor-node` (cache do npm).

- [ ] **Step 1:** Testes que falham: `classificar_falha` (5 frases → `Infra`; `COMPILATION ERROR` →
  `ErpNaoSubiu`); `docker run` com `-p 127.0.0.1:8090:8080`, os 5 `-DDB_*`, senha só por `-e`; `esperar` False →
  `ErpNaoSubiu` + `docker rm -f`; exceção no `with` → worktree removida; órfãos `revisor-erp-`.
- [ ] **Step 2–4:** FAIL → implementar → `$TESTES tests` PASS.
- [ ] **Step 5:** commit `teste de usuário: ERP da branch em container`.

### Task 4 (B4): Planejador e testers

**Files:**
- Create: `revisor_ia/agentes_qa.py`
- Test: `tests/test_agentes_qa.py`

**Interfaces:**
- Consumes: `agente.executar_agente`, `carregar_schema`; B1 (`executar_em_janela`); B2; A7 (`schema_tester.json`,
  `relatorio_qa.ExecucaoDoTester`).
- Produces: `planejar(config, prompt, nome, executar) -> tuple[dict, Metricas]` (container do revisor, só-leitura;
  o orquestrador grava `plano_md` em `<pasta>/plano.md`);
  `comando_tester(config, pasta_rodada: str, dir_worktree: str) -> list[str]` (`claude -p` no host, cwd =
  pasta da rodada, `--add-dir <worktree>`, `--settings tester/settings-tester.json`, `--mcp-config
  tester/mcp-playwright.json`, `--json-schema` do tester, `--max-turns config.max_turns_teste`,
  `--output-format stream-json --verbose` com janelas, `json` sem);
  `ambiente_tester(config, papel: "admin"|"permissoes", url_erp, pasta_rodada) -> dict[str, str]`
  (`QA_LOGIN`/`QA_SENHA` do papel — nunca os dois; `QA_BANCO_*` de leitura; `QA_ERP_URL`; `QA_PASTA_RODADA`);
  `testar(config, papel, prompt, pasta_rodada, url_erp, dir_worktree, executar) -> ExecucaoDoTester`.
- `TetoPassos`/timeout → `ExecucaoDoTester` com `falha` e saída parcial se houver; `LimiteUso` propaga.
  Timeout: `config.timeout_teste_s`.

- [ ] **Step 1:** Testes que falham: `ambiente_tester` sem token do Jira/Bitbucket nem senha de escrita;
  admin só com o login do admin; comando sem senha; timeout → `falha`; saída fora do schema → `falha`.
- [ ] **Step 2–4:** FAIL → implementar → `$TESTES tests` PASS.
- [ ] **Step 5:** commit `teste de usuário: execução do planejador e dos testers`.

### Task 5 (B5): Rodada completa no ciclo

**Files:**
- Create: `revisor_ia/teste_usuario.py`
- Modify: `revisor_ia/ciclo.py`, `revisor_ia/banco.py` (tabela `testes_usuario`), `revisor_ia/constantes.py`
  (`Resultado.INFRA`, `ERP_NAO_SUBIU`), `revisor_ia/__main__.py` (executor de janela quando `config.janelas`)
- Test: `tests/test_teste_usuario.py`, `tests/test_ciclo.py`, `tests/test_banco.py`

**Contrato de etapa (pronto desde a refatoração `refactor/etapas-desacopladas`):** a etapa é um chamável
`(rodada: rodada.Rodada) -> rodada.Veredito` (protocolo `rodada.ExecutorDeEtapa`). Ela publica o que achou e grava o
próprio resultado, mas **nunca transiciona**: quem devolve é `decisao.fechar`, uma vez por rodada. Com
`gravado(pendente) -> Veredito | None` (obrigatório), a rodada retomada reaproveita o que a etapa já gravou, e a
desistência na última tentativa decide com esse veredito (`Ciclo._desistir`, chamada por `Ciclo._falha_local`). Isso já vale para a revisão (`etapa_revisao.EtapaRevisao`). A pendência já é por rodada
(tabela `rodadas`). A revisão que reprova já diz "Devolução decidida ao fim da rodada" quando há outra etapa, e
`decisao.fechar` já comenta a decisão.

**Interfaces:**
- Produces: `class EtapaTesteUsuario(config, jira, git, banco, banco_erp, *, erp=erp_no_ar, agentes=agentes_qa,
  executar_agente=..., agora=agora_utc)` com `__call__(rodada) -> Veredito` e `gravado(pendente) -> Veredito | None`;
  a etapa entra no dicionário `{Etapa.TESTE_USUARIO: EtapaTesteUsuario(...)}` de executores que `__main__.py`
  passa ao `Ciclo`; `ciclo.etapas_padrao` passa a incluir
  `Etapa.TESTE_USUARIO` quando `config.teste_usuario` (ponto de troca do classificador da fase 4);
  `Banco.registrar_teste_usuario(chave, data_transicao, resultado, metricas, duracao_ms, achados: int)` e
  `Banco.teste_da_rodada(chave, data_transicao) -> str | None` (o resultado gravado, para `gravado`).
- Veredito: `reprova = relatorio_qa.reprova(testes)`, `completo = resultado_completo(testes)`,
  `resultado` = o que `publicador_teste.publicar_teste_usuario` devolveu (`TESTE_OK`/`TESTE_REPROVADO`/`TESTE_INCOMPLETO`/
  `CREDENCIAL`). A revisão anterior, se houver, vem de `rodada.veredito(Etapa.REVISAO)` e é só contexto para o
  planejador e o relatório.
- Ordem: A5 análise → idempotência → `banco_preparado` → `erp_no_ar` → `conferir_versao` → planejar → admin →
  permissões (pula se admin falhou) → `separar_evidencias(caminhos, pasta=<pasta da rodada>)` →
  relatório/comentário → `publicador_teste.publicar_teste_usuario`.
- Campos do `PreparoBanco` que a Parte A entregou (os nomes mudaram desde a primeira versão deste plano):
  `versao_inicial`, `blocos_rodam`, `devolucao_tentada`, `falha_ao_devolver`, `excluidas_antes`,
  `excluidas_depois`, `achados`. Não existe mais `devolver_no_fim`.
- `Infra` → a etapa levanta `Infra` (nada publicado, nada gravado): conta em `tentativas` por `_falha_local` e a
  rodada fica aberta. `ErpNaoSubiu` → relatório com esse achado bloqueante; o veredito reprova.
- Fim: `<pasta>/tests` → `<dados>/suite/<CHAVE>/`; pasta da rodada → `<dados>/qa/<rodada>/`.
- **Recuperação:** pronta no ciclo. A rodada só fecha com a linha em `rodadas`; `Infra`, crash ou Stop deixam a
  tarefa pendente, e a revisão já gravada é reaproveitada (`EtapaRevisao.gravado`). Falta só o `gravado` do teste.
- Chamar `publicador_teste.publicar_teste_usuario(..., reprova(testes), completo=resultado_completo(testes),
  pasta=<pasta da rodada>, aviso_banco=preparo.falha_ao_devolver)`, `montar_comentario_qa(...,
  aviso_devolucao=decisao.aviso_de_devolucao(config, rodada.decide_agora), preparo_banco=preparo)`, `montar_relatorio(..., saida_revisao=<a da
  rodada ou None>, perguntas=<do plano.md>)`; `evidencias_validas` + `evidencias_publicaveis` antes do relatório.
  `Infra` com `falha_ao_devolver` → posta `comentario_aviso` mesmo assim.
- B4: saída parcial em `TetoPassos` só entra se validar no `schema_tester.json`; senão `saida=None`.
- O teste roda também quando a revisão deu FALHA/TETO (D12): as etapas não dependem uma da outra.
- **Fallback do antigo `GRAVE_ADIADO` (item 2.2 da spec `2026-12-16-correcoes-revisao-teste-usuario.md`): feito
  na refatoração, de forma genérica.** Na última tentativa, `Ciclo._desistir` fecha a rodada com os vereditos já
  gravados: revisão com grave devolve, cita só `type(erro).__name__` e comenta depois de gravar. Não há
  `devolver_sem_teste` nem `MSG_TESTE_NAO_TERMINOU`; o texto é `ciclo.MSG_RODADA_NAO_TERMINOU`. Testes em
  `tests/test_ciclo.py` (`test_teste_que_nunca_termina_*`). O histórico abaixo fica como registro do desenho
  antigo; **não implementar**.
- <details><summary>Desenho antigo do fallback (substituído)</summary>
  - **Problema:** com `GRAVE_ADIADO`, quem devolve a tarefa é `publicar_teste_usuario`. Se a rodada desiste
    antes de chegar lá, ninguém devolve, e a tarefa com achado grave fica parada em teste.
  - **Desistência:** é a última tentativa (`TENTATIVAS_POR_CHAMADO`) que termina em `INFRA` ou em erro
    inesperado. Os dois caminhos passam por `Ciclo._falha_local`:
    - erro inesperado: já passa hoje;
    - `INFRA`: quando `testar_usuario` devolve `Resultado.INFRA`, `processar` chama
      `self._falha_local(pendente, Infra(...))`. Esse é o "conta em `tentativas`" do item anterior.
  - **Não é desistência:**
    - uma tentativa que não é a última: a tarefa fica pendente e a revisão gravada é reaproveitada;
    - `LimiteUso`, `ErroDocker` e `ComentarioPublico`: sobem por `ERROS_GLOBAIS` (`ciclo.py:32`) e nunca chegam
      a `_falha_local`. O mesmo vale para `ErroJira` indisponível (`ciclo.py:118`).
    - crash ou Stop do PyCharm: também não passam por `_falha_local`.
    - Nesses casos não se conta tentativa, de propósito: falha global ou interrupção esperam a próxima rodada,
      e a tarefa continua pendente até uma rodada terminar ou desistir.
  - **Por que `_falha_local` muda também sem grave:** hoje, na última tentativa, ela grava `ERRO_REPETIDO` em
    `revisoes` (`ciclo.py:148`). Com o teste ligado, a revisão (`OK`, `GRAVE_ADIADO`...) já foi gravada antes do
    teste, e `revisoes` tem `UNIQUE (chave, data_transicao)` (`banco.py:37`). O `INSERT` estoura
    `IntegrityError` e derruba o ciclo inteiro. Além disso, pela regra nova de pendência, só uma linha em
    `testes_usuario` tira a tarefa da fila.
  - **Produces:**
    - `Banco.resultado_da_revisao(chave, data_transicao) -> str | None`: o `resultado` da linha em `revisoes`
      do par, ou `None` se não houver.
    - `publicador.MSG_TESTE_NAO_TERMINOU`: "O teste de usuário não terminou ({erro} em {n} tentativas; veja o
      log do serviço). A decisão fica com a revisão de código do comentário anterior."
      - `{erro}` é `type(erro).__name__`, como em `contar_tentativa`, nunca `str(erro)`: o texto do erro pode
        ter host ou usuário;
      - `{n}` é `TENTATIVAS_POR_CHAMADO`.
      - Ao texto se soma uma frase, conforme o resultado da devolução:
        - `DEVOLVIDO`: "A tarefa voltou para Em Desenvolvimento.";
        - `GRAVE_SEM_DEVOLUCAO`: "A devolução está desligada: a tarefa fica onde está.";
        - `DEVOLUCAO_FALHOU`: nada, porque `_devolver_ou_avisar` já postou `MSG_DEVOLUCAO_FALHOU`.
    - `publicador.devolver_sem_teste(jira, config, chave) -> str`: só a devolução, sem comentário.
      - Com `config.devolver` e sem `config.sombra`, devolve
        `_devolver_ou_avisar(jira, Contexto(chave=chave, sombra=config.sombra), Resultado.DEVOLVIDO)`.
      - Senão, devolve `Resultado.GRAVE_SEM_DEVOLUCAO` sem transicionar. Isso só acontece se a config mudou
        entre as tentativas: `GRAVE_ADIADO` só é gravado com a devolução ligada e fora da sombra
        (`publicador.py:416`).
  - **Em `_falha_local`, na última tentativa, com `config.teste_usuario`:**
    1. `anterior = banco.resultado_da_revisao(...)`.
    2. Se `anterior == GRAVE_ADIADO`, `resultado = devolver_sem_teste(...)`. Senão, `resultado = ERRO_REPETIDO`.
    3. Grava `resultado` em `testes_usuario`. Também grava `ERRO_REPETIDO` em `revisoes`, mas só se
       `anterior is None`, quando o erro veio antes de a revisão ser gravada.
    4. Comenta por último: `MSG_TESTE_NAO_TERMINOU` com a frase do resultado quando houve fallback, senão o
       `MSG_ERRO_REPETIDO` de hoje. É um comentário só.
    - **Por que nessa ordem (devolver, gravar, comentar):** se o comentário sair público (`ComentarioPublico`),
      o serviço é bloqueado já com a linha gravada. Ao desbloquear, a tarefa não está mais pendente e não há
      segundo comentário nem segunda devolução.
    - `ComentarioPublico` que vem de `_devolver_ou_avisar` (com `erro.resultado = DEVOLUCAO_FALHOU`): grava
      `erro.resultado` em `testes_usuario` e relança, como `_publicar` faz (`ciclo.py:217-220`).
    - O tratamento de `FalhaComentario` é o mesmo de hoje: loga e segue.
  - Com `config.teste_usuario` desligado, `_falha_local` segue igual a hoje.

  </details>

- [ ] **Step 1:** Testes que falham (fakes): ordem das chamadas; admin falha → permissões não chamado; `Infra` →
  sobe sem relatório e banco devolvido; `teste_usuario=False` → testes de `test_ciclo.py` intactos;
  `LimiteUso` num tester → propaga e banco devolvido; `EtapaTesteUsuario` sozinha numa rodada (sem revisão) publica,
  e o veredito dela decide; `gravado` devolve o veredito do que está em `testes_usuario`.
- [x] **Step 1b (feito na refatoração; não refazer):** os casos abaixo eram do desenho antigo. Os que ainda
  fazem sentido estão em `tests/test_ciclo.py` e `tests/test_decisao.py`.
  - Revisão `GRAVE_ADIADO` e o tester sobe `Infra` em todas as tentativas. Na última:
    - a tarefa é devolvida e há linha `DEVOLVIDO` em `testes_usuario`;
    - sai um comentário só: `MSG_TESTE_NAO_TERMINOU` com "voltou", citando `Infra` e não o texto do erro;
    - a ordem das chamadas no fake é devolver, gravar, comentar;
    - no ciclo seguinte, a tarefa não está pendente.
  - O mesmo caso com `RuntimeError` no lugar de `Infra`: mesmo resultado.
  - O mesmo caso fora da última tentativa: nada é devolvido nem comentado, e a revisão não é refeita.
  - Sombra ou `devolver=false` desde o início: a revisão grava `GRAVE_SEM_DEVOLUCAO`, não há fallback, sai o
    `MSG_ERRO_REPETIDO` e há linha em `testes_usuario`.
  - `GRAVE_ADIADO` gravado e a config muda para sombra antes da última tentativa: sai o comentário com a frase
    de devolução desligada e nada é devolvido.
  - `LimiteUso` ou `ErroDocker` na última tentativa: nada é devolvido e a tarefa continua pendente.
  - A devolução falha (`TransicaoInexistente`): sai `MSG_DEVOLUCAO_FALHOU` e depois `MSG_TESTE_NAO_TERMINOU`
    sem frase extra, e `DEVOLUCAO_FALHOU` fica em `testes_usuario`.
  - O aviso do fallback sai público (`ComentarioPublico`): a linha já está gravada, o serviço é bloqueado e, ao
    desbloquear, nada se repete.
  - Revisão `OK` e o teste desiste na última: sai `MSG_ERRO_REPETIDO`, não há `IntegrityError` e há linha
    `ERRO_REPETIDO` em `testes_usuario`. `revisoes` continua com o `OK`.
  - Erro antes de a revisão ser gravada, na última tentativa: `ERRO_REPETIDO` em `revisoes` e em
    `testes_usuario`, e a tarefa não fica pendente.
  - `resultado_da_revisao`: devolve o `resultado` gravado, ou `None` sem linha.
- [ ] **Step 2–4:** FAIL → implementar → `$TESTES tests` PASS.
- [ ] **Step 5:** commit `teste de usuário: rodada completa ligada ao ciclo`.

### Task 6 (B6): Pronto para o botão Executar

**Files:**
- Create: `scripts/preparar-maquina.ps1` (confere Docker Desktop, Node 18, `claude`, Git; `npm ci` e
  `npx playwright install chromium` em `tester/`; `docker build` das imagens `revisor-ia-agente:fase1` e
  `revisor-ia-erp-qa:fase1`; cria os volumes `revisor-maven`/`revisor-node`; nunca pede nem grava credencial)
- Create: `revisor_ia/garantir.py` — `garantir_ambiente(executar=subprocess.run) -> list[str]` (o que falta:
  imagem, `claude`, `node_modules` do tester); `main()` loga e para com `CODIGO_CONFIGURACAO_INVALIDA` se faltar
- Modify: `README.md` (seção "Rodar pelo PyCharm": 1 `preparar-maquina.ps1`, 2 preencher `revisor.env`,
  3 Executar), `revisor.env.exemplo` (`REVISOR_JANELAS=true`, `REVISOR_PORTA_ERP_QA=8090`)
- Test: `tests/test_garantir.py`, `tests/test_artefatos.py`

- [ ] **Step 1:** Testes que falham: imagem ausente aparece na lista; tudo presente → lista vazia; script não
  contém `SENHA=`/`TOKEN=` com valor.
- [ ] **Step 2–4:** FAIL → implementar → `$TESTES tests` PASS.
- [ ] **Step 5:** commit `teste de usuário: preparo da máquina e checagem ao iniciar`.
- [ ] **Step 6 (Cauã, quando quiser):** `scripts/preparar-maquina.ps1`, `revisor.env` com `REVISOR_SOMBRA=true`,
  `REVISOR_DEVOLVER=false`, `REVISOR_TESTE_USUARIO=true`, `REVISOR_JANELAS=true`,
  `REVISOR_SO_CHAVES=<uma tarefa>`; Executar no PyCharm.
