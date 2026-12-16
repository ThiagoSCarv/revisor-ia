# Teste de usuário B3: o ERP da branch em container (plano de implementação)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `erp_qa.erp_no_ar(...)` sobe o ERP de um commit da branch num container, numa rede Docker só da
rodada, e espera o `/wicket` responder 200. Entrega as URLs de dentro da rede e do host. No fim, mesmo com erro,
remove container, worktree e rede. A falha do boot sai classificada: `Infra` (tenta de novo no próximo ciclo) ou
`ErpNaoSubiu` (achado bloqueante, com o fim do log). Num ciclo novo, `remover_orfaos` também apaga containers do
ERP e do tester e as redes da rodada que um crash deixou para trás.

**Architecture:** O `revisor_ia/erp_qa.py` é novo e tem quatro partes:

- `NomeDaRodada`: o identificador seguro da rodada, usado no nome do container, da rede e da pasta.
- `Docker`: os comandos `docker`, com o ambiente mínimo e timeout.
- `aguardar_pronto`: a espera do 200, com relógio injetável.
- `erp_no_ar`: o context manager que junta tudo.

A imagem `revisor-ia-erp-qa:fase1` (`erp-qa/Dockerfile` + `erp-qa/subir.sh`) recebe a worktree só para leitura em
`/fonte` e a copia para `/erp` dentro do container. Lá dentro, compila com o `settings.xml` montado só para
leitura e sobe o `StartApp`. As senhas chegam por `-e NOME`: o valor fica no ambiente do processo `docker` e
nunca na linha de comando. O `subir.sh` monta os `-D` dentro do container.

**Tech Stack:** Python 3.12, só biblioteca padrão (`subprocess`, `urllib.request`, `contextlib`), pytest;
`maven:3.9.4-eclipse-temurin-17` com Node 18 copiado de `node:18.20.8-bookworm-slim`.

**Spec:** `docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md`: B-D4, B-D8; seção 3, linha `erp_qa.py` e
"Preparo da máquina"; seção 5, `Infra` e `ErpNaoSubiu`; seção 6, "Container do ERP" e risco 3.

---

## Antes de começar

- Branch: `feature/teste-usuario-b3`, a partir de `main`. A B1 e a B2 correm em paralelo e mexem no fim de
  `Configuracao`, em `carregar` e em `revisor.env.exemplo`. Se uma delas entrar antes, ponha os campos desta
  depois dos dela. O conflito é só de posição.
- Leia `CLAUDE.md`, `revisor_ia/CLAUDE.md` e `tests/CLAUDE.md`. Valem TDD e object calisthenics:
  - um nível de indentação por função;
  - sem `else`;
  - função com até 15 linhas;
  - no máximo 2 variáveis de instância por classe com comportamento.
- Leia `docs/teste-usuario/README.md` antes de mexer em qualquer coisa do teste de usuário.
- Comandos de checagem (rodar do diretório do repo):

```bash
.venv/bin/ruff check revisor_ia/config.py revisor_ia/agente.py revisor_ia/erp_qa.py tests/conftest.py tests/test_config.py tests/test_agente.py tests/test_erp_qa.py tests/test_artefatos.py
.venv/bin/mypy
.venv/bin/python -m pytest -q
```

- O `mypy` acusa erros antigos em outros arquivos. Os arquivos deste plano precisam ficar sem erro; os outros
  não se corrigem aqui.
- Nenhum teste chama Docker, rede ou git remoto de verdade. O Docker é o `DockerFalso` do `conftest.py`, o HTTP é
  o `AbrirFalso` de `tests/test_erp_qa.py` e o git é o `RepoTeste`, com repositórios temporários.

## Decisões deste plano (diferenças em relação à spec, a corrigir nela)

1. **O nome da rodada é um tipo, `NomeDaRodada`.** O valor é `<chave em minúsculas>-<14 primeiros dígitos da
   data da transição>`: `Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300")` vira `proj-1-20261214100000`. O tipo
   recusa o que não casar com `[a-z0-9][a-z0-9-]*`. Ele dá o nome do container (`revisor-erp-<valor>`), da rede
   (`revisor-qa-<valor>`) e da pasta (`<dir_trabalho>/qa/<valor>/erp`). Quem chama é a B4:
   `erp_no_ar(config, git, rodada.preparo.head, NomeDaRodada.da_pendente(rodada.pendente))`. Por isso a
   assinatura real é `erp_no_ar(config, git, head, rodada, executar=subprocess.run, esperar=aguardar_pronto)`,
   e não `erp_no_ar(rodada)`.
2. **A worktree entra no container só para leitura, em `/fonte`, e o `subir.sh` a copia para `/erp`.** O build
   (`target/`, `node_modules/`, `cp.txt`) fica dentro do container e some com o `docker rm -f`. Há três motivos:
   - No Linux, o container roda como root. Arquivos de root na worktree fariam o `limpar_worktree` falhar em
     silêncio, e o `git worktree add` da rodada seguinte quebraria.
   - A branch, que é dado hostil, não escreve no disco do host.
   - O `.git` fica de fora da cópia. Ele aponta para o clone do host, que não está montado.

   A spec diz que a worktree é "montada", sem dizer como.
3. **O `settings.xml` não fica no volume `revisor-maven`.** O arquivo de `REVISOR_MAVEN_SETTINGS`, que
   `exigir_credenciais_teste` já exige, é montado só para leitura em `/run/erp-qa/settings.xml`, fora de `/fonte`
   e de `/erp`. O `mvn` o recebe por `-s`. O volume `revisor-maven` (`/root/.m2`) guarda só o cache do
   repositório Maven, e `revisor-node` (`/root/.npm`), o cache do npm. A spec (seção 6 e "Preparo da máquina")
   diz que o arquivo fica no volume. Assim, o `preparar-maquina.ps1` (B6) não precisa copiar credencial nenhuma.
4. **Onde a falha do boot é classificada:** em `erp_no_ar`, depois que `aguardar_pronto` desiste. O fim do log
   vem de `docker logs --tail 200`, com o stdout e o stderr juntos, e vai para `classificar_falha`. Por isso o
   container sobe com `-d` e **sem `--rm`**: o log continua legível depois que o processo morre, e quem remove o
   container é o `finally`.
5. **Container que morre antes do pronto não espera os 600 s.** O `aguardar_pronto` ganha o parâmetro `vivo`,
   que roda `docker inspect -f {{.State.Running}}` a cada tentativa (a cada 5 s). Com o container parado, a
   espera acaba na hora, e o log é classificado. O `aguardar_pronto` ganha também o `relogio` (`Relogio(agora,
   dormir)`), para os testes não esperarem de verdade. O `abrir` padrão é um opener **sem proxy**: um
   `HTTP_PROXY` da máquina mandaria o pedido a `127.0.0.1` para o proxy.
6. **Falha do próprio Docker:**
   - Um `docker network create` ou `docker run` que devolve código diferente de zero (imagem ausente, porta
     ocupada, daemon recusando) sobe `Infra`.
   - Um `docker` que não executa (`OSError`, timeout de 120 s) sobe `agente.ErroDocker`. Esse é erro global
     (`ERROS_GLOBAIS`), como no agente.
   - A limpeza nunca levanta, para não esconder o erro original.
7. **As constantes de nome ficam em `config.py`, junto de `PREFIXO_AGENTE`:** `PREFIXO_ERP`, `PREFIXO_REDE`,
   `PREFIXO_TESTER` e `IMAGEM_ERP_QA`. O `erp_qa.py` as importa, e `erp_qa.PREFIXO_ERP` continua valendo. Se
   ficassem em `erp_qa.py`, o `agente.py` (órfãos) teria de importar o `erp_qa.py`, que já importa o
   `agente.py`. O `PREFIXO_TESTER` nasce aqui porque a limpeza de órfãos é da B3. O comando do tester é da B4.
8. **`remover_orfaos` roda no começo de todo ciclo** (`Ciclo.executar`, sob a trava) e no `calibrar`, não só "na
   partida seguinte", como diz a spec (seção 5). Em nenhum desses momentos há rodada no ar. É esse mesmo
   `remover_orfaos` que apaga o container do agente que ficou vivo depois de a janela da B1 ser fechada à mão:
   ele cai no prefixo `revisor-agente-` e some no ciclo seguinte, no máximo 3 minutos depois. As redes saem
   depois dos containers, porque `docker network rm` falha com container ligado.
9. **Fora do modo PyCharm, `erp_no_ar` sobe `Infra` sem chamar o Docker.** Sem `REVISOR_DIR_BASE`, a pasta de
   trabalho é o volume `revisor-trabalho`, e o `docker run -v` do host montaria uma pasta vazia. O `mvn` falharia
   sem `pom.xml`, o resultado seria `ErpNaoSubiu` e haveria uma devolução falsa. A spec deveria exigir
   `REVISOR_DIR_BASE` com `REVISOR_TESTE_USUARIO=true` já na partida (B6, `garantir_ambiente`).
10. **A worktree do ERP é a árvore inteira da branch.** Ela não passa por `preparar_worktree_do_agente`: o
    `CLAUDE.md` e os arquivos de `REVISOR_ARQUIVOS_SEGREDO` ficam, porque o build pode precisar deles. Essa
    pasta nunca é montada num container de agente.
11. **O container do ERP sobe com `--memory 6g --memory-swap 6g --security-opt no-new-privileges`, sem
    `--cap-drop ALL`.** O Maven e o npm rodam como root na imagem base. O container já recebe a senha de escrita
    por desenho (risco 2 da spec), então ele não é a fronteira de confiança.
12. **A porta é publicada com `--publish`, nunca `-p`.** Um teste de `test_artefatos.py` lê todo
    `revisor_ia/*.py` e exige que cada `--publish` comece por `127.0.0.1:`. O mesmo teste recusa `"-p", f"…"`.
    O tester da B4 cai na mesma regra.
13. **O `-e NOME` só tira a senha da linha de comando do host.** O `ps` do host e o log do serviço não a mostram.
    Ela continua visível em `docker inspect` e no `ps` de dentro do container (o `java -DDB_PASS=…`). Quem tem o
    Docker da máquina já tem tudo isso. Fica aceito com o risco 2.
14. **`_ambiente_minimo` vira `ambiente_minimo`,** público, para o `erp_qa.py` usar o mesmo filtro de variáveis.
15. **`classificar_falha` devolve `type[FalhaDoErp]`,** a base comum de `Infra` e `ErpNaoSubiu`, com `.log`. Um
    tipo mais estreito que o `type[Exception]` da spec.
16. **Driver e dialeto ficam fixos no `subir.sh`:** `com.mysql.cj.jdbc.Driver` e
    `org.hibernate.dialect.MySQL8Dialect`. `AMBIENTE_DESENVOLVIMENTO=true` e `RODAR_SCHEDULE=false` vão como
    variável de ambiente **e** como `-D`, até o Cauã confirmar qual dos dois o ERP lê (pendência).
17. **Aviso para a B4:** o `ErpNaoSubiu.log` é texto da branch, portanto hostil. No achado, ele passa por
    `util.neutralizar` e pela conferência de credenciais de `publicador_teste.py`, como todo o resto.

## Arquivos

| Arquivo | Muda | Responsabilidade |
|---|---|---|
| `revisor_ia/config.py` | `IMAGEM_ERP_QA`, `PREFIXO_ERP`, `PREFIXO_REDE`, `PREFIXO_TESTER`, `PORTA_ERP_QA_PADRAO`; campo `porta_erp_qa` de `REVISOR_PORTA_ERP_QA` | configuração |
| `revisor_ia/agente.py` | `ambiente_minimo` público; `remover_orfaos` cobre tester, ERP e redes | comando e execução do `claude -p`, limpeza de órfãos |
| `revisor_ia/erp_qa.py` (novo) | `FalhaDoErp`, `Infra`, `ErpNaoSubiu`, `classificar_falha`, `NomeDaRodada`, `UrlsDoErp`, `urls_do_erp`, `Relogio`, `responde_200`, `aguardar_pronto`, `url_jdbc`, `ambiente_erp`, `comando_erp`, `Docker`, `erp_no_ar` | o ERP da branch no ar durante o teste |
| `erp-qa/Dockerfile`, `erp-qa/subir.sh` (novos) | imagem `revisor-ia-erp-qa:fase1` | compilar e subir a branch |
| `revisor.env.exemplo` | `REVISOR_PORTA_ERP_QA=8090` | exemplo de configuração |
| `README.md` | token só de leitura do Artifactory | operação |
| `tests/conftest.py` | `DockerFalso` | fake do `subprocess.run` do Docker |
| `tests/test_config.py`, `tests/test_agente.py`, `tests/test_erp_qa.py` (novo), `tests/test_artefatos.py` | testes | — |

---

### Task 1: `REVISOR_PORTA_ERP_QA` e as constantes do ERP na configuração

**Files:**
- Modify: `revisor_ia/config.py` (constantes do topo; dataclass `Configuracao`, depois de `max_turns_teste`;
  função `carregar`)
- Modify: `revisor.env.exemplo` (depois da linha `REVISOR_MAX_TURNS_TESTE=200`)
- Test: `tests/test_config.py`, `tests/test_artefatos.py`

- [ ] **Step 1: Escrever os testes que falham**

Acrescentar em `tests/test_config.py`, logo depois de `test_numeros_do_teste_invalidos_usam_o_padrao`:

```python
def test_porta_do_erp_qa_vem_do_ambiente():
    assert carregar({"REVISOR_PORTA_ERP_QA": "8191"}).porta_erp_qa == 8191


@pytest.mark.parametrize("valor", [None, "", "abc", "0", "-1"])
def test_porta_do_erp_qa_ausente_ou_invalida_vale_8090(valor):
    ambiente = {} if valor is None else {"REVISOR_PORTA_ERP_QA": valor}
    assert carregar(ambiente).porta_erp_qa == 8090
```

Acrescentar no fim de `tests/test_artefatos.py`:

```python
def test_exemplo_de_ambiente_traz_a_porta_do_erp_qa():
    valores = dict(linha.strip().split("=", 1) for linha in
                   (RAIZ / "revisor.env.exemplo").read_text(encoding="utf-8").splitlines()
                   if "=" in linha and not linha.lstrip().startswith("#"))
    assert valores["REVISOR_PORTA_ERP_QA"] == "8090"
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_config.py tests/test_artefatos.py -q -k "porta_do_erp_qa"`
Expected: FAIL com `AttributeError: 'Configuracao' object has no attribute 'porta_erp_qa'` e
`KeyError: 'REVISOR_PORTA_ERP_QA'`

- [ ] **Step 3: Implementar**

Em `revisor_ia/config.py`, logo depois de `PREFIXO_AGENTE = "revisor-agente-"`:

```python
PREFIXO_ERP = "revisor-erp-"
PREFIXO_TESTER = "revisor-tester-"
PREFIXO_REDE = "revisor-qa-"
```

Logo depois de `IMAGEM_AGENTE = "revisor-ia-agente:fase1"`:

```python
IMAGEM_ERP_QA = "revisor-ia-erp-qa:fase1"
PORTA_ERP_QA_PADRAO = 8090
```

No fim dos campos de `Configuracao` (depois de `max_turns_teste: int = MAX_TURNS_TESTE_PADRAO`):

```python
    porta_erp_qa: int = PORTA_ERP_QA_PADRAO
```

Em `carregar`, depois da linha `max_turns_teste=...`:

```python
        porta_erp_qa=_inteiro_positivo(amb, "REVISOR_PORTA_ERP_QA", PORTA_ERP_QA_PADRAO),
```

Em `revisor.env.exemplo`, logo depois de `REVISOR_MAX_TURNS_TESTE=200`:

```
# Porta do host, só em 127.0.0.1, em que o ERP da branch fica no ar durante o teste de usuário.
REVISOR_PORTA_ERP_QA=8090
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_config.py tests/test_artefatos.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/config.py revisor.env.exemplo tests/test_config.py tests/test_artefatos.py
git commit -m "teste de usuário: REVISOR_PORTA_ERP_QA escolhe a porta do host em que o ERP da branch fica no ar

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: órfãos do tester, do ERP e das redes da rodada

**Files:**
- Modify: `tests/conftest.py` (`DockerFalso`, logo depois de `ExecutarFalso`)
- Modify: `revisor_ia/agente.py` (imports de `config`; constantes; `_ambiente_minimo`, `ambiente_docker`,
  `remover_orfaos`)
- Test: `tests/test_agente.py`

- [ ] **Step 1: Escrever os testes que falham**

Em `tests/conftest.py`, logo depois da classe `ExecutarFalso`:

```python
class DockerFalso:
    """No lugar do `subprocess.run` do Docker: grava cada chamada e responde pelo começo da linha.

    `respostas` liga o começo da linha sem o "docker" (ex.: ("ps", "-aq", "--filter", "name=revisor-erp-"),
    ("network", "create"), ("logs",)) a um `(código, stdout, stderr)` ou a uma exceção, que é levantada. O que não
    estiver lá responde `(0, "", "")`.
    """

    def __init__(self, respostas=None):
        self.respostas = dict(respostas or {})
        self.chamadas = []

    def __call__(self, linha, **opcoes):
        self.chamadas.append((linha, opcoes))
        resposta = self._resposta(tuple(linha[1:]))
        if isinstance(resposta, BaseException):
            raise resposta
        codigo, saida_padrao, saida_erro = resposta
        return subprocess.CompletedProcess(linha, codigo, saida_padrao, saida_erro)

    def _resposta(self, resto):
        casadas = [resposta for prefixo, resposta in self.respostas.items() if resto[:len(prefixo)] == prefixo]
        return casadas[0] if casadas else (0, "", "")

    def linhas(self):
        return [linha for linha, _ in self.chamadas]

    def resumo(self):
        """Os dois primeiros termos depois do "docker" de cada chamada, ex.: "network create", "rm -f"."""
        return [" ".join(linha[1:3]) for linha in self.linhas()]
```

Em `tests/test_agente.py`, trocar a linha `from conftest import config_teste` por:

```python
from conftest import DockerFalso, config_teste
```

Trocar o teste `test_remover_orfaos_lista_e_remove_cada_container` inteiro por:

```python
def test_remover_orfaos_apaga_agente_tester_erp_e_depois_as_redes(monkeypatch):
    monkeypatch.setenv("SEGREDO_QUALQUER", "x")
    docker = DockerFalso({("ps", "-aq", "--filter", "name=revisor-agente-"): (0, "abc\ndef\n", ""),
                          ("ps", "-aq", "--filter", "name=revisor-erp-"): (0, "e1\n", ""),
                          ("network", "ls"): (0, "r1\n", "")})
    agente.remover_orfaos(docker)
    assert docker.linhas() == [
        ["docker", "ps", "-aq", "--filter", "name=revisor-agente-"],
        ["docker", "rm", "-f", "abc"], ["docker", "rm", "-f", "def"],
        ["docker", "ps", "-aq", "--filter", "name=revisor-tester-"],
        ["docker", "ps", "-aq", "--filter", "name=revisor-erp-"],
        ["docker", "rm", "-f", "e1"],
        ["docker", "network", "ls", "-q", "--filter", "name=revisor-qa-"],
        ["docker", "network", "rm", "r1"],
    ]
    assert all(opcoes["timeout"] == 60 and "SEGREDO_QUALQUER" not in opcoes["env"] for _, opcoes in docker.chamadas)
```

Acrescentar, logo depois de `test_ambiente_do_docker_leva_so_o_token_oauth`:

```python
def test_ambiente_minimo_leva_o_que_o_docker_precisa_e_nenhum_token(monkeypatch):
    monkeypatch.setenv("DOCKER_HOST", "tcp://127.0.0.1:2375")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "oauth-segredo-123")
    ambiente = agente.ambiente_minimo()
    assert ambiente["DOCKER_HOST"] == "tcp://127.0.0.1:2375"
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in ambiente
```

O `test_remover_orfaos_engole_erro_e_timeout` e a classe `ComandoFalso` ficam como estão.

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_agente.py -q -k "orfaos or ambiente_minimo"`
Expected: FAIL. `test_remover_orfaos_apaga_agente_tester_erp_e_depois_as_redes` falha no `assert docker.linhas()
== [...]`: só há as 3 primeiras linhas. `test_ambiente_minimo_...` falha com `AttributeError: module
'revisor_ia.agente' has no attribute 'ambiente_minimo'`.

- [ ] **Step 3: Implementar**

Em `revisor_ia/agente.py`, trocar o import de `config` por:

```python
from .config import (
    DIR_TRABALHO_AGENTE,
    DIR_WORKTREE_AGENTE,
    IMAGEM_AGENTE,
    PREFIXO_AGENTE,
    PREFIXO_ERP,
    PREFIXO_REDE,
    PREFIXO_TESTER,
    SETTINGS_AGENTE,
    TENTATIVAS_AGENTE,
    TIMEOUT_AGENTE_S,
    Configuracao,
    locais,
)
```

Logo depois de `VARIAVEIS_DO_DOCKER = (...)`:

```python
PREFIXOS_DE_CONTAINER = (PREFIXO_AGENTE, PREFIXO_TESTER, PREFIXO_ERP)
# (listagem, remoção) de cada órfão; as redes por último, porque `docker network rm` falha com container ligado
ORFAOS = (
    *((("docker", "ps", "-aq", "--filter", f"name={prefixo}"), ("docker", "rm", "-f"))
      for prefixo in PREFIXOS_DE_CONTAINER),
    (("docker", "network", "ls", "-q", "--filter", f"name={PREFIXO_REDE}"), ("docker", "network", "rm")),
)
```

Trocar `_ambiente_minimo` e `ambiente_docker` por:

```python
def ambiente_minimo() -> dict[str, str]:
    """Só o que o `docker` precisa para achar o daemon (e rodar no Windows); nenhum token nem senha."""
    return {nome: valor for nome, valor in os.environ.items() if nome in VARIAVEIS_DO_DOCKER}


def ambiente_docker(config: Configuracao) -> dict[str, str]:
    return {**ambiente_minimo(), "CLAUDE_CODE_OAUTH_TOKEN": config.oauth_claude}
```

Trocar `remover_orfaos` inteira por:

```python
def _remover_listados(executar_comando, listagem, remocao, opcoes) -> None:
    saida = executar_comando([*listagem], **opcoes)
    for identificador in (saida.stdout or "").split():
        executar_comando([*remocao, identificador], **opcoes)


def _remover_todos(executar_comando, opcoes) -> None:
    for listagem, remocao in ORFAOS:
        _remover_listados(executar_comando, listagem, remocao, opcoes)


def remover_orfaos(executar_comando=subprocess.run) -> None:
    """Apaga o que uma rodada interrompida deixou: containers do agente (também o de uma janela fechada à mão), do
    tester e do ERP, e depois as redes da rodada. Roda no começo de cada ciclo, sob a trava: não há rodada no ar."""
    opcoes = {"capture_output": True, "encoding": "utf-8", "env": ambiente_minimo(), "timeout": TIMEOUT_REMOCAO_S}
    with contextlib.suppress(subprocess.SubprocessError, OSError):
        _remover_todos(executar_comando, opcoes)
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_agente.py tests/test_ciclo.py tests/test_calibrar.py -q`
Expected: PASS, incluindo `test_remover_orfaos_engole_erro_e_timeout`

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/agente.py tests/conftest.py tests/test_agente.py
git commit -m "teste de usuário: remover_orfaos também apaga containers do tester e do ERP e as redes da rodada

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: `Infra`, `ErpNaoSubiu` e `classificar_falha`

**Files:**
- Create: `revisor_ia/erp_qa.py`
- Test: `tests/test_erp_qa.py`

- [ ] **Step 1: Escrever os testes que falham**

Criar `tests/test_erp_qa.py`:

```python
import pytest

from revisor_ia import erp_qa


@pytest.mark.parametrize("sinal", [
    "[ERROR] Failed to execute goal on project erp: Could not resolve dependencies for project br.com:erp:war:1.0",
    "[ERROR] Could not transfer artifact br.com:lib:pom:2.1 from/to artifactory: status code: 401",
    "Caused by: java.net.ConnectException: Connection refused",
    "Caused by: java.net.UnknownHostException: artifactory.interno",
    "npm ERR! nospc ENOSPC: No space left on device, write",
])
def test_sinal_de_infra_no_log_e_infra(sinal):
    assert erp_qa.classificar_falha(f"linha antes\n{sinal}\nlinha depois") is erp_qa.Infra


@pytest.mark.parametrize("log", ["[ERROR] COMPILATION ERROR :\n[ERROR] A.java:[3,5] cannot find symbol", ""])
def test_sem_sinal_de_infra_a_culpa_e_da_branch(log):
    assert erp_qa.classificar_falha(log) is erp_qa.ErpNaoSubiu


def test_falha_guarda_o_log_inteiro_e_mostra_so_o_fim():
    log = "início " * 200 + "BUILD FAILURE"
    erro = erp_qa.ErpNaoSubiu(log)
    assert erro.log == log
    assert str(erro).endswith("BUILD FAILURE") and len(str(erro)) <= 500
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_erp_qa.py -q`
Expected: FAIL com `ImportError: cannot import name 'erp_qa' from 'revisor_ia'`

- [ ] **Step 3: Implementar**

Criar `revisor_ia/erp_qa.py`:

```python
"""O ERP da branch no ar para o teste de usuário: a rede da rodada, a worktree do ERP, o container e a espera do
pronto.

O container roda a imagem `revisor-ia-erp-qa` (`erp-qa/`): copia a fonte, montada só para leitura, compila e sobe
o Jetty. A senha de escrita do banco chega por `-e NOME`, com o valor no ambiente do `docker` e nunca na linha de
comando. O que `erp_no_ar` cria some no fim, mesmo com erro; o que sobrar de um crash, `agente.remover_orfaos`
apaga no começo do ciclo seguinte.
"""

from .constantes import LIMITE_MENSAGEM_ERRO

SINAIS_DE_INFRA = ("Could not resolve dependencies", "Could not transfer artifact", "Connection refused",
                   "UnknownHostException", "No space left on device")


class FalhaDoErp(Exception):
    """O ERP da branch não ficou pronto. `log` é o fim do log do container; a mensagem é só o finalzinho dele."""

    def __init__(self, log: str):
        super().__init__(log.strip()[-LIMITE_MENSAGEM_ERRO:])
        self.log = log


class Infra(FalhaDoErp):
    """Artifactory, rede, disco ou Docker: a etapa sobe sem publicar, e o ciclo conta a tentativa."""


class ErpNaoSubiu(FalhaDoErp):
    """A branch não compila ou o ERP não respondeu no teto: vira achado bloqueante (`TESTE_REPROVADO`)."""


def classificar_falha(log: str) -> type[FalhaDoErp]:
    """`Infra` quando o log tem sinal de rede, dependência ou disco; senão, a culpa é da branch."""
    if any(sinal in log for sinal in SINAIS_DE_INFRA):
        return Infra
    return ErpNaoSubiu
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_erp_qa.py -q`
Expected: PASS (8 testes)

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/erp_qa.py tests/test_erp_qa.py
git commit -m "teste de usuário: falha do ERP da branch se classifica em Infra ou ErpNaoSubiu pelo log

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: `NomeDaRodada` e as URLs do ERP

**Files:**
- Modify: `revisor_ia/erp_qa.py`
- Test: `tests/test_erp_qa.py`

- [ ] **Step 1: Escrever os testes que falham**

Em `tests/test_erp_qa.py`, trocar o topo do arquivo (imports) por:

```python
import os

import pytest
from conftest import config_teste

from revisor_ia import erp_qa
from revisor_ia.vigia import Pendente

RODADA = erp_qa.NomeDaRodada.da_pendente(Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300"))
```

E acrescentar no fim:

```python
def test_nome_da_rodada_vem_da_chave_e_da_data_da_transicao():
    assert RODADA.valor == "proj-1-20261214100000"
    assert RODADA.container() == "revisor-erp-proj-1-20261214100000"
    assert RODADA.rede() == "revisor-qa-proj-1-20261214100000"
    assert RODADA.pasta_do_erp("/b/trabalho") == os.path.join("/b/trabalho", "qa", "proj-1-20261214100000", "erp")


@pytest.mark.parametrize("valor", ["", "PROJ-1", "proj 1", "../proj-1", "-proj-1", "proj_1"])
def test_nome_da_rodada_fora_do_padrao_e_recusado(valor):
    with pytest.raises(ValueError, match="nome de rodada"):
        erp_qa.NomeDaRodada(valor)


def test_urls_do_erp_dentro_da_rede_e_no_host():
    assert erp_qa.urls_do_erp(config_teste()) == erp_qa.UrlsDoErp(interna="http://erp:8080",
                                                                   externa="http://127.0.0.1:8090")
    assert erp_qa.urls_do_erp(config_teste(porta_erp_qa=8191)).externa == "http://127.0.0.1:8191"
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_erp_qa.py -q`
Expected: FAIL na coleta com `AttributeError: module 'revisor_ia.erp_qa' has no attribute 'NomeDaRodada'`

- [ ] **Step 3: Implementar**

Em `revisor_ia/erp_qa.py`, trocar o bloco de imports por:

```python
import os
import re
from dataclasses import dataclass

from .config import PREFIXO_ERP, PREFIXO_REDE, Configuracao
from .constantes import LIMITE_MENSAGEM_ERRO
from .vigia import Pendente
```

Acrescentar às constantes, depois de `SINAIS_DE_INFRA`:

```python
PADRAO_RODADA = re.compile(r"[a-z0-9][a-z0-9-]*")
DIGITOS_DA_DATA = 14  # AAAAMMDDhhmmss
APELIDO_NA_REDE = "erp"
PORTA_INTERNA = 8080
```

E no fim do arquivo:

```python
@dataclass(frozen=True)
class NomeDaRodada:
    """A rodada num nome que cabe em container, rede e pasta: `proj-1-20261214100000`."""
    valor: str

    def __post_init__(self) -> None:
        if not PADRAO_RODADA.fullmatch(self.valor):
            raise ValueError(f"nome de rodada fora do padrão {PADRAO_RODADA.pattern}: {self.valor!r}")

    @classmethod
    def da_pendente(cls, pendente: Pendente) -> "NomeDaRodada":
        digitos = re.sub(r"\D", "", pendente.data_transicao)[:DIGITOS_DA_DATA]
        return cls(f"{pendente.chave.lower()}-{digitos}")

    def container(self) -> str:
        return f"{PREFIXO_ERP}{self.valor}"

    def rede(self) -> str:
        return f"{PREFIXO_REDE}{self.valor}"

    def pasta_do_erp(self, dir_trabalho: str) -> str:
        return os.path.join(dir_trabalho, "qa", self.valor, "erp")


@dataclass(frozen=True)
class UrlsDoErp:
    interna: str  # a do tester, dentro da rede da rodada
    externa: str  # a do host: checagem do pronto e depuração


def urls_do_erp(config: Configuracao) -> UrlsDoErp:
    return UrlsDoErp(interna=f"http://{APELIDO_NA_REDE}:{PORTA_INTERNA}",
                     externa=f"http://127.0.0.1:{config.porta_erp_qa}")
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_erp_qa.py -q`
Expected: PASS (16 testes)

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/erp_qa.py tests/test_erp_qa.py
git commit -m "teste de usuário: a rodada ganha um nome seguro para o container, a rede e a pasta do ERP

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: esperar o `/wicket` responder 200, sem esperar um container morto

**Files:**
- Modify: `revisor_ia/erp_qa.py`
- Test: `tests/test_erp_qa.py`

- [ ] **Step 1: Escrever os testes que falham**

Em `tests/test_erp_qa.py`, trocar o bloco de imports do topo por:

```python
import http.client
import os
from dataclasses import dataclass
from urllib.error import HTTPError, URLError

import pytest
from conftest import config_teste

from revisor_ia import erp_qa
from revisor_ia.vigia import Pendente
```

(a linha `RODADA = ...` continua logo abaixo). Acrescentar no fim:

```python
URL = "http://127.0.0.1:8090/wicket"


class RelogioFalso:
    """Tempo de mentira: `dormir` só avança o `agora`."""

    def __init__(self):
        self.agora = 0.0
        self.dormidas = []

    def relogio(self):
        return erp_qa.Relogio(agora=lambda: self.agora, dormir=self._dormir)

    def _dormir(self, segundos):
        self.dormidas.append(segundos)
        self.agora += segundos


@dataclass
class RespostaFalsa:
    status: int
    fechada: bool = False

    def close(self):
        self.fechada = True


class AbrirFalso:
    """No lugar do `urlopen`: cada chamada usa a próxima resposta (status ou exceção); a última se repete."""

    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.pedidos = []
        self.abertas = []

    def __call__(self, url, timeout):
        self.pedidos.append((url, timeout))
        resposta = self.respostas.pop(0) if len(self.respostas) > 1 else self.respostas[0]
        if isinstance(resposta, BaseException):
            raise resposta
        self.abertas.append(RespostaFalsa(resposta))
        return self.abertas[-1]


def test_pronto_quando_o_wicket_responde_200():
    tempo, abrir = RelogioFalso(), AbrirFalso(URLError("recusada"), URLError("recusada"), 200)
    assert erp_qa.aguardar_pronto(URL, 600, abrir=abrir, relogio=tempo.relogio())
    assert abrir.pedidos == [(URL, 5)] * 3
    assert tempo.dormidas == [5, 5]


def test_sem_resposta_ate_o_teto_nao_fica_pronto():
    tempo, abrir = RelogioFalso(), AbrirFalso(URLError("recusada"))
    assert not erp_qa.aguardar_pronto(URL, 600, abrir=abrir, relogio=tempo.relogio())
    assert tempo.agora == 600 and len(abrir.pedidos) == 120


def test_container_morto_para_a_espera_na_hora():
    tempo, abrir = RelogioFalso(), AbrirFalso(200)
    assert not erp_qa.aguardar_pronto(URL, 600, vivo=lambda: False, abrir=abrir, relogio=tempo.relogio())
    assert abrir.pedidos == [] and tempo.dormidas == []


def test_container_que_morre_no_meio_para_a_espera():
    estados = iter([True, True, False])
    tempo, abrir = RelogioFalso(), AbrirFalso(URLError("recusada"))
    assert not erp_qa.aguardar_pronto(URL, 600, vivo=lambda: next(estados), abrir=abrir, relogio=tempo.relogio())
    assert len(abrir.pedidos) == 2 and tempo.agora == 10


@pytest.mark.parametrize("resposta", [
    HTTPError(URL, 503, "Service Unavailable", {}, None),
    URLError("conexão recusada"),
    ConnectionResetError("reiniciada"),
    http.client.RemoteDisconnected("fechou sem responder"),
    TimeoutError("timed out"),
    204,
])
def test_so_200_conta_como_pronto(resposta):
    assert not erp_qa.responde_200(URL, AbrirFalso(resposta))


def test_200_conta_como_pronto_e_fecha_a_resposta():
    abrir = AbrirFalso(200)
    assert erp_qa.responde_200(URL, abrir)
    assert abrir.abertas[0].fechada
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_erp_qa.py -q`
Expected: FAIL com `AttributeError: module 'revisor_ia.erp_qa' has no attribute 'aguardar_pronto'` (e
`'Relogio'`, `'responde_200'`)

- [ ] **Step 3: Implementar**

Em `revisor_ia/erp_qa.py`, trocar o bloco de imports por:

```python
import http.client
import os
import re
import time
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

from .config import PREFIXO_ERP, PREFIXO_REDE, Configuracao
from .constantes import LIMITE_MENSAGEM_ERRO
from .vigia import Pendente
```

Acrescentar às constantes:

```python
TETO_BOOT_S = 600
INTERVALO_PRONTO_S = 5
TIMEOUT_PEDIDO_S = 5
CAMINHO_PRONTO = "/wicket"
# Sem proxy: um HTTP_PROXY da máquina mandaria o pedido a 127.0.0.1 para o proxy.
ABRIR_SEM_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
```

E no fim do arquivo:

```python
@dataclass(frozen=True)
class Relogio:
    """O tempo da espera; os testes trocam por um que não espera de verdade."""
    agora: Callable[[], float] = time.monotonic
    dormir: Callable[[float], None] = time.sleep


RELOGIO_REAL = Relogio()


def _status(url: str, abrir: Callable[..., Any]) -> int:
    resposta = abrir(url, timeout=TIMEOUT_PEDIDO_S)
    resposta.close()
    return int(resposta.status)


def responde_200(url: str, abrir: Callable[..., Any] = ABRIR_SEM_PROXY) -> bool:
    """Só 200 conta: 404, 503 do Jetty subindo, conexão recusada ou fechada e timeout são "ainda não"."""
    try:
        return _status(url, abrir) == HTTPStatus.OK
    except (OSError, http.client.HTTPException):
        return False


def _tentativas(limite: float, vivo: Callable[[], bool], relogio: Relogio) -> Iterator[None]:
    """Uma vez por tentativa, enquanto há tempo e o container vive; dorme entre uma tentativa e a seguinte."""
    while relogio.agora() < limite and vivo():
        yield
        relogio.dormir(INTERVALO_PRONTO_S)


def aguardar_pronto(url: str, teto_s: int, vivo: Callable[[], bool] = lambda: True,
                    abrir: Callable[..., Any] = ABRIR_SEM_PROXY, relogio: Relogio = RELOGIO_REAL) -> bool:
    """Espera `url` responder 200 por até `teto_s` segundos. Para na hora se `vivo()` ficar falso: um build que
    quebrou não espera o teto."""
    limite = relogio.agora() + teto_s
    return any(responde_200(url, abrir) for _ in _tentativas(limite, vivo, relogio))
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_erp_qa.py -q`
Expected: PASS (27 testes)

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/erp_qa.py tests/test_erp_qa.py
git commit -m "teste de usuário: espera do ERP no ar acaba no 200 do /wicket, no teto ou quando o container morre

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: o `docker run` do ERP, com a senha só no ambiente

**Files:**
- Modify: `revisor_ia/erp_qa.py`
- Test: `tests/test_erp_qa.py`

- [ ] **Step 1: Escrever os testes que falham**

Em `tests/test_erp_qa.py`, logo depois da linha `RODADA = ...`:

```python
CONFIG_ERP = config_teste(banco_host="192.0.2.10", banco_schema="erp", banco_usuario="orq",
                          banco_senha="senha-banco-segredo-1", maven_settings="/opt/m2/settings.xml")
```

E no fim do arquivo:

```python
def test_comando_publica_so_em_127_e_liga_o_erp_na_rede_da_rodada():
    linha = erp_qa.comando_erp(CONFIG_ERP, RODADA, "/b/trabalho/qa/x/erp")
    texto = " ".join(linha)
    assert linha[:3] == ["docker", "run", "-d"] and "--rm" not in linha
    assert linha[linha.index("--name") + 1] == "revisor-erp-proj-1-20261214100000"
    assert linha[linha.index("--network") + 1] == "revisor-qa-proj-1-20261214100000"
    assert linha[linha.index("--network-alias") + 1] == "erp"
    assert linha[linha.index("--publish") + 1] == "127.0.0.1:8090:8080"
    for trecho in ("-v /b/trabalho/qa/x/erp:/fonte:ro", "-v /opt/m2/settings.xml:/run/erp-qa/settings.xml:ro",
                   "-v revisor-maven:/root/.m2", "-v revisor-node:/root/.npm", "--memory 6g",
                   "--security-opt no-new-privileges"):
        assert trecho in texto, trecho
    assert linha[-1] == "revisor-ia-erp-qa:fase1"


def test_comando_usa_a_porta_da_configuracao():
    linha = erp_qa.comando_erp(config_teste(porta_erp_qa=8191), RODADA, "/p")
    assert linha[linha.index("--publish") + 1] == "127.0.0.1:8191:8080"


def test_senha_do_banco_vai_so_pelo_ambiente_do_docker(monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "oauth-segredo-123")
    linha = erp_qa.comando_erp(CONFIG_ERP, RODADA, "/p")
    assert [linha[i + 1] for i, parte in enumerate(linha) if parte == "-e"] == ["DB_URL", "DB_USER", "DB_PASS"]
    assert "senha-banco-segredo-1" not in " ".join(linha)
    ambiente = erp_qa.ambiente_erp(CONFIG_ERP)
    assert (ambiente["DB_USER"], ambiente["DB_PASS"]) == ("orq", "senha-banco-segredo-1")
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in ambiente


def test_url_jdbc_pede_tls_como_o_banco_erp():
    assert erp_qa.url_jdbc(CONFIG_ERP) == "jdbc:mysql://192.0.2.10:3306/erp?sslMode=REQUIRED&characterEncoding=UTF-8"
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_erp_qa.py -q -k "comando or senha or jdbc"`
Expected: FAIL com `AttributeError: module 'revisor_ia.erp_qa' has no attribute 'comando_erp'` (e
`'ambiente_erp'`, `'url_jdbc'`)

- [ ] **Step 3: Implementar**

Em `revisor_ia/erp_qa.py`, nos imports, acrescentar `from .agente import ambiente_minimo` (primeiro dos imports
relativos) e trocar o import de `config` por:

```python
from .config import IMAGEM_ERP_QA, PREFIXO_ERP, PREFIXO_REDE, Configuracao
```

Acrescentar às constantes:

```python
DIR_FONTE = "/fonte"
SETTINGS_NO_CONTAINER = "/run/erp-qa/settings.xml"
VOLUME_MAVEN = "revisor-maven"
VOLUME_NODE = "revisor-node"
MEMORIA_ERP = "6g"
```

E no fim do arquivo:

```python
def url_jdbc(config: Configuracao) -> str:
    """A mesma conexão de `banco_erp.conectar_pymysql`: TLS obrigatório, sem conferir o certificado."""
    return (f"jdbc:mysql://{config.banco_host}:{config.banco_porta}/{config.banco_schema}"
            "?sslMode=REQUIRED&characterEncoding=UTF-8")


def ambiente_erp(config: Configuracao) -> dict[str, str]:
    """O ambiente do processo `docker run`: o `-e NOME` do comando lê daqui o valor, que não aparece na linha."""
    return {**ambiente_minimo(), "DB_URL": url_jdbc(config), "DB_USER": config.banco_usuario,
            "DB_PASS": config.banco_senha}


def comando_erp(config: Configuracao, rodada: NomeDaRodada, pasta_do_erp: str) -> list[str]:
    """`docker run -d` sem `--rm`: o log continua legível depois que o container morre; quem remove é `erp_no_ar`."""
    return [
        "docker", "run", "-d", "--name", rodada.container(),
        "--network", rodada.rede(), "--network-alias", APELIDO_NA_REDE,
        "--publish", f"127.0.0.1:{config.porta_erp_qa}:{PORTA_INTERNA}",
        "--memory", MEMORIA_ERP, "--memory-swap", MEMORIA_ERP, "--security-opt", "no-new-privileges",
        "-v", f"{pasta_do_erp}:{DIR_FONTE}:ro",
        "-v", f"{config.maven_settings}:{SETTINGS_NO_CONTAINER}:ro",
        "-v", f"{VOLUME_MAVEN}:/root/.m2", "-v", f"{VOLUME_NODE}:/root/.npm",
        "-e", "DB_URL", "-e", "DB_USER", "-e", "DB_PASS",
        IMAGEM_ERP_QA,
    ]
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_erp_qa.py -q`
Expected: PASS (31 testes)

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/erp_qa.py tests/test_erp_qa.py
git commit -m "teste de usuário: docker run do ERP publica só em 127.0.0.1 e leva a senha só pelo ambiente

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: os comandos `docker` do ERP

**Files:**
- Modify: `revisor_ia/erp_qa.py`
- Test: `tests/test_erp_qa.py`

- [ ] **Step 1: Escrever os testes que falham**

Em `tests/test_erp_qa.py`, trocar o bloco de imports do topo por:

```python
import http.client
import os
import subprocess
from dataclasses import dataclass
from urllib.error import HTTPError, URLError

import pytest
from conftest import DockerFalso, config_teste

from revisor_ia import erp_qa
from revisor_ia.agente import ErroDocker
from revisor_ia.vigia import Pendente
```

E acrescentar no fim:

```python
def test_comando_docker_com_codigo_diferente_de_zero_e_infra():
    docker = erp_qa.Docker(DockerFalso({("network", "create"): (1, "", "Cannot connect to the Docker daemon")}))
    with pytest.raises(erp_qa.Infra, match="Cannot connect"):
        docker.rodar(["docker", "network", "create", "r"])


@pytest.mark.parametrize("erro", [FileNotFoundError("docker"), subprocess.TimeoutExpired("docker", 120)])
def test_docker_que_nao_executa_e_erro_docker(erro):
    with pytest.raises(ErroDocker):
        erp_qa.Docker(DockerFalso({("run",): erro})).rodar(["docker", "run", "-d"])


def test_tentar_engole_a_falha_do_docker():
    docker = erp_qa.Docker(DockerFalso({("rm",): FileNotFoundError("docker")}))
    assert docker.tentar(["docker", "rm", "-f", "x"]) is None


@pytest.mark.parametrize(("resposta", "esperado"), [((0, "true\n", ""), True), ((0, "false\n", ""), False),
                                                    ((1, "", "No such object"), False)])
def test_vivo_le_o_estado_do_container(resposta, esperado):
    docker = DockerFalso({("inspect",): resposta})
    assert erp_qa.Docker(docker).vivo("c") is esperado
    assert docker.linhas() == [["docker", "inspect", "-f", "{{.State.Running}}", "c"]]


def test_fim_do_log_junta_a_saida_e_o_erro_do_container():
    docker = DockerFalso({("logs",): (0, "linha 1\n", "[ERROR] BUILD FAILURE\n")})
    assert erp_qa.Docker(docker).fim_do_log("c") == "linha 1\n[ERROR] BUILD FAILURE\n"
    assert docker.linhas() == [["docker", "logs", "--tail", "200", "c"]]


def test_docker_roda_com_o_ambiente_minimo_e_timeout(monkeypatch):
    monkeypatch.setenv("REVISOR_JIRA_TOKEN", "jira-segredo-456")
    docker = DockerFalso()
    erp_qa.Docker(docker).rodar(["docker", "network", "create", "r"])
    opcoes = docker.chamadas[0][1]
    assert opcoes["timeout"] == 120 and "REVISOR_JIRA_TOKEN" not in opcoes["env"]
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_erp_qa.py -q -k "docker or tentar or vivo or fim_do_log"`
Expected: FAIL com `AttributeError: module 'revisor_ia.erp_qa' has no attribute 'Docker'`

- [ ] **Step 3: Implementar**

Em `revisor_ia/erp_qa.py`, acrescentar `import contextlib` e `import subprocess` aos imports da biblioteca padrão
e trocar o import do agente por:

```python
from .agente import ErroDocker, ambiente_minimo
```

Acrescentar às constantes:

```python
TIMEOUT_DOCKER_S = 120
LINHAS_DO_LOG = 200
```

E no fim do arquivo:

```python
class Docker:
    """Os comandos `docker` do ERP, com o ambiente mínimo e timeout. Um `docker` que não executa (ausente ou
    travado) é `ErroDocker`, erro global; um comando que devolve código diferente de zero é `Infra`."""

    def __init__(self, executar: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run):
        self.executar = executar

    def rodar(self, linha: list[str], ambiente: dict[str, str] | None = None) -> str:
        resultado = self._executar(linha, ambiente or ambiente_minimo())
        if resultado.returncode != 0:
            raise Infra(f"{' '.join(linha[:3])}: {resultado.stderr}")
        return resultado.stdout

    def tentar(self, linha: list[str]) -> subprocess.CompletedProcess[str] | None:
        """Para limpeza e consulta: nunca levanta."""
        with contextlib.suppress(ErroDocker):
            return self._executar(linha, ambiente_minimo())
        return None

    def vivo(self, nome: str) -> bool:
        resultado = self.tentar(["docker", "inspect", "-f", "{{.State.Running}}", nome])
        return resultado is not None and resultado.stdout.strip() == "true"

    def fim_do_log(self, nome: str) -> str:
        resultado = self.tentar(["docker", "logs", "--tail", str(LINHAS_DO_LOG), nome])
        if resultado is None:
            return ""
        return f"{resultado.stdout}{resultado.stderr}"

    def _executar(self, linha: list[str], ambiente: dict[str, str]) -> subprocess.CompletedProcess[str]:
        try:
            return self.executar(linha, capture_output=True, encoding="utf-8", errors="replace", env=ambiente,
                                 timeout=TIMEOUT_DOCKER_S)
        except (subprocess.TimeoutExpired, OSError) as erro:
            raise ErroDocker(f"{' '.join(linha[:3])}: {erro}") from erro
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_erp_qa.py -q`
Expected: PASS (40 testes)

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/erp_qa.py tests/test_erp_qa.py
git commit -m "teste de usuário: comando docker do ERP que falha vira Infra, e docker que não executa vira ErroDocker

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: `erp_no_ar` sobe, espera e sempre derruba

**Files:**
- Modify: `revisor_ia/erp_qa.py`
- Test: `tests/test_erp_qa.py`

- [ ] **Step 1: Escrever os testes que falham**

Em `tests/test_erp_qa.py`, trocar a linha `from conftest import DockerFalso, config_teste` por:

```python
from conftest import DockerFalso, RepoTeste, config_teste
```

E acrescentar no fim:

```python
class EsperarFalso:
    """No lugar do `aguardar_pronto`: grava o pedido, guarda o `vivo` e responde `pronto`."""

    def __init__(self, pronto=True):
        self.pronto = pronto
        self.chamadas = []
        self.vivo = None

    def __call__(self, url, teto_s, vivo):
        self.chamadas.append((url, teto_s))
        self.vivo = vivo
        return self.pronto


def repo_com_branch(tmp_path, monkeypatch):
    monkeypatch.setenv("REVISOR_DIR_BASE", str(tmp_path / "base"))
    repo = RepoTeste(tmp_path)
    repo.branch("feature/PROJ-1")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("branch")
    repo.buscar()
    return repo, repo.head("feature/PROJ-1")


def pasta_do_erp(tmp_path):
    return tmp_path / "base" / "trabalho" / "qa" / RODADA.valor / "erp"


def subir(repo, head, docker, esperar):
    return erp_qa.erp_no_ar(CONFIG_ERP, repo.git, head, RODADA, executar=docker, esperar=esperar)


def test_sobe_o_erp_da_branch_entrega_as_urls_e_derruba_tudo_no_fim(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker, esperar = DockerFalso(), EsperarFalso()
    with subir(repo, head, docker, esperar) as urls:
        assert (pasta_do_erp(tmp_path) / "src" / "B.java").exists()
        assert (pasta_do_erp(tmp_path) / "CLAUDE.md").exists()  # o build lê a árvore inteira
        assert docker.resumo() == ["rm -f", "network rm", "network create", "run -d"]
    assert urls == erp_qa.UrlsDoErp(interna="http://erp:8080", externa="http://127.0.0.1:8090")
    assert esperar.chamadas == [("http://127.0.0.1:8090/wicket", 600)]
    assert docker.resumo()[-2:] == ["rm -f", "network rm"]
    assert docker.linhas()[-2:] == [["docker", "rm", "-f", "revisor-erp-proj-1-20261214100000"],
                                    ["docker", "network", "rm", "revisor-qa-proj-1-20261214100000"]]
    assert not pasta_do_erp(tmp_path).exists()
    assert str(pasta_do_erp(tmp_path)) not in repo.git("worktree", "list")


def test_docker_run_leva_a_senha_so_no_ambiente_e_a_fonte_so_para_leitura(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker = DockerFalso()
    with subir(repo, head, docker, EsperarFalso()):
        pass
    linha, opcoes = next((linha, opcoes) for linha, opcoes in docker.chamadas if linha[1] == "run")
    assert opcoes["env"]["DB_PASS"] == "senha-banco-segredo-1"
    assert "senha-banco-segredo-1" not in " ".join(linha)
    assert linha[linha.index("-v") + 1] == f"{pasta_do_erp(tmp_path)}:/fonte:ro"


def test_a_espera_pergunta_ao_docker_se_o_container_da_rodada_vive(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker, esperar = DockerFalso({("inspect",): (0, "true\n", "")}), EsperarFalso()
    with subir(repo, head, docker, esperar):
        assert esperar.vivo() is True
        assert docker.linhas()[-1] == ["docker", "inspect", "-f", "{{.State.Running}}",
                                       "revisor-erp-proj-1-20261214100000"]


def test_erp_que_nao_fica_pronto_sobe_erp_nao_subiu_com_o_log_e_limpa_tudo(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker = DockerFalso({("logs",): (0, "[ERROR] COMPILATION ERROR\n", "")})
    with pytest.raises(erp_qa.ErpNaoSubiu) as erro, subir(repo, head, docker, EsperarFalso(pronto=False)):
        pytest.fail("o corpo do with não roda sem o ERP no ar")
    assert "COMPILATION ERROR" in erro.value.log
    assert docker.resumo()[-3:] == ["logs --tail", "rm -f", "network rm"]
    assert not pasta_do_erp(tmp_path).exists()


def test_sinal_de_infra_no_log_sobe_infra(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker = DockerFalso({("logs",): (0, "[ERROR] Could not transfer artifact br.com:lib:pom:2.1\n", "")})
    with pytest.raises(erp_qa.Infra), subir(repo, head, docker, EsperarFalso(pronto=False)):
        pytest.fail("o corpo do with não roda sem o ERP no ar")
    assert docker.resumo()[-2:] == ["rm -f", "network rm"]


def test_erro_dentro_do_with_propaga_e_derruba_tudo(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker = DockerFalso()
    with pytest.raises(RuntimeError, match="tester quebrou"), subir(repo, head, docker, EsperarFalso()):
        raise RuntimeError("tester quebrou")
    assert docker.resumo()[-2:] == ["rm -f", "network rm"]
    assert not pasta_do_erp(tmp_path).exists()


def test_rede_que_nao_cria_sobe_infra_sem_rodar_o_container(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker = DockerFalso({("network", "create"): (1, "", "Error response from daemon: network exists")})
    with pytest.raises(erp_qa.Infra, match="network exists"), subir(repo, head, docker, EsperarFalso()):
        pytest.fail("o corpo do with não roda sem o ERP no ar")
    assert docker.resumo() == ["rm -f", "network rm", "network create", "rm -f", "network rm"]
    assert not pasta_do_erp(tmp_path).exists()


def test_sobra_de_rodada_interrompida_e_limpa_antes_de_subir(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    repo.git("worktree", "add", "--detach", str(pasta_do_erp(tmp_path)), head)
    with subir(repo, head, DockerFalso(), EsperarFalso()):
        assert (pasta_do_erp(tmp_path) / "src" / "B.java").exists()
    assert not pasta_do_erp(tmp_path).exists()


def test_sem_revisor_dir_base_sobe_infra_sem_chamar_o_docker(tmp_path):
    repo = RepoTeste(tmp_path)
    docker = DockerFalso()
    with pytest.raises(erp_qa.Infra, match="REVISOR_DIR_BASE"), subir(repo, repo.head("master"), docker,
                                                                       EsperarFalso()):
        pytest.fail("o corpo do with não roda sem o ERP no ar")
    assert docker.chamadas == []
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_erp_qa.py -q -k "sobe or docker_run or espera_pergunta or pronto_sobe or infra or with or rede_que or sobra or dir_base"`
Expected: FAIL com `AttributeError: module 'revisor_ia.erp_qa' has no attribute 'erp_no_ar'`

- [ ] **Step 3: Implementar**

Em `revisor_ia/erp_qa.py`, trocar o bloco de imports pelo bloco final do módulo:

```python
import contextlib
import http.client
import os
import re
import subprocess
import time
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

from .agente import ErroDocker, ambiente_minimo
from .config import IMAGEM_ERP_QA, PREFIXO_ERP, PREFIXO_REDE, Configuracao, locais
from .constantes import LIMITE_MENSAGEM_ERRO
from .preparador import ErroGit, Git, limpar_worktree
from .vigia import Pendente
```

Acrescentar às constantes:

```python
MSG_SEM_BASE = ("o ERP da branch só sobe com REVISOR_DIR_BASE (modo PyCharm): no modo container, a pasta de "
                "trabalho é um volume que o docker run do host não monta")
```

E no fim do arquivo:

```python
def _pasta_no_host(rodada: NomeDaRodada) -> str:
    """Só no modo PyCharm a pasta de trabalho é um caminho do host, que o `docker run -v` consegue montar."""
    lugar = locais()
    if lugar.origem_trabalho != lugar.dir_trabalho:
        raise Infra(MSG_SEM_BASE)
    return rodada.pasta_do_erp(lugar.dir_trabalho)


def _criar_worktree(git: Git, head: str, pasta: str) -> None:
    """A árvore inteira da branch, com `CLAUDE.md` e arquivos de segredo: quem a lê é o build, não um agente."""
    os.makedirs(os.path.dirname(pasta), exist_ok=True)
    git("worktree", "add", "--detach", pasta, head)


def _limpar(docker: Docker, git: Git, rodada: NomeDaRodada, pasta: str) -> None:
    """Container, worktree e rede, nessa ordem (a rede só sai sem container ligado). Nunca levanta, para não
    esconder o erro de quem chamou."""
    docker.tentar(["docker", "rm", "-f", rodada.container()])
    with contextlib.suppress(ErroGit):
        limpar_worktree(git, pasta)
    docker.tentar(["docker", "network", "rm", rodada.rede()])


def _esperar_pronto(config: Configuracao, rodada: NomeDaRodada, docker: Docker, esperar) -> UrlsDoErp:
    """As URLs, se o `/wicket` responder 200 no teto; senão, o fim do log do container decide a exceção."""
    urls = urls_do_erp(config)
    if esperar(f"{urls.externa}{CAMINHO_PRONTO}", TETO_BOOT_S, lambda: docker.vivo(rodada.container())):
        return urls
    log_do_erp = docker.fim_do_log(rodada.container())
    raise classificar_falha(log_do_erp)(log_do_erp)


@contextlib.contextmanager
def erp_no_ar(config: Configuracao, git: Git, head: str, rodada: NomeDaRodada, executar=subprocess.run,
              esperar=aguardar_pronto) -> Iterator[UrlsDoErp]:
    """O ERP do commit `head` no ar durante o `with`, na rede `revisor-qa-<rodada>`. Sobe `Infra` ou `ErpNaoSubiu`
    se não ficar pronto. Container, worktree e rede saem no fim, também com erro; a sobra de uma rodada
    interrompida sai antes de subir."""
    docker = Docker(executar)
    pasta = _pasta_no_host(rodada)
    _limpar(docker, git, rodada, pasta)
    try:
        docker.rodar(["docker", "network", "create", rodada.rede()])
        _criar_worktree(git, head, pasta)
        docker.rodar(comando_erp(config, rodada, pasta), ambiente_erp(config))
        yield _esperar_pronto(config, rodada, docker, esperar)
    finally:
        _limpar(docker, git, rodada, pasta)
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_erp_qa.py -q`
Expected: PASS (49 testes)

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/erp_qa.py tests/test_erp_qa.py
git commit -m "teste de usuário: erp_no_ar sobe o ERP da branch na rede da rodada e sempre derruba container, worktree e rede

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: a imagem `revisor-ia-erp-qa` e as travas dos artefatos

**Files:**
- Create: `erp-qa/Dockerfile`, `erp-qa/subir.sh`
- Test: `tests/test_artefatos.py`

- [ ] **Step 1: Escrever os testes que falham**

Em `tests/test_artefatos.py`, trocar os imports do topo por:

```python
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
```

E acrescentar no fim:

```python
def test_imagem_do_erp_fixa_maven_e_node_e_nao_leva_credencial():
    texto = (RAIZ / "erp-qa/Dockerfile").read_text(encoding="utf-8")
    assert "FROM maven:3.9.4-eclipse-temurin-17" in texto
    assert re.search(r"^FROM node:18\.\d+\.\d+-bookworm-slim AS node$", texto, re.MULTILINE)
    assert "settings.xml" not in texto and "TOKEN" not in texto.upper()
    assert 'ENTRYPOINT ["/opt/erp-qa/subir.sh"]' in texto


def test_subir_do_erp_monta_os_d_dentro_do_container_sem_imprimir_o_ambiente():
    texto = (RAIZ / "erp-qa/subir.sh").read_text(encoding="utf-8")
    for trecho in ("set -euo pipefail", "-Dfile.encoding=UTF-8", "RODAR_SCHEDULE=false",
                   "AMBIENTE_DESENVOLVIMENTO=true", '-DDB_PASS="$DB_PASS"', "br.com.controlese.jetty.StartApp",
                   "--exclude=.git"):
        assert trecho in texto, trecho
    assert "set -x" not in texto and "echo" not in texto and "printenv" not in texto


def test_settings_xml_nunca_vai_para_a_fonte_do_erp():
    linhas = [l for l in (RAIZ / "erp-qa/subir.sh").read_text(encoding="utf-8").splitlines() if "settings.xml" in l]
    assert linhas and all("-s /run/erp-qa/settings.xml" in l for l in linhas)


def test_porta_publicada_so_em_127_e_senha_so_pelo_nome_no_codigo():
    fontes = "\n".join(p.read_text(encoding="utf-8") for p in sorted((RAIZ / "revisor_ia").glob("*.py")))
    publicadas = re.findall(r'"--publish",\s*f?"([^"]*)"', fontes)
    assert publicadas and all(p.startswith("127.0.0.1:") for p in publicadas)
    assert not re.search(r'"-p",\s*f"', fontes)
    assert not re.search(r'"-e",\s*f?"[^"]*(?:PASS|SENHA|TOKEN)[^"]*=', fontes)
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_artefatos.py -q`
Expected: FAIL com `FileNotFoundError` para `erp-qa/Dockerfile` e `erp-qa/subir.sh`;
`test_porta_publicada_so_em_127_...` já passa (a Task 6 criou o `--publish`)

- [ ] **Step 3: Implementar**

Criar `erp-qa/Dockerfile`:

```dockerfile
# Imagem do ERP da branch no teste de usuário: revisor-ia-erp-qa:fase1.
# Maven e JDK 17 vêm da imagem base; o Node 18 é copiado da imagem oficial, com versão fixa.
# Nenhuma credencial entra na imagem: o arquivo do Artifactory é montado só para leitura no docker run.
FROM node:18.20.8-bookworm-slim AS node

FROM maven:3.9.4-eclipse-temurin-17
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
 && node --version && npm --version
COPY subir.sh /opt/erp-qa/subir.sh
# Num checkout do Windows o script pode vir com CRLF; o bash não o roda assim.
RUN sed -i 's/\r$//' /opt/erp-qa/subir.sh && chmod 0755 /opt/erp-qa/subir.sh
ENV LANG=C.UTF-8
EXPOSE 8080
ENTRYPOINT ["/opt/erp-qa/subir.sh"]
```

Criar `erp-qa/subir.sh`:

```bash
#!/usr/bin/env bash
# Sobe o ERP da branch dentro do container revisor-erp-<rodada>.
# A fonte chega só para leitura em /fonte e é copiada para /erp: o build não escreve na worktree do host.
# DB_URL, DB_USER e DB_PASS chegam pelo ambiente (docker run -e NOME) e só viram -D aqui, no java.
# Nada aqui imprime o ambiente.
set -euo pipefail

: "${DB_URL:?DB_URL ausente}" "${DB_USER:?DB_USER ausente}" "${DB_PASS:?DB_PASS ausente}"
export AMBIENTE_DESENVOLVIMENTO=true RODAR_SCHEDULE=false

mkdir -p /erp
tar -C /fonte --exclude=.git -cf - . | tar -C /erp --no-same-owner -xf -
cd /erp

mvn -B -q compile dependency:build-classpath -Dmdep.outputFile=cp.txt -DskipTests -Dskip.angular.build=true \
    -s /run/erp-qa/settings.xml
(cd src/angular && npm ci && npm run build:prod)

exec java -Dfile.encoding=UTF-8 \
    -DAMBIENTE_DESENVOLVIMENTO=true -DRODAR_SCHEDULE=false \
    -DDB_URL="$DB_URL" -DDB_USER="$DB_USER" -DDB_PASS="$DB_PASS" \
    -DDB_DRIVER=com.mysql.cj.jdbc.Driver -DDB_DIALECT=org.hibernate.dialect.MySQL8Dialect \
    -cp "target/classes:$(cat cp.txt)" br.com.controlese.jetty.StartApp
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_artefatos.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

O `chmod` do Dockerfile já garante o bit de execução na imagem; o `update-index` é para quem roda o script fora
dela.

```bash
git add erp-qa/Dockerfile erp-qa/subir.sh tests/test_artefatos.py
git update-index --chmod=+x erp-qa/subir.sh
git commit -m "teste de usuário: imagem revisor-ia-erp-qa compila a branch e sobe o StartApp com as senhas só no ambiente

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: README exige token só de leitura do Artifactory, e a suíte inteira

**Files:**
- Modify: `README.md` (seção "Teste de usuário (em construção)", depois do item "**Parte B**")

- [ ] **Step 1: Escrever o aviso**

Em `README.md`, logo depois da linha
`- **Parte B** (janelas, ERP em container, planejador e testers, ligação no ciclo): a fazer.`, acrescentar:

```markdown

**`settings.xml` do Artifactory (`REVISOR_MAVEN_SETTINGS`): use um token só de leitura, criado para esta
máquina.** O `pom.xml` da branch revisada roda no build do ERP com esse arquivo montado, e um plugin malicioso
pode lê-lo. O arquivo fica fora do repositório e nunca é copiado para a worktree.
```

- [ ] **Step 2: Rodar a suíte inteira e as checagens**

Run:

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check revisor_ia/config.py revisor_ia/agente.py revisor_ia/erp_qa.py tests/conftest.py tests/test_config.py tests/test_agente.py tests/test_erp_qa.py tests/test_artefatos.py
.venv/bin/mypy
```

Expected:
- Todos os testes passam: os de antes mais 61 novos.
  - 7 de config e do exemplo de ambiente;
  - 1 do agente (o teste de órfãos foi trocado, sem somar);
  - 49 do `erp_qa`;
  - 4 de artefatos.
- O `ruff` fica limpo nos arquivos listados.
- O `mypy` fica sem erro em `config.py`, `agente.py` e `erp_qa.py`.

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: README exige token só de leitura do Artifactory no settings.xml do ERP de teste

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: conferência manual na máquina (exige o `settings.xml` e o banco de dev)

Não é TDD: confere que a imagem compila e que uma branch real sobe. **Exige:**
- Docker;
- o `settings.xml` do Artifactory (token só de leitura) no caminho de `REVISOR_MAVEN_SETTINGS`;
- o `revisor.env` com `REVISOR_DIR_BASE`, `REVISOR_BANCO_*` do banco de dev e o clone já feito por uma execução
  do serviço.

**Cuidado:** subir uma branch roda as migrações dela no banco de dev (`AtualizarErp`). A B3 não tem o
`banco_preparado`, que é da B4. Use só a master ou uma branch **sem migração nova**.

- [ ] **Step 1: Montar a imagem e os volumes**

```bash
docker build -t revisor-ia-erp-qa:fase1 erp-qa
docker volume create revisor-maven
docker volume create revisor-node
```

Expected: o build termina e imprime as versões do `node` (v18.20.8) e do `npm`.

- [ ] **Step 2: Subir a master e abrir no navegador**

```bash
.venv/bin/python - <<'EOF'
import os, time
from revisor_ia import erp_qa, preparador
from revisor_ia.config import aplicar_arquivo_env, carregar, locais
aplicar_arquivo_env(os.environ, None)
config = carregar()
config.exigir_credenciais_teste()
git = preparador.Git(locais().dir_clone, preparador.ambiente_git(config.bitbucket_token))
preparador.buscar(git)
head = git("rev-parse", "origin/master").strip()
inicio = time.monotonic()
with erp_qa.erp_no_ar(config, git, head, erp_qa.NomeDaRodada("manual-master")) as urls:
    print(urls, f"pronto em {time.monotonic() - inicio:.0f} s")
    input("Abra a URL externa no navegador; Enter derruba o ERP. ")
EOF
```

Expected: imprime `UrlsDoErp(interna='http://erp:8080', externa='http://127.0.0.1:8090') pronto em N s`, e
`http://127.0.0.1:8090/wicket` abre o login do ERP. Observar e anotar no PR:
- o tempo da primeira subida, com o cache vazio, e o da segunda. Se a primeira passar de 600 s, a máquina
  precisa de um aquecimento do `revisor-maven` antes do primeiro teste real (anotar para a B6);
- `docker ps --filter name=revisor-erp-` mostra o container com `127.0.0.1:8090->8080/tcp`, e nunca
  `0.0.0.0`;
- `docker exec revisor-erp-manual-master ls /erp` não tem `.git`, e o `settings.xml` não aparece em
  `<REVISOR_DIR_BASE>/trabalho/qa/manual-master/erp`;
- `ps aux | grep docker` no host, durante a subida, não mostra a senha.

- [ ] **Step 3: Conferir a limpeza depois do Enter**

```bash
docker ps -a --filter name=revisor-erp-
docker network ls --filter name=revisor-qa-
git -C "<REVISOR_DIR_BASE>/repo" worktree list
```

Expected: nenhum container, nenhuma rede, e a worktree `qa/manual-master/erp` fora da lista.

- [ ] **Step 4: Branch sem migração nova**

Repetir o Step 2 com `head = git("rev-parse", "origin/feature/<CHAVE>").strip()` e
`erp_qa.NomeDaRodada("manual-branch")`. Use uma branch aberta sem SQL novo. Expected: o mesmo resultado do
Step 2.

- [ ] **Step 5: Falhas**

- Uma branch que não compila: o Step 2 termina em `ErpNaoSubiu` com o `COMPILATION ERROR` no `.log`, antes dos
  600 s, porque o container morre. Na falta de uma branch assim, use uma branch descartável com um erro de
  sintaxe num `.java`.
- `REVISOR_MAVEN_SETTINGS` apontando para uma cópia com o token trocado por um inválido, e o volume
  `revisor-maven` apagado (`docker volume rm revisor-maven && docker volume create revisor-maven`): o Step 2
  termina em `Infra`, com `Could not transfer artifact` ou `Could not resolve dependencies` na mensagem.
- No meio da espera, `Ctrl+C`: o Step 3 mostra tudo limpo.
- No meio da espera, `kill -9` no processo do Python: o container e a rede ficam. Depois,
  `.venv/bin/python -c "from revisor_ia.agente import remover_orfaos; remover_orfaos()"` e o Step 3 mostram tudo
  limpo, menos a worktree, que sai na próxima `erp_no_ar` da mesma rodada.

- [ ] **Step 6:** Anotar no PR o resultado de cada passo, os tempos e o que divergiu das pendências abaixo.

## Pendências com o Cauã (antes da Task 11)

Supostas, sem conferência no código do ERP. Se alguma estiver errada, ela muda o `subir.sh` ou `url_jdbc`, e os
testes de artefato acompanham.

1. **Nomes das propriedades** `DB_URL`, `DB_USER`, `DB_PASS`, `DB_DRIVER` e `DB_DIALECT`, além de
   `-Dfile.encoding=UTF-8`. Vêm do plano antigo da Parte B.
2. **Formato da URL JDBC:** `jdbc:mysql://<host>:<porta>/<schema>?sslMode=REQUIRED&characterEncoding=UTF-8`. O
   `sslMode=REQUIRED` vem do comentário de `banco_erp.py`, e o `characterEncoding` é suposição. Falta saber se o
   ERP de dev usa outros parâmetros, como `serverTimezone` ou `useSSL`. O `REVISOR_BANCO_HOST` precisa ser
   alcançável de dentro do container: um IP da rede, nunca `localhost`.
3. **Driver e dialeto:** `com.mysql.cj.jdbc.Driver` e `org.hibernate.dialect.MySQL8Dialect`.
4. **`AMBIENTE_DESENVOLVIMENTO` e `RODAR_SCHEDULE`:** variável de ambiente ou `-D`? O plano manda os dois.
5. **Entrada e prontidão:** a classe `br.com.controlese.jetty.StartApp`, a porta 8080 dentro do container e o
   `/wicket` respondendo 200 quando o ERP está pronto. Vêm do desenho antigo.
6. **Build:**
   - `-Dskip.angular.build=true`, `src/angular` e `npm run build:prod`;
   - o Jetty, com o cwd na raiz, lê o front compilado sem passo extra?
   - o `pom.xml` usa plugin de git (`git-commit-id`, `buildnumber`)? O `.git` fica fora da cópia;
   - o `npm ci` precisa de `.npmrc` com token (registro privado)?
7. **Recursos:** 6 GB bastam para Maven, Angular e Jetty, e o Docker Desktop do Windows tem esse tanto? Fuso
   horário: o ERP precisa de `-Duser.timezone=America/Sao_Paulo`?
8. **Tempo:** com o cache vazio, a primeira subida cabe nos 600 s?
