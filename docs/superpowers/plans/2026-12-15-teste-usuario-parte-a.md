# Teste de usuário — Parte A (orquestrador) — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Preparar o orquestrador do `revisor-ia` para o teste de usuário: devolução adiada, configuração nova,
anexo binário no Jira, versão do banco .137 (D15/D20), análise das migrações da branch e o fechamento
(relatório + decisão de devolver). Tudo testável com fakes, **sem** a máquina de teste pronta.

**Architecture:** Módulos novos e pequenos no pacote `revisor_ia`, no padrão do repo (funções puras + objetos
injetáveis, fakes em `tests/conftest.py`). A Parte B (containers, agentes, ligação no ciclo) consome as
interfaces daqui.

**Tech Stack:** Python 3.12, pytest, jsonschema, PyMySQL (nova dependência), API REST do Jira.

**Spec:** `C:\workspace\erp\doc-individual\QA-AGENTE\DESIGN.md` + `DECISOES.md` (mesma pasta). Leia os dois.
Esses dois ficam fora deste repo (público), na máquina do Cauã; o resumo está em `docs/teste-usuario/README.md`.

**Status (16/12): concluída.** Tasks 1–8 implementadas e revisadas (cada uma + revisão final da branch inteira),
commits `3639e07..1b2cdce` na `feature/teste-usuario`, 513 testes passando, `ruff` limpo. As caixas `- [ ]`
abaixo ficaram como estavam no plano; o que mudou em relação a ele está em `docs/teste-usuario/README.md`.

## Global Constraints

- **Nada roda de verdade nesta fase** (pedido do Cauã, 15/12): só testes unitários com fakes. Sem Jira, sem
  .137, sem subir ERP, sem `docker compose up`. O projeto fica pronto para o Cauã executar pelo PyCharm.

- Branch: `feature/teste-usuario` (já criada, sem upstream). **Nunca** commitar na `main`.
- Commits: mensagem curta em português no estilo do repo; **sem `Co-Authored-By` nem qualquer rodapé de
  atribuição**. `git add` pelo nome do arquivo, nunca `-A`/`.`.
- Testes rodam em Docker (não há Python na máquina). Comando, chamado de `$TESTES <alvo>` abaixo:
  `MSYS_NO_PATHCONV=1 docker run --rm -v "C:/workspace/revisor-ia:/app" -w /app python:3.12 sh -c "pip install -q --root-user-action=ignore -r requirements-dev.txt && python -m pytest -q -p no:cacheprovider <alvo>"`
- Fim de cada task: `$TESTES tests` inteiro verde e `ruff check .` (mesma linha de docker, trocando o pytest).
- Ausente ou inválido = mais seguro: `REVISOR_TESTE_USUARIO` só liga com `true`.
- Nenhuma senha em log, comentário ou anexo; tudo que vai ao Jira passa por `credencial_vazada`.
- Banco .137: a única escrita é `DELETE` em `CF_VERSAO_ERP` (colunas `ID_VERSAO_ERP` bigint, `VERSAO` varchar,
  `DATA_ATUALIZACAO` datetime). Nunca `INSERT`/`UPDATE` de versão. Nunca DDL.
- No MySQL, `DELETE … WHERE ID > (SELECT … FROM a mesma tabela)` falha: buscar o id primeiro, apagar depois.

## Review Focus

1. Falha ao **excluir as versões no fim** (D20, banco caiu no meio) → o .137 fica na versão da branch e quebra o
   ERP da sprint de todos: tem de virar aviso no Jira com a versão e o comando, nunca silêncio. (Task A6)
2. Caminho de evidência vindo do agente fora da pasta da rodada (`../`, absoluto) → nunca anexar. (Task A7)
3. Senha de teste com menos de 8 caracteres escapa do `credencial_vazada` (`TAMANHO_MINIMO_CREDENCIAL = 8`) →
   senhas de teste entram sempre, sem o mínimo. (Task A2)
4. Mais de uma linha `CF_VERSAO_ERP` com a versão da master → usar a de **maior** id. (Task A4)
5. Anexo grande demais (vídeo) → pular, listar no relatório, não derrubar a publicação. (Task A3)

---

### Task 1 (A1): Devolução adiada (D13)

**Files:**
- Modify: `revisor_ia/publicador.py` (`publicar_revisao`, `montar_comentario`)
- Modify: `revisor_ia/constantes.py` (`Resultado`)
- Test: `tests/test_publicador.py`

**Interfaces:**
- Produces: `publicar_revisao(jira, config, ctx, saida, adiar_devolucao: bool = False) -> str`;
  `Resultado.GRAVE_ADIADO`.

- [ ] **Step 1: Testes que falham**

```python
def test_com_grave_e_adiar_nao_transiciona_e_avisa():
    jira = FakeJira()
    r = publicar_revisao(jira, config_teste(), Contexto("PROJ-1", sombra=False),
                         saida([achado(gravidade="grave")]), adiar_devolucao=True)
    assert r == Resultado.GRAVE_ADIADO
    assert jira.transicionados == []
    assert "Devolução decidida após o teste de usuário." in textos_dos_comentarios(jira)[-1]

def test_sem_grave_e_adiar_continua_ok():
    r = publicar_revisao(FakeJira(), config_teste(), Contexto("PROJ-1", sombra=False), saida(),
                         adiar_devolucao=True)
    assert r == Resultado.OK
```

- [ ] **Step 2:** `$TESTES tests/test_publicador.py` → FAIL (parâmetro inexistente).
- [ ] **Step 3:** Implementar: com `adiar_devolucao`, não chama `devolver`; `montar_comentario` troca a frase de
  devolução pela cópia exata `Devolução decidida após o teste de usuário.`; `GRAVE_ADIADO` entra em
  `RESULTADOS_BASE` de `banco.py` (é revisão completa, serve de base para a incremental).
- [ ] **Step 4:** `$TESTES tests` → PASS.
- [ ] **Step 5:** `git add revisor_ia/publicador.py revisor_ia/constantes.py revisor_ia/banco.py tests/test_publicador.py` e commit `teste de usuário: revisão pode adiar a devolução`.

### Task 2 (A2): Configuração nova (DESIGN §10)

**Files:**
- Modify: `revisor_ia/config.py`, `revisor.env.exemplo`, `revisor_ia/publicador.py` (`credencial_vazada`)
- Test: `tests/test_config.py`, `tests/test_artefatos.py`, `tests/test_publicador.py`

**Interfaces:**
- Produces, em `Configuracao`: `teste_usuario: bool`, `banco_host: str`, `banco_porta: int` (padrão 3306),
  `banco_schema: str`, `banco_usuario: str`, `banco_senha: str`, `banco_leitura_usuario: str`,
  `banco_leitura_senha: str`, `qa_admin_login: str`, `qa_admin_senha: str`, `qa_persona_login: str`,
  `qa_persona_senha: str`, `maven_settings: str`, `timeout_teste_s: int` (padrão 3600),
  `max_turns_teste: int` (padrão 200). Todos com padrão, para `CONFIG_PADRAO` do conftest seguir valendo.
- Produces: `Configuracao.exigir_credenciais_teste() -> None` (levanta `ConfiguracaoInvalida` listando as que
  faltam); `Configuracao.credenciais_teste() -> dict[str, str]` (senhas do banco e das contas de teste).
- Variáveis: `REVISOR_TESTE_USUARIO`, `REVISOR_BANCO_HOST`, `REVISOR_BANCO_PORTA`, `REVISOR_BANCO_SCHEMA`,
  `REVISOR_BANCO_USUARIO`, `REVISOR_BANCO_SENHA`, `REVISOR_BANCO_LEITURA_USUARIO`,
  `REVISOR_BANCO_LEITURA_SENHA`, `REVISOR_QA_ADMIN_LOGIN`, `REVISOR_QA_ADMIN_SENHA`,
  `REVISOR_QA_PERSONA_LOGIN`, `REVISOR_QA_PERSONA_SENHA`, `REVISOR_MAVEN_SETTINGS`, `REVISOR_TIMEOUT_TESTE_S`,
  `REVISOR_MAX_TURNS_TESTE`.

- [ ] **Step 1: Testes que falham**
  - `test_teste_usuario_so_liga_com_true`: `"TRUE"`→True, `"sim"`/ausente→False.
  - `test_exigir_credenciais_teste_lista_as_que_faltam`: sem `REVISOR_QA_PERSONA_SENHA` e sem
    `REVISOR_BANCO_SENHA` → mensagem contém os dois nomes.
  - `test_main_com_teste_ligado_exige_credenciais_teste` (em `test_main.py`): `main()` devolve
    `CODIGO_CONFIGURACAO_INVALIDA`.
  - `test_senha_de_teste_curta_e_detectada`: `credencial_vazada({"resumo": "senha abc12"}, {}, {"persona": "abc12"})
    == "persona"`.
  - `test_artefatos`: o exemplo traz todas as variáveis novas; as `*_SENHA` vazias; `REVISOR_TESTE_USUARIO=false`.
- [ ] **Step 2:** `$TESTES tests/test_config.py tests/test_publicador.py tests/test_artefatos.py tests/test_main.py` → FAIL.
- [ ] **Step 3:** Implementar. `credencial_vazada(saida, credenciais, exatas: dict[str, str] | None = None)`:
  as de `exatas` são checadas sem o `TAMANHO_MINIMO_CREDENCIAL` (vazias continuam ignoradas). `__main__.main`
  chama `exigir_credenciais_teste()` quando `ativo and teste_usuario`.
- [ ] **Step 4:** `$TESTES tests` → PASS.
- [ ] **Step 5:** add dos 7 arquivos pelo nome; commit `teste de usuário: configuração e senhas de teste no filtro de vazamento`.

### Task 3 (A3): Anexo binário no Jira

**Files:**
- Modify: `revisor_ia/jira.py` (`ClienteJira.anexar`), `revisor_ia/publicador.py`, `tests/conftest.py` (`FakeJira`)
- Test: `tests/test_jira.py`, `tests/test_publicador.py`

**Interfaces:**
- Produces: `ClienteJira.anexar_arquivo(chave: str, nome: str, dados: bytes, tipo: str) -> list[dict]`
  (`anexar` passa a chamar esta com `text/markdown; charset=utf-8`).
- Produces: `publicador.anexar_evidencias(jira, chave: str, caminhos: list[Path]) -> list[str]` — devolve os
  nomes **não** anexados (tamanho ou tipo). `LIMITE_ANEXO_BYTES = 20_000_000`.
  Tipos: `.png`→`image/png`, `.jpg`→`image/jpeg`, `.webm`→`video/webm`, `.zip`→`application/zip`,
  `.md`→`text/markdown; charset=utf-8`; outro sufixo → não anexa.

- [ ] **Step 1: Testes que falham**
  - `test_anexar_arquivo_monta_multipart_com_o_tipo`: corpo enviado contém `Content-Type: image/png` e os bytes.
  - `test_evidencia_grande_nao_anexa_e_volta_na_lista`: arquivo de 20_000_001 bytes (`tmp_path`) →
    `["video.webm"]`, `FakeJira.anexos` vazio.
  - `test_sufixo_desconhecido_nao_anexa`: `.exe` → volta na lista.
- [ ] **Step 2:** `$TESTES tests/test_jira.py tests/test_publicador.py` → FAIL.
- [ ] **Step 3:** Implementar; `FakeJira.anexar_arquivo` grava `(chave, nome, tipo, len(dados))` em `anexos`.
- [ ] **Step 4:** `$TESTES tests` → PASS.
- [ ] **Step 5:** commit `teste de usuário: anexo de print e vídeo no Jira`.

### Task 4 (A4): Versões do banco do ERP (.137)

**Files:**
- Create: `revisor_ia/banco_erp.py`
- Modify: `requirements.txt` (`pymysql>=1.1,<2`)
- Test: `tests/test_banco_erp.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) LinhaVersao(id: int, versao: str, data: str)`;
  `class SemLinhaDaMaster(Exception)`;
  `class BancoErp(conectar: Callable[[], Any], marcador: str = "%s")` com
  `versao_atual() -> str` (VERSAO da linha de maior `ID_VERSAO_ERP`),
  `linhas_acima_de(versao: str) -> list[LinhaVersao]` (acima da **maior** linha com essa versão; levanta
  `SemLinhaDaMaster` se não houver) e
  `excluir_acima_de(versao: str) -> list[LinhaVersao]` (numa transação: acha o id, lista, `DELETE … WHERE
  ID_VERSAO_ERP > %s`, commit; rollback em erro; devolve as excluídas).
- Produces: `conectar_pymysql(config, leitura: bool = False) -> Callable[[], Any]` — TLS obrigatório sem
  verificar certificado (o mesmo que `sslMode=REQUIRED` do JDBC; conferir a opção certa do PyMySQL no Context7),
  `autocommit=False`.

- [ ] **Step 1: Testes que falham** (sqlite3 em memória, `marcador="?"`, tabela `CF_VERSAO_ERP` com os 3 campos)
  - linhas 10=`206.1`, 11=`206.2`, 12=`207.0` → `excluir_acima_de("206.1")` devolve ids `[11, 12]` e
    `versao_atual() == "206.1"`.
  - linhas 5=`206.1`, 9=`206.1`, 10=`207.0` → apaga só o 10 (usa o id 9).
  - sem linha `206.1` → `SemLinhaDaMaster`, nada apagado.
  - conexão cujo `DELETE` levanta erro → rollback, linhas intactas, erro propagado.
- [ ] **Step 2:** `$TESTES tests/test_banco_erp.py` → FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** `$TESTES tests` → PASS.
- [ ] **Step 5:** commit `teste de usuário: leitura e exclusão de versões do banco do ERP`.

### Task 5 (A5): Migrações da branch (D15, passos 1–3)

**Files:**
- Create: `revisor_ia/migracao.py`, `revisor_ia/schema_migracao.json`
- Test: `tests/test_migracao.py`

**Interfaces:**
- Consumes: `preparador.Git.__call__(*args) -> str`; `revisor.executar_agente(config, prompt, nome,
  schema_compacto, validador, executar)`; `revisor.carregar_schema(nome)`.
- Produces: `ARQUIVO_ATUALIZAR_ERP = "src/main/java/br/com/controlese/util/AtualizarErp.java"`;
  `versoes(texto: str) -> list[str]` (todas as de `atualizarVersao("X.Y")`, ordenadas por `(int, int)`);
  `proxima(versao: str) -> str` (`"206.1"→"206.2"`, `"206.9"→"207.0"`);
  `@dataclass AnaliseMigracao(versao_master: str, novas: list[str], problema: str | None, diff: str)`;
  `analisar(git, head: str) -> AnaliseMigracao` (master = `git("show", f"origin/master:{ARQ}")`, branch =
  `git("show", f"{head}:{ARQ}")`, `novas` = versões da branch fora da master, `diff` =
  `git("diff", f"origin/master...{head}", "--", ARQ)`);
  `verificar_idempotencia(config, diff: str, nome: str, executar=executar_docker) -> tuple[dict, Metricas]`
  com schema `{idempotente: bool, mysql_e_oracle: bool, motivos: [{versao: str, motivo: str}]}`.
- `problema` (texto em português, vira achado): `novas` não começa em `proxima(versao_master)`; buracos na
  sequência; `equals("<versao_master>")` ausente na branch.

- [ ] **Step 1: Testes que falham** (textos de `AtualizarErp` mínimos como fixture)
  - `proxima("206.9") == "207.0"`; `versoes` ordena `206.10` depois de `206.9`.
  - master até `206.1`, branch com `206.2`, `206.3` → `novas == ["206.2", "206.3"]`, `problema is None`.
  - branch com `206.3` sem `206.2` → `problema` cita `206.2`.
  - branch sem bloco novo → `novas == []`, `problema is None`.
  - `verificar_idempotencia` com `executar` falso que devolve um JSON válido → dict igual; o prompt enviado
    contém o diff e a frase `Responda só pelo schema`.
- [ ] **Step 2:** `$TESTES tests/test_migracao.py` → FAIL.
- [ ] **Step 3:** Implementar. Prompt do agente: o diff como DADOS, a regra (DDL dentro de `existeTabela`/
  `existeColunaTabela`/`verificaSeExisteIndice`; variante MySQL **e** Oracle).
- [ ] **Step 4:** `$TESTES tests` → PASS.
- [ ] **Step 5:** commit `teste de usuário: análise dos blocos novos do AtualizarErp`.

### Task 6 (A6): Preparar e devolver o banco (D15 passos 4–6, D20)

**Files:**
- Create: `revisor_ia/preparar_banco.py`
- Test: `tests/test_preparar_banco.py`

**Interfaces:**
- Consumes: A4 (`BancoErp`, `LinhaVersao`, `SemLinhaDaMaster`), A5 (`AnaliseMigracao`).
- Produces: `@dataclass PreparoBanco(analise: AnaliseMigracao, resetou: bool, excluidas_antes: list[LinhaVersao],
  excluidas_depois: list[LinhaVersao], achados: list[str], falha_ao_devolver: str | None)`;
  `@contextmanager banco_preparado(analise, banco: BancoErp, idempotencia: dict | None) -> Iterator[PreparoBanco]`;
  `conferir_versao(preparo, banco) -> str | None` (achado se `versao_atual()` ≠ última de `novas`).
- Regras: sem `novas` → não toca. `problema` ou `idempotencia` com `idempotente`/`mysql_e_oracle` falso →
  não reseta, motivo em `achados`. `SemLinhaDaMaster` → não reseta, achado. Reset feito → no `finally`
  `excluir_acima_de(versao_master)` → `excluidas_depois`; se isso levantar, `falha_ao_devolver` =
  `MSG_BANCO_NAO_DEVOLVIDO` com a versão da master e a versão atual, e **não** propaga.

- [ ] **Step 1: Testes que falham** (`BancoErp` falso em memória)
  - reset: `excluidas_antes` preenchida antes do `yield`, `excluidas_depois` preenchida depois.
  - exceção dentro do `with` → ainda exclui no fim e a exceção propaga.
  - `excluir_acima_de` falha no fim → `falha_ao_devolver` contém `"206.1"`; sem exceção.
  - idempotência falsa → `resetou is False`, nada excluído, achado com o motivo.
  - `conferir_versao` com banco em `206.2` e `novas == ["206.2", "206.3"]` → achado citando `206.3`.
- [ ] **Step 2:** `$TESTES tests/test_preparar_banco.py` → FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** `$TESTES tests` → PASS.
- [ ] **Step 5:** commit `teste de usuário: preparar e devolver a versão do banco do ERP`.

### Task 7 (A7): Fechamento — relatório, comentário e devolução (DESIGN §8–9)

**Files:**
- Create: `revisor_ia/schema_tester.json`, `revisor_ia/relatorio_qa.py`
- Modify: `revisor_ia/publicador.py` (`publicar_teste_usuario`)
- Test: `tests/test_relatorio_qa.py`, `tests/test_publicador.py`

**Interfaces:**
- Produces `schema_tester.json` (saída JSON de cada tester; o `.md` é para humanos e para o próximo agente):
  `{incompleto: bool, resumo: {passaram: int, falharam: int, bloqueados: int},
    casos: [{id: str, status: "passou"|"falhou"|"bloqueado"|"divergencia", obtido: str, evidencias: [str]}],
    achados: [{caso: str, gravidade: "bloqueante"|"alta"|"media"|"baixa", titulo: str, cenario: str,
               esperado: str, obtido: str, arquivo: str, linha: int, evidencias: [str]}],
    dados_nao_limpos: [str]}` — `additionalProperties: false`.
- Produces: `@dataclass ResultadoTeste(papel: str, saida: dict | None, falha: str | None, metricas: Metricas)`;
  `deve_devolver(saida_revisao: dict | None, testes: list[ResultadoTeste]) -> bool` (≥1 grave na revisão ou ≥1
  achado `bloqueante`/`alta`);
  `evidencias_validas(testes, pasta: Path) -> list[Path]` (só de achados e casos `falhou`; só arquivos que
  existem **dentro** de `pasta` depois de `resolve()`);
  `montar_relatorio(chave, preparo_banco, saida_revisao, testes, nao_anexados: list[str]) -> str` (Markdown,
  achados ordenados bloqueante→baixa, passou só como contagem);
  `montar_comentario_qa(chave, sombra, testes, devolve: bool) -> dict` (ADF: veredito, contagem por gravidade,
  até 5 achados, "detalhes no anexo").
- Produces: `publicar_teste_usuario(jira, config, ctx, relatorio: str, comentario: dict, evidencias: list[Path],
  devolve: bool) -> str` — vazamento (credenciais + `credenciais_teste()` como exatas) → só aviso,
  `Resultado.CREDENCIAL`; senão anexa `relatorio-qa-<CHAVE>.md` + evidências, comenta, devolve se `devolve`,
  `config.devolver` e fora da sombra. Novos: `Resultado.TESTE_OK`, `TESTE_DEVOLVIDO`, `TESTE_SEM_DEVOLUCAO`.

- [ ] **Step 1: Testes que falham**
  - `deve_devolver`: só `media` → False; um `alta` → True; grave na revisão e testers OK → True.
  - `evidencias_validas`: `["../fora.png", "/etc/passwd", "ok.png"]` → só `ok.png`; caso `passou` → nenhum.
  - `montar_relatorio`: `bloqueante` aparece antes de `baixa`; `falha_ao_devolver` do banco aparece no topo.
  - `publicar_teste_usuario` com a senha da persona no relatório → `Resultado.CREDENCIAL`, `anexos == []`.
  - sombra com `devolve=True` → não transiciona.
- [ ] **Step 2:** `$TESTES tests/test_relatorio_qa.py tests/test_publicador.py` → FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** `$TESTES tests` → PASS.
- [ ] **Step 5:** commit `teste de usuário: relatório final e decisão de devolver`.

### Task 8 (A8): Rodar pelo PyCharm, direto no host (D21)

O Cauã executa o projeto pelo PyCharm (botão Executar) numa máquina Windows dedicada, sem o `docker compose`
para o orquestrador. O modo container atual tem de continuar funcionando igual (sem `REVISOR_DIR_BASE`).

**Files:**
- Modify: `revisor_ia/config.py` (constantes de caminho → `locais()`), `revisor_ia/ciclo.py` (`trava`, padrões do
  `Ciclo`), `revisor_ia/__main__.py`, `revisor_ia/calibrar.py`, `revisor_ia/revisor.py` (`comando_docker`)
- Create: `.run/revisor-ia.run.xml` (configuração de execução do PyCharm, versionada)
- Modify: `revisor.env.exemplo`, `README.md` (seção curta "Rodar pelo PyCharm")
- Test: `tests/test_config.py`, `tests/test_ciclo.py`, `tests/test_main.py`, `tests/test_revisor.py`, `tests/test_artefatos.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) Locais(dir_clone: str, dir_trabalho: str, dir_worktree: str, dir_dados: str,
  arquivo_banco: str, arquivo_trava: str, arquivo_bloqueio: str, dir_calibragem: str, origem_trabalho: str)`;
  `locais(ambiente=None) -> Locais`. Sem `REVISOR_DIR_BASE`: exatamente os valores de hoje (`/repo`,
  `/trabalho/wt`, `/dados/...`, `origem_trabalho="revisor-trabalho"`). Com `REVISOR_DIR_BASE=<b>`:
  `<b>/repo`, `<b>/trabalho`, `<b>/trabalho/wt`, `<b>/dados`, `<b>/dados/revisor.sqlite`, `<b>/dados/revisor.lock`,
  `<b>/dados/BLOQUEADO`, `<b>/dados/calibragem`, `origem_trabalho=<b>/trabalho` (caminho do host para o
  `docker run -v`). Caminhos com `os.path.join`; as pastas são criadas no `main()`.
- Produces: `carregar_arquivo_env(caminho: str) -> dict[str, str]` (linhas `NOME=valor`, ignora vazias e `#`, sem
  aspas) e `aplicar_arquivo_env(ambiente: MutableMapping, caminho: str | None) -> None` (o que já está no ambiente
  vence). Arquivo: `REVISOR_ENV_ARQUIVO`, senão `revisor.env` na pasta atual se existir. `main()` aplica antes do
  `carregar()`.
- `trava(caminho)` multiplataforma: `fcntl.flock` no Linux, `msvcrt.locking` no Windows (import condicional; o
  módulo não pode quebrar no import em nenhum dos dois).
- `comando_docker` monta `-v <locais().origem_trabalho>:/trabalho:ro` (no Windows, caminho do host).
- `.run/revisor-ia.run.xml`: Python, módulo `revisor_ia`, pasta de trabalho `$PROJECT_DIR$`, variável
  `REVISOR_ENV_ARQUIVO=$PROJECT_DIR$/revisor.env`, `PYTHONUNBUFFERED=1`. Nenhum valor de credencial.
- `revisor.env.exemplo` ganha `REVISOR_DIR_BASE=` (vazio = modo container) com um comentário de uma linha.

- [ ] **Step 1: Testes que falham**
  - `test_locais_sem_base_mantem_os_caminhos_do_container`: `locais({})` == valores de hoje.
  - `test_locais_com_base`: `locais({"REVISOR_DIR_BASE": "/b"}).arquivo_banco == os.path.join("/b", "dados", "revisor.sqlite")`
    e `.origem_trabalho == os.path.join("/b", "trabalho")`.
  - `test_arquivo_env_nao_sobrescreve_o_ambiente`: arquivo com `A=1` e `B=2`, ambiente com `A=9` → `A=9`, `B=2`.
  - `test_arquivo_env_ignora_comentario_e_linha_vazia`.
  - `test_comando_docker_usa_a_origem_do_trabalho`: com base `/b`, o comando contém `/b/trabalho:/trabalho:ro`
    (via `os.path.join`).
  - `test_trava_segunda_vez_nao_obtem` (já existe ou criar: duas travas no mesmo arquivo → a segunda `False`).
  - `test_run_config_do_pycharm_nao_tem_credencial`: o XML não contém `TOKEN`, `SENHA` nem `PASS` com valor.
- [ ] **Step 2:** `$TESTES tests` → FAIL nos novos.
- [ ] **Step 3:** Implementar. Trocar os usos de `DIR_CLONE`, `DIR_WORKTREE`, `ARQUIVO_*`, `DIR_CALIBRAGEM`,
  `VOLUME_TRABALHO` por `locais()` (padrões de argumento viram `None` → `locais()` na hora da chamada).
- [ ] **Step 4:** `$TESTES tests` → PASS; `ruff check .` limpo.
- [ ] **Step 5:** commit `rodar pelo PyCharm direto na máquina, sem compose`.
