# Teste de usuário B5: a etapa no ciclo (publicação, gravação, marcador e arquivo) — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Com `REVISOR_TESTE_USUARIO=true`, toda rodada roda a revisão e depois o teste de usuário. O teste publica
no chamado, grava o resultado em `testes_usuario`, arquiva a pasta e devolve um `Veredito` para `decisao.fechar`.
Um Stop ou crash no meio do teste não deixa o banco de dev com as migrações da branch.

**Architecture:**

- `etapa_teste_usuario.py` (novo): `EtapaTesteUsuario(bancada, publicacao)` roda `Bancada.testar`. A
  `PublicacaoDoTeste(config, destino)` publica e grava, e `arquivar` move a pasta.
- `devolucao_pendente.py` (novo): o marcador "reset pendente". `banco_preparado` anota no SQLite, logo depois do
  reset, para onde o banco volta, e apaga a anotação depois de devolvê-lo. Se o processo morre, o ciclo seguinte faz
  a devolução com as mesmas regras.
- Muda pouco em `banco.py`, `modelos.py`, `preparar_banco.py`, `bancada.py`, `log_do_erp.py`,
  `publicador_teste.py`, `ciclo.py` e `__main__.py`.

**Tech Stack:** Python 3.12 (biblioteca padrão: `sqlite3`, `shutil`), pytest. Nenhuma dependência nova.

**Spec:** `docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md`:

- seção 3: `etapa_teste_usuario.py`, `PublicacaoDoTeste`, `banco.py` e `__main__.py`;
- seção 4: passos 2, 6, 7 e 8, e o veredito;
- seção 5: `Infra`, `LimiteUso`/`ErroDocker`, Stop ou crash;
- seção 6, risco aceito 3 (o `settings.xml` nos alvos da publicação).

---

## Antes de começar

- Branch: `feature/teste-usuario-b5`, a partir de `main` (`9d3ec40` ou depois):

```bash
git switch -c feature/teste-usuario-b5 main
```

- Leia `CLAUDE.md`, `revisor_ia/CLAUDE.md`, `tests/CLAUDE.md` e `docs/teste-usuario/README.md`. Valem TDD e object
  calisthenics:
  - um nível de indentação por função;
  - sem `else`;
  - função com até 15 linhas e classe com até 50;
  - no máximo 2 variáveis de instância por classe com comportamento. Os registros `dataclass(frozen=True)` sem
    comportamento, como `Destino` e `Recursos`, estão fora dessa regra.
- Comandos de checagem, rodados do diretório do repo:

```bash
.venv/bin/ruff check revisor_ia tests
.venv/bin/mypy
.venv/bin/python -m pytest -q
```

- O `ruff` e o `mypy` acusam erros antigos em outros arquivos. Os arquivos deste plano precisam ficar sem erro; os
  outros não se corrigem aqui.
- Nenhum teste chama Docker, Claude, MySQL, Jira ou o ERP de verdade:
  - o Jira é o `FakeJira`;
  - o banco do ERP é o `_BancoFalso` de `tests/test_preparar_banco.py`;
  - o SQLite é `Banco(":memory:")`, ou um arquivo em `tmp_path` quando o teste reabre o banco;
  - a bancada é a `BancadaFalsa` (nova, Task 8), que devolve um `TesteDaRodada` pronto ou levanta um erro.

## Decisões deste plano (diferenças em relação à spec, corrigidas nela na Task 12)

1. **O marcador é anotado dentro de `banco_preparado`, não "em volta de `bancada.testar`".** A spec (§4, passo 2)
   o grava antes do reset. Mas a devolução depois de um crash precisa de três dados: a versão da master, as
   versões da branch e a versão em que o banco estava. Esses dados só existem depois de `migracao.analisar` e do
   reset, dentro de `testar`. Um marcador sem eles não deixa devolver com segurança: sem as versões da branch,
   seria preciso apagar às cegas, e isso pode levar a linha de outra branch. Por isso `banco_preparado` recebe uma
   `Pendencia`:
   - `anotar(preparo)` roda antes do `yield`, dentro do `try`;
   - `esquecer()` roda depois de `_devolver`, no `finally`.

   Se `_devolver` for interrompido (Ctrl-C ou Stop), `esquecer` não roda, e a anotação fica.
2. **A recuperação roda no começo de todo ciclo, sob a trava, e não só "antes do primeiro ciclo".** Sem anotação,
   custa um `SELECT` no SQLite. Com ela, faz a mesma devolução de `preparar_banco._devolver`. Assim não há um
   caminho especial para a partida: o crash pode acontecer em qualquer ciclo. Se a devolução falhar, a anotação
   fica para o ciclo seguinte e o log diz o que corrigir.
3. **O veredito vem do resultado publicado, como na revisão.** A spec diz `reprova = execucoes.reprova()`. Com
   `CREDENCIAL`, isso devolveria o chamado sem comentário que explique o motivo, porque a publicação foi
   descartada. Aqui vale `reprova = resultado == TESTE_REPROVADO` e
   `completo = resultado in (TESTE_OK, TESTE_REPROVADO)`. Fora do caso `CREDENCIAL`, as duas regras dão o mesmo
   resultado. Com essa regra, `gravado` só precisa do resultado gravado.
4. **`log_do_erp.credenciais_do_teste(config)` é a fonte única da conferência do teste.** Ela junta as credenciais
   do serviço e o usuário e a senha de cada `<server>` do `settings.xml` (risco aceito 3). Se o `settings.xml` não
   se confere pelo texto, ela devolve `None`. É usada por `log_publicavel` e por `publicar_teste_usuario`. Com
   `None`, `publicar_teste_usuario` só comenta um aviso e devolve `CREDENCIAL`. Nos testes, `CONFIG_PADRAO` passa a
   apontar para `tests/settings-maven-teste.xml`.
5. **O aviso de banco não devolvido sai também com `Infra`.** A spec (§5) pede isso. A etapa comenta o aviso e
   levanta a `Infra` de novo, sem gravar.

---

## Mapa dos arquivos

| Arquivo | O que muda |
|---|---|
| `tests/settings-maven-teste.xml` (novo) | `settings.xml` falso com `maven-segredo-1` |
| `tests/conftest.py` | `CONFIG_PADRAO.maven_settings` aponta para o arquivo acima |
| `revisor_ia/log_do_erp.py` | `credenciais_do_teste(config)` |
| `revisor_ia/publicador_teste.py` | confere também o `settings.xml`; sem ele, não publica |
| `revisor_ia/modelos.py` | `RegistroTeste` e `DevolucaoPendente` |
| `revisor_ia/banco.py` | tabelas `testes_usuario` e `devolucoes_pendentes` e os métodos delas |
| `revisor_ia/preparar_banco.py` | `Pendencia`, `SEM_PENDENCIA`, `PreparoBanco.devolucao`, `devolver_anotada` |
| `revisor_ia/devolucao_pendente.py` (novo) | `PendenciaDaRodada`, `devolver_pendentes`, `devolucao_do_ciclo` |
| `revisor_ia/bancada.py` | `Recursos.pendencia`; `recursos_padrao(config, git, banco)` |
| `revisor_ia/etapa_teste_usuario.py` (novo) | `veredito_do_teste`, `Destino`, `PublicacaoDoTeste`, `arquivar`, `EtapaTesteUsuario`, `montar_etapa` |
| `revisor_ia/ciclo.py` | `etapas_padrao` inclui `TESTE_USUARIO` com o teste ligado |
| `revisor_ia/__main__.py` | monta a etapa e roda `devolucao_do_ciclo` a cada ciclo |
| docs | spec, `docs/teste-usuario/README.md`, `revisor_ia/CLAUDE.md`, `tests/CLAUDE.md` |

---

### Task 1: `credenciais_do_teste` junta o `settings.xml` às credenciais do serviço

**Files:**
- Create: `tests/settings-maven-teste.xml`
- Modify: `tests/conftest.py:1-11`
- Modify: `revisor_ia/log_do_erp.py:52-61`
- Test: `tests/test_log_do_erp.py`

- [ ] **Step 1: Crie o `settings.xml` dos testes**

`tests/settings-maven-teste.xml`:

```xml
<?xml version="1.0"?>
<settings xmlns="http://maven.apache.org/SETTINGS/1.0.0">
  <servers>
    <server><id>artifactory</id><username>leitor-maven</username><password>maven-segredo-1</password></server>
  </servers>
</settings>
```

- [ ] **Step 2: Aponte `CONFIG_PADRAO` para ele**

Em `tests/conftest.py`, troque o começo do arquivo até o fim de `CONFIG_PADRAO` por:

```python
import contextlib
from dataclasses import replace
from pathlib import Path

from revisor_ia.config import Configuracao

SETTINGS_MAVEN_TESTE = str(Path(__file__).parent / "settings-maven-teste.xml")
CONFIG_PADRAO = Configuracao(
    ativo=True, devolver=True, sombra=False,
    oauth_claude="oauth-segredo-123", jira_url="https://jira.teste", jira_email="servico@teste",
    jira_token="jira-segredo-456", bitbucket_token="bb-segredo-789", repo_url="https://bitbucket.teste/app.git",
    modelo="claude-opus-5-5", effort="high", max_turns=40, projeto="PROJ", maven_settings=SETTINGS_MAVEN_TESTE,
)
```

Se o arquivo já importar `Path` mais abaixo, deixe só um import.

- [ ] **Step 3: Rode a suíte inteira**

Run: `.venv/bin/python -m pytest -q`
Expected: PASS. Se algum teste esperava `MSG_LOG_SEM_CONFERENCIA` sem passar `maven_settings`, passe
`maven_settings=""` nele e anote o nome no commit.

- [ ] **Step 4: Escreva os testes que falham**

Em `tests/test_log_do_erp.py`, depois de `test_credenciais_do_maven_sao_o_usuario_e_a_senha_de_cada_servidor`:

```python
def test_credenciais_do_teste_juntam_as_do_servico_e_as_do_settings(config):
    credenciais = log_do_erp.credenciais_do_teste(config)
    assert credenciais["token do Jira"] == "jira-segredo-456"
    assert credenciais["senha do servidor 1 do settings.xml"] == "token-artifactory-segredo"


def test_credenciais_do_teste_sem_settings_legivel_sao_none(tmp_path):
    assert log_do_erp.credenciais_do_teste(config_qa(maven_settings=str(tmp_path / "sumiu.xml"))) is None
```

- [ ] **Step 5: Rode e veja falhar**

Run: `.venv/bin/python -m pytest tests/test_log_do_erp.py -q`
Expected: FAIL com `AttributeError: module 'revisor_ia.log_do_erp' has no attribute 'credenciais_do_teste'`

- [ ] **Step 6: Implemente**

Em `revisor_ia/log_do_erp.py`, troque `log_publicavel` por:

```python
def credenciais_do_teste(config: Configuracao) -> dict[str, str] | None:
    """As credenciais do serviço mais as do `settings.xml`: o que nenhum texto do teste de usuário pode levar ao
    Jira. None se o `settings.xml` não se confere pelo texto: aí nada do teste se publica."""
    do_maven = credenciais_do_maven(config.maven_settings)
    if do_maven is None:
        return None
    return {**config.credenciais(), **do_maven}


def log_publicavel(log: str, config: Configuracao) -> str:
    """O log neutralizado, ou a frase que diz por que ele foi omitido."""
    credenciais = credenciais_do_teste(config)
    if credenciais is None:
        return MSG_LOG_SEM_CONFERENCIA
    vazada = procurar_credencial(log, alvos_da_conferencia(credenciais, config.credenciais_teste()))
    if vazada:
        return MSG_LOG_OMITIDO.format(nome=vazada)
    return neutralizar(log)
```

- [ ] **Step 7: Rode a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check revisor_ia/log_do_erp.py tests/conftest.py tests/test_log_do_erp.py`
Expected: PASS, ruff sem erro.

- [ ] **Step 8: Commit**

```bash
git add tests/settings-maven-teste.xml tests/conftest.py tests/test_log_do_erp.py revisor_ia/log_do_erp.py
git commit -m "teste de usuário: as credenciais do teste juntam as do serviço e as do settings.xml do Maven

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: a publicação do teste confere também o `settings.xml`

**Files:**
- Modify: `revisor_ia/publicador_teste.py:1-20` (imports e mensagens) e `:165-181` (`publicar_teste_usuario`)
- Test: `tests/test_publicador_teste.py`

- [ ] **Step 1: Escreva os testes que falham**

Em `tests/test_publicador_teste.py`, acrescente `config_qa` ao import do `conftest` e, depois de `comentario_qa`:

```python
def test_token_do_settings_no_relatorio_descarta_a_publicacao(tmp_path):
    jira = FakeJira()
    resultado = publicar_teste_usuario(jira, config_qa(), contexto(), "o token é maven-segredo-1", comentario_qa(),
                                       [], False, completo=True, aviso_banco=None, pasta=tmp_path)
    assert resultado == ResultadoTeste.CREDENCIAL and jira.anexos == []
    assert "senha do servidor 1 do settings.xml" in textos_dos_comentarios(jira)[0]


def test_sem_settings_legivel_so_avisa_e_nao_anexa(tmp_path):
    jira = FakeJira()
    config = config_qa(maven_settings=str(tmp_path / "sumiu.xml"))
    resultado = publicar_teste_usuario(jira, config, contexto(), RELATORIO, comentario_qa(), [], False,
                                       completo=True, aviso_banco="o banco não voltou", pasta=tmp_path)
    assert resultado == ResultadoTeste.CREDENCIAL and jira.anexos == []
    (texto,) = textos_dos_comentarios(jira)
    assert "settings.xml" in texto and "o banco não voltou" in texto
```

- [ ] **Step 2: Rode e veja falhar**

Run: `.venv/bin/python -m pytest tests/test_publicador_teste.py -q -k "settings"`
Expected: FAIL. O primeiro devolve `TESTE_OK`; o segundo anexa o relatório.

- [ ] **Step 3: Implemente**

Em `revisor_ia/publicador_teste.py`, acrescente o import e a mensagem:

```python
from .log_do_erp import credenciais_do_teste
```

```python
MSG_SEM_CONFERENCIA_TESTE = ("Teste de usuário não publicado: o settings.xml do Maven (REVISOR_MAVEN_SETTINGS) não "
                             "pôde ser lido, ou tem usuário ou senha que não se confere pelo texto (placeholder "
                             "${...} ou senha cifrada {...}). Nada foi anexado.")
```

Em `publicar_teste_usuario`, troque a linha `alvos = alvos_da_conferencia(config.credenciais(), config.credenciais_teste())`
por:

```python
    credenciais = credenciais_do_teste(config)
    if credenciais is None:  # sem conferir o token do Artifactory, nada sai
        comentar(jira, ctx.chave, comentario_aviso(ctx.sombra, MSG_SEM_CONFERENCIA_TESTE, aviso_banco))
        return ResultadoTeste.CREDENCIAL
    alvos = alvos_da_conferencia(credenciais, config.credenciais_teste())
```

Acrescente ao docstring: "As credenciais conferidas são as de `log_do_erp.credenciais_do_teste`, que incluem as do
`settings.xml`; sem ele legível, só o aviso sai."

- [ ] **Step 4: Rode a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check revisor_ia/publicador_teste.py tests/test_publicador_teste.py`
Expected: PASS, ruff sem erro.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/publicador_teste.py tests/test_publicador_teste.py
git commit -m "teste de usuário: a publicação descarta o que traz o token do settings.xml e não publica sem conferi-lo

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: tabela `testes_usuario`

**Files:**
- Modify: `revisor_ia/modelos.py` (no fim)
- Modify: `revisor_ia/banco.py:25-80` (`ESQUEMA`) e a classe `Banco`
- Test: `tests/test_banco.py`

- [ ] **Step 1: Escreva o teste que falha**

Em `tests/test_banco.py`, acrescente aos imports `ResultadoTeste` (de `revisor_ia.constantes`) e `RegistroTeste` (de
`revisor_ia.modelos`). No fim do arquivo:

```python
D_TESTE = "2026-12-14T10:00:00.000-0300"


def test_teste_de_usuario_gravado_volta_pela_rodada():
    banco = Banco(":memory:")
    banco.registrar_teste_usuario(RegistroTeste("PROJ-1", D_TESTE, "abc123", ResultadoTeste.TESTE_REPROVADO,
                                                Metricas(custo_usd=1.5, passos=7)))
    assert banco.teste_da_rodada("PROJ-1", D_TESTE) == "teste_reprovado"
    assert banco.teste_da_rodada("PROJ-1", "2026-12-15T10:00:00.000-0300") is None
    linha = banco.con.execute("SELECT commit_testado, custo_usd, passos FROM testes_usuario").fetchone()
    assert tuple(linha) == ("abc123", 1.5, 7)
```

- [ ] **Step 2: Rode e veja falhar**

Run: `.venv/bin/python -m pytest tests/test_banco.py -q -k teste_de_usuario`
Expected: FAIL com `ImportError: cannot import name 'RegistroTeste'`

- [ ] **Step 3: Implemente**

No fim de `revisor_ia/modelos.py`:

```python
@dataclass(frozen=True)
class RegistroTeste:
    """O que a etapa de teste de usuário grava em `testes_usuario`: o resultado publicado e o custo da rodada."""
    chave: str
    data_transicao: str
    commit: str
    resultado: str
    metricas: Metricas
```

Em `revisor_ia/banco.py`, acrescente ao fim de `ESQUEMA`, antes das aspas de fechamento:

```sql
CREATE TABLE IF NOT EXISTS testes_usuario (
    id INTEGER PRIMARY KEY,
    chave TEXT NOT NULL,
    data_transicao TEXT NOT NULL,
    commit_testado TEXT,
    resultado TEXT NOT NULL,
    custo_usd REAL,
    tokens_entrada INTEGER,
    tokens_saida INTEGER,
    tokens_cache_leitura INTEGER,
    tokens_cache_gravacao INTEGER,
    passos INTEGER,
    duracao_ms INTEGER,
    criado_em TEXT NOT NULL,
    UNIQUE (chave, data_transicao)
);
```

`CREATE TABLE IF NOT EXISTS` cria a tabela também num banco que já existe, por isso `VERSAO_DO_ESQUEMA` não muda.
Importe `RegistroTeste` junto de `RegistroRevisao` e, depois de `registrar_revisao`, acrescente:

```python
    def registrar_teste_usuario(self, registro: RegistroTeste) -> None:
        metricas = registro.metricas
        with self.con:
            self.con.execute(
                "INSERT INTO testes_usuario (chave, data_transicao, commit_testado, resultado, custo_usd, "
                "tokens_entrada, tokens_saida, tokens_cache_leitura, tokens_cache_gravacao, passos, duracao_ms, "
                "criado_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (registro.chave, registro.data_transicao, registro.commit, registro.resultado, metricas.custo_usd,
                 metricas.tokens_entrada, metricas.tokens_saida, metricas.cache_leitura, metricas.cache_gravacao,
                 metricas.passos, metricas.duracao_ms, agora_iso()))

    def teste_da_rodada(self, chave: str, data_transicao: str) -> str | None:
        """O resultado do teste de usuário já gravado para o par, para a rodada retomada não testar de novo."""
        linha = self.con.execute("SELECT resultado FROM testes_usuario WHERE chave = ? AND data_transicao = ?",
                                 (chave, data_transicao)).fetchone()
        if linha is None:
            return None
        return linha["resultado"]
```

- [ ] **Step 4: Rode a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check revisor_ia/banco.py revisor_ia/modelos.py tests/test_banco.py`
Expected: PASS, ruff sem erro.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/banco.py revisor_ia/modelos.py tests/test_banco.py
git commit -m "teste de usuário: o banco grava o resultado do teste de cada rodada em testes_usuario

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: tabela `devolucoes_pendentes` (o marcador)

**Files:**
- Modify: `revisor_ia/modelos.py` (no fim)
- Modify: `revisor_ia/banco.py` (`ESQUEMA` e `Banco`)
- Test: `tests/test_banco.py`

- [ ] **Step 1: Escreva o teste que falha**

Em `tests/test_banco.py`, acrescente `DevolucaoPendente` ao import de `revisor_ia.modelos`. No fim do arquivo:

```python
DEVOLUCAO = DevolucaoPendente("PROJ-1", D_TESTE, "206.1", ("206.2", "206.3"), "206.1")


def test_devolucao_anotada_sobrevive_ao_processo_ate_ser_esquecida(tmp_path):
    caminho = str(tmp_path / "revisor.sqlite")
    Banco(caminho).anotar_devolucao(DEVOLUCAO)
    reaberto = Banco(caminho)
    reaberto.anotar_devolucao(DEVOLUCAO)  # a nova tentativa da mesma rodada substitui a anotação
    assert reaberto.devolucoes_pendentes() == [DEVOLUCAO]
    reaberto.esquecer_devolucao("PROJ-1", D_TESTE)
    assert Banco(caminho).devolucoes_pendentes() == []
```

- [ ] **Step 2: Rode e veja falhar**

Run: `.venv/bin/python -m pytest tests/test_banco.py -q -k devolucao`
Expected: FAIL com `ImportError: cannot import name 'DevolucaoPendente'`

- [ ] **Step 3: Implemente**

No fim de `revisor_ia/modelos.py`:

```python
@dataclass(frozen=True)
class DevolucaoPendente:
    """O que a devolução do banco do ERP precisa para rodar depois de um crash: a versão da master, as versões da
    branch (as únicas que ela apaga) e a versão em que o banco estava antes da rodada."""
    chave: str
    data_transicao: str
    versao_master: str
    novas: tuple[str, ...]
    versao_inicial: str
```

Em `ESQUEMA`, depois de `testes_usuario`:

```sql
CREATE TABLE IF NOT EXISTS devolucoes_pendentes (
    chave TEXT NOT NULL,
    data_transicao TEXT NOT NULL,
    versao_master TEXT NOT NULL,
    novas TEXT NOT NULL,
    versao_inicial TEXT NOT NULL,
    criado_em TEXT NOT NULL,
    PRIMARY KEY (chave, data_transicao)
);
```

Importe `DevolucaoPendente` em `banco.py` e, depois de `teste_da_rodada`, acrescente:

```python
    def anotar_devolucao(self, devolucao: DevolucaoPendente) -> None:
        """O banco do ERP saiu da versão inicial: até `esquecer_devolucao`, um crash deixa a devolução por fazer."""
        with self.con:
            self.con.execute(
                "INSERT OR REPLACE INTO devolucoes_pendentes (chave, data_transicao, versao_master, novas, "
                "versao_inicial, criado_em) VALUES (?, ?, ?, ?, ?, ?)",
                (devolucao.chave, devolucao.data_transicao, devolucao.versao_master, ",".join(devolucao.novas),
                 devolucao.versao_inicial, agora_iso()))

    def devolucoes_pendentes(self) -> list[DevolucaoPendente]:
        linhas = self.con.execute("SELECT chave, data_transicao, versao_master, novas, versao_inicial "
                                  "FROM devolucoes_pendentes ORDER BY criado_em").fetchall()
        return [DevolucaoPendente(linha["chave"], linha["data_transicao"], linha["versao_master"],
                                  tuple(versao for versao in linha["novas"].split(",") if versao),
                                  linha["versao_inicial"]) for linha in linhas]

    def esquecer_devolucao(self, chave: str, data_transicao: str) -> None:
        with self.con:
            self.con.execute("DELETE FROM devolucoes_pendentes WHERE chave = ? AND data_transicao = ?",
                             (chave, data_transicao))
```

- [ ] **Step 4: Rode a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check revisor_ia/banco.py revisor_ia/modelos.py tests/test_banco.py`
Expected: PASS, ruff sem erro.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/banco.py revisor_ia/modelos.py tests/test_banco.py
git commit -m "teste de usuário: o banco guarda a devolução pendente do banco do ERP até ela terminar

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: `banco_preparado` anota a devolução e a esquece depois de devolver

**Files:**
- Modify: `revisor_ia/preparar_banco.py`
- Test: `tests/test_preparar_banco.py`

- [ ] **Step 1: Escreva os testes que falham**

Em `tests/test_preparar_banco.py`, acrescente `DevolucaoPendente` (de `revisor_ia.modelos`) e `devolver_anotada`
(de `revisor_ia.preparar_banco`) aos imports. Depois de `_subir_o_erp_e_falhar`:

```python
class PendenciaFalsa:
    """Grava o que `banco_preparado` anotou e quando esqueceu."""

    def __init__(self):
        self.eventos = []

    def anotar(self, preparo):
        self.eventos.append(("anotar", preparo.devolucao("PROJ-1", "d")))

    def esquecer(self):
        self.eventos.append(("esquecer", None))


DEVOLUCAO_DA_MASTER = DevolucaoPendente("PROJ-1", "d", "206.1", ("206.2", "206.3"), "206.1")


def test_anota_a_devolucao_depois_do_reset_e_esquece_depois_de_devolver():
    banco = _BancoFalso(["206.0", "206.1", "206.2"])
    pendencia = PendenciaFalsa()
    with banco_preparado(_analise(), banco, IDEMPOTENTE, pendencia):
        assert pendencia.eventos == [("anotar", DEVOLUCAO_DA_MASTER)]
        banco.acrescentar("206.2")
    assert pendencia.eventos[-1] == ("esquecer", None)
    assert [linha.versao for linha in banco.linhas] == ["206.0", "206.1"]


def test_devolucao_interrompida_deixa_a_anotacao():
    banco = _BancoFalso(["206.0", "206.1"], erros=[None, KeyboardInterrupt()])
    pendencia = PendenciaFalsa()
    with pytest.raises(KeyboardInterrupt), banco_preparado(_analise(), banco, IDEMPOTENTE, pendencia):
        banco.acrescentar("206.2")
    assert [evento for evento, _ in pendencia.eventos] == ["anotar"]


def test_sem_versao_inicial_nao_ha_devolucao_a_anotar():
    assert PreparoBanco(_analise()).devolucao("PROJ-1", "d") is None


def test_devolver_anotada_apaga_so_as_versoes_da_branch():
    banco = _BancoFalso(["206.0", "206.1", "206.2"])
    assert devolver_anotada(DEVOLUCAO_DA_MASTER, banco) is None
    assert [linha.versao for linha in banco.linhas] == ["206.0", "206.1"]


def test_devolver_anotada_com_versao_alheia_nao_apaga_e_avisa():
    banco = _BancoFalso(["206.1", "206.2", "300.0"])
    assert "NÃO foi devolvido" in devolver_anotada(DEVOLUCAO_DA_MASTER, banco)
    assert len(banco.linhas) == 3
```

Se `pytest` ainda não estiver importado no arquivo, importe-o.

- [ ] **Step 2: Rode e veja falhar**

Run: `.venv/bin/python -m pytest tests/test_preparar_banco.py -q`
Expected: FAIL com `ImportError: cannot import name 'devolver_anotada'`

- [ ] **Step 3: Implemente**

Em `revisor_ia/preparar_banco.py`:

1. Imports: `from typing import Protocol` e `from .modelos import DevolucaoPendente`.
2. Depois de `PreparoBanco.descrever_analise`, acrescente o método:

```python
    def devolucao(self, chave: str, data_transicao: str) -> DevolucaoPendente | None:
        """O que a devolução precisa depois de um crash; None sem a versão do início (aí o fim nunca apaga)."""
        if self.versao_inicial is None:
            return None
        return DevolucaoPendente(chave, data_transicao, self.analise.versao_master, tuple(self.analise.novas),
                                 self.versao_inicial)
```

3. Depois da classe `PreparoBanco`:

```python
class Pendencia(Protocol):
    """Quem guarda, fora da memória, que o banco ainda não voltou: a devolução sobrevive a um crash."""

    def anotar(self, preparo: PreparoBanco) -> None: ...

    def esquecer(self) -> None: ...


class _SemPendencia:
    """Sem anotação: um crash no meio deixa a devolução por fazer à mão (o comportamento da B4)."""

    def anotar(self, preparo: PreparoBanco) -> None:
        pass

    def esquecer(self) -> None:
        pass


SEM_PENDENCIA = _SemPendencia()
```

4. Troque o fim de `banco_preparado` e a assinatura dele:

```python
@contextmanager
def banco_preparado(analise: AnaliseMigracao, banco: BancoErp, idempotencia: dict | None,
                    pendencia: Pendencia = SEM_PENDENCIA) -> Iterator[PreparoBanco]:
    """`pendencia` é anotada antes do `yield` e esquecida só depois de o banco ser devolvido: uma devolução
    interrompida (Ctrl-C, Stop) deixa a anotação para `devolucao_pendente.devolver_pendentes`."""
    preparo = PreparoBanco(analise)
    if not analise.novas:  # sem bloco novo o banco nem é tocado; colisão com a master ainda vira achado
        if analise.problema:
            preparo.achados.append(f"Problema na numeração do AtualizarErp: {analise.problema}")
        yield preparo
        return
    preparo.achados = _motivos_para_nao_resetar(analise, idempotencia)
    if not preparo.achados:
        _resetar(preparo, banco)
    if not preparo.resetou:
        _ler_versao_inicial(preparo, banco)
    try:
        pendencia.anotar(preparo)
        yield preparo
    finally:
        _devolver(preparo, banco)
        pendencia.esquecer()
```

5. Depois de `banco_preparado`:

```python
def devolver_anotada(devolucao: DevolucaoPendente, banco: BancoErp) -> str | None:
    """A devolução de uma rodada interrompida, com as mesmas regras do fim de `banco_preparado`. Devolve o aviso de
    `falha_ao_devolver`, ou None se o banco voltou ou não tinha o que devolver."""
    analise = AnaliseMigracao(devolucao.versao_master, list(devolucao.novas), None, "")
    preparo = PreparoBanco(analise, versao_inicial=devolucao.versao_inicial)
    _devolver(preparo, banco)
    return preparo.falha_ao_devolver
```

`pendencia.anotar` fica dentro do `try`: se o SQLite falhar ao anotar, o banco do ERP é devolvido mesmo assim.

- [ ] **Step 4: Rode a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check revisor_ia/preparar_banco.py tests/test_preparar_banco.py && .venv/bin/mypy`
Expected: PASS; ruff e mypy sem erro novo nesses arquivos.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/preparar_banco.py tests/test_preparar_banco.py
git commit -m "teste de usuário: o preparo do banco anota a devolução até ela terminar e sabe refazê-la depois de um crash

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: `devolucao_pendente.py`, a devolução depois de um crash

**Files:**
- Create: `revisor_ia/devolucao_pendente.py`
- Test: `tests/test_devolucao_pendente.py`

- [ ] **Step 1: Escreva os testes que falham**

`tests/test_devolucao_pendente.py`:

```python
from functools import partial

from conftest import config_qa, config_teste
from test_preparar_banco import _BancoFalso

from revisor_ia.banco import Banco
from revisor_ia.devolucao_pendente import PendenciaDaRodada, devolucao_do_ciclo, devolver_pendentes
from revisor_ia.migracao import AnaliseMigracao
from revisor_ia.modelos import DevolucaoPendente
from revisor_ia.preparar_banco import PreparoBanco
from revisor_ia.vigia import Pendente

PENDENTE = Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300")
DEVOLUCAO = DevolucaoPendente(PENDENTE.chave, PENDENTE.data_transicao, "206.1", ("206.2",), "206.1")


def _preparo(versao_inicial="206.1"):
    return PreparoBanco(AnaliseMigracao("206.1", ["206.2"], None, ""), versao_inicial=versao_inicial)


def test_pendencia_da_rodada_anota_e_esquece_no_banco():
    banco = Banco(":memory:")
    pendencia = PendenciaDaRodada(banco, PENDENTE)
    pendencia.anotar(_preparo())
    assert banco.devolucoes_pendentes() == [DEVOLUCAO]
    pendencia.esquecer()
    assert banco.devolucoes_pendentes() == []


def test_sem_versao_inicial_nada_e_anotado():
    banco = Banco(":memory:")
    PendenciaDaRodada(banco, PENDENTE).anotar(_preparo(versao_inicial=None))
    assert banco.devolucoes_pendentes() == []


def test_devolve_a_pendente_e_esquece_a_anotacao():
    banco = Banco(":memory:")
    banco.anotar_devolucao(DEVOLUCAO)
    banco_erp = _BancoFalso(["206.0", "206.1", "206.2"])
    devolver_pendentes(banco, banco_erp)
    assert [linha.versao for linha in banco_erp.linhas] == ["206.0", "206.1"]
    assert banco.devolucoes_pendentes() == []


def test_devolucao_que_falha_fica_anotada_para_o_proximo_ciclo(caplog):
    banco = Banco(":memory:")
    banco.anotar_devolucao(DEVOLUCAO)
    devolver_pendentes(banco, _BancoFalso(["206.1", "206.2"], falhar_leitura=True))
    assert banco.devolucoes_pendentes() == [DEVOLUCAO]
    assert "NÃO voltou para a versão da master" in caplog.text


def test_sem_o_teste_de_usuario_o_ciclo_nem_olha_o_banco_do_erp():
    banco = Banco(":memory:")
    banco.anotar_devolucao(DEVOLUCAO)
    devolucao_do_ciclo(config_teste(), banco)()
    assert banco.devolucoes_pendentes() == [DEVOLUCAO]


def test_com_o_teste_de_usuario_o_ciclo_devolve_pelo_banco_do_erp():
    banco = Banco(":memory:")
    devolver = devolucao_do_ciclo(config_qa(), banco)
    assert isinstance(devolver, partial) and devolver.func is devolver_pendentes and devolver.args[0] is banco
```

- [ ] **Step 2: Rode e veja falhar**

Run: `.venv/bin/python -m pytest tests/test_devolucao_pendente.py -q`
Expected: FAIL com `ModuleNotFoundError: No module named 'revisor_ia.devolucao_pendente'`

- [ ] **Step 3: Implemente**

`revisor_ia/devolucao_pendente.py`:

```python
"""A devolução do banco do ERP que sobrevive a um crash.

`banco_preparado` anota no SQLite, logo depois do reset, para onde o banco volta, e apaga a anotação depois de
devolvê-lo. Se o processo morre no meio (Stop do PyCharm, crash), a anotação fica, e `devolver_pendentes`, no começo
do ciclo seguinte e sob a trava, faz a devolução com as mesmas regras (`preparar_banco.devolver_anotada`). Se ela
falhar, a anotação fica para o próximo ciclo e o log diz o que corrigir.
"""

import logging
from collections.abc import Callable
from functools import partial

from .banco import Banco
from .banco_erp import BancoErp, conectar_pymysql
from .config import Configuracao
from .modelos import DevolucaoPendente
from .preparar_banco import PreparoBanco, devolver_anotada
from .vigia import Pendente

log = logging.getLogger("revisor_ia")


class PendenciaDaRodada:
    """A `preparar_banco.Pendencia` de uma rodada, guardada no SQLite do serviço."""

    def __init__(self, banco: Banco, pendente: Pendente):
        self.banco = banco
        self.pendente = pendente

    def anotar(self, preparo: PreparoBanco) -> None:
        devolucao = preparo.devolucao(self.pendente.chave, self.pendente.data_transicao)
        if devolucao is None:
            return
        self.banco.anotar_devolucao(devolucao)

    def esquecer(self) -> None:
        self.banco.esquecer_devolucao(self.pendente.chave, self.pendente.data_transicao)


def devolver_pendentes(banco: Banco, banco_erp: BancoErp) -> None:
    for devolucao in banco.devolucoes_pendentes():
        _devolver(banco, banco_erp, devolucao)


def _devolver(banco: Banco, banco_erp: BancoErp, devolucao: DevolucaoPendente) -> None:
    aviso = devolver_anotada(devolucao, banco_erp)
    if aviso:
        log.error("a devolução pendente do banco do ERP (%s) não terminou: %s", devolucao.chave, aviso)
        return
    banco.esquecer_devolucao(devolucao.chave, devolucao.data_transicao)
    log.info("banco do ERP devolvido depois da rodada interrompida de %s", devolucao.chave)


def _nada() -> None:
    """Sem o teste de usuário não há banco do ERP a devolver."""


def devolucao_do_ciclo(config: Configuracao, banco: Banco) -> Callable[[], None]:
    """O que o ciclo roda antes de tudo, sob a trava. Sem o teste de usuário, nada: nem conecta ao MySQL."""
    if not config.teste_usuario:
        return _nada
    return partial(devolver_pendentes, banco, BancoErp(conectar_pymysql(config)))
```

`conectar_pymysql` só devolve a função que conecta: montar o `BancoErp` não abre conexão.

- [ ] **Step 4: Rode a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check revisor_ia/devolucao_pendente.py tests/test_devolucao_pendente.py && .venv/bin/mypy`
Expected: PASS; ruff e mypy sem erro novo.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/devolucao_pendente.py tests/test_devolucao_pendente.py
git commit -m "teste de usuário: o ciclo devolve o banco do ERP que uma rodada interrompida deixou com a branch

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: a bancada anota a devolução da rodada

**Files:**
- Modify: `revisor_ia/bancada.py:12-61` e `:106-124`
- Test: `tests/test_bancada.py`

- [ ] **Step 1: Escreva o teste que falha e ajuste os de `recursos_padrao`**

Em `tests/test_bancada.py`, acrescente aos imports:

```python
from functools import partial

from revisor_ia.banco import Banco
from revisor_ia.devolucao_pendente import PendenciaDaRodada
```

Depois de `test_com_migracao_reseta_confere_a_versao_e_devolve_o_banco`:

```python
def test_a_devolucao_fica_anotada_enquanto_o_erp_esta_no_ar(repo):
    rodada = rodada_da_branch(repo, "206.2")
    banco = Banco(":memory:")
    vistas = []
    subir = SubirErpFalso(ao_subir=lambda: vistas.append(banco.devolucoes_pendentes()))
    planejador = ExecutarFalso(resultado_cli(structured_output=IDEMPOTENTE),
                               resultado_cli(structured_output=PLANO_QA))
    tester = ExecutarFalso(*[resultado_cli(structured_output=saida_teste())] * 2)
    recursos = Recursos(repo.git, _BancoFalso(["206.0", "206.1"]), Executores(planejador, tester), subir,
                        partial(PendenciaDaRodada, banco))
    Bancada(config_qa(), recursos).testar(rodada)
    (anotadas,) = vistas
    assert [(devolucao.chave, devolucao.versao_inicial) for devolucao in anotadas] == [("PROJ-1", "206.1")]
    assert banco.devolucoes_pendentes() == []
```

Nos dois testes de `recursos_padrao`, troque `recursos_padrao(config_qa(...), repo.git)` por
`recursos_padrao(config_qa(...), repo.git, Banco(":memory:"))`. No primeiro, acrescente:

```python
    assert recursos.pendencia.func is PendenciaDaRodada
```

- [ ] **Step 2: Rode e veja falhar**

Run: `.venv/bin/python -m pytest tests/test_bancada.py -q`
Expected: FAIL. `Recursos` não aceita o quinto argumento, e `recursos_padrao` não aceita o terceiro.

- [ ] **Step 3: Implemente**

Em `revisor_ia/bancada.py`:

1. Imports: `from functools import partial`, `from .banco import Banco`,
   `from .devolucao_pendente import PendenciaDaRodada`, `from .preparar_banco import SEM_PENDENCIA, Pendencia`
   (junto do import que já existe de `preparar_banco`) e `from .vigia import Pendente`.
2. Antes de `Recursos`:

```python
def sem_pendencia(pendente: Pendente) -> Pendencia:
    """Sem anotar a devolução: os testes que não olham o marcador."""
    return SEM_PENDENCIA
```

3. Em `Recursos`, depois de `subir_erp`:

```python
    pendencia: Callable[[Pendente], Pendencia] = sem_pendencia
```

4. Troque `recursos_padrao`:

```python
def recursos_padrao(config: Configuracao, git: preparador.Git, banco: Banco) -> Recursos:
    """Os de verdade: o MySQL do ERP com o usuário de escrita (só DELETE em CF_VERSAO_ERP), o Docker, as janelas e
    a devolução anotada no SQLite do serviço."""
    return Recursos(git, BancoErp(conectar_pymysql(config)), executores_padrao(config),
                    pendencia=partial(PendenciaDaRodada, banco))
```

5. Em `Bancada.testar` e `_no_banco`:

```python
    def testar(self, rodada: Rodada) -> TesteDaRodada:
        nome = NomeDaRodada.da_pendente(rodada.pendente)
        alvo = AlvoDoTeste(rodada, nome, criar_pasta(nome), rodada.preparo.head)
        pendencia = self.recursos.pendencia(rodada.pendente)
        git = self.recursos.git
        with preparador.worktree(git, alvo.head, locais().dir_worktree, self.config.arquivos_segredo):
            analise = migracao.analisar(git, alvo.head)
            idempotencia, metricas = self._sessoes().idempotencia(analise, nome)
            preparo, plano, desfecho = self._no_banco(alvo, analise, idempotencia, pendencia)
        return concluir(alvo, preparo, plano, desfecho, metricas)
```

```python
    def _no_banco(self, alvo: AlvoDoTeste, analise: migracao.AnaliseMigracao, idempotencia: dict | None,
                  pendencia: Pendencia) -> tuple[PreparoBanco, Plano, ExecucoesDoTeste | Infra]:
        with banco_preparado(analise, self.recursos.banco_erp, idempotencia, pendencia) as preparo:
            plano = self._sessoes().planejar(alvo, preparo)
            desfecho = self._com_plano(alvo, preparo, plano)
        return preparo, plano, desfecho
```

Confira se não há ciclo de import: `devolucao_pendente` importa `banco`, `banco_erp`, `config`, `modelos`,
`preparar_banco` e `vigia`, e nenhum deles importa `bancada`.

- [ ] **Step 4: Rode a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check revisor_ia/bancada.py tests/test_bancada.py && .venv/bin/mypy`
Expected: PASS; ruff e mypy sem erro novo.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/bancada.py tests/test_bancada.py
git commit -m "teste de usuário: a bancada anota a devolução do banco enquanto a branch está nele

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: `PublicacaoDoTeste` publica, grava e responde ao `gravado`

**Files:**
- Create: `revisor_ia/etapa_teste_usuario.py`
- Test: `tests/test_etapa_teste_usuario.py`

- [ ] **Step 1: Escreva os testes que falham**

`tests/test_etapa_teste_usuario.py`:

```python
from pathlib import Path

import pytest
from conftest import FakeJira, config_qa, textos_dos_comentarios
from test_preparar_banco import _analise
from test_relatorio_qa import saida_teste

from revisor_ia.banco import Banco
from revisor_ia.bancada import TesteDaRodada
from revisor_ia.constantes import Etapa, GravidadeTeste, ResultadoTeste
from revisor_ia.etapa_teste_usuario import Destino, PublicacaoDoTeste, veredito_do_teste
from revisor_ia.modelos import Chamado, Metricas
from revisor_ia.preparador import Preparo
from revisor_ia.preparar_banco import PreparoBanco
from revisor_ia.relatorio_qa import ExecucaoDoTester, ExecucoesDoTeste
from revisor_ia.rodada import Rodada
from revisor_ia.vigia import Pendente

PENDENTE = Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300")
BLOQUEANTE = {"caso": "C01", "gravidade": GravidadeTeste.BLOQUEANTE, "titulo": "Não salva o NCM",
              "cenario": "Salvar o produto", "esperado": "Salva", "obtido": "Erro 500", "arquivo": "", "linha": 0,
              "evidencias": ["admin/erro.png"]}


def rodada_de_teste(etapas=(Etapa.REVISAO, Etapa.TESTE_USUARIO)):
    preparo = Preparo(branch="feature/PROJ-1", ignoradas=[], head="abc1234567", merge_base="m", modo="completa",
                      base_incremento=None, diff="", enviados=["src/B.java"], fora=[], removidos=[], mapa="")
    return Rodada(PENDENTE, Chamado("PROJ-1", "Cadastro", "Gravar o NCM."), preparo, None, etapas)


def teste_da_rodada(pasta: Path, *saidas, falha_ao_devolver=None) -> TesteDaRodada:
    execucoes = ExecucoesDoTeste([ExecucaoDoTester(papel, saida, None, Metricas(custo_usd=0.5))
                                  for papel, saida in zip(("admin", "permissoes"), saidas, strict=False)])
    preparo = PreparoBanco(_analise(), falha_ao_devolver=falha_ao_devolver)
    return TesteDaRodada(preparo, execucoes, ("O NCM é obrigatório?",), pasta, Metricas(custo_usd=1.0))


@pytest.fixture
def destino():
    return Destino(FakeJira(), Banco(":memory:"))


def test_aprovado_publica_grava_e_nao_reprova(tmp_path, destino):
    teste = teste_da_rodada(tmp_path, saida_teste(), saida_teste())
    veredito = PublicacaoDoTeste(config_qa(), destino).publicar(rodada_de_teste(), teste)
    assert veredito == veredito_do_teste(ResultadoTeste.TESTE_OK)
    assert veredito.etapa == Etapa.TESTE_USUARIO and not veredito.reprova and veredito.completo
    assert [anexo[1] for anexo in destino.jira.anexos] == ["relatorio-qa-PROJ-1.md"]  # (chave, nome, ...)
    assert destino.banco.teste_da_rodada(PENDENTE.chave, PENDENTE.data_transicao) == "teste_ok"
    assert destino.jira.transicionados == []
    custo = destino.banco.con.execute("SELECT custo_usd FROM testes_usuario").fetchone()[0]
    assert custo == pytest.approx(2.0)


def test_bloqueante_reprova_anexa_a_evidencia_e_espera_o_fim_da_rodada(tmp_path, destino):
    (tmp_path / "admin").mkdir()
    (tmp_path / "admin" / "erro.png").write_bytes(b"png")
    teste = teste_da_rodada(tmp_path, saida_teste(achados=[BLOQUEANTE]), saida_teste())
    veredito = PublicacaoDoTeste(config_qa(), destino).publicar(rodada_de_teste(), teste)
    assert veredito.resultado == ResultadoTeste.TESTE_REPROVADO and veredito.reprova
    assert "admin__erro.png" in [anexo[1] for anexo in destino.jira.anexos]
    assert "decidida ao fim da rodada" in textos_dos_comentarios(destino.jira)[0]
    assert destino.jira.transicionados == []


def test_credencial_nao_reprova_nem_completa(tmp_path, destino):
    vazou = {**BLOQUEANTE, "obtido": "a senha é admin-segredo-1", "evidencias": []}
    teste = teste_da_rodada(tmp_path, saida_teste(achados=[vazou]), saida_teste())
    veredito = PublicacaoDoTeste(config_qa(), destino).publicar(rodada_de_teste(), teste)
    assert veredito.resultado == ResultadoTeste.CREDENCIAL
    assert not veredito.reprova and not veredito.completo
    assert destino.banco.teste_da_rodada(PENDENTE.chave, PENDENTE.data_transicao) == "credencial"


def test_gravado_devolve_o_veredito_da_rodada_ja_publicada(tmp_path, destino):
    publicacao = PublicacaoDoTeste(config_qa(), destino)
    assert publicacao.gravado(PENDENTE) is None
    publicacao.publicar(rodada_de_teste(), teste_da_rodada(tmp_path, saida_teste(achados=[BLOQUEANTE])))
    assert publicacao.gravado(PENDENTE) == veredito_do_teste(ResultadoTeste.TESTE_REPROVADO)


def test_aviso_do_banco_sai_com_a_infra(destino):
    PublicacaoDoTeste(config_qa(), destino).avisar_infra("PROJ-1", "ATENÇÃO: o banco do ERP NÃO voltou")
    (texto,) = textos_dos_comentarios(destino.jira)
    assert "infraestrutura" in texto and "NÃO voltou" in texto


def test_infra_sem_aviso_do_banco_nao_comenta(destino):
    PublicacaoDoTeste(config_qa(), destino).avisar_infra("PROJ-1", None)
    assert destino.jira.comentarios == []
```

- [ ] **Step 2: Rode e veja falhar**

Run: `.venv/bin/python -m pytest tests/test_etapa_teste_usuario.py -q`
Expected: FAIL com `ModuleNotFoundError: No module named 'revisor_ia.etapa_teste_usuario'`

- [ ] **Step 3: Implemente**

`revisor_ia/etapa_teste_usuario.py`:

```python
"""A etapa de teste de usuário da rodada: roda a bancada, publica, grava e arquiva a pasta.

Nunca transiciona: quem decide a devolução é `decisao.fechar`. O veredito vem do resultado publicado, como na
revisão: com a publicação descartada (`CREDENCIAL`), a etapa não reprova nem completa. `Infra` sobe sem publicar nem
gravar (o ciclo conta a tentativa), mas o aviso de banco não devolvido sai antes, porque o banco de dev é
compartilhado.
"""

import logging
from dataclasses import dataclass
from typing import Any

from . import publicador
from .banco import Banco
from .bancada import TesteDaRodada
from .config import Configuracao
from .constantes import Etapa, ResultadoTeste
from .decisao import aviso_de_devolucao
from .log_do_erp import credenciais_do_teste
from .modelos import Metricas, RegistroTeste
from .publicador_teste import evidencias_publicaveis, publicar_teste_usuario
from .relatorio_qa import montar_comentario_qa, montar_relatorio
from .rodada import Rodada, Veredito
from .sessoes_qa import saida_da_revisao
from .vigia import Pendente

log = logging.getLogger("revisor_ia")

COMPLETOS = (ResultadoTeste.TESTE_OK, ResultadoTeste.TESTE_REPROVADO)
MSG_INFRA = ("Teste de usuário não terminou: falha de infraestrutura ao subir o ERP da branch. Ele roda de novo no "
             "próximo ciclo.")


def veredito_do_teste(resultado: ResultadoTeste) -> Veredito:
    return Veredito(Etapa.TESTE_USUARIO, resultado, reprova=resultado == ResultadoTeste.TESTE_REPROVADO,
                    completo=resultado in COMPLETOS)


@dataclass(frozen=True)
class Destino:
    """Onde o teste vai parar: o chamado no Jira e o SQLite do serviço."""
    jira: Any
    banco: Banco


def custo_total(teste: TesteDaRodada) -> Metricas:
    """O planejador e a idempotência (`teste.metricas`) mais cada sessão de tester."""
    total = Metricas()
    total.somar(teste.metricas)
    for execucao in teste.execucoes:
        total.somar(execucao.metricas)
    return total


class PublicacaoDoTeste:
    def __init__(self, config: Configuracao, destino: Destino):
        self.config = config
        self.destino = destino

    def gravado(self, pendente: Pendente) -> Veredito | None:
        banco = self.destino.banco
        resultado = banco.teste_da_rodada(pendente.chave, pendente.data_transicao)
        if resultado is None:
            return None
        return veredito_do_teste(ResultadoTeste(resultado))

    def publicar(self, rodada: Rodada, teste: TesteDaRodada) -> Veredito:
        resultado = self._publicar(rodada, teste)
        self._gravar(rodada, teste, resultado)
        return veredito_do_teste(resultado)

    def avisar_infra(self, chave: str, aviso_banco: str | None) -> None:
        """Só com banco não devolvido: o resto da `Infra` é do log do serviço."""
        if aviso_banco is None:
            return
        try:
            publicador.comentar(self.destino.jira, chave,
                                publicador.comentario_aviso(self.config.sombra, MSG_INFRA, aviso_banco))
        except publicador.FalhaComentario as erro:
            log.warning("aviso de banco não devolvido de %s não saiu: %s", chave, erro)

    def _publicar(self, rodada: Rodada, teste: TesteDaRodada) -> ResultadoTeste:
        publicaveis, recusadas = evidencias_publicaveis(teste.execucoes.evidencias(teste.pasta),
                                                        credenciais_do_teste(self.config) or {},
                                                        self.config.credenciais_teste(), pasta=teste.pasta)
        contexto = self._contexto(rodada, teste)
        relatorio = montar_relatorio(contexto.chave, teste.preparo_banco, saida_da_revisao(rodada),
                                     list(teste.execucoes), recusadas, contexto, perguntas=teste.perguntas)
        comentario = montar_comentario_qa(contexto.chave, self.config.sombra, list(teste.execucoes),
                                          aviso_devolucao=aviso_de_devolucao(self.config, rodada.decide_agora),
                                          preparo_banco=teste.preparo_banco)
        return publicar_teste_usuario(self.destino.jira, self.config, contexto, relatorio, comentario, publicaveis,
                                      teste.execucoes.reprova(), completo=teste.execucoes.completo(),
                                      aviso_banco=teste.preparo_banco.falha_ao_devolver, pasta=teste.pasta)

    def _contexto(self, rodada: Rodada, teste: TesteDaRodada) -> publicador.Contexto:
        preparo = rodada.preparo
        return publicador.Contexto(chave=rodada.pendente.chave, sombra=self.config.sombra, commit=preparo.head,
                                   branch=preparo.branch, metricas=teste.metricas)

    def _gravar(self, rodada: Rodada, teste: TesteDaRodada, resultado: ResultadoTeste) -> None:
        pendente = rodada.pendente
        registro = RegistroTeste(pendente.chave, pendente.data_transicao, rodada.preparo.head, resultado,
                                 custo_total(teste))
        self.destino.banco.registrar_teste_usuario(registro)
        log.info("%s: teste de usuário %s", pendente.chave, resultado)
```

Com `credenciais_do_teste` igual a `None`, `evidencias_publicaveis` recebe `{}`, mas nada é publicado:
`publicar_teste_usuario` faz a mesma conferência, só comenta o aviso e devolve `CREDENCIAL` (Task 2).

`_publicar` passa de 15 linhas por causa das quebras dos argumentos. São 4 chamadas, uma por passo da §4.7. Se o
revisor de código pedir, separe `_documentos(rodada, teste, recusadas) -> (relatorio, comentario)`.

- [ ] **Step 4: Rode a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check revisor_ia/etapa_teste_usuario.py tests/test_etapa_teste_usuario.py && .venv/bin/mypy`
Expected: PASS; ruff e mypy sem erro novo.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/etapa_teste_usuario.py tests/test_etapa_teste_usuario.py
git commit -m "teste de usuário: a publicação do teste comenta, anexa e grava o resultado da rodada sem transicionar

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: `arquivar` leva a suíte e as evidências para `<dados>`

**Files:**
- Modify: `revisor_ia/etapa_teste_usuario.py`
- Test: `tests/test_etapa_teste_usuario.py`

- [ ] **Step 1: Escreva os testes que falham**

Em `tests/test_etapa_teste_usuario.py`, acrescente `from revisor_ia.config import locais` e
`from revisor_ia.etapa_teste_usuario import arquivar` aos imports, e no fim:

```python
@pytest.fixture
def base(tmp_path, monkeypatch):
    monkeypatch.setenv("REVISOR_DIR_BASE", str(tmp_path / "base"))
    pasta = tmp_path / "base" / "trabalho" / "qa" / "proj-1-20261214100000" / "teste"
    (pasta / "tests").mkdir(parents=True)
    (pasta / "tests" / "c01.spec.ts").write_text("test('c01')", encoding="utf-8")
    (pasta / "plano.md").write_text("# Plano", encoding="utf-8")
    return pasta


def test_arquivar_guarda_a_suite_por_chave_e_a_pasta_por_rodada(base):
    arquivar(base, PENDENTE)
    dados = Path(locais().dir_dados)
    assert (dados / "suite" / "PROJ-1" / "c01.spec.ts").read_text(encoding="utf-8") == "test('c01')"
    assert (dados / "qa" / "proj-1-20261214100000" / "plano.md").is_file()
    assert not base.exists()


def test_a_suite_da_rodada_nova_substitui_a_anterior(base):
    antiga = Path(locais().dir_dados) / "suite" / "PROJ-1"
    antiga.mkdir(parents=True)
    (antiga / "velho.spec.ts").write_text("x", encoding="utf-8")
    arquivar(base, PENDENTE)
    assert sorted(item.name for item in antiga.iterdir()) == ["c01.spec.ts"]


def test_arquivar_sem_a_pasta_so_loga(tmp_path, caplog, monkeypatch):
    monkeypatch.setenv("REVISOR_DIR_BASE", str(tmp_path / "base"))
    arquivar(tmp_path / "nao-existe" / "teste", PENDENTE)
    assert "não foi arquivada" in caplog.text
```

- [ ] **Step 2: Rode e veja falhar**

Run: `.venv/bin/python -m pytest tests/test_etapa_teste_usuario.py -q -k arquivar`
Expected: FAIL com `ImportError: cannot import name 'arquivar'`

- [ ] **Step 3: Implemente**

Em `revisor_ia/etapa_teste_usuario.py`, acrescente os imports `import shutil`, `from pathlib import Path` e
`from .config import locais`, as constantes e as funções:

```python
PASTA_DOS_TESTES = "tests"  # onde o tester escreve os .spec.ts (`tester/playwright.config.ts`)
PASTA_DA_SUITE = "suite"
PASTA_DAS_RODADAS = "qa"
```

```python
def arquivar(pasta: Path, pendente: Pendente) -> None:
    """A suíte vai para `<dados>/suite/<CHAVE>/` (a da rodada nova substitui a anterior), e a pasta da rodada, com
    as evidências, para `<dados>/qa/<rodada>/`. A rodada já foi publicada: um erro aqui só vai para o log, e o
    `erp_qa.limpar_sobras` do ciclo seguinte apaga o que ficou em `<trabalho>/qa/`."""
    dados = Path(locais().dir_dados)
    try:
        _substituir(pasta / PASTA_DOS_TESTES, dados / PASTA_DA_SUITE / pendente.chave, shutil.copytree)
        _substituir(pasta, dados / PASTA_DAS_RODADAS / pasta.parent.name, shutil.move)
    except OSError as erro:
        log.warning("a pasta do teste de %s não foi arquivada: %s", pendente.chave, erro)


def _substituir(origem: Path, destino: Path, levar) -> None:
    """`levar(origem, destino)` depois de apagar o destino; sem a origem, levanta `FileNotFoundError`."""
    if not origem.is_dir():
        raise FileNotFoundError(origem)
    shutil.rmtree(destino, ignore_errors=True)
    destino.parent.mkdir(parents=True, exist_ok=True)
    levar(str(origem), str(destino))
```

`pasta.parent.name` é o nome da rodada: a pasta do teste é `<trabalho>/qa/<rodada>/teste`
(`NomeDaRodada.pasta_do_teste`).

- [ ] **Step 4: Rode a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check revisor_ia/etapa_teste_usuario.py tests/test_etapa_teste_usuario.py`
Expected: PASS, ruff sem erro.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/etapa_teste_usuario.py tests/test_etapa_teste_usuario.py
git commit -m "teste de usuário: a suíte do chamado e as evidências da rodada ficam guardadas na pasta de dados

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: `EtapaTesteUsuario` liga a bancada, a publicação e o arquivo

**Files:**
- Modify: `revisor_ia/etapa_teste_usuario.py`
- Modify: `tests/conftest.py` (fake `BancadaFalsa`)
- Test: `tests/test_etapa_teste_usuario.py`

- [ ] **Step 1: Crie o fake da bancada**

No fim de `tests/conftest.py`:

```python
class BancadaFalsa:
    """No lugar de `bancada.Bancada`: devolve o `TesteDaRodada` dado, ou levanta `erro`; grava as rodadas."""

    def __init__(self, teste=None, erro=None):
        self.teste = teste
        self.erro = erro
        self.rodadas = []

    def testar(self, rodada):
        self.rodadas.append(rodada)
        if self.erro:
            raise self.erro
        return self.teste
```

- [ ] **Step 2: Escreva os testes que falham**

Em `tests/test_etapa_teste_usuario.py`, acrescente `BancadaFalsa` ao import do `conftest` e, aos imports do
pacote, `from revisor_ia import etapa_teste_usuario`, `from revisor_ia.agente import LimiteUso`,
`from revisor_ia.erp_qa import Infra` e `EtapaTesteUsuario` (de `revisor_ia.etapa_teste_usuario`). No fim:

```python
def etapa(destino, bancada):
    return EtapaTesteUsuario(bancada, PublicacaoDoTeste(config_qa(), destino))


def test_roda_a_bancada_publica_e_arquiva(base, destino):
    bancada = BancadaFalsa(teste_da_rodada(base, saida_teste(), saida_teste()))
    rodada = rodada_de_teste()
    veredito = etapa(destino, bancada)(rodada)
    assert bancada.rodadas == [rodada] and veredito.resultado == ResultadoTeste.TESTE_OK
    assert (Path(locais().dir_dados) / "suite" / "PROJ-1" / "c01.spec.ts").is_file()


def test_retomada_devolve_o_gravado_sem_testar_de_novo(tmp_path, destino):
    PublicacaoDoTeste(config_qa(), destino).publicar(rodada_de_teste(), teste_da_rodada(tmp_path, saida_teste()))
    comentarios = len(destino.jira.comentarios)
    bancada = BancadaFalsa(erro=AssertionError("não devia testar"))
    veredito = etapa(destino, bancada)(rodada_de_teste())
    assert veredito.etapa == Etapa.TESTE_USUARIO and bancada.rodadas == []
    assert len(destino.jira.comentarios) == comentarios


def test_infra_avisa_o_banco_nao_devolvido_sobe_e_nao_grava(destino):
    infra = Infra("Could not transfer artifact")
    infra.aviso_banco = "ATENÇÃO: o banco do ERP NÃO voltou"
    with pytest.raises(Infra):
        etapa(destino, BancadaFalsa(erro=infra))(rodada_de_teste())
    assert "NÃO voltou" in textos_dos_comentarios(destino.jira)[0]
    assert destino.banco.teste_da_rodada(PENDENTE.chave, PENDENTE.data_transicao) is None


def test_limite_de_uso_sobe_sem_comentar_nem_gravar(destino):
    with pytest.raises(LimiteUso):
        etapa(destino, BancadaFalsa(erro=LimiteUso("limit reached")))(rodada_de_teste())
    assert destino.jira.comentarios == []
    assert destino.banco.teste_da_rodada(PENDENTE.chave, PENDENTE.data_transicao) is None


def test_a_etapa_nunca_transiciona_o_chamado():
    fonte = Path(etapa_teste_usuario.__file__).read_text(encoding="utf-8")
    assert "devolver(" not in fonte and "transicionar" not in fonte
```

- [ ] **Step 3: Rode e veja falhar**

Run: `.venv/bin/python -m pytest tests/test_etapa_teste_usuario.py -q`
Expected: FAIL com `ImportError: cannot import name 'EtapaTesteUsuario'`

- [ ] **Step 4: Implemente**

No fim de `revisor_ia/etapa_teste_usuario.py`, com os imports `from .bancada import Bancada` (junto de
`TesteDaRodada`) e `from .erp_qa import Infra`:

```python
class EtapaTesteUsuario:
    """O `rodada.ExecutorDeEtapa` do teste de usuário."""

    def __init__(self, bancada: Bancada, publicacao: PublicacaoDoTeste):
        self.bancada = bancada
        self.publicacao = publicacao

    def gravado(self, pendente: Pendente) -> Veredito | None:
        return self.publicacao.gravado(pendente)

    def __call__(self, rodada: Rodada) -> Veredito:
        gravado = self.gravado(rodada.pendente)
        if gravado:  # rodada retomada: o teste já foi publicado
            return gravado
        teste = self._testar(rodada)
        veredito = self.publicacao.publicar(rodada, teste)
        arquivar(teste.pasta, rodada.pendente)
        return veredito

    def _testar(self, rodada: Rodada) -> TesteDaRodada:
        """`Infra` sobe para o ciclo contar a tentativa; antes, o aviso de banco não devolvido, se houver."""
        try:
            return self.bancada.testar(rodada)
        except Infra as erro:
            self.publicacao.avisar_infra(rodada.pendente.chave, erro.aviso_banco)
            raise
```

O tipo de `bancada` é `Bancada`, e nos testes ele recebe a `BancadaFalsa`. Se o mypy reclamar no teste, anote o
parâmetro da função `etapa` do teste com `Any`.

- [ ] **Step 5: Rode a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check revisor_ia/etapa_teste_usuario.py tests && .venv/bin/mypy`
Expected: PASS; ruff e mypy sem erro novo.

- [ ] **Step 6: Commit**

```bash
git add revisor_ia/etapa_teste_usuario.py tests/conftest.py tests/test_etapa_teste_usuario.py
git commit -m "teste de usuário: a etapa roda a bancada, publica, arquiva e reaproveita o teste já gravado na retomada

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: o teste de usuário entra no ciclo

**Files:**
- Modify: `revisor_ia/etapa_teste_usuario.py` (`montar_etapa`)
- Modify: `revisor_ia/ciclo.py:98-101` (`etapas_padrao`)
- Modify: `revisor_ia/__main__.py:32-37` e `:75-89`
- Test: `tests/test_ciclo.py`, `tests/test_main.py`

- [ ] **Step 1: Escreva os testes que falham**

Em `tests/test_ciclo.py`, acrescente `config_qa` ao import do `conftest` e, no fim:

```python
def test_etapas_padrao_so_a_revisao_com_o_teste_desligado():
    assert ciclo_modulo.etapas_padrao(config_teste(), None, None) == (Etapa.REVISAO,)


def test_etapas_padrao_revisao_e_depois_o_teste_com_ele_ligado():
    assert ciclo_modulo.etapas_padrao(config_qa(), None, None) == (Etapa.REVISAO, Etapa.TESTE_USUARIO)
```

Se `config_teste` não estiver importado em `test_ciclo.py`, importe-o também.

Em `tests/test_main.py`, acrescente `from conftest import config_qa` (junto de `config_teste`),
`from revisor_ia.banco import Banco` e `from revisor_ia.etapa_teste_usuario import EtapaTesteUsuario`. No fim:

```python
def test_sem_o_teste_so_a_revisao_tem_executor():
    assert set(principal.executores(config_teste(), Banco(":memory:"), None, None)) == {Etapa.REVISAO}


def test_com_o_teste_ligado_a_etapa_de_teste_tem_executor(tmp_path):
    executores = principal.executores(config_qa(), Banco(":memory:"), None, None)
    assert isinstance(executores[Etapa.TESTE_USUARIO], EtapaTesteUsuario)
```

- [ ] **Step 2: Rode e veja falhar**

Run: `.venv/bin/python -m pytest tests/test_ciclo.py tests/test_main.py -q -k "etapas_padrao or executor"`
Expected: FAIL. `etapas_padrao` devolve só `(Etapa.REVISAO,)`, e `executores[Etapa.TESTE_USUARIO]` levanta
`KeyError`.

- [ ] **Step 3: Implemente**

Em `revisor_ia/etapa_teste_usuario.py`, acrescente `from . import preparador` e `recursos_padrao` ao import de
`.bancada`, e no fim:

```python
def montar_etapa(config: Configuracao, banco: Banco, jira, git: preparador.Git) -> EtapaTesteUsuario:
    """A etapa com os recursos de verdade: Docker, MySQL do ERP, janelas (se ligadas) e o SQLite do serviço."""
    bancada = Bancada(config, recursos_padrao(config, git, banco))
    return EtapaTesteUsuario(bancada, PublicacaoDoTeste(config, Destino(jira, banco)))
```

Em `revisor_ia/ciclo.py`:

```python
def etapas_padrao(config, chamado, preparo) -> tuple[Etapa, ...]:
    """Quais etapas rodam na rodada. Ponto de troca do classificador (fase 4): hoje, a revisão e, com o teste de
    usuário ligado, ele depois dela."""
    if config.teste_usuario:
        return (Etapa.REVISAO, Etapa.TESTE_USUARIO)
    return (Etapa.REVISAO,)
```

Em `revisor_ia/__main__.py`, importe `from .devolucao_pendente import devolucao_do_ciclo` e
`from .etapa_teste_usuario import montar_etapa`, e troque `executores`:

```python
def executores(config, banco, jira, git) -> dict[Etapa, ExecutorDeEtapa]:
    """As etapas da rodada, com o executor do `claude -p` que a configuração pede (com ou sem janela)."""
    executar = executor_de(config)
    revisao = EtapaRevisao(config, banco, jira, git, revisar=partial(revisar, executar=executar),
                           verificar=partial(verificar, executar=executar))
    if not config.teste_usuario:
        return {Etapa.REVISAO: revisao}
    return {Etapa.REVISAO: revisao, Etapa.TESTE_USUARIO: montar_etapa(config, banco, jira, git)}
```

Em `main`, depois de `ciclo = Ciclo(...)`:

```python
    devolver_pendentes = devolucao_do_ciclo(config, banco)
```

e, em `executar_ciclo`, antes de `preparador.garantir_clone`:

```python
                devolver_pendentes()  # rodada interrompida (Stop, crash) deixou o banco do ERP com a branch
```

`devolver_pendentes` roda antes de `Ciclo.executar` e também quando o serviço está bloqueado: devolver o banco é
sempre seguro, porque só apaga versões da branch acima da versão anotada.

- [ ] **Step 4: Rode a suíte**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check revisor_ia/ciclo.py revisor_ia/__main__.py revisor_ia/etapa_teste_usuario.py tests/test_ciclo.py tests/test_main.py && .venv/bin/mypy`
Expected: PASS; ruff e mypy sem erro novo. Se algum teste de `test_ciclo.py` usa `config_qa()` e monta o `Ciclo`
sem executor de `TESTE_USUARIO`, ele passa a falhar com "etapa sem executor": passe `classificar=lambda *_:
(Etapa.REVISAO,)` nele.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/ciclo.py revisor_ia/__main__.py revisor_ia/etapa_teste_usuario.py tests/test_ciclo.py tests/test_main.py
git commit -m "teste de usuário: com o teste ligado, toda rodada roda a revisão e depois o teste, e o ciclo devolve o banco pendente

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: docs

**Files:**
- Modify: `docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md`
- Modify: `docs/teste-usuario/README.md`
- Modify: `revisor_ia/CLAUDE.md`
- Modify: `tests/CLAUDE.md`

- [ ] **Step 1: Spec**

1. **Estado (linha 5):** "B1 a B4 na `main` em `9d3ec40` (PRs #11, #12, #13 e #16). B5 feita na branch
   `feature/teste-usuario-b5` (plano `docs/superpowers/plans/2026-12-17-teste-usuario-b5-etapa.md`). B6 sem plano."
2. **§3, `bancada.py`:** troque "O marcador fica na etapa (B5), em volta de `testar`." por "`Recursos.pendencia`
   anota a devolução do banco (B5)."
3. **§3, `etapa_teste_usuario.py` e `PublicacaoDoTeste`:** marque **Feito (B5).** Acrescente `avisar_infra`,
   `arquivar` e `montar_etapa`, e que `PublicacaoDoTeste(config, destino)` recebe `Destino(jira, banco)`.
4. **§3, `banco.py`:** marque **Feito (B5).** Troque o marcador por "tabela `devolucoes_pendentes`:
   `anotar_devolucao`, `devolucoes_pendentes` e `esquecer_devolucao`".
5. **§3:** acrescente a linha `revisor_ia/devolucao_pendente.py` (**Feito (B5)**): `PendenciaDaRodada`,
   `devolver_pendentes` e `devolucao_do_ciclo`, que roda no começo de todo ciclo, sob a trava.
6. **§3, `__main__.py`:** marque **Feito (B5)** e troque "Antes do primeiro ciclo" por "No começo de cada ciclo,
   sob a trava".
7. **§4, passo 2:** "**Marcador** gravado no SQLite por `banco_preparado`, logo depois do reset, com a master, as
   versões da branch e a versão inicial (B5)."
8. **§4, passo 6:** "Saindo de `banco_preparado`, o banco é devolvido e o marcador apagado. Se a devolução é
   interrompida, o marcador fica."
9. **§4, veredito:** troque pela regra da Decisão 3 deste plano.
10. **§5, linha `Infra`:** "A etapa comenta só o aviso de banco não devolvido (`avisar_infra`) e sobe `Infra`, sem
    gravar."
11. **§5, Stop ou crash:** troque "Se houver o marcador, a devolução do `.137` roda antes do primeiro ciclo." por
    "Se houver marcador, `devolver_pendentes` devolve o banco no começo do ciclo; se falhar, o marcador fica e o
    log diz o que corrigir."
12. **§6, risco 3:** troque "A B5 junta ... (com `None`, não publica)." por "`log_do_erp.credenciais_do_teste`
    junta essas credenciais às do serviço em `log_publicavel` e `publicar_teste_usuario`; sem o `settings.xml`
    legível, nada se publica (B5)."
13. **§8:** B4 "na main (#16)"; B5 "feita na `feature/teste-usuario-b5`".

- [ ] **Step 2: `docs/teste-usuario/README.md`**

1. Título da seção "Parte B": "B1–B5 feitas, falta a B6".
2. Linha B5 da tabela: acrescente ": feita".
3. "Pendências conhecidas", primeiro item: troque por "**Recuperação depois de Stop/crash:** pronta. A etapa de
   teste reaproveita o teste gravado (`gravado`) e o ciclo devolve o banco que uma rodada interrompida deixou
   (`devolucao_pendente.py`)."
4. Linha "Planos": acrescente `docs/superpowers/plans/2026-12-17-teste-usuario-b5-etapa.md` (B5, feita).

- [ ] **Step 3: `revisor_ia/CLAUDE.md`**

1. Fluxo, item 4, `teste_usuario`: "→ `etapa_teste_usuario.py`: `bancada.py` roda o teste,
   `PublicacaoDoTeste` publica (`publicador_teste.py`) e grava, `arquivar` guarda a suíte e as evidências."
2. Tabela "Onde fica cada coisa", acrescente:
   - `| o teste de usuário como etapa da rodada | etapa_teste_usuario.py |`
   - `| devolução do banco do ERP depois de um crash | devolucao_pendente.py |`
3. Invariantes, acrescente: "- `banco_preparado` anota a devolução do banco antes de entregar o preparo e só a
   apaga depois de devolver: não mexa no banco do ERP fora dele."

- [ ] **Step 4: `tests/CLAUDE.md`**

Na tabela do `conftest.py`, acrescente:

- `| settings.xml do Maven | `SETTINGS_MAVEN_TESTE` (já em `CONFIG_PADRAO`; senha `maven-segredo-1`) |`
- `| bancada do teste de usuário | `BancadaFalsa(teste, erro)` no lugar de `Bancada` |`

- [ ] **Step 5: Checagem final**

Run:

```bash
.venv/bin/ruff check .
.venv/bin/mypy
.venv/bin/python -m pytest -q
```

Expected: pytest PASS. Em ruff e mypy, nenhum erro nos arquivos deste plano; os antigos continuam iguais aos da
`main`. Para comparar, rode `git stash && .venv/bin/ruff check . | tail -1 && git stash pop`.

- [ ] **Step 6: Commit**

```bash
git add docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md docs/teste-usuario/README.md revisor_ia/CLAUDE.md tests/CLAUDE.md
git commit -m "docs: spec, README e guias registram a B5 feita e o marcador dentro do preparo do banco

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Conferência manual (depois da B6)

A B5 liga a etapa, mas o teste real só roda com a máquina pronta (B6). Quando a B6 estiver pronta:

1. Rode com `REVISOR_SOMBRA=true`, `REVISOR_DEVOLVER=false`, `REVISOR_TESTE_USUARIO=true` e uma chave em
   `REVISOR_SO_CHAVES`.
2. Com o tester admin no ar, pare o serviço pelo Stop do PyCharm.
3. Confira em `devolucoes_pendentes` (SQLite em `<base>/dados/revisor.sqlite`) a linha da rodada.
4. Execute de novo e veja no log "banco do ERP devolvido depois da rodada interrompida" e a linha sumir.
