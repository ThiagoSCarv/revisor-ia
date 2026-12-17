# Teste de usuário B6: preparo da máquina e checagem do ambiente na partida — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O Cauã roda `scripts/preparar-maquina.ps1` uma vez, preenche o `revisor.env` e clica em Executar. Se
faltar o Docker, uma imagem ou o `REVISOR_DIR_BASE` (com o teste ligado), o serviço não sobe: ele sai com
`CODIGO_CONFIGURACAO_INVALIDA` e diz no log o que falta e como resolver.

**Architecture:**

- `config.na_maquina(lugar)` (novo): a regra "rodando direto na máquina", que hoje fica dentro de
  `erp_qa._pasta_no_host`. Passa a ser usada pelos dois.
- `revisor_ia/garantir.py` (novo): `faltas_do_ambiente(config, lugar, docker) -> list[str]` e
  `exigir_ambiente(...)`, que levanta `ConfiguracaoInvalida`. Pergunta ao Docker por `erp_qa.Docker.tentar`, que
  nunca levanta. `__main__.main` chama `exigir_ambiente` depois de `criar_pastas`, só com `config.ativo`.
- `scripts/preparar-maquina.ps1` (novo): confere Git e Docker, monta as 4 imagens com os nomes de `config.py` e
  cria os volumes `revisor-maven` e `revisor-node`. Nunca pede nem grava credencial.
- README: a seção "Rodar pelo PyCharm" passa a ser 1. preparar a máquina, 2. `revisor.env`, 3. Executar, com os
  mesmos comandos para o Linux.

**Tech Stack:** Python 3.12 (biblioteca padrão), pytest, PowerShell 5.1 (Windows PowerShell, que já vem no
Windows). Nenhuma dependência nova.

**Spec:** `docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md`:

- seção 3, "Preparo da máquina";
- seção 8, linha B6.

**O que muda em relação à spec (registrar na Task 6):**

1. A assinatura é `faltas_do_ambiente(config, lugar, docker)`, não `garantir_ambiente(executar=subprocess.run)`. O
   `Docker` de `erp_qa.py` já tem o ambiente mínimo do Windows, o timeout e o tratamento de `docker` ausente. Nos
   testes, ele recebe o `DockerFalso` do `conftest.py`.
2. A pasta de catálogos não entra no `garantir`: `Configuracao.exigir_catalogos()` já recusa a partida sem ela.
3. Sem o teste ligado, só a imagem `revisor-ia-agente` é exigida. As outras três só servem ao teste.

---

## Antes de começar

- Branch: `feature/teste-usuario-b6`, que já existe, a partir de `main` (`824d16b`), com o commit da spec
  (`b521fe5`):

```bash
git switch feature/teste-usuario-b6
```

- Leia `CLAUDE.md`, `revisor_ia/CLAUDE.md` e `tests/CLAUDE.md`. Valem TDD e object calisthenics:
  - um nível de indentação por função;
  - sem `else`;
  - função com até 15 linhas e classe com até 50;
  - nomes por extenso.
- Comandos de checagem, rodados do diretório do repo:

```bash
.venv/bin/ruff check revisor_ia tests
.venv/bin/mypy
.venv/bin/python -m pytest -q
```

- O `ruff` e o `mypy` acusam erros antigos em outros arquivos. Os arquivos deste plano precisam ficar sem erro; os
  outros não se corrigem aqui.
- Nenhum teste chama o Docker de verdade. Use o `DockerFalso` do `conftest.py`: ele responde pelo começo da linha
  sem o `"docker"`, e o que não estiver em `respostas` responde `(0, "", "")`.
- Arquivos novos ou alterados só com `Read`/`Edit`/`Write`, nunca `sed -i`, heredoc ou `cat >`.

---

### Task 1: `config.na_maquina`, a regra "rodando direto na máquina"

**Files:**
- Modify: `revisor_ia/config.py` (depois de `locais`)
- Modify: `revisor_ia/erp_qa.py:296-301` (`_pasta_no_host`)
- Test: `tests/test_config.py`

- [ ] **Step 1: Escrever o teste que falha**

No fim de `tests/test_config.py` (acrescente `na_maquina` ao import de `revisor_ia.config` que já existe):

```python
def test_na_maquina_so_com_a_base_definida():
    assert na_maquina(locais({"REVISOR_DIR_BASE": "/srv/revisor"})) is True
    assert na_maquina(locais({})) is False
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_config.py::test_na_maquina_so_com_a_base_definida -q`
Expected: FAIL com `ImportError: cannot import name 'na_maquina'`.

- [ ] **Step 3: Implementar**

Em `revisor_ia/config.py`, logo depois de `locais`:

```python
def na_maquina(lugar: Locais) -> bool:
    """Com `REVISOR_DIR_BASE`, a pasta de trabalho é um caminho do host, que o `docker run -v` consegue montar; no
    modo container, ela é o volume `revisor-trabalho`."""
    return lugar.origem_trabalho == lugar.dir_trabalho
```

Em `revisor_ia/erp_qa.py`, importe `na_maquina` de `.config` e troque o corpo de `_pasta_no_host`:

```python
def _pasta_no_host(rodada: NomeDaRodada) -> str:
    """Só no modo PyCharm a pasta de trabalho é um caminho do host, que o `docker run -v` consegue montar."""
    lugar = locais()
    if not na_maquina(lugar):
        raise Infra(MSG_SEM_BASE)
    return rodada.pasta_do_erp(lugar.dir_trabalho)
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_config.py tests/test_erp_qa.py -q`
Expected: PASS. Os testes de `erp_qa` sem `REVISOR_DIR_BASE` continuam subindo `Infra` com `MSG_SEM_BASE`.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/config.py revisor_ia/erp_qa.py tests/test_config.py
git commit -m "refatoração: a regra de rodar direto na máquina fica em config.na_maquina

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: `garantir.py`: o que falta na máquina

**Files:**
- Create: `revisor_ia/garantir.py`
- Test: `tests/test_garantir.py`

- [ ] **Step 1: Escrever os testes que falham**

`tests/test_garantir.py`:

```python
import pytest
from conftest import DockerFalso, config_qa, config_teste

from revisor_ia.config import (
    IMAGEM_AGENTE,
    IMAGEM_ERP_QA,
    IMAGEM_SAIDA_QA,
    IMAGEM_TESTER,
    ConfiguracaoInvalida,
    locais,
)
from revisor_ia.erp_qa import Docker
from revisor_ia.garantir import FALTA_DIR_BASE, FALTA_DOCKER, exigir_ambiente, faltas_do_ambiente

NA_MAQUINA = locais({"REVISOR_DIR_BASE": "/srv/revisor"})
NO_CONTAINER = locais({})
SEM_IMAGEM = (1, "", "Error: No such image")


def sem_as_imagens(*imagens):
    return {("image", "inspect", "--format", "{{.Id}}", imagem): SEM_IMAGEM for imagem in imagens}


def test_maquina_pronta_para_a_revisao_nao_tem_falta():
    docker = DockerFalso()
    assert faltas_do_ambiente(config_teste(), NO_CONTAINER, Docker(docker)) == []
    assert docker.resumo() == ["version --format", "image inspect"]


def test_maquina_pronta_para_o_teste_confere_as_quatro_imagens():
    docker = DockerFalso()
    assert faltas_do_ambiente(config_qa(), NA_MAQUINA, Docker(docker)) == []
    assert [linha[-1] for linha in docker.linhas()[1:]] == [IMAGEM_AGENTE, IMAGEM_TESTER, IMAGEM_ERP_QA,
                                                             IMAGEM_SAIDA_QA]


def test_sem_o_teste_as_imagens_do_teste_nao_sao_exigidas():
    docker = DockerFalso(sem_as_imagens(IMAGEM_TESTER, IMAGEM_ERP_QA, IMAGEM_SAIDA_QA))
    assert faltas_do_ambiente(config_teste(), NO_CONTAINER, Docker(docker)) == []


def test_cada_imagem_que_falta_vira_uma_frase_com_o_que_fazer():
    docker = DockerFalso(sem_as_imagens(IMAGEM_TESTER, IMAGEM_SAIDA_QA))
    faltas = faltas_do_ambiente(config_qa(), NA_MAQUINA, Docker(docker))
    assert len(faltas) == 2
    assert IMAGEM_TESTER in faltas[0] and IMAGEM_SAIDA_QA in faltas[1]
    assert all("preparar-maquina.ps1" in falta for falta in faltas)


@pytest.mark.parametrize("resposta", [(1, "", "Cannot connect to the Docker daemon"), FileNotFoundError("docker")])
def test_docker_parado_ou_ausente_e_uma_falta_so_e_as_imagens_nem_sao_conferidas(resposta):
    docker = DockerFalso({("version",): resposta})
    assert faltas_do_ambiente(config_qa(), NA_MAQUINA, Docker(docker)) == [FALTA_DOCKER]
    assert docker.resumo() == ["version --format"]


def test_teste_ligado_no_modo_container_e_falta():
    faltas = faltas_do_ambiente(config_qa(), NO_CONTAINER, Docker(DockerFalso()))
    assert faltas == [FALTA_DIR_BASE]


def test_sem_o_teste_o_modo_container_nao_e_falta():
    assert faltas_do_ambiente(config_teste(), NO_CONTAINER, Docker(DockerFalso())) == []


def test_exigir_junta_as_faltas_numa_configuracao_invalida():
    docker = DockerFalso(sem_as_imagens(IMAGEM_AGENTE))
    with pytest.raises(ConfiguracaoInvalida) as erro:
        exigir_ambiente(config_qa(), NO_CONTAINER, Docker(docker))
    assert FALTA_DIR_BASE in str(erro.value) and IMAGEM_AGENTE in str(erro.value)


def test_exigir_com_a_maquina_pronta_nao_levanta():
    exigir_ambiente(config_qa(), NA_MAQUINA, Docker(DockerFalso()))
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_garantir.py -q`
Expected: FAIL com `ModuleNotFoundError: No module named 'revisor_ia.garantir'`.

- [ ] **Step 3: Implementar**

`revisor_ia/garantir.py`:

```python
"""Na partida, o que a máquina precisa ter para as etapas ligadas: o Docker no ar, as imagens e, com o teste de
usuário, a pasta da máquina (`REVISOR_DIR_BASE`)."""

import subprocess

from .config import (
    IMAGEM_AGENTE,
    IMAGEM_ERP_QA,
    IMAGEM_SAIDA_QA,
    IMAGEM_TESTER,
    Configuracao,
    ConfiguracaoInvalida,
    Locais,
    na_maquina,
)
from .erp_qa import Docker

IMAGENS_DA_REVISAO = (IMAGEM_AGENTE,)
IMAGENS_DO_TESTE = (IMAGEM_TESTER, IMAGEM_ERP_QA, IMAGEM_SAIDA_QA)
COMO_PREPARAR = 'rode scripts/preparar-maquina.ps1 (no Linux, os comandos da seção "Rodar pelo PyCharm" do README)'
FALTA_DOCKER = "o Docker não respondeu a `docker version`: abra o Docker Desktop (no Linux, suba o serviço docker)"
FALTA_DIR_BASE = ("REVISOR_DIR_BASE está vazio e REVISOR_TESTE_USUARIO=true: o teste de usuário só roda direto "
                  "na máquina (PyCharm), não pelo docker compose")


def faltas_do_ambiente(config: Configuracao, lugar: Locais, docker: Docker) -> list[str]:
    """Uma frase por falta, com o que fazer; vazia se a máquina está pronta."""
    return _faltas_da_pasta(config, lugar) + _faltas_do_docker(config, docker)


def exigir_ambiente(config: Configuracao, lugar: Locais, docker: Docker) -> None:
    faltas = faltas_do_ambiente(config, lugar, docker)
    if faltas:
        raise ConfiguracaoInvalida("a máquina não está pronta: " + "; ".join(faltas))


def _faltas_da_pasta(config: Configuracao, lugar: Locais) -> list[str]:
    if config.teste_usuario and not na_maquina(lugar):
        return [FALTA_DIR_BASE]
    return []


def _faltas_do_docker(config: Configuracao, docker: Docker) -> list[str]:
    """Com o Docker parado, conferir imagem só repetiria a mesma falta."""
    if not _deu_certo(docker.tentar(["docker", "version", "--format", "{{.Server.Version}}"])):
        return [FALTA_DOCKER]
    return [f"falta a imagem {imagem}: {COMO_PREPARAR}" for imagem in _imagens(config) if not _existe(docker, imagem)]


def _imagens(config: Configuracao) -> tuple[str, ...]:
    if config.teste_usuario:
        return IMAGENS_DA_REVISAO + IMAGENS_DO_TESTE
    return IMAGENS_DA_REVISAO


def _existe(docker: Docker, imagem: str) -> bool:
    return _deu_certo(docker.tentar(["docker", "image", "inspect", "--format", "{{.Id}}", imagem]))


def _deu_certo(resultado: subprocess.CompletedProcess[str] | None) -> bool:
    return resultado is not None and resultado.returncode == 0
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_garantir.py -q && .venv/bin/ruff check revisor_ia/garantir.py tests/test_garantir.py && .venv/bin/mypy`
Expected: PASS, e o `ruff` sem erro nos dois arquivos. No `mypy`, nenhum erro novo em `revisor_ia/garantir.py`.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/garantir.py tests/test_garantir.py
git commit -m "teste de usuário: a partida diz o que falta na máquina (Docker, imagens e pasta da máquina)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: `main` recusa a partida com a máquina incompleta

**Files:**
- Modify: `revisor_ia/__main__.py` (imports e `main`)
- Test: `tests/test_main.py`

- [ ] **Step 1: Escrever os testes que falham**

No fim de `tests/test_main.py` (acrescente `import pytest`, `from conftest import DockerFalso` e
`from revisor_ia import erp_qa` aos imports):

```python
AMBIENTE_SO_REVISAO = {
    "CLAUDE_CODE_OAUTH_TOKEN": "a", "REVISOR_JIRA_URL": "https://jira.teste", "REVISOR_JIRA_EMAIL": "e",
    "REVISOR_JIRA_TOKEN": "b", "REVISOR_BITBUCKET_TOKEN": "c", "REVISOR_REPO_URL": "https://repo.teste/x.git",
    "REVISOR_PROJETO": "PROJ", "REVISOR_ATIVO": "true",
}


class PassouDaPartida(Exception):
    pass


def _ligado_com_docker(monkeypatch, docker):
    for nome, valor in AMBIENTE_SO_REVISAO.items():
        monkeypatch.setenv(nome, valor)
    for nome in ("ANTHROPIC_API_KEY", "REVISOR_TESTE_USUARIO"):
        monkeypatch.delenv(nome, raising=False)
    monkeypatch.setattr(principal, "Docker", lambda: erp_qa.Docker(docker))
    monkeypatch.setattr(principal.signal, "signal", lambda *_: None)

    def passou(*_):
        raise PassouDaPartida

    monkeypatch.setattr(principal.preparador, "ambiente_git", passou)


def test_main_ligado_com_o_docker_parado_devolve_2_antes_de_montar_o_servico(monkeypatch):
    _ligado_com_docker(monkeypatch, DockerFalso({("version",): (1, "", "Cannot connect to the Docker daemon")}))
    assert principal.main() == CODIGO_CONFIGURACAO_INVALIDA


def test_main_ligado_com_a_maquina_pronta_segue_para_o_servico(monkeypatch):
    _ligado_com_docker(monkeypatch, DockerFalso())
    with pytest.raises(PassouDaPartida):
        principal.main()


def test_main_desligado_nao_pergunta_ao_docker(monkeypatch):
    monkeypatch.setenv("REVISOR_ATIVO", "false")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    docker = DockerFalso()
    monkeypatch.setattr(principal, "Docker", lambda: erp_qa.Docker(docker))
    monkeypatch.setattr(principal.signal, "signal", lambda *_: None)
    monkeypatch.setattr(principal, "laco", lambda *_: None)
    assert principal.main() == 0
    assert docker.chamadas == []
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_main.py -q`
Expected: FAIL. `monkeypatch.setattr(principal, "Docker", ...)` falha com `AttributeError: ... has no attribute
'Docker'`.

- [ ] **Step 3: Implementar**

Em `revisor_ia/__main__.py`, nos imports:

```python
from .erp_qa import Docker
from .garantir import exigir_ambiente
```

E no `try` de `main`, depois de `criar_pastas()`:

```python
        lugar = locais()
        criar_pastas()
        if config.ativo:
            exigir_ambiente(config, lugar, Docker())
```

O `except ConfiguracaoInvalida` que já existe loga `configuração inválida: a máquina não está pronta: ...` e
devolve `CODIGO_CONFIGURACAO_INVALIDA`.

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest -q && .venv/bin/ruff check revisor_ia/__main__.py tests/test_main.py`
Expected: suíte inteira PASS. Os testes antigos de `test_main.py` que ligam o serviço param antes, em
`exigir_credenciais*` ou `exigir_catalogos`, e não chegam ao Docker.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/__main__.py tests/test_main.py
git commit -m "teste de usuário: o serviço não sobe com a máquina incompleta e diz o que falta

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: `scripts/preparar-maquina.ps1`

**Files:**
- Create: `scripts/preparar-maquina.ps1`
- Test: `tests/test_artefatos.py`

- [ ] **Step 1: Escrever os testes que falham**

No fim de `tests/test_artefatos.py` (acrescente `import codecs` e os imports abaixo):

```python
from revisor_ia.config import IMAGEM_AGENTE, IMAGEM_ERP_QA, IMAGEM_SAIDA_QA, IMAGEM_TESTER
from revisor_ia.erp_qa import VOLUME_MAVEN, VOLUME_NODE
from revisor_ia.garantir import IMAGENS_DA_REVISAO, IMAGENS_DO_TESTE

PREPARO = RAIZ / "scripts/preparar-maquina.ps1"
PASTA_DA_IMAGEM = {IMAGEM_AGENTE: "agente", IMAGEM_TESTER: "tester", IMAGEM_ERP_QA: "erp-qa",
                   IMAGEM_SAIDA_QA: "saida-qa"}


def _versao_do_claude_no_ci():
    texto = (RAIZ / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    return re.search(r"CLAUDE_CODE_VERSAO: .*'(\d+\.\d+\.\d+)'", texto).group(1)


def test_preparo_monta_cada_imagem_que_a_partida_confere():
    texto = PREPARO.read_text(encoding="utf-8-sig")
    assert set(PASTA_DA_IMAGEM) == set(IMAGENS_DA_REVISAO + IMAGENS_DO_TESTE)
    for imagem, pasta in PASTA_DA_IMAGEM.items():
        assert f"'{imagem}'" in texto and f"'{pasta}'" in texto
        assert (RAIZ / pasta / "Dockerfile").is_file()


def test_preparo_cria_os_volumes_do_erp_e_usa_a_versao_do_claude_do_ci():
    texto = PREPARO.read_text(encoding="utf-8-sig")
    assert f"'{VOLUME_MAVEN}'" in texto and f"'{VOLUME_NODE}'" in texto
    assert f"$ClaudeCodeVersao = '{_versao_do_claude_no_ci()}'" in texto


def test_preparo_nunca_pede_nem_grava_credencial():
    texto = PREPARO.read_text(encoding="utf-8-sig")
    assert not SENHA_COM_VALOR.search(texto)
    for comando in ("Read-Host", "Get-Credential", "Get-Content", "Set-Content", "Out-File", "Add-Content"):
        assert comando not in texto


def test_preparo_para_no_primeiro_erro_e_tem_bom_para_o_windows_powershell():
    """O Windows PowerShell 5.1 lê .ps1 sem BOM como ANSI: os acentos das mensagens virariam lixo."""
    assert PREPARO.read_bytes().startswith(codecs.BOM_UTF8)
    texto = PREPARO.read_text(encoding="utf-8-sig")
    assert "$ErrorActionPreference = 'Stop'" in texto
    assert texto.count("$LASTEXITCODE -ne 0") >= 2  # o `docker version` e o `docker` de cada passo
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_artefatos.py -q -k preparo`
Expected: FAIL com `FileNotFoundError` em `scripts/preparar-maquina.ps1`.

- [ ] **Step 3: Implementar**

Crie `scripts/preparar-maquina.ps1` com o `Write`. **O conteúdo começa com o caractere U+FEFF (BOM)**, colado antes
do `#` da primeira linha. Sem ele, o último teste falha.

```powershell
# Prepara esta máquina para rodar o revisor pelo PyCharm: confere o Git e o Docker, monta as quatro imagens e cria
# os volumes de cache do ERP. Rode de novo depois de atualizar o repositório: o cache do Docker deixa rápido.
# Nunca pede nem grava credencial: o revisor.env é preenchido à mão (README, seção "Rodar pelo PyCharm").
#
# Uso, numa janela do PowerShell na pasta do projeto:
#   powershell -ExecutionPolicy Bypass -File scripts\preparar-maquina.ps1
param(
    [string]$ClaudeCodeVersao = '2.1.346'
)
$ErrorActionPreference = 'Stop'
$raiz = Split-Path -Parent $PSScriptRoot

function Exigir-Comando([string]$nome, [string]$comoInstalar) {
    if (-not (Get-Command $nome -ErrorAction SilentlyContinue)) {
        throw "Falta o ${nome}: $comoInstalar"
    }
}

function Rodar-Docker([string]$descricao, [string[]]$argumentos) {
    Write-Host "==> $descricao"
    & docker @argumentos
    if ($LASTEXITCODE -ne 0) {
        throw "Falhou: docker $($argumentos -join ' ')"
    }
}

function Montar-Imagem([string]$imagem, [string]$pasta, [string[]]$extras) {
    Rodar-Docker "imagem $imagem" (@('build', '-t', $imagem) + $extras + @((Join-Path $raiz $pasta)))
}

Exigir-Comando 'git' 'instale o Git for Windows (https://git-scm.com/download/win)'
Exigir-Comando 'docker' 'instale o Docker Desktop (https://www.docker.com/products/docker-desktop/)'
& docker version --format '{{.Server.Version}}' | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw 'O Docker não respondeu: abra o Docker Desktop, espere ele ficar pronto e rode de novo'
}

$versao = @('--build-arg', "CLAUDE_CODE_VERSAO=$ClaudeCodeVersao")
Montar-Imagem 'revisor-ia-agente:fase1' 'agente' $versao
Montar-Imagem 'revisor-ia-tester:fase1' 'tester' $versao
Montar-Imagem 'revisor-ia-erp-qa:fase1' 'erp-qa' @()
Montar-Imagem 'revisor-ia-saida-qa:fase1' 'saida-qa' @()
Rodar-Docker 'volume do cache do Maven' @('volume', 'create', 'revisor-maven')
Rodar-Docker 'volume do cache do npm' @('volume', 'create', 'revisor-node')

Write-Host ''
Write-Host 'Máquina pronta. Agora preencha o revisor.env e clique em Executar no PyCharm.'
```

Notas para quem implementa:

- `docker volume create` com um nome que já existe devolve 0. Rodar o script de novo é seguro.
- `throw` com `$ErrorActionPreference = 'Stop'` encerra o script com código 1.
- `${nome}:` usa chaves porque `$nome:` seria lido como variável com escopo.

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_artefatos.py -q && .venv/bin/ruff check tests/test_artefatos.py`
Expected: PASS.

Se o `pwsh` estiver instalado, confira também a sintaxe (nesta máquina Linux ele não está, e o passo pode ficar
para o Cauã no Windows):

```bash
pwsh -NoProfile -Command '$null = [System.Management.Automation.Language.Parser]::ParseFile("scripts/preparar-maquina.ps1", [ref]$null, [ref]$erros); $erros'
```

Expected: nenhuma linha de erro.

- [ ] **Step 5: Commit**

```bash
git add scripts/preparar-maquina.ps1 tests/test_artefatos.py
git commit -m "ferramentas: preparar-maquina.ps1 monta as quatro imagens e os volumes do ERP sem tocar em credencial

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: README: preparar, preencher e executar

**Files:**
- Modify: `README.md` (seções "Rodar pelo PyCharm" e "Teste de usuário (em construção)")
- Modify: `revisor.env.exemplo` (comentário de `REVISOR_TESTE_USUARIO`)
- Test: `tests/test_artefatos.py`

- [ ] **Step 1: Escrever o teste que falha**

No fim de `tests/test_artefatos.py`:

```python
def test_readme_lista_para_o_linux_os_mesmos_passos_do_preparo():
    texto = (RAIZ / "README.md").read_text(encoding="utf-8")
    for imagem, pasta in PASTA_DA_IMAGEM.items():
        assert re.search(rf"^\s*docker build -t {re.escape(imagem)} .*\b{pasta}$", texto, re.MULTILINE), imagem
    assert f"CLAUDE_CODE_VERSAO={_versao_do_claude_no_ci()}" in texto
    for volume in (VOLUME_MAVEN, VOLUME_NODE):
        assert f"docker volume create {volume}" in texto
    assert "Deixe-a em `false` até a B6" not in texto
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_artefatos.py::test_readme_lista_para_o_linux_os_mesmos_passos_do_preparo -q`
Expected: FAIL na imagem `revisor-ia-tester:fase1`. O README só mostra o `docker build` do agente.

- [ ] **Step 3: Reescrever a seção "Rodar pelo PyCharm"**

Troque a seção inteira, do título até antes de `## Teste de usuário (em construção)`, por:

````markdown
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
````

- [ ] **Step 4: Atualizar a seção "Teste de usuário (em construção)"**

Troque o título por `## Teste de usuário` e a lista "Parte A / Parte B" por:

```markdown
- **Parte A** (orquestrador: banco, migração, anexos, relatório, PyCharm): pronta.
- **Parte B** (janelas, ERP em container, planejador e testers, ligação no ciclo, preparo da máquina): pronta. Com
  `REVISOR_TESTE_USUARIO=false`, o revisor funciona como antes. Antes do primeiro teste real, veja as pendências
  da seção 9 da spec (`docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md`).
```

Na linha `Planos: ...` do fim da seção, troque por:
`Spec da Parte B: docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md. Planos: docs/superpowers/plans/.`

- [ ] **Step 5: Atualizar o `revisor.env.exemplo`**

Acima de `REVISOR_TESTE_USUARIO=false`, acrescente:

```
# true: depois da revisão, testa a tarefa como usuário (só com REVISOR_DIR_BASE; prepare a máquina antes, README).
```

- [ ] **Step 6: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_artefatos.py -q`
Expected: PASS, incluindo `test_exemplo_de_ambiente_nao_tem_valor_de_credencial_e_vem_seguro`.

- [ ] **Step 7: Commit**

```bash
git add README.md revisor.env.exemplo tests/test_artefatos.py
git commit -m "docs: README leva do preparo da máquina ao primeiro teste de usuário, no Windows e no Linux

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: spec, guia e CLAUDE.md registram a B6 feita

**Files:**
- Modify: `docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md` (cabeçalho "Estado", seção 3 "Preparo da
  máquina", seção 8)
- Modify: `docs/teste-usuario/README.md` (cabeçalho, tabela da Parte B, "Nada roda de verdade até a B6")
- Modify: `CLAUDE.md` (linha "Teste de usuário (em construção, parte B pendente)")

- [ ] **Step 1: Spec**

- Estado: "B1 a B5 na `main` ... B6 feita na branch `feature/teste-usuario-b6` (plano
  `docs/superpowers/plans/2026-12-17-teste-usuario-b6-maquina.md`)."
- Seção 3, "Preparo da máquina", primeiro item, troque por:

```markdown
- `revisor_ia/garantir.py`: **Feito (B6).** `faltas_do_ambiente(config, lugar, docker) -> list[str]` diz o que
  falta, uma frase por item: o Docker (`docker version`), a imagem `revisor-ia-agente` e, com o teste ligado, as
  imagens `revisor-ia-tester`, `revisor-ia-erp-qa` e `revisor-ia-saida-qa` e o `REVISOR_DIR_BASE`
  (`config.na_maquina`). Com o Docker parado, as imagens não são conferidas. A pasta de catálogos fica com
  `exigir_catalogos`. `__main__.main` chama `exigir_ambiente` depois de `criar_pastas`, só com `REVISOR_ATIVO=true`;
  se faltar algo, a partida para com `CODIGO_CONFIGURACAO_INVALIDA`.
```

- Itens de `preparar-maquina.ps1` e do README: acrescente **Feito (B6).**
- Seção 8, linha B6: estado `feita na feature/teste-usuario-b6`.

- [ ] **Step 2: `docs/teste-usuario/README.md`**

- Cabeçalho: `Branch feature/teste-usuario-b6, a partir de main (824d16b).`
- Título "Parte B: B1–B5 feitas, falta a B6" → "Parte B: B1–B6 feitas".
- Linha da B6 na tabela: acrescente `: feita`.
- Troque "Nada roda de verdade até a B6." por "O primeiro teste real segue o README, seção \"Rodar pelo
  PyCharm\"."

- [ ] **Step 3: `CLAUDE.md`**

Troque `Teste de usuário (em construção, parte B pendente)` por `Teste de usuário`.

- [ ] **Step 4: Checagem completa**

```bash
.venv/bin/ruff check revisor_ia/garantir.py revisor_ia/config.py revisor_ia/erp_qa.py revisor_ia/__main__.py tests/test_garantir.py tests/test_main.py tests/test_artefatos.py tests/test_config.py
.venv/bin/mypy
.venv/bin/python -m pytest -q
```

Expected: `ruff` sem erro nesses arquivos, `mypy` sem erro novo neles e a suíte inteira passando.

- [ ] **Step 5: Commit**

```bash
git add docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md docs/teste-usuario/README.md CLAUDE.md
git commit -m "docs: spec, guia e CLAUDE.md registram a B6 feita e a Parte B pronta para o primeiro teste

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: conferência manual no Linux (Thiago)

Nenhum teste automático cobre o Docker de verdade. Faça na máquina Linux antes de passar para o Cauã. Leva cerca
de 30 minutos, a maior parte no build da imagem do ERP.

- [ ] **Step 1: A partida acusa o que falta.** Com `REVISOR_ATIVO=true`, `REVISOR_TESTE_USUARIO=true` e o
  `REVISOR_DIR_BASE` preenchidos no `revisor.env`, e o Docker parado (`sudo systemctl stop docker`), rode
  `.venv/bin/python -m revisor_ia`. Expected: sai com código 2 e loga `configuração inválida: a máquina não está
  pronta: o Docker não respondeu ...`.
- [ ] **Step 2: Montar as imagens.** Com o Docker no ar, rode os comandos do README para o Linux. Expected: as 4
  imagens em `docker image ls 'revisor-ia-*'`.
- [ ] **Step 3: A partida passa.** Rode `.venv/bin/python -m revisor_ia` de novo. Expected: loga `revisor ativo;
  ...`. Pare com Ctrl+C.
- [ ] **Step 4: Conferências que ficaram da B3 e da B4** (spec, seção 8):
  - subir o ERP de verdade com o `settings.xml` e o banco de dev e medir a primeira subida com o cache do Maven
    vazio (risco 5). Se passar dos 600 s, anote na spec: o aquecimento do cache vira tarefa nova;
  - com o tester e o repasse no ar, abrir `http://127.0.0.1:6080/vnc.html?autoconnect=1&view_only=1` e ver que a
    tela aparece e não aceita clique.
- [ ] **Step 5: Registrar.** Anote os resultados na seção 8 da spec e faça o commit
  `docs: spec registra as conferências manuais da B3, da B4 e da B6`.
