# Teste de usuário B4: a bancada (planejador, ERP e testers) — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `Bancada(config, recursos).testar(rodada)` roda o teste de usuário de uma rodada de ponta a ponta. Analisa
a migração, prepara o banco, roda o planejador, sobe o ERP da branch e roda o tester admin e depois o tester
permissões. Devolve um `TesteDaRodada` pronto para a B5 publicar. Não publica nem grava nada.

**Architecture:** Quatro módulos novos e mudanças pequenas em cinco que já existem:

- `tester_qa.py`: o `docker run` do tester e o ambiente dele.
- `novnc_qa.py`: o repasse do noVNC para o host e a abertura do navegador.
- `log_do_erp.py`: a conferência do log do ERP antes de ele virar achado.
- `sessoes_qa.py`: as sessões do Claude (idempotência, planejador, testers), em que falha vira valor.
- `bancada.py`: a orquestração dentro de `worktree` → `banco_preparado` → `erp_no_ar`.

**Tech Stack:** Python 3.12 (biblioteca padrão: `xml.etree`, `threading`, `webbrowser`), pytest, Docker. Nenhuma
dependência nova.

**Spec:** `docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md`:

- B-D2 a B-D5 e B-D9;
- seção 3, linhas `agente.py`, `bancada.py` e `ExecucoesDoTeste`;
- seção 4, passos 1 a 6;
- seção 5;
- seção 6, "Container do tester" e o log do ERP.

---

## Antes de começar

- Branch: `feature/teste-usuario-b4`, a partir de `main` (`3c1caf9` ou depois).
- Leia `CLAUDE.md`, `revisor_ia/CLAUDE.md`, `tests/CLAUDE.md` e `docs/teste-usuario/README.md`. Valem TDD e object
  calisthenics:
  - um nível de indentação por função;
  - sem `else`;
  - função com até 15 linhas e classe com até 50;
  - no máximo 2 variáveis de instância por classe com comportamento (registros `dataclass(frozen=True)` sem
    comportamento estão fora dessa regra).
- Comandos de checagem, rodados do diretório do repo:

```bash
.venv/bin/ruff check revisor_ia tests
.venv/bin/mypy
.venv/bin/python -m pytest -q
```

- O `ruff` e o `mypy` acusam erros antigos em outros arquivos. Os arquivos deste plano precisam ficar sem erro; os
  outros não se corrigem aqui.
- Nenhum teste chama Docker, Claude, MySQL ou o ERP de verdade:
  - o Docker é o `DockerFalso`;
  - o `claude -p` é o `ExecutarFalso`;
  - o ERP é o `SubirErpFalso` (novo, Task 8);
  - o banco do ERP é o `_BancoFalso` de `tests/test_preparar_banco.py`;
  - o git é o `RepoTeste`.

## Decisões deste plano (diferenças em relação à spec, corrigidas nela na Task 11)

1. **noVNC por um container de repasse.** Conferido no Docker 29.9.3 desta máquina: um container só numa rede
   `--internal` não publica porta (`curl 127.0.0.1:18081` deu `000`). O B-D3, como está, não funciona. O
   repasse `revisor-novnc-<rodada>` usa a imagem `revisor-ia-saida-qa` com `--entrypoint socat` (o socat já está
   nela). Ele fica na `bridge`, publica `127.0.0.1:<REVISOR_PORTA_NOVNC>`, entra na rede da rodada e repassa para
   `tester:6080`. O tester entra na rede com `--network-alias tester`.
   - Conferido também: com o repasse no ar, `127.0.0.1` respondeu `200` e o container interno continuou sem
     saída (`wget example.com`: `bad address`).
   - O socat só alcança `tester:6080`, então não vira saída para fora.
   - O repasse só sobe com `REVISOR_JANELAS=true`. Sem janelas ninguém olha a tela, e uma porta 6080 ocupada no
     host derrubaria o teste por nada.
   - O navegador do host abre numa thread, quando `vnc.html` responde 200 (teto de 120 s). Abrir antes de o
     tester subir daria conexão recusada.
2. **O planejador roda antes do ERP**, logo depois de `banco_preparado`. O `comando_docker` monta a
   `<dir_trabalho>` inteira, e com o ERP no ar ela tem `qa/<rodada>/erp`, a árvore inteira da branch com os
   arquivos de segredo. Rodando antes, o planejador não lê essa pasta. E, sem plano, o ERP nem sobe: são 10 min
   a menos.
3. **A sessão do tester fica em `tester_qa.py`, e não em `agente.py`.** O `saida_qa` importa `agente`, então
   `agente` importar `saida_qa.ambiente_da_saida` faria um ciclo de import.
4. **O tester roda uma vez só** (`agente.executar_uma_vez`), sem as 3 tentativas de `executar_agente`. Uma sessão
   leva até 1 h e cria dados `QA-<CHAVE>` no banco. O teto é `config.timeout_teste_s`, com
   `executar_docker(..., timeout_s=)` e `janela.executor_do_tester`.
5. **O tester monta só a worktree do agente** (`locais().dir_worktree` em `/trabalho/wt`), e não a
   `<dir_trabalho>` inteira: assim não vê a worktree do ERP.
6. **`testar` devolve `TesteDaRodada`**, e não `ExecucoesDoTeste`: a B5 precisa também do `PreparoBanco`, das
   perguntas sem gabarito, da pasta das evidências e das métricas. O marcador "reset pendente" fica na B5, em
   volta de `bancada.testar`: grava antes, apaga depois. A devolução do banco acontece dentro de `testar`.
7. **`ErpNaoSubiu` vira uma `ExecucaoDoTester` de papel `ERP`** com um achado bloqueante. O `reprova`, o
   `completo`, o relatório e o comentário de `relatorio_qa` funcionam sem mudança.
8. **O log do ERP é omitido inteiro** se tiver uma credencial (do `.env` ou de um `<server>` do `settings.xml`) ou
   se o `settings.xml` não puder ser lido. No lugar dele vai uma frase com o nome da credencial. Sem credencial,
   o log passa por `util.neutralizar`.
9. **`Infra` sobe depois da devolução do banco**, com `erro.aviso_banco = preparo.falha_ao_devolver`. A B5 usa
   esse aviso para o `comentario_aviso`. `Infra` com o aviso vazio é o caso comum.
10. **TetoPassos no tester dá `saida=None`.** O `claude -p` não devolve `structured_output` no
    `error_max_turns`, então não há saída parcial para validar.
11. **Pasta da rodada:** `<dir_trabalho>/qa/<rodada>/teste`, com modo 0777, porque o tester (uid 10001) escreve
    numa pasta criada pelo usuário do host. O `tester/entrypoint.sh` ganha `umask 0000`, para o host conseguir
    apagar o que o tester grava. A bancada não apaga a pasta: a B5 arquiva, e o `erp_qa.limpar_sobras` do ciclo
    seguinte apaga a sobra.

## Arquivos

| Arquivo | O que muda |
|---|---|
| `revisor_ia/agente.py` | `executar_docker(..., timeout_s)`, `comando_docker(..., catalogos)`, `executar_agente(..., catalogos)`, `executar_uma_vez`, `PREFIXO_NOVNC` nos órfãos |
| `revisor_ia/janela.py` | `executor_do_tester` |
| `revisor_ia/config.py` | `PREFIXO_NOVNC`, `APELIDO_TESTER` |
| `revisor_ia/erp_qa.py` | `NomeDaRodada.tester/novnc/pasta_do_teste`, `FalhaDoErp.aviso_banco`, `novnc_no_ar` em `erp_no_ar` |
| `revisor_ia/novnc_qa.py` (novo) | repasse do noVNC e navegador do host |
| `revisor_ia/tester_qa.py` (novo) | `comando_tester`, `ambiente_do_tester`, schema do tester |
| `revisor_ia/log_do_erp.py` (novo) | `credenciais_do_maven`, `log_publicavel` |
| `revisor_ia/relatorio_qa.py` | `ExecucoesDoTeste` |
| `revisor_ia/sessoes_qa.py` (novo) | `Executores`, `AlvoDoTeste`, `Plano`, `SessoesDoTeste` |
| `revisor_ia/bancada.py` (novo) | `Recursos`, `TesteDaRodada`, `Bancada`, `recursos_padrao` |
| `tester/entrypoint.sh` | `umask 0000` |
| `tests/conftest.py` | `config_qa`, `PLANO_QA`, `SubirErpFalso` |
| testes | `test_agente`, `test_janela`, `test_erp_qa`, `test_novnc_qa`, `test_tester_qa`, `test_log_do_erp`, `test_relatorio_qa`, `test_sessoes_qa`, `test_bancada`, `test_artefatos` |
| docs | spec da Parte B, `revisor_ia/CLAUDE.md` |

---

### Task 1: o teto do `claude -p` por sessão e a sessão de uma tentativa só

**Files:**
- Modify: `revisor_ia/agente.py`
- Modify: `revisor_ia/janela.py`
- Test: `tests/test_agente.py`, `tests/test_janela.py`

- [ ] **Step 1: Write the failing tests**

No fim de `tests/test_agente.py` (acrescente `import pytest`, `ExecutarFalso`, `resultado_cli` e `saida` aos
imports de `conftest` e `VALIDADOR` ao import de `revisor_ia.revisor`):

```python
def test_executar_docker_usa_o_teto_pedido(monkeypatch):
    tetos = []

    def run_falso(linha, **opcoes):
        tetos.append(opcoes["timeout"])
        if len(tetos) == 1:
            raise subprocess.TimeoutExpired(linha, 1)
        return subprocess.CompletedProcess(linha, 0, "", "")

    monkeypatch.setattr(agente.subprocess, "run", run_falso)
    assert agente.executar_docker(comando("n-t1"), "p", {}, timeout_s=3600) == (None, "", "agente passou de 3600 s")
    assert tetos[0] == 3600


def test_executar_uma_vez_devolve_a_saida_e_as_metricas():
    estruturada, metricas = agente.executar_uma_vez(ExecutarFalso(resultado_cli()), comando(), "p", {}, VALIDADOR)
    assert estruturada == saida() and metricas.passos == 8


def test_executar_uma_vez_nao_repete_a_sessao_que_falhou():
    executar = ExecutarFalso(resultado_cli(subtype="error_during_execution", is_error=True, result="quebrou"),
                             resultado_cli())
    with pytest.raises(agente.FalhaAgente):
        agente.executar_uma_vez(executar, comando(), "p", {}, VALIDADOR)
    assert len(executar.chamadas) == 1


def test_executar_uma_vez_sem_saida_mostra_o_erro_da_execucao():
    with pytest.raises(agente.FalhaAgente, match="agente passou de 3600 s"):
        agente.executar_uma_vez(ExecutarFalso((None, "", "agente passou de 3600 s")), comando(), "p", {}, VALIDADOR)


def test_executar_uma_vez_com_imagem_ausente_e_erro_docker():
    with pytest.raises(agente.ErroDocker):
        agente.executar_uma_vez(ExecutarFalso((125, "", "Unable to find image")), comando(), "p", {}, VALIDADOR)
```

No fim de `tests/test_janela.py`:

```python
def test_executor_do_tester_sem_janela_e_o_docker_com_o_teto_do_teste():
    executar = janela.executor_do_tester(config_teste(janelas=False, timeout_teste_s=3600))
    assert executar.func is agente.executar_docker and executar.keywords == {"timeout_s": 3600}


def test_executor_do_tester_com_janela_usa_o_teto_do_teste():
    executar = janela.executor_do_tester(config_teste(janelas=True, timeout_teste_s=3600), TerminalFalso)
    assert isinstance(executar, janela.ExecutarEmJanela) and executar.timeout_s == 3600
```

- [ ] **Step 2: Run them and see them fail**

Run: `.venv/bin/python -m pytest -q tests/test_agente.py tests/test_janela.py`
Expected: FAIL. O primeiro falha com `TypeError: executar_docker() got an unexpected keyword argument 'timeout_s'`;
os outros, com `AttributeError: ... 'executar_uma_vez'` e `... 'executor_do_tester'`.

- [ ] **Step 3: Implement**

Em `revisor_ia/agente.py`, troque `executar_docker` e acrescente `executar_uma_vez` logo depois de `interpretar`:

```python
def executar_docker(comando: list[str], prompt: str, ambiente: dict[str, str], timeout_s: int = TIMEOUT_AGENTE_S):
    nome = nome_do_container(comando)
    try:
        resultado = subprocess.run(comando, input=prompt, capture_output=True, encoding="utf-8", errors="replace",
                                   env=ambiente, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        remover_container(nome, ambiente)
        return None, "", mensagem_de_timeout(timeout_s)
    return resultado.returncode, resultado.stdout, resultado.stderr
```

```python
def executar_uma_vez(executar, comando: list[str], prompt: str, ambiente: dict[str, str],
                     validador: Draft202012Validator) -> tuple[dict, Metricas]:
    """Uma tentativa só, para a sessão que muda o mundo: o tester cria dados no banco e leva até uma hora."""
    codigo, saida_padrao, saida_erro = executar(comando, prompt, ambiente)
    if codigo in CODIGOS_ERRO_DOCKER:
        raise ErroDocker(truncar(saida_erro))
    if not saida_padrao.strip():
        raise FalhaAgente(f"código {codigo}: {truncar(saida_erro) or 'sem saída'}", Metricas())
    return interpretar(saida_padrao, validador)
```

Em `revisor_ia/janela.py`, acrescente `from functools import partial` e troque `executor_de` por:

```python
def _escolher(config, terminal_encontrado, sem_janela, timeout_s: int):
    if not config.janelas:
        return sem_janela
    terminal = terminal_encontrado()
    if terminal is None:
        log.warning("%s", MSG_SEM_TERMINAL)
        return sem_janela
    return ExecutarEmJanela(terminal, timeout_s)


def executor_de(config, terminal_encontrado=terminal_disponivel):
    """`executar_docker` sem janelas; com REVISOR_JANELAS=true e um terminal, cada sessão abre numa janela."""
    return _escolher(config, terminal_encontrado, executar_docker, TIMEOUT_AGENTE_S)


def executor_do_tester(config, terminal_encontrado=terminal_disponivel):
    """Como `executor_de`, com o teto de `REVISOR_TIMEOUT_TESTE_S`: o tester leva mais que o revisor."""
    sem_janela = partial(executar_docker, timeout_s=config.timeout_teste_s)
    return _escolher(config, terminal_encontrado, sem_janela, config.timeout_teste_s)
```

- [ ] **Step 4: Run them and see them pass**

Run: `.venv/bin/python -m pytest -q tests/test_agente.py tests/test_janela.py`
Expected: PASS, com os testes antigos (`executor_de(...) is agente.executar_docker`) ainda verdes.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/agente.py revisor_ia/janela.py tests/test_agente.py tests/test_janela.py
git commit -m "teste de usuário: a sessão do tester roda uma vez só, com o teto do teste"
```

---

### Task 2: catálogos só para leitura no container do planejador

**Files:**
- Modify: `revisor_ia/agente.py` (`comando_docker`, `executar_agente`)
- Test: `tests/test_agente.py`

- [ ] **Step 1: Write the failing tests**

```python
def test_comando_docker_monta_os_catalogos_so_para_leitura_quando_pedido():
    linha = agente.comando_docker(config_teste(), "revisor-agente-x", SCHEMA_COMPACTO, catalogos="/srv/catalogos")
    assert "-v /srv/catalogos:/catalogos:ro" in " ".join(linha)
    assert "/catalogos" not in " ".join(comando())


def test_executar_agente_leva_os_catalogos_ao_comando():
    executar = ExecutarFalso(resultado_cli())
    agente.executar_agente(config_teste(), "p", "revisor-agente-x", SCHEMA_COMPACTO, VALIDADOR, executar,
                           catalogos="/srv/catalogos")
    assert "/srv/catalogos:/catalogos:ro" in " ".join(executar.chamadas[0][0])
```

- [ ] **Step 2: Run them and see them fail**

Run: `.venv/bin/python -m pytest -q tests/test_agente.py -k catalogos`
Expected: FAIL com `TypeError: ... unexpected keyword argument 'catalogos'`.

- [ ] **Step 3: Implement**

Acrescente `DIR_CATALOGOS_AGENTE` ao import de `.config`. Antes de `comando_docker`:

```python
def _catalogos(catalogos: str | None) -> list[str]:
    """Os catálogos do teste de usuário, só para leitura; o revisor e o verificador não os recebem."""
    if not catalogos:
        return []
    return ["-v", f"{catalogos}:{DIR_CATALOGOS_AGENTE}:ro"]
```

Em `comando_docker`, a assinatura passa a ser
`def comando_docker(config: Configuracao, nome: str, schema_compacto: str, catalogos: str | None = None)`.
A linha da montagem passa a ser:

```python
        "-v", f"{locais().origem_trabalho}:{DIR_TRABALHO_AGENTE}:ro", *_catalogos(catalogos), "-w", DIR_WORKTREE_AGENTE,
```

Em `executar_agente`, acrescente o parâmetro `catalogos: str | None = None` depois de `executar` e troque a linha
do comando por `comando = comando_docker(config, f"{nome}-t{tentativa}", schema_compacto, catalogos)`.

- [ ] **Step 4: Run them and see them pass**

Run: `.venv/bin/python -m pytest -q tests/test_agente.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/agente.py tests/test_agente.py
git commit -m "teste de usuário: o planejador lê os catálogos montados só para leitura"
```

---

### Task 3: nomes do tester, do repasse do noVNC e da pasta do teste

**Files:**
- Modify: `revisor_ia/config.py`, `revisor_ia/agente.py`, `revisor_ia/erp_qa.py`
- Test: `tests/test_erp_qa.py`, `tests/test_agente.py`

- [ ] **Step 1: Write the failing tests**

Em `tests/test_erp_qa.py`, acrescente `from revisor_ia.constantes import PapelDoTester` e:

```python
def test_nome_da_rodada_da_o_tester_o_repasse_do_novnc_e_a_pasta_do_teste():
    assert RODADA.tester(PapelDoTester.ADMIN) == "revisor-tester-proj-1-20261214100000-admin"
    assert RODADA.novnc() == "revisor-novnc-proj-1-20261214100000"
    assert RODADA.pasta_do_teste("/b/trabalho") == os.path.join("/b/trabalho", "qa", "proj-1-20261214100000",
                                                                "teste")


def test_falha_do_erp_comeca_sem_aviso_do_banco():
    assert erp_qa.Infra("log").aviso_banco is None
```

Em `tests/test_agente.py`, `test_remover_orfaos_apaga_agente_tester_erp_e_depois_as_redes`: depois de
`["docker", "rm", "-f", "s1"],`, acrescente `["docker", "ps", "-aq", "--filter", "name=^revisor-novnc-"],`. Em
`test_remover_orfaos_so_apaga_o_que_comeca_com_o_prefixo`, o `filtros` esperado ganha `"name=^revisor-novnc-"` no
fim.

- [ ] **Step 2: Run them and see them fail**

Run: `.venv/bin/python -m pytest -q tests/test_erp_qa.py tests/test_agente.py -k "nome_da_rodada or aviso or orfaos"`
Expected: FAIL (`AttributeError: 'NomeDaRodada' object has no attribute 'tester'` e a lista de órfãos sem o
noVNC).

- [ ] **Step 3: Implement**

Em `revisor_ia/config.py`, perto de `PREFIXO_SAIDA`:

```python
PREFIXO_NOVNC = "revisor-novnc-"
APELIDO_TESTER = "tester"  # o tester na rede da rodada: o repasse do noVNC o alcança por este nome
```

Em `revisor_ia/agente.py`, importe `PREFIXO_NOVNC` e troque
`PREFIXOS_DE_CONTAINER = (PREFIXO_AGENTE, PREFIXO_TESTER, PREFIXO_ERP, PREFIXO_SAIDA, PREFIXO_NOVNC)`. Na docstring
de `remover_orfaos`, troque "do ERP e de saída" por "do ERP, de saída e do repasse do noVNC".

Em `revisor_ia/erp_qa.py`, importe `PREFIXO_NOVNC` e `PREFIXO_TESTER` de `.config` e acrescente a constante
`PASTA_DO_TESTE = "teste"` perto de `PASTA_QA`. Em `FalhaDoErp.__init__`, depois de `self.log = log`:

```python
        self.aviso_banco: str | None = None  # a bancada preenche com o falha_ao_devolver do banco, se houver
```

Em `NomeDaRodada`, depois de `saida`:

```python
    def tester(self, papel: str) -> str:
        return f"{PREFIXO_TESTER}{self.valor}-{papel}"

    def novnc(self) -> str:
        return f"{PREFIXO_NOVNC}{self.valor}"

    def pasta_do_teste(self, dir_trabalho: str) -> str:
        """A pasta que o tester monta em /rodada: plano, specs, evidências e relatórios."""
        return os.path.join(dir_trabalho, PASTA_QA, self.valor, PASTA_DO_TESTE)
```

- [ ] **Step 4: Run them and see them pass**

Run: `.venv/bin/python -m pytest -q tests/test_erp_qa.py tests/test_agente.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/config.py revisor_ia/agente.py revisor_ia/erp_qa.py tests/test_erp_qa.py tests/test_agente.py
git commit -m "teste de usuário: a rodada dá nome ao tester, ao repasse do noVNC e à pasta do teste"
```

---

### Task 4: o repasse do noVNC e o navegador do host

**Files:**
- Create: `revisor_ia/novnc_qa.py`
- Modify: `revisor_ia/erp_qa.py` (`erp_no_ar`)
- Test: `tests/test_novnc_qa.py`, `tests/test_erp_qa.py`, `tests/test_artefatos.py`

- [ ] **Step 1: Write the failing tests**

`tests/test_novnc_qa.py`:

```python
import pytest
from conftest import DockerFalso, config_teste

from revisor_ia import erp_qa, novnc_qa
from revisor_ia.vigia import Pendente

RODADA = erp_qa.NomeDaRodada.da_pendente(Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300"))
NOVNC = "revisor-novnc-proj-1-20261214100000"
REDE = "revisor-qa-proj-1-20261214100000"


def test_url_do_novnc_e_so_de_olhar_e_conecta_sozinha():
    assert novnc_qa.url_do_novnc(config_teste(porta_novnc=6081)) == (
        "http://127.0.0.1:6081/vnc.html?autoconnect=1&view_only=1")


def test_repasse_publica_so_em_127_na_bridge_e_so_repassa_para_o_tester():
    linha = novnc_qa.comando_novnc(config_teste(), RODADA)
    texto = " ".join(linha)
    assert linha[:3] == ["docker", "run", "-d"] and linha[linha.index("--name") + 1] == NOVNC
    assert linha[linha.index("--network") + 1] == "bridge"
    assert linha[linha.index("--publish") + 1] == "127.0.0.1:6080:6080"
    for trecho in ("--cap-drop ALL", "--security-opt no-new-privileges", "--read-only", "--entrypoint socat",
                   "revisor-ia-saida-qa:fase1"):
        assert trecho in texto, trecho
    assert linha[-2:] == ["TCP-LISTEN:6080,fork,reuseaddr", "TCP:tester:6080"]
    assert "-e" not in linha


def test_sem_janelas_o_repasse_nem_sobe():
    docker = DockerFalso()
    with novnc_qa.novnc_no_ar(config_teste(janelas=False), RODADA, erp_qa.Docker(docker)):
        pass
    assert docker.chamadas == []


def test_com_janelas_o_repasse_entra_na_rede_da_rodada_e_sai_no_fim():
    docker = DockerFalso()
    with novnc_qa.novnc_no_ar(config_teste(janelas=True), RODADA, erp_qa.Docker(docker)):
        assert docker.linhas()[-1] == ["docker", "network", "connect", REDE, NOVNC]
    assert docker.linhas()[0] == docker.linhas()[-1] == ["docker", "rm", "-f", NOVNC]


def test_repasse_que_nao_sobe_e_infra_e_sai_mesmo_assim():
    docker = DockerFalso({("run",): (1, "", "port is already allocated")})
    with pytest.raises(erp_qa.Infra), novnc_qa.novnc_no_ar(config_teste(janelas=True), RODADA,
                                                           erp_qa.Docker(docker)):
        pass
    assert docker.linhas()[-1] == ["docker", "rm", "-f", NOVNC]


def test_navegador_abre_quando_o_novnc_responde():
    abertos, esperas = [], []

    def esperar(url, teto_s):
        esperas.append((url, teto_s))
        return True

    novnc_qa.mostrar_quando_pronto("http://127.0.0.1:6080/vnc.html", esperar, abertos.append)
    assert esperas == [("http://127.0.0.1:6080/vnc.html", 120)] and abertos == ["http://127.0.0.1:6080/vnc.html"]


def test_novnc_mudo_so_avisa_no_log(caplog):
    abertos = []
    novnc_qa.mostrar_quando_pronto("http://127.0.0.1:6080/vnc.html", lambda url, teto_s: False, abertos.append)
    assert abertos == [] and "noVNC" in caplog.text


def test_mostrar_em_segundo_plano_nao_prende_quem_chamou():
    abertos = []
    linha = novnc_qa.mostrar_em_segundo_plano("http://x", lambda url, teto_s: True, abertos.append)
    linha.join(timeout=5)
    assert linha.daemon and abertos == ["http://x"]
```

Em `tests/test_erp_qa.py`, acrescente `replace` ao import de `dataclasses` e:

```python
def test_com_janelas_o_erp_sobe_com_o_repasse_do_novnc_na_rede_da_rodada(tmp_path, monkeypatch):
    repo, head = repo_com_branch(tmp_path, monkeypatch)
    docker = DockerFalso()
    novnc = RODADA.novnc()
    with erp_qa.erp_no_ar(replace(CONFIG_ERP, janelas=True), repo.git, head, RODADA, executar=docker,
                          esperar=EsperarFalso()):
        assert ["docker", "network", "connect", REDE, novnc] in docker.linhas()
    assert docker.linhas().count(["docker", "rm", "-f", novnc]) == 2
```

Em `tests/test_artefatos.py`, depois de `test_rede_da_rodada_sem_saida_e_container_de_saida_sem_porta_publicada`:

```python
def test_novnc_do_host_e_so_de_olhar():
    assert "view_only=1" in (RAIZ / "revisor_ia/novnc_qa.py").read_text(encoding="utf-8")
```

- [ ] **Step 2: Run them and see them fail**

Run: `.venv/bin/python -m pytest -q tests/test_novnc_qa.py tests/test_erp_qa.py tests/test_artefatos.py`
Expected: FAIL com `ImportError: cannot import name 'novnc_qa'` e o teste de janelas do `erp_qa` sem o
`network connect` do repasse.

- [ ] **Step 3: Implement**

`revisor_ia/novnc_qa.py`:

```python
"""A tela do tester no host (REVISOR_JANELAS=true): o repasse do noVNC e o navegador.

O tester fica só na rede `--internal` da rodada, e o Docker não publica porta de container que está só numa rede
interna. O repasse `revisor-novnc-<rodada>` (imagem da saída, só o socat) fica na `bridge`, onde publica
`127.0.0.1:<REVISOR_PORTA_NOVNC>`, e na rede da rodada, de onde alcança `tester:6080`. Ele só repassa para o
tester: não é saída para fora. Quem cria a rede é `erp_qa.erp_no_ar` (daqui, `erp_qa` só para o tipo, sem ciclo).
"""

import contextlib
import logging
import threading
import webbrowser
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING

from .config import APELIDO_TESTER, IMAGEM_SAIDA_QA, Configuracao

if TYPE_CHECKING:  # erp_qa importa este módulo: só o tipo vem de lá
    from .erp_qa import Docker, NomeDaRodada

log = logging.getLogger("revisor_ia")

PORTA_DO_NOVNC = 6080  # a do websockify no tester (tester/subir-tela.sh)
MEMORIA_NOVNC = "32m"
TETO_NOVNC_S = 120
CAMINHO_DA_TELA = "/vnc.html?autoconnect=1&view_only=1"
MSG_NOVNC_MUDO = "o noVNC do tester não respondeu em %s: o navegador do host não abriu"


def url_do_novnc(config: Configuracao) -> str:
    return f"http://127.0.0.1:{config.porta_novnc}{CAMINHO_DA_TELA}"


def comando_novnc(config: Configuracao, rodada: "NomeDaRodada") -> list[str]:
    """Na `bridge`, para publicar a porta; sem ambiente nenhum: o socat só repassa para o tester."""
    return [
        "docker", "run", "-d", "--name", rodada.novnc(), "--network", "bridge",
        "--publish", f"127.0.0.1:{config.porta_novnc}:{PORTA_DO_NOVNC}",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
        "--memory", MEMORIA_NOVNC, "--memory-swap", MEMORIA_NOVNC,
        "--entrypoint", "socat", IMAGEM_SAIDA_QA,
        f"TCP-LISTEN:{PORTA_DO_NOVNC},fork,reuseaddr", f"TCP:{APELIDO_TESTER}:{PORTA_DO_NOVNC}",
    ]


@contextlib.contextmanager
def novnc_no_ar(config: Configuracao, rodada: "NomeDaRodada", docker: "Docker") -> Iterator[None]:
    """O repasse no ar durante o `with`, só com janelas. Falha do Docker é `Infra`; o container sai no fim."""
    if not config.janelas:
        yield
        return
    docker.tentar(["docker", "rm", "-f", rodada.novnc()])
    try:
        docker.rodar(comando_novnc(config, rodada))
        docker.rodar(["docker", "network", "connect", rodada.rede(), rodada.novnc()])
        yield
    finally:
        docker.tentar(["docker", "rm", "-f", rodada.novnc()])


def mostrar_quando_pronto(url: str, esperar: Callable[[str, int], bool],
                          abrir: Callable[[str], object] = webbrowser.open) -> None:
    """Abre o navegador do host quando o noVNC responde: antes disso, o tester ainda não subiu a tela."""
    if esperar(url, TETO_NOVNC_S):
        abrir(url)
        return
    log.warning(MSG_NOVNC_MUDO, url)


def mostrar_em_segundo_plano(url: str, esperar: Callable[[str, int], bool],
                             abrir: Callable[[str], object] = webbrowser.open) -> threading.Thread:
    """A espera não prende a sessão do tester, que começa logo depois."""
    linha = threading.Thread(target=mostrar_quando_pronto, args=(url, esperar, abrir), name="novnc", daemon=True)
    linha.start()
    return linha
```

Em `revisor_ia/erp_qa.py`, importe `from .novnc_qa import novnc_no_ar` e troque a linha do `with` de `erp_no_ar`:

```python
    with (_rede_da_rodada(docker, git, rodada, pasta), saida_no_ar(config, rodada, docker),
          novnc_no_ar(config, rodada, docker)):
```

Na docstring de `erp_no_ar`, depois de "a saída restrita (`saida_qa`)", acrescente ", o repasse do noVNC
(`novnc_qa`, só com janelas)".

- [ ] **Step 4: Run them and see them pass**

Run: `.venv/bin/python -m pytest -q tests/test_novnc_qa.py tests/test_erp_qa.py tests/test_artefatos.py`
Expected: PASS. O `test_porta_publicada_so_em_127_e_senha_so_pelo_nome_no_codigo` também pega o `--publish` novo.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/novnc_qa.py revisor_ia/erp_qa.py tests/test_novnc_qa.py tests/test_erp_qa.py tests/test_artefatos.py
git commit -m "teste de usuário: o noVNC do tester chega ao host por um repasse na bridge"
```

---

### Task 5: o `docker run` do tester e o ambiente dele

**Files:**
- Create: `revisor_ia/tester_qa.py`
- Modify: `tester/entrypoint.sh`
- Modify: `tests/conftest.py` (`config_qa`)
- Test: `tests/test_tester_qa.py`, `tests/test_artefatos.py`

- [ ] **Step 1: Write the failing tests**

No `tests/conftest.py`, logo depois de `config_teste`:

```python
def config_qa(**campos):
    """`config_teste` com o teste de usuário ligado e as contas de teste preenchidas."""
    base = dict(teste_usuario=True, dir_catalogos="/srv/catalogos", banco_host="192.0.2.10", banco_schema="erp",
                banco_usuario="orq", banco_senha="escrita-segredo-1", banco_leitura_usuario="leitor",
                banco_leitura_senha="leitura-segredo-1", qa_admin_login="admin.qa",
                qa_admin_senha="admin-segredo-1", qa_persona_login="persona.qa",
                qa_persona_senha="persona-segredo-1")
    base.update(campos)
    return config_teste(**base)
```

`tests/test_tester_qa.py`:

```python
import json

import pytest
from conftest import config_qa

from revisor_ia import agente, erp_qa, tester_qa
from revisor_ia.constantes import PapelDoTester
from revisor_ia.vigia import Pendente

RODADA = erp_qa.NomeDaRodada.da_pendente(Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300"))
REDE = "revisor-qa-proj-1-20261214100000"
SEGREDOS = ("oauth-segredo-123", "admin-segredo-1", "persona-segredo-1", "leitura-segredo-1", "escrita-segredo-1",
            "jira-segredo-456", "bb-segredo-789")


@pytest.fixture
def base(tmp_path, monkeypatch):
    monkeypatch.setenv("REVISOR_DIR_BASE", str(tmp_path / "base"))
    return tmp_path / "base"


def comando(papel=PapelDoTester.ADMIN, **campos):
    return tester_qa.comando_tester(config_qa(**campos), RODADA, papel, "/host/rodada")


def test_tester_fica_so_na_rede_da_rodada_sem_porta_publicada(base):
    linha = comando()
    assert linha[linha.index("--network") + 1] == REDE
    assert linha[linha.index("--network-alias") + 1] == "tester"
    assert "bridge" not in linha and "--publish" not in linha and "-p" not in linha[:linha.index("revisor-ia-tester:fase1")]


def test_tester_roda_com_as_travas_e_a_memoria_do_chromium(base):
    texto = " ".join(comando())
    for trecho in ("--rm -i", "--user 10001:10001", "--cap-drop ALL", "--security-opt no-new-privileges",
                   "--memory 4g", "--memory-swap 4g", "--shm-size 1g", "--pids-limit 512"):
        assert trecho in texto, trecho
    assert "docker.sock" not in texto


def test_tester_monta_so_a_worktree_do_agente_e_os_catalogos_para_leitura_e_a_rodada_para_escrita(base):
    linha = comando()
    montagens = [linha[i + 1] for i, parte in enumerate(linha) if parte == "-v"]
    assert montagens == [f"{base / 'trabalho' / 'wt'}:/trabalho/wt:ro", "/srv/catalogos:/catalogos:ro",
                         "/host/rodada:/rodada"]


def test_tester_recebe_os_valores_so_pelo_ambiente_do_docker(base):
    linha = comando()
    texto = " ".join(linha)
    assert all(segredo not in texto for segredo in SEGREDOS)
    nomes = [linha[i + 1] for i, parte in enumerate(linha) if parte == "-e"]
    assert set(nomes) >= {"CLAUDE_CODE_OAUTH_TOKEN", "QA_LOGIN", "QA_SENHA", "QA_BANCO_USUARIO", "QA_BANCO_SENHA",
                          "QA_BANCO_SCHEMA", "QA_BANCO_HOST", "QA_BANCO_PORTA", "QA_ERP_URL", "QA_PASTA_RODADA",
                          "HTTPS_PROXY", "NO_PROXY"}
    assert all("=" not in nome for nome in nomes if nome != "LANG=C.UTF-8")


def test_tester_roda_o_claude_com_o_kit_e_o_schema_do_tester(base):
    linha = comando(max_turns_teste=150)
    texto = " ".join(linha)
    assert linha[linha.index("revisor-ia-tester:fase1") + 1] == "-p"
    for trecho in ("--max-turns 150", "--output-format json", "--mcp-config /opt/tester/mcp-playwright.json",
                   "--strict-mcp-config", "--settings /opt/tester/settings-tester.json",
                   "--permission-mode dontAsk", "--tools Bash,Read,Write,Edit,Glob,Grep"):
        assert trecho in texto, trecho
    assert json.loads(linha[linha.index("--json-schema") + 1])["required"][0] == "incompleto"


def test_comando_do_tester_serve_a_janela(base):
    linha = comando(papel=PapelDoTester.PERMISSOES)
    assert agente.nome_do_container(linha) == "revisor-tester-proj-1-20261214100000-permissoes"
    assert "--output-format stream-json --verbose" in " ".join(agente.para_stream_json(linha))


def test_admin_recebe_so_o_login_do_admin():
    ambiente = tester_qa.ambiente_do_tester(config_qa(), PapelDoTester.ADMIN, "http://erp:8080")
    assert (ambiente["QA_LOGIN"], ambiente["QA_SENHA"]) == ("admin.qa", "admin-segredo-1")
    assert "persona-segredo-1" not in ambiente.values()


def test_permissoes_recebe_so_o_login_da_persona():
    ambiente = tester_qa.ambiente_do_tester(config_qa(), PapelDoTester.PERMISSOES, "http://erp:8080")
    assert (ambiente["QA_LOGIN"], ambiente["QA_SENHA"]) == ("persona.qa", "persona-segredo-1")
    assert "admin-segredo-1" not in ambiente.values()


def test_ambiente_do_tester_leva_o_banco_de_leitura_a_saida_e_o_erp_e_nada_do_jira():
    ambiente = tester_qa.ambiente_do_tester(config_qa(), PapelDoTester.ADMIN, "http://erp:8080")
    assert (ambiente["QA_BANCO_USUARIO"], ambiente["QA_BANCO_SENHA"]) == ("leitor", "leitura-segredo-1")
    assert (ambiente["QA_BANCO_HOST"], ambiente["HTTPS_PROXY"]) == ("saida", "http://saida:8888")
    assert (ambiente["QA_ERP_URL"], ambiente["QA_PASTA_RODADA"], ambiente["QA_BANCO_SCHEMA"]) == (
        "http://erp:8080", "/rodada", "erp")
    assert ambiente["CLAUDE_CODE_OAUTH_TOKEN"] == "oauth-segredo-123"
    proibidos = ("escrita-segredo-1", "jira-segredo-456", "bb-segredo-789")
    assert all(segredo not in ambiente.values() for segredo in proibidos)


def test_cada_variavel_do_comando_tem_valor_no_ambiente(base):
    nomes = {nome for nome in tester_qa.VARIAVEIS_DO_TESTER}
    assert nomes <= set(tester_qa.ambiente_do_tester(config_qa(), PapelDoTester.ADMIN, "http://erp:8080"))
```

Em `tests/test_artefatos.py`, perto de `test_entrypoint_cria_a_sessao_vazia_que_o_mcp_carrega`:

```python
def test_entrypoint_deixa_o_host_apagar_o_que_o_tester_grava_na_rodada():
    linhas = texto_do_tester("entrypoint.sh").splitlines()
    assert "umask 0000" in linhas
    assert linhas.index("umask 0000") < next(i for i, linha in enumerate(linhas) if linha.startswith("exec "))


def test_tester_sem_porta_publicada_e_fora_da_bridge():
    fonte = (RAIZ / "revisor_ia/tester_qa.py").read_text(encoding="utf-8")
    assert "--publish" not in fonte and '"bridge"' not in fonte
```

- [ ] **Step 2: Run them and see them fail**

Run: `.venv/bin/python -m pytest -q tests/test_tester_qa.py tests/test_artefatos.py`
Expected: FAIL com `ImportError: cannot import name 'tester_qa'` e sem `umask 0000` no entrypoint.

- [ ] **Step 3: Implement**

`revisor_ia/tester_qa.py`:

```python
"""A sessão do tester: o `docker run` da imagem `revisor-ia-tester` e o ambiente do processo `docker`.

O tester roda só na rede da rodada (`--internal`): chega ao ERP por `erp:8080` e sai só pela saída restrita
(`saida_qa`). Ele monta só a worktree do agente (nunca a do ERP, que traz os segredos da branch), os catálogos e a
pasta da rodada. Os valores vão por `-e NOME`, no ambiente do processo `docker`; cada sessão recebe só o login do
próprio papel, e nunca a senha de escrita do banco nem os tokens do Jira e do Bitbucket.
"""

from .agente import ambiente_minimo, carregar_schema
from .config import (
    APELIDO_TESTER,
    DIR_CATALOGOS_AGENTE,
    DIR_RODADA_TESTER,
    DIR_WORKTREE_AGENTE,
    IMAGEM_TESTER,
    Configuracao,
    locais,
)
from .constantes import PapelDoTester
from .erp_qa import NomeDaRodada
from .saida_qa import ambiente_da_saida

SCHEMA_TESTER_COMPACTO, VALIDADOR_TESTER = carregar_schema("schema_tester.json")
MCP_DO_TESTER = "/opt/tester/mcp-playwright.json"
SETTINGS_DO_TESTER = "/opt/tester/settings-tester.json"
FERRAMENTAS_DO_TESTER = "Bash,Read,Write,Edit,Glob,Grep"  # o MCP do Playwright vem do --mcp-config
MEMORIA_TESTER = "4g"
VARIAVEIS_DO_TESTER = ("CLAUDE_CODE_OAUTH_TOKEN", "QA_LOGIN", "QA_SENHA", "QA_BANCO_USUARIO", "QA_BANCO_SENHA",
                       "QA_BANCO_SCHEMA", "QA_ERP_URL", "QA_PASTA_RODADA", *ambiente_da_saida())


def _login(config: Configuracao, papel: PapelDoTester) -> tuple[str, str]:
    logins = {PapelDoTester.ADMIN: (config.qa_admin_login, config.qa_admin_senha),
              PapelDoTester.PERMISSOES: (config.qa_persona_login, config.qa_persona_senha)}
    return logins[papel]


def ambiente_do_tester(config: Configuracao, papel: PapelDoTester, url_do_erp: str) -> dict[str, str]:
    """O ambiente do processo `docker run`: o `-e NOME` do comando lê daqui o valor."""
    login, senha = _login(config, papel)
    return {**ambiente_minimo(), **ambiente_da_saida(), "CLAUDE_CODE_OAUTH_TOKEN": config.oauth_claude,
            "QA_LOGIN": login, "QA_SENHA": senha, "QA_BANCO_USUARIO": config.banco_leitura_usuario,
            "QA_BANCO_SENHA": config.banco_leitura_senha, "QA_BANCO_SCHEMA": config.banco_schema,
            "QA_ERP_URL": url_do_erp, "QA_PASTA_RODADA": DIR_RODADA_TESTER}


def _variaveis() -> list[str]:
    return [parte for nome in VARIAVEIS_DO_TESTER for parte in ("-e", nome)]


def comando_tester(config: Configuracao, rodada: NomeDaRodada, papel: PapelDoTester, pasta: str) -> list[str]:
    """O entrypoint da imagem sobe a tela e roda `claude` com o que vem depois da imagem."""
    return [
        "docker", "run", "--rm", "-i", "--name", rodada.tester(papel),
        "--network", rodada.rede(), "--network-alias", APELIDO_TESTER,
        "--memory", MEMORIA_TESTER, "--memory-swap", MEMORIA_TESTER, "--shm-size", "1g", "--pids-limit", "512",
        "--user", "10001:10001", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "-v", f"{locais().dir_worktree}:{DIR_WORKTREE_AGENTE}:ro",
        "-v", f"{config.dir_catalogos}:{DIR_CATALOGOS_AGENTE}:ro",
        "-v", f"{pasta}:{DIR_RODADA_TESTER}",
        *_variaveis(), "-e", "LANG=C.UTF-8",
        IMAGEM_TESTER,
        "-p", "--model", config.modelo, "--effort", config.effort, "--max-turns", str(config.max_turns_teste),
        "--output-format", "json", "--json-schema", SCHEMA_TESTER_COMPACTO,
        "--tools", FERRAMENTAS_DO_TESTER, "--mcp-config", MCP_DO_TESTER, "--strict-mcp-config",
        "--setting-sources", "project", "--settings", SETTINGS_DO_TESTER, "--permission-mode", "dontAsk",
    ]
```

Em `tester/entrypoint.sh`, logo depois de `set -eu`:

```sh
# O host (outro usuário) arquiva e apaga o que o tester grava em /rodada.
umask 0000
```

- [ ] **Step 4: Run them and see them pass**

Run: `.venv/bin/python -m pytest -q tests/test_tester_qa.py tests/test_artefatos.py`
Expected: PASS. Se `test_scripts_do_tester_saem_com_fim_de_linha_lf` falhar, o editor gravou CRLF: regrave com LF.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/tester_qa.py tester/entrypoint.sh tests/conftest.py tests/test_tester_qa.py tests/test_artefatos.py
git commit -m "teste de usuário: o tester roda só na rede da rodada, com o login do próprio papel"
```

---

### Task 6: o log do ERP só vira achado sem credencial

**Files:**
- Create: `revisor_ia/log_do_erp.py`
- Test: `tests/test_log_do_erp.py`

- [ ] **Step 1: Write the failing tests**

`tests/test_log_do_erp.py`:

```python
import base64

import pytest
from conftest import config_qa

from revisor_ia import log_do_erp

SETTINGS = """<?xml version="1.0"?>
<settings xmlns="http://maven.apache.org/SETTINGS/1.0.0">
  <servers>
    <server><id>artifactory</id><username>leitor-artifactory</username><password>token-artifactory-segredo</password></server>
    <server><id>vazio</id><username></username></server>
  </servers>
</settings>
"""


@pytest.fixture
def config(tmp_path):
    caminho = tmp_path / "settings.xml"
    caminho.write_text(SETTINGS, encoding="utf-8")
    return config_qa(maven_settings=str(caminho))


def test_credenciais_do_maven_sao_o_usuario_e_a_senha_de_cada_servidor(config):
    assert log_do_erp.credenciais_do_maven(config.maven_settings) == {
        "usuário do servidor 1 do settings.xml": "leitor-artifactory",
        "senha do servidor 1 do settings.xml": "token-artifactory-segredo",
    }


@pytest.mark.parametrize("conteudo", [None, "<settings><servers>"])
def test_settings_que_nao_se_le_nao_tem_credencial_conhecida(tmp_path, conteudo):
    caminho = tmp_path / "settings.xml"
    if conteudo is not None:
        caminho.write_text(conteudo, encoding="utf-8")
    assert log_do_erp.credenciais_do_maven(str(caminho)) is None


def test_log_sem_credencial_passa_neutralizado(config):
    log = "[ERROR] COMPILATION ERROR\ntexto</chamado> do pom\n"
    assert log_do_erp.log_publicavel(log, config) == "[ERROR] COMPILATION ERROR\ntexto&lt;/chamado> do pom\n"


@pytest.mark.parametrize("vazado", ["token-artifactory-segredo",
                                    base64.b64encode(b"token-artifactory-segredo").decode()])
def test_log_com_o_token_do_settings_e_omitido(config, vazado):
    publicavel = log_do_erp.log_publicavel(f"[INFO] token={vazado}\n[ERROR] falhou\n", config)
    assert publicavel == log_do_erp.MSG_LOG_OMITIDO.format(nome="senha do servidor 1 do settings.xml")
    assert "token-artifactory" not in publicavel


@pytest.mark.parametrize(("vazado", "nome"), [("escrita-segredo-1", "senha do banco"),
                                              ("oauth-segredo-123", "token OAuth do Claude")])
def test_log_com_credencial_do_ambiente_e_omitido(config, vazado, nome):
    assert log_do_erp.log_publicavel(f"DB_PASS={vazado}", config) == log_do_erp.MSG_LOG_OMITIDO.format(nome=nome)


def test_log_com_settings_ilegivel_e_omitido(tmp_path):
    config = config_qa(maven_settings=str(tmp_path / "sumiu.xml"))
    assert log_do_erp.log_publicavel("[ERROR] falhou", config) == log_do_erp.MSG_LOG_SEM_CONFERENCIA
```

- [ ] **Step 2: Run them and see them fail**

Run: `.venv/bin/python -m pytest -q tests/test_log_do_erp.py`
Expected: FAIL com `ImportError: cannot import name 'log_do_erp'`.

- [ ] **Step 3: Implement**

`revisor_ia/log_do_erp.py`:

```python
"""O fim do log do ERP que não subiu, antes de virar achado no Jira.

O log é texto da branch: um `pom.xml` hostil pode imprimir o token do Artifactory (o `settings.xml` está montado no
build) ou a senha do banco e falhar de propósito. Por isso ele é conferido também contra o `<username>` e o
`<password>` de cada `<server>` do `settings.xml`, que a conferência da publicação não conhece. Com credencial, ou
sem dar para ler o `settings.xml`, o log some inteiro do achado.
"""

from xml.etree import ElementTree

from .config import Configuracao
from .credenciais import alvos_da_conferencia, procurar_credencial
from .util import neutralizar

MSG_LOG_OMITIDO = "O fim do log do ERP foi omitido: ele continha a credencial \"{nome}\"."
MSG_LOG_SEM_CONFERENCIA = ("O fim do log do ERP foi omitido: o settings.xml do Maven não pôde ser lido para a "
                           "conferência de credenciais.")
CAMPOS_DO_SERVIDOR = {"username": "usuário", "password": "senha"}


def _local(tag: str) -> str:
    """O nome sem o namespace do Maven: `{http://maven.apache.org/SETTINGS/1.0.0}server` vira `server`."""
    return tag.rsplit("}", 1)[-1]


def _campos(servidor: ElementTree.Element) -> list[tuple[str, str]]:
    return [(CAMPOS_DO_SERVIDOR[_local(filho.tag)], (filho.text or "").strip()) for filho in servidor
            if _local(filho.tag) in CAMPOS_DO_SERVIDOR and (filho.text or "").strip()]


def credenciais_do_maven(caminho: str) -> dict[str, str] | None:
    """O usuário e a senha de cada `<server>`, pelo número dele; None se o arquivo não pôde ser lido."""
    try:
        raiz = ElementTree.parse(caminho).getroot()
    except (OSError, ElementTree.ParseError):
        return None
    servidores = [elemento for elemento in raiz.iter() if _local(elemento.tag) == "server"]
    return {f"{campo} do servidor {numero} do settings.xml": valor
            for numero, servidor in enumerate(servidores, start=1) for campo, valor in _campos(servidor)}


def log_publicavel(log: str, config: Configuracao) -> str:
    """O log neutralizado, ou a frase que diz por que ele foi omitido."""
    do_maven = credenciais_do_maven(config.maven_settings)
    if do_maven is None:
        return MSG_LOG_SEM_CONFERENCIA
    alvos = alvos_da_conferencia({**config.credenciais(), **do_maven}, config.credenciais_teste())
    vazada = procurar_credencial(log, alvos)
    if vazada:
        return MSG_LOG_OMITIDO.format(nome=vazada)
    return neutralizar(log)
```

- [ ] **Step 4: Run them and see them pass**

Run: `.venv/bin/python -m pytest -q tests/test_log_do_erp.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/log_do_erp.py tests/test_log_do_erp.py
git commit -m "teste de usuário: o log do ERP com credencial do settings.xml ou do ambiente não vira achado"
```

---

### Task 7: `ExecucoesDoTeste`, a coleção dos testers da rodada

**Files:**
- Modify: `revisor_ia/relatorio_qa.py`
- Test: `tests/test_relatorio_qa.py`

- [ ] **Step 1: Write the failing tests**

Em `tests/test_relatorio_qa.py`, acrescente `ExecucoesDoTeste` ao import de `revisor_ia.relatorio_qa` e:

```python
def test_execucoes_do_teste_reprovam_com_achado_alto_de_qualquer_tester():
    execucoes = ExecucoesDoTeste([rodada("admin", saida_teste()),
                                  rodada("permissoes", saida_teste([achado_teste("alta")]))])
    assert execucoes.reprova() and execucoes.completo()


def test_execucoes_do_teste_sem_saida_de_um_tester_nao_estao_completas():
    execucoes = ExecucoesDoTeste([rodada("admin", saida_teste()), rodada("permissoes", None, falha="não rodou")])
    assert not execucoes.reprova() and not execucoes.completo()
    assert [teste.papel for teste in execucoes] == ["admin", "permissoes"]


def test_execucoes_do_teste_dao_as_evidencias_de_dentro_da_pasta(tmp_path):
    (tmp_path / "a.png").write_bytes(b"png")
    execucoes = ExecucoesDoTeste([rodada("admin", saida_teste([achado_teste("alta", evidencias=["a.png"])]))])
    assert execucoes.evidencias(tmp_path) == [(tmp_path / "a.png").resolve()]
```

- [ ] **Step 2: Run them and see them fail**

Run: `.venv/bin/python -m pytest -q tests/test_relatorio_qa.py -k execucoes_do_teste`
Expected: FAIL com `ImportError: cannot import name 'ExecucoesDoTeste'`.

- [ ] **Step 3: Implement**

Em `revisor_ia/relatorio_qa.py`, troque `from dataclasses import dataclass` por
`from dataclasses import dataclass, field`, acrescente `from collections.abc import Iterator, Sequence` (no lugar
do import de `Sequence`) e, logo depois de `evidencias_validas`:

```python
@dataclass
class ExecucoesDoTeste:
    """As sessões do teste de usuário da rodada (os testers, ou o ERP que não subiu), na ordem em que rodaram."""
    itens: list[ExecucaoDoTester] = field(default_factory=list)

    def reprova(self) -> bool:
        return reprova(self.itens)

    def completo(self) -> bool:
        return resultado_completo(self.itens)

    def evidencias(self, pasta: Path) -> list[Path]:
        return evidencias_validas(self.itens, pasta)

    def __iter__(self) -> Iterator[ExecucaoDoTester]:
        return iter(self.itens)
```

- [ ] **Step 4: Run them and see them pass**

Run: `.venv/bin/python -m pytest -q tests/test_relatorio_qa.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/relatorio_qa.py tests/test_relatorio_qa.py
git commit -m "teste de usuário: as execuções dos testers viram coleção com reprova, completo e evidências"
```

---

### Task 8: as sessões do teste (idempotência, planejador, testers)

**Files:**
- Create: `revisor_ia/sessoes_qa.py`
- Modify: `tests/conftest.py` (`PLANO_QA`)
- Test: `tests/test_sessoes_qa.py`

- [ ] **Step 1: Write the failing tests**

No `tests/conftest.py`, logo depois de `config_qa`:

```python
PLANO_QA = {"classificacao": "pontual", "blocos": ["cadastro.md: NCM"],
            "plano_md": "# Plano\n\n## C01 (admin)\nSalvar o produto com NCM.\n\n## Permissões\n",
            "permissoes": [], "perguntas": ["O NCM é obrigatório?"]}
```

`tests/test_sessoes_qa.py`:

```python
import pytest
from conftest import PLANO_QA, ExecutarFalso, config_qa, resultado_cli, saida
from test_relatorio_qa import saida_teste

from revisor_ia import agente, erp_qa
from revisor_ia.constantes import Etapa, ResultadoRevisao
from revisor_ia.migracao import AnaliseMigracao
from revisor_ia.modelos import Chamado, Metricas
from revisor_ia.preparador import Preparo
from revisor_ia.preparar_banco import PreparoBanco
from revisor_ia.rodada import Rodada, Veredito
from revisor_ia.sessoes_qa import MSG_ADMIN_NAO_TERMINOU, AlvoDoTeste, Executores, SessoesDoTeste
from revisor_ia.vigia import Pendente

PENDENTE = Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300")
RODADA = erp_qa.NomeDaRodada.da_pendente(PENDENTE)
CHAMADO = Chamado("PROJ-1", "Cadastro de produto", "Ao salvar, gravar o NCM.")
PREPARO = Preparo(branch="feature/PROJ-1", ignoradas=[], head="abc123", merge_base="def456", modo="completa",
                  base_incremento=None, diff="diff --git a/src/B.java b/src/B.java\n+linha\n",
                  enviados=["src/B.java"], fora=[], removidos=[], mapa="")
SEM_MIGRACAO = AnaliseMigracao("", [], None, "")
COM_MIGRACAO = AnaliseMigracao("206.1", ["206.2"], None, "diff do AtualizarErp")
IDEMPOTENTE = {"idempotente": True, "mysql_e_oracle": True, "motivos": []}
FALHA = resultado_cli(subtype="error_during_execution", is_error=True, result="quebrou", total_cost_usd=0.1)


def alvo(tmp_path, vereditos=()):
    rodada = Rodada(PENDENTE, CHAMADO, PREPARO, None, (Etapa.REVISAO, Etapa.TESTE_USUARIO))
    for veredito in vereditos:
        rodada.vereditos.adicionar(veredito)
    return AlvoDoTeste(rodada, RODADA, tmp_path)


def sessoes(executar=None, tester=None, mostrar=lambda: None):
    return SessoesDoTeste(config_qa(), Executores(executar or ExecutarFalso(), tester or ExecutarFalso(), mostrar))


def test_sem_bloco_novo_a_idempotencia_nem_roda():
    executar = ExecutarFalso()
    assert sessoes(executar).idempotencia(SEM_MIGRACAO, RODADA) == (None, Metricas())
    assert executar.chamadas == []


def test_idempotencia_roda_no_container_do_revisor_com_o_diff_da_migracao():
    executar = ExecutarFalso(resultado_cli(structured_output=IDEMPOTENTE))
    idempotencia, _ = sessoes(executar).idempotencia(COM_MIGRACAO, RODADA)
    comando, prompt, _ = executar.chamadas[0]
    assert idempotencia == IDEMPOTENTE and "diff do AtualizarErp" in prompt
    assert agente.nome_do_container(comando) == "revisor-agente-proj-1-20261214100000-migracao-t1"


def test_idempotencia_que_falha_volta_sem_resposta_e_com_o_custo():
    idempotencia, metricas = sessoes(ExecutarFalso(FALHA, FALHA, FALHA)).idempotencia(COM_MIGRACAO, RODADA)
    assert idempotencia is None and metricas.custo_usd == pytest.approx(0.3)


def test_planejador_le_os_catalogos_e_grava_o_plano_na_pasta(tmp_path):
    executar = ExecutarFalso(resultado_cli(structured_output=PLANO_QA))
    plano = sessoes(executar).planejar(alvo(tmp_path), PreparoBanco(SEM_MIGRACAO))
    comando, prompt, _ = executar.chamadas[0]
    assert plano.saida == PLANO_QA and plano.falha is None
    assert (tmp_path / "plano.md").read_text(encoding="utf-8") == PLANO_QA["plano_md"]
    assert "/srv/catalogos:/catalogos:ro" in " ".join(comando)
    assert agente.nome_do_container(comando) == "revisor-agente-proj-1-20261214100000-planejador-t1"
    assert "Ao salvar, gravar o NCM." in prompt and "+linha" in prompt


def test_planejador_recebe_a_revisao_da_rodada_como_contexto(tmp_path):
    revisao = Veredito(Etapa.REVISAO, ResultadoRevisao.OK, reprova=False, saida=saida(resumo="Resumo da revisão X."))
    executar = ExecutarFalso(resultado_cli(structured_output=PLANO_QA))
    sessoes(executar).planejar(alvo(tmp_path, [revisao]), PreparoBanco(SEM_MIGRACAO))
    assert "Resumo da revisão X." in executar.chamadas[0][1]


def test_planejador_que_falha_nao_grava_plano(tmp_path):
    plano = sessoes(ExecutarFalso(FALHA, FALHA, FALHA)).planejar(alvo(tmp_path), PreparoBanco(SEM_MIGRACAO))
    assert plano.saida is None and "quebrou" in plano.falha and plano.metricas.custo_usd == pytest.approx(0.3)
    assert not (tmp_path / "plano.md").exists()


def test_testers_rodam_admin_e_depois_permissoes_cada_um_com_o_seu_login(tmp_path):
    eventos = []
    tester = ExecutarFalso(resultado_cli(structured_output=saida_teste()),
                           resultado_cli(structured_output=saida_teste()))
    execucoes = sessoes(tester=tester, mostrar=lambda: eventos.append("mostrar")).rodar_testers(
        alvo(tmp_path), "http://erp:8080")
    assert [teste.papel for teste in execucoes] == ["admin", "permissoes"] and execucoes.completo()
    assert [agente.nome_do_container(comando) for comando, _, _ in tester.chamadas] == [
        "revisor-tester-proj-1-20261214100000-admin", "revisor-tester-proj-1-20261214100000-permissoes"]
    assert [ambiente["QA_LOGIN"] for _, _, ambiente in tester.chamadas] == ["admin.qa", "persona.qa"]
    assert "Fase 2" in tester.chamadas[0][1] and "persona de teste" in tester.chamadas[1][1]
    assert eventos == ["mostrar", "mostrar"]


def test_admin_que_falha_deixa_o_tester_de_permissoes_sem_rodar(tmp_path):
    tester = ExecutarFalso(FALHA, resultado_cli(structured_output=saida_teste()))
    admin, permissoes = sessoes(tester=tester).rodar_testers(alvo(tmp_path), "http://erp:8080")
    assert len(tester.chamadas) == 1
    assert admin.saida is None and "quebrou" in admin.falha
    assert (permissoes.saida, permissoes.falha) == (None, MSG_ADMIN_NAO_TERMINOU)


def test_tester_no_teto_de_passos_vira_falha_sem_saida(tmp_path):
    tester = ExecutarFalso(resultado_cli(subtype="error_max_turns", structured_output=None, num_turns=200))
    admin, _ = sessoes(tester=tester).rodar_testers(alvo(tmp_path), "http://erp:8080")
    assert admin.saida is None and admin.falha == "teto de passos atingido" and admin.metricas.passos == 200


def test_limite_de_uso_no_tester_sobe(tmp_path):
    tester = ExecutarFalso(resultado_cli(is_error=True, api_error_status=429, result="limit reached"))
    with pytest.raises(agente.LimiteUso):
        sessoes(tester=tester).rodar_testers(alvo(tmp_path), "http://erp:8080")
```

- [ ] **Step 2: Run them and see them fail**

Run: `.venv/bin/python -m pytest -q tests/test_sessoes_qa.py`
Expected: FAIL com `ModuleNotFoundError: No module named 'revisor_ia.sessoes_qa'`.

- [ ] **Step 3: Implement**

`revisor_ia/sessoes_qa.py`:

```python
"""As sessões do Claude no teste de usuário: a idempotência da migração e o planejador, no container do revisor
(só leitura), e os dois testers, na imagem do tester.

Sessão que falha ou chega ao teto de passos vira valor (`Plano` ou `ExecucaoDoTester` com `falha`): a bancada
segue e o relatório diz o que não rodou. Só os erros globais (`LimiteUso`, `ErroDocker`) sobem.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import migracao
from .agente import FalhaAgente, TetoPassos, carregar_schema, executar_agente, executar_uma_vez
from .config import PREFIXO_AGENTE, Configuracao
from .constantes import Etapa, PapelDoTester
from .erp_qa import NomeDaRodada
from .modelos import Metricas
from .preparar_banco import PreparoBanco
from .prompts_qa import ARQUIVO_DO_PLANO, prompt_planejador, prompt_tester_admin, prompt_tester_permissoes
from .relatorio_qa import ExecucaoDoTester, ExecucoesDoTeste
from .rodada import Rodada
from .tester_qa import VALIDADOR_TESTER, ambiente_do_tester, comando_tester

SCHEMA_PLANEJADOR_COMPACTO, VALIDADOR_PLANEJADOR = carregar_schema("schema_planejador.json")
MSG_ADMIN_NAO_TERMINOU = "não rodou: o tester admin não terminou, e o tester permissões depende da Fase 2 dele"
PROMPTS_DOS_TESTERS = {PapelDoTester.ADMIN: prompt_tester_admin, PapelDoTester.PERMISSOES: prompt_tester_permissoes}


def nada() -> None:
    """O `mostrar` sem janelas: ninguém olha a tela do tester."""


@dataclass(frozen=True)
class Executores:
    """Quem roda o `claude -p`: `executar` no container do revisor, `executar_tester` na imagem do tester (uma
    vez só, com o teto do teste). `mostrar` abre a tela do tester no host antes de cada sessão."""
    executar: Callable[..., tuple[int | None, str, str]]
    executar_tester: Callable[..., tuple[int | None, str, str]]
    mostrar: Callable[[], object] = nada


@dataclass(frozen=True)
class AlvoDoTeste:
    """A rodada em teste, o nome dela no Docker e a pasta que o tester monta em /rodada."""
    rodada: Rodada
    nome: NomeDaRodada
    pasta: Path


@dataclass(frozen=True)
class Plano:
    """A saída do planejador (schema_planejador.json), ou o motivo de não haver plano."""
    saida: dict | None
    falha: str | None
    metricas: Metricas


def nao_rodou(papel: str, motivo: str) -> ExecucaoDoTester:
    return ExecucaoDoTester(papel, None, motivo, Metricas())


def saida_da_revisao(rodada: Rodada) -> dict | None:
    """A revisão de código desta rodada, se rodou: só contexto para o planejador."""
    veredito = rodada.veredito(Etapa.REVISAO)
    if veredito is None:
        return None
    return veredito.saida


class SessoesDoTeste:
    def __init__(self, config: Configuracao, executores: Executores):
        self.config = config
        self.executores = executores

    def idempotencia(self, analise: migracao.AnaliseMigracao, nome: NomeDaRodada) -> tuple[dict | None, Metricas]:
        """Só com bloco novo no AtualizarErp. Sem resposta, o banco não é resetado (`preparar_banco`)."""
        if not analise.novas:
            return None, Metricas()
        try:
            return migracao.verificar_idempotencia(self.config, analise.diff, f"{PREFIXO_AGENTE}{nome.valor}-migracao",
                                                   self.executores.executar)
        except (FalhaAgente, TetoPassos) as erro:
            return None, erro.metricas

    def planejar(self, alvo: AlvoDoTeste, preparo: PreparoBanco) -> Plano:
        rodada = alvo.rodada
        prompt = prompt_planejador(rodada.chamado, rodada.preparo.diff, preparo, saida_da_revisao(rodada))
        try:
            saida, metricas = executar_agente(self.config, prompt, f"{PREFIXO_AGENTE}{alvo.nome.valor}-planejador",
                                              SCHEMA_PLANEJADOR_COMPACTO, VALIDADOR_PLANEJADOR,
                                              self.executores.executar, catalogos=self.config.dir_catalogos)
        except (FalhaAgente, TetoPassos) as erro:
            return Plano(None, str(erro), erro.metricas)
        (alvo.pasta / ARQUIVO_DO_PLANO).write_text(saida["plano_md"], encoding="utf-8")
        return Plano(saida, None, metricas)

    def rodar_testers(self, alvo: AlvoDoTeste, url_do_erp: str) -> ExecucoesDoTeste:
        """O admin e, se ele terminou, o permissões, que depende do perfil que o admin ajustou."""
        admin = self._testar(alvo, PapelDoTester.ADMIN, url_do_erp)
        if admin.falha:
            return ExecucoesDoTeste([admin, nao_rodou(PapelDoTester.PERMISSOES, MSG_ADMIN_NAO_TERMINOU)])
        return ExecucoesDoTeste([admin, self._testar(alvo, PapelDoTester.PERMISSOES, url_do_erp)])

    def _testar(self, alvo: AlvoDoTeste, papel: PapelDoTester, url_do_erp: str) -> ExecucaoDoTester:
        comando = comando_tester(self.config, alvo.nome, papel, str(alvo.pasta))
        ambiente = ambiente_do_tester(self.config, papel, url_do_erp)
        prompt = PROMPTS_DOS_TESTERS[papel](alvo.rodada.chamado)
        self.executores.mostrar()
        try:
            saida, metricas = executar_uma_vez(self.executores.executar_tester, comando, prompt, ambiente,
                                               VALIDADOR_TESTER)
        except (FalhaAgente, TetoPassos) as erro:
            return ExecucaoDoTester(papel, None, str(erro), erro.metricas)
        return ExecucaoDoTester(papel, saida, None, metricas)
```

Se a linha de `migracao.verificar_idempotencia` passar de 120 colunas, quebre-a depois de `analise.diff,`.

- [ ] **Step 4: Run them and see them pass**

Run: `.venv/bin/python -m pytest -q tests/test_sessoes_qa.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/sessoes_qa.py tests/conftest.py tests/test_sessoes_qa.py
git commit -m "teste de usuário: planejador e testers rodam como sessões que viram valor quando falham"
```

---

### Task 9: a bancada, do banco aos testers

**Files:**
- Create: `revisor_ia/bancada.py`
- Modify: `tests/conftest.py` (`SubirErpFalso`)
- Test: `tests/test_bancada.py`

- [ ] **Step 1: Write the failing tests**

No `tests/conftest.py`, depois de `DockerFalso` (o arquivo já importa `subprocess`; acrescente `import contextlib`
no topo):

```python
from revisor_ia.erp_qa import UrlsDoErp


class SubirErpFalso:
    """No lugar de `erp_qa.erp_no_ar`: grava as chamadas, diz se o ERP está no ar e, se pedido, roda `ao_subir`
    (ex.: o ERP gravando uma versão no banco) e depois levanta `erro`."""

    def __init__(self, erro=None, ao_subir=None):
        self.erro = erro
        self.ao_subir = ao_subir or (lambda: None)
        self.chamadas = []
        self.no_ar = False

    @contextlib.contextmanager
    def __call__(self, config, git, head, rodada):
        self.chamadas.append((head, rodada))
        self.ao_subir()
        if self.erro:
            raise self.erro
        self.no_ar = True
        try:
            yield UrlsDoErp(interna="http://erp:8080", externa="http://127.0.0.1:8090")
        finally:
            self.no_ar = False
```

`tests/test_bancada.py`:

```python
import os
import stat
from pathlib import Path

import pytest
from conftest import PLANO_QA, ExecutarFalso, RepoTeste, SubirErpFalso, config_qa, resultado_cli
from test_migracao import atualizar_erp
from test_preparar_banco import _BancoFalso
from test_relatorio_qa import saida_teste

from revisor_ia import agente, erp_qa, preparador
from revisor_ia.bancada import Bancada, Recursos
from revisor_ia.config import locais
from revisor_ia.constantes import Etapa, GravidadeTeste
from revisor_ia.erp_qa import ErpNaoSubiu, Infra
from revisor_ia.migracao import ARQUIVO_ATUALIZAR_ERP
from revisor_ia.modelos import Chamado
from revisor_ia.rodada import Rodada
from revisor_ia.sessoes_qa import Executores
from revisor_ia.vigia import Pendente

PENDENTE = Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300")
RODADA = erp_qa.NomeDaRodada.da_pendente(PENDENTE)
IDEMPOTENTE = {"idempotente": True, "mysql_e_oracle": True, "motivos": []}
FALHA = resultado_cli(subtype="error_during_execution", is_error=True, result="quebrou")


class Observado(ExecutarFalso):
    """Um `ExecutarFalso` que anota, a cada sessão, se o ERP estava no ar e se o plano já estava gravado."""

    def __init__(self, subir, pasta, *respostas):
        super().__init__(*respostas)
        self.subir = subir
        self.pasta = pasta
        self.vistos = []

    def __call__(self, comando, prompt, ambiente):
        self.vistos.append((self.subir.no_ar, (self.pasta / "plano.md").exists()))
        return super().__call__(comando, prompt, ambiente)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setenv("REVISOR_DIR_BASE", str(tmp_path / "base"))
    return RepoTeste(tmp_path)


def pasta_do_teste():
    return Path(RODADA.pasta_do_teste(locais().dir_trabalho))


def rodada_da_branch(repo, *versoes_novas):
    """A branch PROJ-1 com um arquivo novo e, se pedido, blocos novos no AtualizarErp a partir da 206.1."""
    if versoes_novas:
        repo.escrever(ARQUIVO_ATUALIZAR_ERP, atualizar_erp(("206.0", "206.1")))
        repo.commit("AtualizarErp da master")
    repo.branch("feature/PROJ-1")
    repo.escrever("src/B.java", "class B {}\n")
    pares = list(zip(("206.1", *versoes_novas), versoes_novas, strict=False))
    if versoes_novas:
        repo.escrever(ARQUIVO_ATUALIZAR_ERP, atualizar_erp(("206.0", "206.1"), *pares))
    repo.commit("PROJ-1")
    repo.master()
    repo.buscar()
    preparo = preparador.preparar(repo.git, "PROJ-1", None, segredos=())
    return Rodada(PENDENTE, Chamado("PROJ-1", "Cadastro", "Gravar o NCM."), preparo, None,
                  (Etapa.REVISAO, Etapa.TESTE_USUARIO))


def bancada(repo, executar, tester, subir, banco=None, **campos):
    executores = Executores(executar, tester)
    return Bancada(config_qa(**campos), Recursos(repo.git, banco or _BancoFalso(["206.1"]), executores, subir))


def test_planeja_sobe_o_erp_e_roda_os_testers_nessa_ordem(repo):
    rodada = rodada_da_branch(repo)
    subir = SubirErpFalso()
    pasta = pasta_do_teste()
    planejador = Observado(subir, pasta, resultado_cli(structured_output=PLANO_QA))
    tester = Observado(subir, pasta, *[resultado_cli(structured_output=saida_teste())] * 2)
    teste = bancada(repo, planejador, tester, subir).testar(rodada)
    assert planejador.vistos == [(False, False)]
    assert tester.vistos == [(True, True), (True, True)]
    assert subir.chamadas == [(rodada.preparo.head, RODADA)]
    assert [execucao.papel for execucao in teste.execucoes] == ["admin", "permissoes"]
    assert teste.perguntas == ("O NCM é obrigatório?",) and teste.pasta == pasta
    assert teste.metricas.custo_usd == pytest.approx(0.5)
    assert stat.S_IMODE(os.stat(pasta).st_mode) == 0o777
    assert not os.path.exists(locais().dir_worktree)


def test_sem_plano_o_erp_nem_sobe_e_os_testers_nao_rodam(repo):
    subir, tester = SubirErpFalso(), ExecutarFalso()
    teste = bancada(repo, ExecutarFalso(FALHA, FALHA, FALHA), tester, subir).testar(rodada_da_branch(repo))
    assert subir.chamadas == [] and tester.chamadas == []
    assert not teste.execucoes.completo() and not teste.execucoes.reprova()
    assert all(execucao.falha.startswith("não rodou: o planejador") for execucao in teste.execucoes)
    assert teste.perguntas == ()


def test_erp_que_nao_subiu_vira_achado_bloqueante_com_o_fim_do_log(repo, tmp_path):
    settings = tmp_path / "settings.xml"
    settings.write_text("<settings/>", encoding="utf-8")
    subir = SubirErpFalso(erro=ErpNaoSubiu("[ERROR] COMPILATION ERROR\nProduto.java:[10] cannot find symbol"))
    tester = ExecutarFalso()
    teste = bancada(repo, ExecutarFalso(resultado_cli(structured_output=PLANO_QA)), tester, subir,
                    maven_settings=str(settings)).testar(rodada_da_branch(repo))
    (erp,) = list(teste.execucoes)
    (achado,) = erp.saida["achados"]
    assert tester.chamadas == [] and teste.execucoes.reprova() and teste.execucoes.completo()
    assert erp.papel == "ERP" and achado["gravidade"] == GravidadeTeste.BLOQUEANTE
    assert "cannot find symbol" in achado["obtido"]


def test_log_do_erp_com_o_token_do_settings_nao_vai_para_o_achado(repo, tmp_path):
    settings = tmp_path / "settings.xml"
    settings.write_text("<settings><servers><server><password>token-artifactory-segredo</password></server>"
                        "</servers></settings>", encoding="utf-8")
    subir = SubirErpFalso(erro=ErpNaoSubiu("token-artifactory-segredo\n[ERROR] falhou"))
    teste = bancada(repo, ExecutarFalso(resultado_cli(structured_output=PLANO_QA)), ExecutarFalso(), subir,
                    maven_settings=str(settings)).testar(rodada_da_branch(repo))
    (erp,) = list(teste.execucoes)
    assert "token-artifactory-segredo" not in str(erp.saida)
    assert "senha do servidor 1 do settings.xml" in erp.saida["achados"][0]["obtido"]


def test_com_migracao_reseta_confere_a_versao_e_devolve_o_banco(repo):
    rodada = rodada_da_branch(repo, "206.2", "206.3")
    banco = _BancoFalso(["206.0", "206.1", "206.2"])
    subir = SubirErpFalso(ao_subir=lambda: banco.acrescentar("206.2"))
    planejador = ExecutarFalso(resultado_cli(structured_output=IDEMPOTENTE),
                               resultado_cli(structured_output=PLANO_QA))
    tester = ExecutarFalso(*[resultado_cli(structured_output=saida_teste())] * 2)
    teste = bancada(repo, planejador, tester, subir, banco).testar(rodada)
    assert agente.nome_do_container(planejador.chamadas[0][0]).endswith("-migracao-t1")
    assert teste.preparo_banco.resetou and [linha.versao for linha in teste.preparo_banco.excluidas_antes] == ["206.2"]
    assert any("206.3" in achado for achado in teste.preparo_banco.achados)
    assert [linha.versao for linha in banco.linhas] == ["206.0", "206.1"]
    assert teste.metricas.custo_usd == pytest.approx(1.0)


def test_infra_sobe_depois_de_devolver_o_banco_com_o_aviso_da_devolucao(repo):
    rodada = rodada_da_branch(repo, "206.2")
    banco = _BancoFalso(["206.0", "206.1"], erros=[None, RuntimeError("caiu")])
    subir = SubirErpFalso(erro=Infra("Could not transfer artifact"), ao_subir=lambda: banco.acrescentar("206.2"))
    planejador = ExecutarFalso(resultado_cli(structured_output=IDEMPOTENTE),
                               resultado_cli(structured_output=PLANO_QA))
    with pytest.raises(Infra) as erro:
        bancada(repo, planejador, ExecutarFalso(), subir, banco).testar(rodada)
    assert "NÃO voltou para a versão da master" in erro.value.aviso_banco
    assert not os.path.exists(locais().dir_worktree)


def test_infra_sem_migracao_sobe_sem_aviso(repo):
    subir = SubirErpFalso(erro=Infra("Could not transfer artifact"))
    with pytest.raises(Infra) as erro:
        bancada(repo, ExecutarFalso(resultado_cli(structured_output=PLANO_QA)), ExecutarFalso(),
                subir).testar(rodada_da_branch(repo))
    assert erro.value.aviso_banco is None
```

- [ ] **Step 2: Run them and see them fail**

Run: `.venv/bin/python -m pytest -q tests/test_bancada.py`
Expected: FAIL com `ModuleNotFoundError: No module named 'revisor_ia.bancada'`.

- [ ] **Step 3: Implement**

`revisor_ia/bancada.py`:

```python
"""A bancada do teste de usuário: prepara o banco, planeja, sobe o ERP da branch e roda os dois testers.

Não publica nem grava: devolve o `TesteDaRodada`, que a etapa publica. A ordem, cada passo dentro do anterior:
1. a worktree do agente (sem a config nem os segredos da branch) e a análise da migração;
2. `banco_preparado`, que reseta as versões e as devolve no fim, também com erro;
3. o planejador, antes do ERP: sem plano o ERP nem sobe, e o planejador não vê a worktree do ERP, que traz a
   árvore inteira da branch;
4. `erp_no_ar`, `conferir_versao`, o tester admin e, se ele terminou, o tester permissões.
`ErpNaoSubiu` vira achado bloqueante. `Infra` sobe depois de o banco ser devolvido, com o aviso da devolução.
"""

import os
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path

from . import erp_qa, migracao, preparador
from .banco_erp import BancoErp
from .config import Configuracao, locais
from .constantes import GravidadeTeste, PapelDoTester
from .erp_qa import ErpNaoSubiu, Infra, NomeDaRodada, UrlsDoErp
from .log_do_erp import log_publicavel
from .modelos import Metricas
from .preparar_banco import PreparoBanco, banco_preparado, conferir_versao
from .relatorio_qa import ExecucaoDoTester, ExecucoesDoTeste
from .rodada import Rodada
from .sessoes_qa import AlvoDoTeste, Executores, Plano, SessoesDoTeste, nao_rodou

MODO_DA_PASTA = 0o777  # o tester (uid 10001) grava numa pasta criada pelo usuário do host
MSG_SEM_PLANO = "não rodou: o planejador não devolveu o plano ({motivo})"
PAPEL_DO_ERP = "ERP"
ACHADO_DO_ERP = {"caso": PAPEL_DO_ERP, "gravidade": GravidadeTeste.BLOQUEANTE, "titulo": "O ERP da branch não subiu",
                 "cenario": "Subir o ERP da branch para o teste de usuário",
                 "esperado": "O ERP compila, sobe e responde em /wicket", "arquivo": "", "linha": 0,
                 "evidencias": []}


@dataclass(frozen=True)
class Recursos:
    """O que a bancada usa de fora; os testes trocam cada um por um falso."""
    git: preparador.Git
    banco_erp: BancoErp
    executores: Executores
    subir_erp: Callable[..., AbstractContextManager[UrlsDoErp]] = erp_qa.erp_no_ar


@dataclass(frozen=True)
class TesteDaRodada:
    """O que a etapa publica: o banco, as sessões, as perguntas sem gabarito, a pasta das evidências e o custo do
    planejador e da idempotência (o dos testers está em cada execução)."""
    preparo_banco: PreparoBanco
    execucoes: ExecucoesDoTeste
    perguntas: tuple[str, ...]
    pasta: Path
    metricas: Metricas


def criar_pasta(nome: NomeDaRodada) -> Path:
    pasta = Path(nome.pasta_do_teste(locais().dir_trabalho))
    pasta.mkdir(parents=True, exist_ok=True)
    os.chmod(pasta, MODO_DA_PASTA)
    return pasta


def sem_plano(motivo: str | None) -> ExecucoesDoTeste:
    texto = MSG_SEM_PLANO.format(motivo=motivo)
    return ExecucoesDoTeste([nao_rodou(papel, texto) for papel in PapelDoTester])


def erp_que_nao_subiu(obtido: str) -> ExecucoesDoTeste:
    """Um achado bloqueante, no formato do schema_tester.json: o relatório e o veredito o tratam como os outros."""
    saida = {"incompleto": False, "resumo": {"passaram": 0, "falharam": 0, "bloqueados": 0}, "casos": [],
             "achados": [{**ACHADO_DO_ERP, "obtido": obtido}], "dados_nao_limpos": []}
    return ExecucoesDoTeste([ExecucaoDoTester(PAPEL_DO_ERP, saida, None, Metricas())])


def conferir(preparo: PreparoBanco, banco_erp: BancoErp) -> None:
    """Com o ERP no ar: as migrações novas chegaram ao banco? A divergência entra nos achados do banco."""
    divergencia = conferir_versao(preparo, banco_erp)
    if divergencia:
        preparo.achados.append(divergencia)


def concluir(alvo: AlvoDoTeste, preparo: PreparoBanco, plano: Plano, desfecho: ExecucoesDoTeste | Infra,
             metricas: Metricas) -> TesteDaRodada:
    """`Infra` só sobe aqui, com o banco já devolvido: leva o aviso da devolução para a etapa."""
    if isinstance(desfecho, Infra):
        desfecho.aviso_banco = preparo.falha_ao_devolver
        raise desfecho
    metricas.somar(plano.metricas)
    perguntas = tuple((plano.saida or {}).get("perguntas") or ())
    return TesteDaRodada(preparo, desfecho, perguntas, alvo.pasta, metricas)


class Bancada:
    def __init__(self, config: Configuracao, recursos: Recursos):
        self.config = config
        self.recursos = recursos

    def testar(self, rodada: Rodada) -> TesteDaRodada:
        nome = NomeDaRodada.da_pendente(rodada.pendente)
        alvo = AlvoDoTeste(rodada, nome, criar_pasta(nome))
        git, head = self.recursos.git, rodada.preparo.head
        with preparador.worktree(git, head, locais().dir_worktree, self.config.arquivos_segredo):
            analise = migracao.analisar(git, head)
            idempotencia, metricas = self._sessoes().idempotencia(analise, nome)
            preparo, plano, desfecho = self._no_banco(alvo, analise, idempotencia)
        return concluir(alvo, preparo, plano, desfecho, metricas)

    def _sessoes(self) -> SessoesDoTeste:
        return SessoesDoTeste(self.config, self.recursos.executores)

    def _no_banco(self, alvo: AlvoDoTeste, analise: migracao.AnaliseMigracao,
                  idempotencia: dict | None) -> tuple[PreparoBanco, Plano, ExecucoesDoTeste | Infra]:
        with banco_preparado(analise, self.recursos.banco_erp, idempotencia) as preparo:
            plano = self._sessoes().planejar(alvo, preparo)
            desfecho = self._com_plano(alvo, preparo, plano)
        return preparo, plano, desfecho

    def _com_plano(self, alvo: AlvoDoTeste, preparo: PreparoBanco, plano: Plano) -> ExecucoesDoTeste | Infra:
        """`Infra` volta como valor, para subir só depois de o banco ser devolvido (`concluir`)."""
        if plano.saida is None:
            return sem_plano(plano.falha)
        try:
            return self._no_ar(alvo, preparo)
        except ErpNaoSubiu as erro:
            return erp_que_nao_subiu(log_publicavel(erro.log, self.config))
        except Infra as erro:
            return erro

    def _no_ar(self, alvo: AlvoDoTeste, preparo: PreparoBanco) -> ExecucoesDoTeste:
        with self.recursos.subir_erp(self.config, self.recursos.git, alvo.rodada.preparo.head, alvo.nome) as urls:
            conferir(preparo, self.recursos.banco_erp)
            return self._sessoes().rodar_testers(alvo, urls.interna)
```

- [ ] **Step 4: Run them and see them pass**

Run: `.venv/bin/python -m pytest -q tests/test_bancada.py`
Expected: PASS. Se `test_com_migracao_reseta_confere_a_versao_e_devolve_o_banco` falhar no `excluidas_antes`,
confira o `_BancoFalso`: o reset apaga o que está acima da última `206.1`.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/bancada.py tests/conftest.py tests/test_bancada.py
git commit -m "teste de usuário: a bancada prepara o banco, planeja, sobe o ERP e roda os testers"
```

---

### Task 10: `recursos_padrao`, a bancada de verdade

**Files:**
- Modify: `revisor_ia/bancada.py`, `revisor_ia/sessoes_qa.py`
- Test: `tests/test_bancada.py`

- [ ] **Step 1: Write the failing tests**

No fim de `tests/test_bancada.py` (acrescente `novnc_qa` ao import de `revisor_ia`):

```python
def test_recursos_padrao_sem_janelas_nao_mostram_a_tela(repo):
    recursos = recursos_padrao(config_qa(janelas=False), repo.git)
    assert recursos.subir_erp is erp_qa.erp_no_ar and isinstance(recursos.banco_erp, BancoErp)
    assert recursos.executores.executar is agente.executar_docker
    assert recursos.executores.executar_tester.keywords == {"timeout_s": 3600}
    assert recursos.executores.mostrar is nada


def test_recursos_padrao_com_janelas_abrem_o_novnc_so_de_olhar(repo):
    mostrar = recursos_padrao(config_qa(janelas=True), repo.git).executores.mostrar
    assert mostrar.func is novnc_qa.mostrar_em_segundo_plano
    assert mostrar.args == ("http://127.0.0.1:6080/vnc.html?autoconnect=1&view_only=1", erp_qa.aguardar_pronto)
```

Imports novos: `from revisor_ia.bancada import Bancada, Recursos, recursos_padrao`,
`from revisor_ia.banco_erp import BancoErp` e `from revisor_ia.sessoes_qa import Executores, nada`.

- [ ] **Step 2: Run them and see them fail**

Run: `.venv/bin/python -m pytest -q tests/test_bancada.py -k recursos_padrao`
Expected: FAIL com `ImportError: cannot import name 'recursos_padrao'`.

- [ ] **Step 3: Implement**

Em `revisor_ia/sessoes_qa.py`, acrescente `from functools import partial`, `from . import erp_qa, novnc_qa` e
`from .janela import executor_de, executor_do_tester`, e depois de `saida_da_revisao`:

```python
def executores_padrao(config: Configuracao) -> Executores:
    """Com janelas, cada sessão abre num console, e a tela do tester abre no navegador do host."""
    mostrar: Callable[[], object] = nada
    if config.janelas:
        mostrar = partial(novnc_qa.mostrar_em_segundo_plano, novnc_qa.url_do_novnc(config), erp_qa.aguardar_pronto)
    return Executores(executor_de(config), executor_do_tester(config), mostrar)
```

Com janelas, o `executor_de` procura um terminal de verdade: acha um na máquina com tela e cai no
`executar_docker` no CI. Montar o `ExecutarEmJanela` não abre nada, por isso o teste com janelas só confere o
`mostrar`.

Em `revisor_ia/bancada.py`, acrescente `from .banco_erp import BancoErp, conectar_pymysql` e
`from .sessoes_qa import executores_padrao`:

```python
def recursos_padrao(config: Configuracao, git: preparador.Git) -> Recursos:
    """Os de verdade: o MySQL do ERP com o usuário de escrita (só DELETE em CF_VERSAO_ERP), o Docker e as janelas."""
    return Recursos(git, BancoErp(conectar_pymysql(config)), executores_padrao(config))
```

- [ ] **Step 4: Run them and see them pass**

Run: `.venv/bin/python -m pytest -q tests/test_bancada.py tests/test_sessoes_qa.py`
Expected: PASS. Se o import de `janela` em `sessoes_qa` abrir um ciclo (`janela` → `agente`, nunca o contrário),
o pytest acusa `ImportError` na coleta: confira que nem `agente` nem `janela` importam `sessoes_qa`.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/bancada.py revisor_ia/sessoes_qa.py tests/test_bancada.py
git commit -m "teste de usuário: a bancada de verdade usa o MySQL do ERP, o Docker e as janelas"
```

---

### Task 11: spec, guia do pacote e a suíte inteira

**Files:**
- Modify: `docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md`
- Modify: `revisor_ia/CLAUDE.md`

- [ ] **Step 1: Corrigir a spec**

Em `docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md`:

1. **Estado:** "B1, B2, B3 e B4 na `main`", com o número do PR da B4 quando ele existir.
2. **B-D3:** troque o texto pelo repasse: "O tester fica só na rede `--internal`, e o Docker não publica porta de
   container nessa rede (conferido no 29.9.3). Com `REVISOR_JANELAS=true`, o repasse `revisor-novnc-<rodada>`
   (imagem `revisor-ia-saida-qa`, `--entrypoint socat`) fica na `bridge`, publica `127.0.0.1:<porta>` e repassa
   para `tester:6080`. O navegador do host abre numa thread quando `vnc.html` responde 200 (teto de 120 s)."
3. **B-D9:** acrescente o `revisor-novnc-<rodada>` aos containers da rodada.
4. **Seção 3, `agente.py`:** troque a frase da B4 por "`comando_docker(..., catalogos=None)`,
   `executar_agente(..., catalogos=None)`, `executar_docker(..., timeout_s)` e `executar_uma_vez` (o tester roda
   uma vez só). O `comando_tester` ficou em `tester_qa.py`: o `agente` importar `saida_qa` faria ciclo."
5. **Seção 3, linhas novas:** `tester_qa.py`, `novnc_qa.py`, `log_do_erp.py` e `sessoes_qa.py`, com uma linha cada
   (texto das docstrings).
6. **Seção 3, `bancada.py`:** "`Bancada(config, recursos).testar(rodada) -> TesteDaRodada` (preparo do banco,
   execuções, perguntas, pasta, métricas). O marcador fica na etapa (B5), em volta de `testar`." Marque como
   **Feito (B4)**.
7. **Seção 4:** troque a ordem para análise → marcador (B5) → `banco_preparado` → **planejador** → `erp_no_ar` →
   `conferir_versao` → testers, com a frase "o planejador roda antes do ERP: sem plano, o ERP nem sobe, e o
   planejador não lê a worktree do ERP".
8. **Seção 5, tester com `TetoPassos`:** "`saida=None`: o `error_max_turns` não traz `structured_output`".
9. **Seção 6, container do tester:** montagens "a worktree do agente (`/trabalho/wt`), `/catalogos` só para
   leitura e a pasta da rodada para escrita (modo 0777; o entrypoint roda com `umask 0000`)"; rede "só a da
   rodada, com o apelido `tester`, sem porta publicada".
10. **Seção 6, log do ERP:** troque "(B4/B5, ainda não feito)" por "(`log_do_erp.py`): com credencial, ou sem dar
    para ler o `settings.xml`, o log é omitido inteiro do achado".
11. **Seção 8:** B4 "na main (#<PR>)".

- [ ] **Step 2: Guia do pacote**

Em `revisor_ia/CLAUDE.md`, na tabela "Onde fica cada coisa", acrescente:

```markdown
| ERP da branch, saída restrita e repasse do noVNC da rodada | `erp_qa.py`, `saida_qa.py`, `novnc_qa.py` |
| `docker run` e ambiente do tester | `tester_qa.py` |
| sessões do teste de usuário (idempotência, planejador, testers) | `sessoes_qa.py` |
| o teste de usuário de uma rodada, sem publicar | `bancada.py` |
```

Ainda no `revisor_ia/CLAUDE.md`, no item `teste_usuario` do fluxo, troque "parte B, ainda não ligada" por "parte
B: `bancada.py` roda o teste (B4); a etapa que publica é a B5".

- [ ] **Step 3: A suíte inteira**

Run:

```bash
.venv/bin/ruff check revisor_ia/agente.py revisor_ia/janela.py revisor_ia/config.py revisor_ia/erp_qa.py revisor_ia/novnc_qa.py revisor_ia/tester_qa.py revisor_ia/log_do_erp.py revisor_ia/relatorio_qa.py revisor_ia/sessoes_qa.py revisor_ia/bancada.py tests
.venv/bin/mypy
.venv/bin/python -m pytest -q
```

Expected: o `ruff` sem erro nos arquivos listados. O `mypy` sem erro novo nos arquivos deste plano (compare com
`git stash; .venv/bin/mypy; git stash pop` se houver dúvida). O pytest todo verde.

- [ ] **Step 4: Commit**

```bash
git add docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md revisor_ia/CLAUDE.md
git commit -m "docs: spec da Parte B descreve a bancada da B4 e o repasse do noVNC"
```

---

### Task 12: conferência manual do tester e do noVNC (Linux, sem o ERP)

Fecha a conferência pendente da B2 (a tela no host e a recusa do clique). Não precisa do ERP, do banco nem do
Jira. Leva uns 15 minutos.

- [ ] **Step 1: Subir a rede, o repasse e um tester de mentira**

```bash
docker network create --internal revisor-qa-manual-b4
docker run -d --name revisor-novnc-manual-b4 --network bridge --publish 127.0.0.1:6080:6080 \
  --cap-drop ALL --security-opt no-new-privileges --read-only --entrypoint socat revisor-ia-saida-qa:fase1 \
  TCP-LISTEN:6080,fork,reuseaddr TCP:tester:6080
docker network connect revisor-qa-manual-b4 revisor-novnc-manual-b4
docker run -d --rm --name revisor-tester-manual-b4 --network revisor-qa-manual-b4 --network-alias tester \
  --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges --shm-size 1g \
  --entrypoint /opt/tester/subir-tela.sh revisor-ia-tester:fase1 sleep 600
```

- [ ] **Step 2: Olhar**

Abra `http://127.0.0.1:6080/vnc.html?autoconnect=1&view_only=1` no navegador do host.
Esperado: a tela `:99` aparece (preta, sem janela nenhuma), e clique e teclado não fazem nada.

- [ ] **Step 3: Conferir que o tester continua sem saída**

```bash
docker exec revisor-tester-manual-b4 node -e "fetch('https://example.com').then(()=>console.log('SAIU')).catch(e=>console.log('sem saída:', e.cause?.code))"
```

Esperado: `sem saída: ENOTFOUND` ou `EAI_AGAIN`.

- [ ] **Step 4: Limpar**

```bash
docker rm -f revisor-tester-manual-b4 revisor-novnc-manual-b4; docker network rm revisor-qa-manual-b4
```

Anote o resultado no PR da B4. Se a tela não aparecer, o mais provável é o websockify do `subir-tela.sh`: veja
`docker exec revisor-tester-manual-b4 cat /tmp/websockify.log`.

---

## O que fica para a B5

- `EtapaTesteUsuario(bancada, publicacao)`: grava o marcador, chama `bancada.testar` e apaga o marcador num
  `finally`. Com `Infra`, publica o `comentario_aviso` se `erro.aviso_banco` vier preenchido, e sobe o erro.
- `PublicacaoDoTeste`: `teste.execucoes.evidencias(teste.pasta)` → `evidencias_publicaveis` → `montar_relatorio`
  (com `list(teste.execucoes)` e `perguntas=teste.perguntas`) → `publicar_teste_usuario` → `testes_usuario`.
- Arquivar `teste.pasta` em `<dados>/qa/<rodada>/` e `teste.pasta / "tests"` em `<dados>/suite/<CHAVE>/` antes do
  ciclo seguinte, cujo `limpar_sobras` apaga `<dir_trabalho>/qa/`.
- Montar `Bancada(config, recursos_padrao(config, git))` em `__main__.py` e incluir `Etapa.TESTE_USUARIO` em
  `etapas_padrao` quando `config.teste_usuario`.
- Riscos apontados na revisão final da B4:
  - juntar `log_do_erp.credenciais_do_maven(config.maven_settings)` aos alvos de `publicar_teste_usuario` e
    `evidencias_publicaveis`; com `None`, não publicar;
  - com `Infra`, publicar só `erro.aviso_banco`, nunca `str(erro)`, que traz o fim do log do ERP sem conferência;
  - `LimiteUso` e `ErroDocker` perdem o `falha_ao_devolver` do banco: decidir se avisam no Jira;
  - `ExecucoesDoTeste` não tem `__len__`: passar `list(...)` a `relatorio_qa`, ou dar `__len__` à coleção;
  - com janelas, a porta 6080 ocupada vira `Infra` e derruba o teste inteiro.
