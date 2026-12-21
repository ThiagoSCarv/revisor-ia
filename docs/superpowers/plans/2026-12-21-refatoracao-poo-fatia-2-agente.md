# Fatia 2 da refatoração POO: agente — plano de implementação

> **Para agentes:** sub-skill obrigatória: superpowers:subagent-driven-development (recomendada) ou
> superpowers:executing-plans, tarefa por tarefa. Os passos usam caixas (`- [ ]`) para acompanhamento.

**Objetivo:** trocar as funções soltas de `revisor.py` e `verificador.py` por `AgenteDocker`, `RespostaClaude`,
`Revisor` e `Verificador`, criar `revisor_ia/erros.py` com as famílias `InterrompeCiclo` e `DesfechoSemRevisao` e levar
`revisor.py` e `verificador.py` a zero violação da régua, sem mudar comportamento.

**Arquitetura:** quatro módulos com uma responsabilidade cada. `erros.py` guarda as exceções do agente. `resposta.py`
lê a saída do `claude -p` (`RespostaClaude`) e confere o schema (`SchemaDaResposta`). `agente.py` roda o `docker`
(`ContainerDocker`) e as tentativas do `claude -p` (`AgenteDocker`, que soma as falhas em `Tentativas`). `revisor.py` e
`verificador.py` ficam só com a regra de cada papel (`Revisor`, `Verificador`). O `Ciclo` e a calibragem continuam
recebendo as funções `revisar` e `verificar`, que viram pontes de duas linhas até a fatia 6.

**Tecnologias:** Python 3.12, `dataclasses`, `jsonschema`, `subprocess`, `pytest`, `ruff`, `mypy`, verificador
`tests/calistenia.py`.

Spec: `docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md`, tabela "Fatias" e seção "Política de erros".

---

## Ponto de partida

Medido em `082eee8`:

| Módulo | Violações da régua | Erros do `mypy` |
|---|---|---|
| `revisor.py` | 6: `executar_docker`, `remover_orfaos`, `interpretar` (2) e `executar_agente` (2) | 0 |
| `verificador.py` | 2: `ResultadoVerificacao` com 5 atributos e `verificar` com 18 linhas | 0 |

`pytest --collect-only -q`: 385 testes. O `mypy` acusa 11 erros antigos, todos em `jira.py` e `preparador.py`. Eles
continuam lá no fim da fatia.

O código final desta fatia foi conferido numa cópia do repositório antes de o plano ser escrito: 419 testes verdes,
`ruff` limpo, os mesmos 11 erros do `mypy` e os 5 módulos novos ou migrados sem violação.

## Decisões que ajustam a spec

A spec manda seguir a regra e explicar a troca. Cada decisão entra no commit da tarefa em que aparece.

1. **`revisar` e `verificar` ficam como pontes de duas linhas até a fatia 6.** O `Ciclo` e o `calibrar` recebem uma
   função com assinatura `(config, prompt, nome)` e `(config, chamado, preparo, saida, nome)`, e os dublês
   `RevisarFalso` e `VerificarFalso` seguem essa assinatura. A spec diz que o `test_ciclo.py` só muda no construtor do
   `Ciclo` na fatia 6. Trocar a injeção agora mexeria nele antes da hora. A ponte monta `Revisor(AgenteDocker(config))`
   e chama o método.
2. **Três objetos além dos quatro da spec: `ContainerDocker`, `Tentativas` e `SchemaDaResposta`.** Num `AgenteDocker`
   só, o `subprocess`, a soma das tentativas e o schema passariam de 50 linhas e de 2 atributos. `ContainerDocker` fala
   com o `docker` e é o que o `ExecutarFalso` substitui. `Tentativas` soma as métricas e guarda o motivo da última
   falha. `SchemaDaResposta` leva o schema compacto ao comando e confere a saída estruturada.
3. **`remover_orfaos` vira método de `ContainerDocker`.** `agente.py` publica o método ligado
   `remover_orfaos = ContainerDocker().remover_orfaos`, para o `Ciclo` e o `calibrar` continuarem com o mesmo nome e o
   `monkeypatch.setattr(calibrar, "remover_orfaos", ...)` dos testes continuar valendo.
4. **`LimiteUso` e `ErroDocker` também vão para `erros.py`.** O dono delas é o agente, refatorado nesta fatia.
   As duas entram em `InterrompeCiclo`. `TetoPassos` e `FalhaRevisao` entram em `DesfechoSemRevisao`, que leva as
   `metricas`. O `resultado` e a `mensagem()` de cada desfecho ficam para a fatia 6, quando o `Ciclo` passa a usá-los:
   `MSG_TETO` e `MSG_FALHA` continuam em `ciclo.py` até lá.
5. **Funções privadas de módulo continuam.** `_comando`, `_ambiente_minimo`, `_metricas_de`, `_julgada` e `_falhou`
   são detalhes do próprio módulo. "Funções soltas" na spec quer dizer a interface pública de `revisor.py` e
   `verificador.py`.
6. **`ResultadoRevisao` e `ResultadoVerificacao` ficam `frozen`.** Ninguém os altera depois de criados. Com isso,
   `ResultadoVerificacao` vira registro isento da regra 8, e os 5 campos deixam de ser violação.

Diferença sem efeito no resultado: o ambiente do container passa a ser montado a cada tentativa, e não uma vez antes
do laço. Ele vem de `os.environ`, que não muda entre tentativas.

## Mapa dos arquivos

| Arquivo | O que muda |
|---|---|
| `revisor_ia/erros.py` | novo: `InterrompeCiclo`, `LimiteUso`, `ErroDocker`, `DesfechoSemRevisao`, `TetoPassos`, `FalhaRevisao` |
| `revisor_ia/resposta.py` | novo: `SchemaDaResposta`, `RespostaClaude` |
| `revisor_ia/agente.py` | novo: `ContainerDocker`, `remover_orfaos`, `Tentativas`, `AgenteDocker`, tipo `Executar` |
| `revisor_ia/verificador.py` | reescrito: `ResultadoVerificacao` frozen, `Verificador`, ponte `verificar` |
| `revisor_ia/revisor.py` | reescrito: `ResultadoRevisao` frozen, `Revisor`, ponte `revisar` |
| `revisor_ia/ciclo.py`, `revisor_ia/calibrar.py` | só os imports |
| `tests/test_erros.py`, `tests/test_resposta.py`, `tests/test_agente.py` | novos |
| `tests/test_revisor.py` | ganha a caracterização e o teste do `Revisor`; perde 6 testes para `test_agente.py` |
| `tests/test_verificador.py` | ganha o teste do `Verificador` |
| `tests/test_ciclo.py`, `tests/test_calibrar.py` | só os imports |
| `tests/test_calistenia.py` | `MODULOS_MIGRADOS` ganha os 5 módulos |

## Contagem de testes esperada

| Depois da tarefa | Testes |
|---|---|
| início | 385 |
| 1 | 394 |
| 2 | 399 |
| 3 | 409 |
| 4 | 415 |
| 5 | 421 |
| 6 | 423 |
| 7 | 419 |

A queda de 423 para 419 na Tarefa 7 é a remoção das cópias antigas de 6 testes que a Tarefa 4 e a Tarefa 5 já
reescreveram em `test_agente.py`, com o mesmo nome. Nenhum caso deixa de ser coberto, e o número nunca fica abaixo
de 385.

Os comandos de checagem rodam da raiz do repositório:

```bash
.venv/bin/ruff check .
.venv/bin/mypy
.venv/bin/python -m pytest -q
```

---

### Tarefa 1: caracterizar o agente

Cerca de 15 minutos. Os testes fixam o comportamento atual que nenhum teste fixa hoje: o comando completo e na ordem, a
resposta em lista, a resposta que não é objeto, o motivo do schema, a soma das métricas entre tentativas e os 3
códigos de erro do Docker. Eles passam logo de cara. Se algum falhar, o teste está errado, não o código.

**Arquivos:**
- Modificar: `tests/test_revisor.py`

- [ ] **Passo 1: acrescentar os imports**

No topo de `tests/test_revisor.py`, troque

```python
import subprocess
```

por

```python
import json
import subprocess
from pathlib import Path
```

- [ ] **Passo 2: acrescentar os testes no fim do arquivo**

```python


FORA_DO_SCHEMA = {"resumo": 1}


def _schema_compacto(nome):
    schema = json.loads((Path(revisor.__file__).with_name(nome)).read_text(encoding="utf-8"))
    return json.dumps(schema, separators=(",", ":"))


def test_comando_do_agente_sai_inteiro_e_na_ordem():
    executar = ExecutarFalso(resultado_cli())
    revisor.revisar(config_teste(), "p", "revisor-agente-x", executar)
    assert executar.chamadas[0][0] == [
        "docker", "run", "--rm", "-i", "--name", "revisor-agente-x-t1",
        "--memory", "2g", "--memory-swap", "2g", "--pids-limit", "256", "--user", "10001:10001",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--tmpfs", "/home/agente:rw,uid=10001,gid=10001,size=256m",
        "-v", "revisor-trabalho:/trabalho:ro", "-w", "/trabalho/wt",
        "-e", "CLAUDE_CODE_OAUTH_TOKEN", "-e", "LANG=C.UTF-8",
        "revisor-ia-agente:fase1",
        "claude", "-p", "--model", "claude-opus-5-5", "--effort", "high",
        "--max-turns", "40", "--output-format", "json", "--json-schema", _schema_compacto("schema_saida.json"),
        "--tools", "Read,Grep,Glob", "--disallowedTools", "mcp__*",
        "--setting-sources", "project", "--strict-mcp-config", "--settings", "/opt/revisor/settings-agente.json",
        "--permission-mode", "dontAsk",
    ]


def test_resposta_em_lista_usa_a_ultima_mensagem_result():
    mensagens = [json.loads(resultado_cli(total_cost_usd=9.0)), {"type": "assistant"}, json.loads(resultado_cli())]
    resultado = revisor.revisar(config_teste(), "p", "n", ExecutarFalso(json.dumps(mensagens)))
    assert resultado.metricas.custo_usd == 0.5


def test_resposta_que_nao_e_objeto_falha():
    with pytest.raises(FalhaRevisao, match="^código 0: a saída do claude -p não é um objeto$"):
        revisor.revisar(config_teste(), "p", "n", ExecutarFalso("42", "42", "42"))


def test_saida_fora_do_schema_diz_o_motivo():
    executar = ExecutarFalso(*[resultado_cli(structured_output=FORA_DO_SCHEMA)] * 3)
    with pytest.raises(FalhaRevisao, match="^código 0: JSON fora do schema: "):
        revisor.revisar(config_teste(), "p", "n", executar)


def test_teto_depois_de_falha_soma_as_metricas():
    teto = resultado_cli(subtype="error_max_turns", is_error=True, structured_output=None, num_turns=40)
    executar = ExecutarFalso(resultado_cli(structured_output=FORA_DO_SCHEMA), teto)
    with pytest.raises(TetoPassos) as erro:
        revisor.revisar(config_teste(), "p", "n", executar)
    assert (erro.value.metricas.custo_usd, erro.value.metricas.passos) == (pytest.approx(1.0), 48)


def test_sucesso_depois_de_falha_soma_as_metricas():
    executar = ExecutarFalso(resultado_cli(structured_output=FORA_DO_SCHEMA), resultado_cli())
    resultado = revisor.revisar(config_teste(), "p", "n", executar)
    assert (resultado.metricas.custo_usd, resultado.metricas.passos) == (pytest.approx(1.0), 16)


@pytest.mark.parametrize("codigo", [125, 126, 127])
def test_codigo_de_erro_do_docker_para_na_primeira_tentativa(codigo):
    executar = ExecutarFalso((codigo, "", "docker recusou"))
    with pytest.raises(ErroDocker, match="docker recusou"):
        revisor.revisar(config_teste(), "p", "n", executar)
    assert len(executar.chamadas) == 1
```

- [ ] **Passo 3: rodar e ver passar**

Rode `.venv/bin/python -m pytest -q tests/test_revisor.py`.
Esperado: `31 passed`.

- [ ] **Passo 4: commit**

```bash
git add tests/test_revisor.py
git commit -m "refatoração: testes fixam o comando do agente e a soma das métricas entre tentativas" \
  -m "Caracterização antes da fatia 2: o comando completo e na ordem, a resposta em lista, a resposta que não é objeto, o motivo do schema e os 3 códigos de erro do Docker." \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 2: `erros.py` com as duas famílias

Cerca de 15 minutos.

**Arquivos:**
- Criar: `revisor_ia/erros.py`, `tests/test_erros.py`
- Modificar: `revisor_ia/revisor.py`, `revisor_ia/verificador.py`, `revisor_ia/ciclo.py`, `revisor_ia/calibrar.py`,
  `tests/test_revisor.py`, `tests/test_verificador.py`, `tests/test_ciclo.py`, `tests/test_calibrar.py`,
  `tests/test_calistenia.py`

- [ ] **Passo 1: escrever o teste**

Crie `tests/test_erros.py`:

```python
import pytest

from revisor_ia.erros import DesfechoSemRevisao, ErroDocker, FalhaRevisao, InterrompeCiclo, LimiteUso, TetoPassos
from revisor_ia.modelos import Metricas


@pytest.mark.parametrize("erro", [LimiteUso("cheio"), ErroDocker("daemon parado")])
def test_limite_e_docker_interrompem_o_ciclo(erro):
    assert isinstance(erro, InterrompeCiclo) and not isinstance(erro, DesfechoSemRevisao)


def test_teto_leva_as_metricas_e_a_mensagem_de_hoje():
    erro = TetoPassos(Metricas(passos=40))
    assert isinstance(erro, DesfechoSemRevisao) and not isinstance(erro, InterrompeCiclo)
    assert (str(erro), erro.metricas.passos) == ("teto de passos atingido", 40)


def test_falha_leva_o_motivo_e_as_metricas():
    erro = FalhaRevisao("código 3: quebrou", Metricas(custo_usd=0.5))
    assert isinstance(erro, DesfechoSemRevisao) and not isinstance(erro, InterrompeCiclo)
    assert (str(erro), erro.metricas.custo_usd) == ("código 3: quebrou", 0.5)
```

- [ ] **Passo 2: rodar e ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_erros.py`.
Esperado: erro de coleta com `ModuleNotFoundError: No module named 'revisor_ia.erros'`.

- [ ] **Passo 3: criar `revisor_ia/erros.py`**

```python
"""Exceções do revisor, agrupadas pelo alcance: a família diz o que o ciclo faz com o erro."""
from .modelos import Metricas


class InterrompeCiclo(Exception):
    """O ciclo para inteiro, é registrado como falho e a janela não avança."""


class LimiteUso(InterrompeCiclo):
    pass


class ErroDocker(InterrompeCiclo):
    pass


class DesfechoSemRevisao(Exception):
    """O chamado fica sem revisão: o ciclo avisa no Jira e grava o registro."""

    def __init__(self, motivo: str, metricas: Metricas):
        super().__init__(motivo)
        self.metricas = metricas


class TetoPassos(DesfechoSemRevisao):
    def __init__(self, metricas: Metricas):
        super().__init__("teto de passos atingido", metricas)


class FalhaRevisao(DesfechoSemRevisao):
    pass
```

- [ ] **Passo 4: tirar as 4 classes de `revisor.py`**

Em `revisor_ia/revisor.py`, apague o bloco das classes `LimiteUso`, `ErroDocker`, `TetoPassos` e `FalhaRevisao`, da
linha `class LimiteUso(Exception):` até a linha `        self.metricas = metricas` da `FalhaRevisao`. Depois troque

```python
from .dominio import SaidaRevisao
```

por

```python
from .dominio import SaidaRevisao
from .erros import ErroDocker, FalhaRevisao, LimiteUso, TetoPassos
```

- [ ] **Passo 5: trocar os imports de quem usa as exceções**

Em `revisor_ia/verificador.py`, troque

```python
from .revisor import FalhaRevisao, TetoPassos, carregar_schema, executar_agente, executar_docker
```

por

```python
from .erros import FalhaRevisao, TetoPassos
from .revisor import carregar_schema, executar_agente, executar_docker
```

Em `revisor_ia/ciclo.py` e em `revisor_ia/calibrar.py`, troque

```python
from .revisor import ErroDocker, FalhaRevisao, LimiteUso, TetoPassos, remover_orfaos, revisar
```

por

```python
from .erros import ErroDocker, FalhaRevisao, LimiteUso, TetoPassos
from .revisor import remover_orfaos, revisar
```

Em `tests/test_revisor.py`, troque

```python
from revisor_ia.revisor import ErroDocker, FalhaRevisao, LimiteUso, TetoPassos
```

por

```python
from revisor_ia.erros import ErroDocker, FalhaRevisao, LimiteUso, TetoPassos
```

Em `tests/test_verificador.py`, troque

```python
from revisor_ia.revisor import ErroDocker, LimiteUso
```

por

```python
from revisor_ia.erros import ErroDocker, LimiteUso
```

Em `tests/test_calibrar.py`, troque

```python
from revisor_ia.revisor import ErroDocker, LimiteUso, ResultadoRevisao
```

por

```python
from revisor_ia.erros import ErroDocker, LimiteUso
from revisor_ia.revisor import ResultadoRevisao
```

Em `tests/test_ciclo.py`, troque

```python
from revisor_ia.revisor import LimiteUso, ResultadoRevisao, TetoPassos
```

por

```python
from revisor_ia.erros import LimiteUso, TetoPassos
from revisor_ia.revisor import ResultadoRevisao
```

e, dentro do teste perto da linha 264, troque

```python
    from revisor_ia.revisor import ErroDocker
```

por

```python
    from revisor_ia.erros import ErroDocker
```

- [ ] **Passo 6: pôr `erros.py` na régua**

Em `tests/test_calistenia.py`, troque

```python
    "revisor_ia/util.py",
)
```

por

```python
    "revisor_ia/util.py",
    "revisor_ia/erros.py",
)
```

- [ ] **Passo 7: conferir que nada mais importa as exceções de `revisor`**

Rode `grep -rn "revisor import.*\(LimiteUso\|ErroDocker\|TetoPassos\|FalhaRevisao\)" revisor_ia tests`.
Esperado: nenhuma linha.

- [ ] **Passo 8: rodar as checagens**

Rode os três comandos de checagem.
Esperado: `ruff` limpo, `mypy` com `Found 11 errors in 2 files`, `pytest` com `399 passed`.

- [ ] **Passo 9: commit**

```bash
git add revisor_ia/erros.py tests/test_erros.py revisor_ia/revisor.py revisor_ia/verificador.py revisor_ia/ciclo.py \
  revisor_ia/calibrar.py tests/test_revisor.py tests/test_verificador.py tests/test_ciclo.py tests/test_calibrar.py \
  tests/test_calistenia.py
git commit -m "refatoração: as exceções do agente passam a morar em erros, agrupadas pelo alcance" \
  -m "LimiteUso e ErroDocker entram em InterrompeCiclo; TetoPassos e FalhaRevisao em DesfechoSemRevisao, que leva as métricas. O resultado e a mensagem de cada desfecho ficam para a fatia 6, quando o Ciclo passa a usá-los." \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 3: `RespostaClaude` e `SchemaDaResposta`

Cerca de 20 minutos. O módulo novo nasce ao lado do código antigo. `revisor.py` passa a usá-lo na Tarefa 7.

**Arquivos:**
- Criar: `revisor_ia/resposta.py`, `tests/test_resposta.py`
- Modificar: `tests/test_calistenia.py`

- [ ] **Passo 1: escrever os testes**

Crie `tests/test_resposta.py`:

```python
import json

import pytest

from conftest import resultado_cli, saida
from revisor_ia.erros import ErroDocker, FalhaRevisao, LimiteUso, TetoPassos
from revisor_ia.resposta import RespostaClaude, SchemaDaResposta

SCHEMA = SchemaDaResposta("schema_saida.json")


def interpretar(texto):
    return RespostaClaude.de_texto(texto).interpretada(SCHEMA)


def test_resposta_valida_devolve_a_saida_e_as_metricas():
    estruturada, metricas = interpretar(resultado_cli())
    assert estruturada == saida()
    assert (metricas.custo_usd, metricas.passos, metricas.cache_gravacao, metricas.duracao_ms) == (0.5, 8, 200, 1000)


def test_resposta_em_lista_usa_a_ultima_mensagem_result():
    mensagens = [json.loads(resultado_cli(total_cost_usd=9.0)), {"type": "assistant"}, json.loads(resultado_cli())]
    _, metricas = interpretar(json.dumps(mensagens))
    assert metricas.custo_usd == 0.5


def test_texto_que_nao_e_json_falha_sem_metricas():
    with pytest.raises(FalhaRevisao, match="não é JSON") as erro:
        RespostaClaude.de_texto("lixo")
    assert erro.value.metricas.custo_usd == 0


def test_json_que_nao_e_objeto_falha():
    with pytest.raises(FalhaRevisao, match="não é um objeto"):
        RespostaClaude.de_texto("42")


def test_teto_leva_as_metricas_da_resposta():
    with pytest.raises(TetoPassos) as erro:
        interpretar(resultado_cli(subtype="error_max_turns", is_error=True, structured_output=None, num_turns=40))
    assert erro.value.metricas.passos == 40


def test_limite_de_uso_vem_antes_da_falha():
    with pytest.raises(LimiteUso):
        interpretar(resultado_cli(is_error=True, structured_output=None, api_error_status=429))


def test_autenticacao_recusada_vira_erro_docker():
    with pytest.raises(ErroDocker, match="autenticação do Claude recusada"):
        interpretar(resultado_cli(is_error=True, structured_output=None, api_error_status=401, result=""))


def test_schema_recusa_saida_fora_dele_com_as_metricas():
    with pytest.raises(FalhaRevisao, match="^JSON fora do schema: ") as erro:
        interpretar(resultado_cli(structured_output={"resumo": 1}))
    assert erro.value.metricas.custo_usd == 0.5


def test_schema_vai_compacto_nas_opcoes_do_claude():
    opcao, texto = SCHEMA.opcoes_do_claude()
    assert opcao == "--json-schema" and "achados" in json.loads(texto)["properties"]
    assert texto == json.dumps(json.loads(texto), separators=(",", ":"))
```

- [ ] **Passo 2: rodar e ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_resposta.py`.
Esperado: erro de coleta com `ModuleNotFoundError: No module named 'revisor_ia.resposta'`.

- [ ] **Passo 3: criar `revisor_ia/resposta.py`**

```python
"""A resposta do `claude -p --output-format json` e o schema que a saída estruturada precisa seguir."""
import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator

from .constantes import STATUS_HTTP_AUTENTICACAO, STATUS_HTTP_LIMITE
from .erros import ErroDocker, FalhaRevisao, LimiteUso, TetoPassos
from .modelos import Metricas
from .util import truncar

PADRAO_LIMITE = re.compile(r"usage limit|limit reached|rate limit|limite de uso|hit your .*limit|· resets",
                           re.IGNORECASE)
PADRAO_AUTENTICACAO = re.compile(r"invalid api key|oauth token|please run /login|authentication", re.IGNORECASE)
MOTIVO_AUTENTICACAO = "autenticação do Claude recusada"


class SchemaDaResposta:
    """Um schema de `revisor_ia/`: vai compacto no comando do agente e confere a saída estruturada."""

    def __init__(self, nome_do_arquivo: str):
        schema = json.loads(Path(__file__).with_name(nome_do_arquivo).read_text(encoding="utf-8"))
        self._compacto = json.dumps(schema, separators=(",", ":"))
        self._validador = Draft202012Validator(schema)

    def opcoes_do_claude(self) -> list[str]:
        return ["--json-schema", self._compacto]

    def validada(self, estruturada: dict, metricas: Metricas) -> dict:
        erros = [erro.message for erro in self._validador.iter_errors(estruturada)]
        if erros:
            raise FalhaRevisao(truncar("JSON fora do schema: " + "; ".join(erros)), metricas)
        return estruturada


class RespostaClaude:
    """O resultado final de uma execução do agente."""

    def __init__(self, resultado: dict):
        self._resultado = resultado

    @classmethod
    def de_texto(cls, saida_padrao: str) -> "RespostaClaude":
        try:
            resultado = json.loads(saida_padrao)
        except json.JSONDecodeError:
            raise FalhaRevisao("a saída do claude -p não é JSON", Metricas()) from None
        if isinstance(resultado, list):
            resultado = next((mensagem for mensagem in reversed(resultado) if _e_resultado(mensagem)), {})
        if not isinstance(resultado, dict):
            raise FalhaRevisao("a saída do claude -p não é um objeto", Metricas())
        return cls(resultado)

    def interpretada(self, schema: SchemaDaResposta) -> tuple[dict, Metricas]:
        metricas = _metricas_de(self._resultado)
        if self._resultado.get("subtype") == "error_max_turns":
            raise TetoPassos(metricas)
        self._recusar_erro_da_conta()
        estruturada = self._resultado.get("structured_output")
        if self._resultado.get("subtype") != "success" or self._resultado.get("is_error") or estruturada is None:
            raise FalhaRevisao(truncar(self._texto()) or truncar(str(self._resultado.get("subtype"))), metricas)
        return schema.validada(estruturada, metricas), metricas

    def _recusar_erro_da_conta(self) -> None:
        if not self._resultado.get("is_error"):
            return
        status = self._resultado.get("api_error_status")
        texto = self._texto()
        if status == STATUS_HTTP_LIMITE or PADRAO_LIMITE.search(texto):
            raise LimiteUso(truncar(texto))
        if status in STATUS_HTTP_AUTENTICACAO or PADRAO_AUTENTICACAO.search(texto):
            raise ErroDocker(MOTIVO_AUTENTICACAO)

    def _texto(self) -> str:
        erros = (str(erro) for erro in self._resultado.get("errors") or [])
        return " ".join([str(self._resultado.get("result") or ""), *erros])


def _e_resultado(mensagem: object) -> bool:
    return isinstance(mensagem, dict) and mensagem.get("type") == "result"


def _metricas_de(resultado: dict) -> Metricas:
    uso = resultado.get("usage") or {}
    return Metricas(
        custo_usd=float(resultado.get("total_cost_usd") or 0),
        tokens_entrada=int(uso.get("input_tokens") or 0),
        tokens_saida=int(uso.get("output_tokens") or 0),
        cache_leitura=int(uso.get("cache_read_input_tokens") or 0),
        cache_gravacao=int(uso.get("cache_creation_input_tokens") or 0),
        passos=int(resultado.get("num_turns") or 0),
        duracao_ms=int(resultado.get("duration_ms") or 0),
    )
```

A ordem das checagens em `interpretada` é a mesma de `revisor.interpretar`: teto, depois erro da conta (limite e
autenticação), depois falha genérica, depois schema.

- [ ] **Passo 4: pôr `resposta.py` na régua**

Em `tests/test_calistenia.py`, troque

```python
    "revisor_ia/erros.py",
)
```

por

```python
    "revisor_ia/erros.py",
    "revisor_ia/resposta.py",
)
```

- [ ] **Passo 5: rodar as checagens**

Rode os três comandos de checagem.
Esperado: `ruff` limpo, `mypy` com `Found 11 errors in 2 files`, `pytest` com `409 passed`.

- [ ] **Passo 6: commit**

```bash
git add revisor_ia/resposta.py tests/test_resposta.py tests/test_calistenia.py
git commit -m "refatoração: RespostaClaude lê a saída do claude -p e SchemaDaResposta confere o JSON estruturado" \
  -m "Mesma ordem de checagens de revisor.interpretar, que só sai na tarefa em que o revisor passa a usar os objetos novos." \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 4: `ContainerDocker`

Cerca de 20 minutos. Os testes de prazo e de órfãos nascem aqui com o mesmo nome dos atuais. As cópias antigas saem de
`test_revisor.py` na Tarefa 7.

**Arquivos:**
- Criar: `revisor_ia/agente.py`, `tests/test_agente.py`
- Modificar: `tests/test_calistenia.py`

- [ ] **Passo 1: escrever os testes**

Crie `tests/test_agente.py`:

```python
import subprocess

from revisor_ia.agente import ContainerDocker


def test_timeout_remove_o_container_com_rm_f_e_conta_como_falha():
    chamadas = []

    def run_falso(comando, **opcoes):
        chamadas.append((comando, opcoes))
        if len(chamadas) == 1:
            raise subprocess.TimeoutExpired(comando, 1)
        raise subprocess.TimeoutExpired(comando, 60)

    codigo, saida_padrao, saida_erro = ContainerDocker(run_falso).executar(
        ["docker", "run", "--name", "n-t1"], "p", {})
    assert chamadas[1][0] == ["docker", "rm", "-f", "n-t1"]
    assert chamadas[1][1]["timeout"] == 60
    assert codigo is None and "1800" in saida_erro


def test_timeout_com_docker_ausente_nao_propaga():
    chamadas = []

    def run_falso(comando, **opcoes):
        chamadas.append(comando)
        if len(chamadas) == 1:
            raise subprocess.TimeoutExpired(comando, 1)
        raise OSError("docker sumiu")

    assert ContainerDocker(run_falso).executar(["docker", "run", "--name", "n-t1"], "p", {})[0] is None


def test_container_devolve_codigo_e_saidas_do_docker():
    def run_falso(comando, **opcoes):
        assert opcoes["input"] == "p" and opcoes["timeout"] == 1800 and opcoes["errors"] == "replace"
        return subprocess.CompletedProcess(comando, 3, "saída", "erro")

    assert ContainerDocker(run_falso).executar(["docker", "run", "--name", "n"], "p", {}) == (3, "saída", "erro")


class ComandoFalso:
    def __init__(self, ids="abc\ndef\n", erro=None):
        self.ids = ids
        self.erro = erro
        self.chamadas = []

    def __call__(self, comando, **opcoes):
        self.chamadas.append((comando, opcoes))
        if self.erro:
            raise self.erro
        return subprocess.CompletedProcess(comando, 0, self.ids if comando[1] == "ps" else "", "")


def test_remover_orfaos_lista_e_remove_cada_container(monkeypatch):
    monkeypatch.setenv("SEGREDO_QUALQUER", "x")
    executar = ComandoFalso()
    ContainerDocker(executar).remover_orfaos()
    assert executar.chamadas[0][0] == ["docker", "ps", "-aq", "--filter", "name=revisor-agente-"]
    assert [c[0] for c in executar.chamadas[1:]] == [["docker", "rm", "-f", "abc"], ["docker", "rm", "-f", "def"]]
    assert all(c[1]["timeout"] == 60 and "SEGREDO_QUALQUER" not in c[1]["env"] for c in executar.chamadas)


def test_remover_orfaos_engole_erro_e_timeout():
    ContainerDocker(ComandoFalso(erro=subprocess.TimeoutExpired("docker", 60))).remover_orfaos()
    ContainerDocker(ComandoFalso(erro=FileNotFoundError("docker"))).remover_orfaos()
```

- [ ] **Passo 2: rodar e ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_agente.py`.
Esperado: erro de coleta com `ModuleNotFoundError: No module named 'revisor_ia.agente'`.

- [ ] **Passo 3: criar `revisor_ia/agente.py` só com o container**

```python
"""O agente em container: o `docker` do serviço e as tentativas do `claude -p`."""
import os
import subprocess
from collections.abc import Callable
from typing import Any

from .config import PREFIXO_AGENTE, TIMEOUT_AGENTE_S

TIMEOUT_REMOCAO_S = 60
VARIAVEIS_DO_DOCKER = ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONFIG")


class ContainerDocker:
    """Roda o `docker` do serviço: o container do agente, com prazo, e a limpeza dos que sobraram."""

    def __init__(self, executar_comando: Callable[..., Any] = subprocess.run):
        self._executar_comando = executar_comando

    def executar(self, comando: list[str], prompt: str, ambiente: dict[str, str]) -> tuple[int | None, str, str]:
        try:
            resultado = self._executar_comando(comando, input=prompt, capture_output=True, encoding="utf-8",
                                               errors="replace", env=ambiente, timeout=TIMEOUT_AGENTE_S)
        except subprocess.TimeoutExpired:
            self._remover_apos_o_prazo(comando[comando.index("--name") + 1], ambiente)
            return None, "", f"agente passou de {TIMEOUT_AGENTE_S} s"
        return resultado.returncode, resultado.stdout, resultado.stderr

    def remover_orfaos(self) -> None:
        opcoes = _opcoes_de_remocao(_ambiente_minimo())
        try:
            listagem = self._executar_comando(["docker", "ps", "-aq", "--filter", f"name={PREFIXO_AGENTE}"], **opcoes)
            self._remover_todos((listagem.stdout or "").split(), opcoes)
        except (subprocess.SubprocessError, OSError):
            pass

    def _remover_todos(self, identificadores: list[str], opcoes: dict[str, Any]) -> None:
        for identificador in identificadores:
            self._executar_comando(["docker", "rm", "-f", identificador], **opcoes)

    def _remover_apos_o_prazo(self, nome: str, ambiente: dict[str, str]) -> None:
        try:
            self._executar_comando(["docker", "rm", "-f", nome], **_opcoes_de_remocao(ambiente))
        except (subprocess.TimeoutExpired, OSError):
            pass


remover_orfaos = ContainerDocker().remover_orfaos


def _ambiente_minimo() -> dict[str, str]:
    return {nome: valor for nome, valor in os.environ.items() if nome in VARIAVEIS_DO_DOCKER}


def _opcoes_de_remocao(ambiente: dict[str, str]) -> dict[str, Any]:
    return {"capture_output": True, "encoding": "utf-8", "env": ambiente, "timeout": TIMEOUT_REMOCAO_S}
```

Equivalência com `revisor.py`: as opções da remoção depois do prazo e as da limpeza de órfãos já eram as mesmas
(`capture_output`, `encoding`, `env`, `timeout=60`). Um erro no `rm` de um órfão continua interrompendo o laço e
sendo engolido, porque `_remover_todos` roda dentro do `try` de `remover_orfaos`.

- [ ] **Passo 4: pôr `agente.py` na régua**

Em `tests/test_calistenia.py`, troque

```python
    "revisor_ia/resposta.py",
)
```

por

```python
    "revisor_ia/resposta.py",
    "revisor_ia/agente.py",
)
```

- [ ] **Passo 5: rodar as checagens**

Rode os três comandos de checagem.
Esperado: `ruff` limpo, `mypy` com `Found 11 errors in 2 files`, `pytest` com `415 passed`.

- [ ] **Passo 6: commit**

```bash
git add revisor_ia/agente.py tests/test_agente.py tests/test_calistenia.py
git commit -m "refatoração: ContainerDocker roda o container do agente com prazo e remove os órfãos" \
  -m "remover_orfaos vira método; agente publica o método ligado com o mesmo nome para o Ciclo e a calibragem." \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 5: `AgenteDocker` e `Tentativas`

Cerca de 30 minutos. Os testes do comando e do ambiente nascem aqui com o mesmo nome dos atuais, agora pelo
`AgenteDocker`. As cópias antigas saem de `test_revisor.py` na Tarefa 7.

**Arquivos:**
- Modificar: `revisor_ia/agente.py`, `tests/test_agente.py`

- [ ] **Passo 1: escrever os testes**

Em `tests/test_agente.py`, troque o cabeçalho

```python
import subprocess

from revisor_ia.agente import ContainerDocker
```

por

```python
import subprocess

import pytest

from conftest import ExecutarFalso, config_teste, resultado_cli, saida
from revisor_ia.agente import AgenteDocker, ContainerDocker
from revisor_ia.erros import FalhaRevisao, TetoPassos
from revisor_ia.resposta import SchemaDaResposta

SCHEMA = SchemaDaResposta("schema_saida.json")
FORA_DO_SCHEMA = {"resumo": 1}


def rodar(*respostas, nome="n"):
    executar = ExecutarFalso(*respostas)
    return AgenteDocker(config_teste(), executar).rodar("p", nome, SCHEMA), executar


def test_rodar_devolve_a_saida_estruturada_e_as_metricas():
    (estruturada, metricas), executar = rodar(resultado_cli())
    assert estruturada == saida() and metricas.custo_usd == 0.5 and len(executar.chamadas) == 1


def test_falhas_antes_do_sucesso_entram_na_soma():
    (_, metricas), _ = rodar(resultado_cli(structured_output=FORA_DO_SCHEMA), resultado_cli())
    assert (metricas.custo_usd, metricas.passos) == (pytest.approx(1.0), 16)


def test_tres_falhas_desistem_com_o_motivo_da_ultima():
    with pytest.raises(FalhaRevisao, match="^código 5: a saída do claude -p não é JSON$") as erro:
        rodar((3, "", "primeira"), resultado_cli(structured_output=FORA_DO_SCHEMA), (5, "lixo", "ignorado"))
    assert erro.value.metricas.custo_usd == 0.5


def test_teto_soma_as_tentativas_anteriores():
    teto = resultado_cli(subtype="error_max_turns", is_error=True, structured_output=None, num_turns=40)
    with pytest.raises(TetoPassos) as erro:
        rodar(resultado_cli(structured_output=FORA_DO_SCHEMA), teto)
    assert (erro.value.metricas.custo_usd, erro.value.metricas.passos) == (pytest.approx(1.0), 48)


def test_comando_docker_isola_o_agente():
    _, executar = rodar(resultado_cli(), nome="revisor-agente-x")
    comando = executar.chamadas[0][0]
    texto = " ".join(comando)
    assert {"--rm", "-i", "--strict-mcp-config"} <= set(comando)
    for trecho in ("--memory 2g", "--memory-swap 2g", "--pids-limit 256", "--user 10001:10001",
                   "--permission-mode dontAsk", "--cap-drop ALL", "--security-opt no-new-privileges",
                   "-v revisor-trabalho:/trabalho:ro", "-w /trabalho/wt", "--tools Read,Grep,Glob",
                   "--disallowedTools mcp__*", "--setting-sources project",
                   "--settings /opt/revisor/settings-agente.json", "--max-turns 40", "--effort high",
                   "--model claude-opus-5-5", "--output-format json", "-e LANG=C.UTF-8"):
        assert trecho in texto, trecho
    assert comando[comando.index("-e") + 1] == "CLAUDE_CODE_OAUTH_TOKEN"
    assert "ANTHROPIC_API_KEY" not in texto
    assert "oauth-segredo-123" not in texto
    assert "docker.sock" not in texto and "revisor-repo" not in texto and "revisor-dados" not in texto


def test_ambiente_do_docker_leva_so_o_token_oauth(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-api")
    monkeypatch.setenv("REVISOR_JIRA_TOKEN", "jira-segredo-456")
    _, executar = rodar(resultado_cli())
    ambiente = executar.chamadas[0][2]
    assert ambiente["CLAUDE_CODE_OAUTH_TOKEN"] == "oauth-segredo-123"
    assert "ANTHROPIC_API_KEY" not in ambiente and "REVISOR_JIRA_TOKEN" not in ambiente
```

Os testes do `ContainerDocker` da Tarefa 4 continuam abaixo, sem mudança.

- [ ] **Passo 2: rodar e ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_agente.py`.
Esperado: erro de coleta com `ImportError: cannot import name 'AgenteDocker' from 'revisor_ia.agente'`.

- [ ] **Passo 3: completar `revisor_ia/agente.py`**

Troque o cabeçalho de `revisor_ia/agente.py`, do `import os` até a linha `VARIAVEIS_DO_DOCKER = ...`, por:

```python
import os
import subprocess
from collections.abc import Callable
from typing import Any

from .config import (DIR_WORKTREE, IMAGEM_AGENTE, PREFIXO_AGENTE, SETTINGS_AGENTE, TENTATIVAS_AGENTE, TIMEOUT_AGENTE_S,
                     VOLUME_TRABALHO, Configuracao)
from .erros import ErroDocker, FalhaRevisao, TetoPassos
from .modelos import Metricas
from .resposta import RespostaClaude, SchemaDaResposta
from .util import truncar

Executar = Callable[[list[str], str, dict[str, str]], tuple[int | None, str, str]]

TIMEOUT_REMOCAO_S = 60
FERRAMENTAS = "Read,Grep,Glob"
CODIGOS_ERRO_DOCKER = (125, 126, 127)
VARIAVEIS_DO_DOCKER = ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONFIG")
ISOLAMENTO_DO_CONTAINER = (
    "--memory", "2g", "--memory-swap", "2g", "--pids-limit", "256", "--user", "10001:10001",
    "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
    "--tmpfs", "/home/agente:rw,uid=10001,gid=10001,size=256m",
    "-v", f"{VOLUME_TRABALHO}:/trabalho:ro", "-w", DIR_WORKTREE,
    "-e", "CLAUDE_CODE_OAUTH_TOKEN", "-e", "LANG=C.UTF-8",
)
RESTRICOES_DO_CLAUDE = (
    "--tools", FERRAMENTAS, "--disallowedTools", "mcp__*",
    "--setting-sources", "project", "--strict-mcp-config", "--settings", SETTINGS_AGENTE,
    "--permission-mode", "dontAsk",
)
```

Depois troque

```python
remover_orfaos = ContainerDocker().remover_orfaos


def _ambiente_minimo() -> dict[str, str]:
```

por

```python
remover_orfaos = ContainerDocker().remover_orfaos


class Tentativas:
    """As tentativas que falharam numa execução do agente: a soma das métricas e o motivo da última."""

    def __init__(self) -> None:
        self._metricas = Metricas()
        self._motivo = ""

    def falhou(self, erro: FalhaRevisao, codigo: int | None, saida_padrao: str, saida_erro: str) -> None:
        motivo = str(erro) if saida_padrao.strip() else truncar(saida_erro) or str(erro)
        self._metricas = self._metricas + erro.metricas
        self._motivo = f"código {codigo}: {motivo}"

    def estourou(self, erro: TetoPassos) -> TetoPassos:
        return TetoPassos(self._metricas + erro.metricas)

    def concluiu(self, metricas: Metricas) -> Metricas:
        return self._metricas + metricas

    def desistir(self) -> FalhaRevisao:
        return FalhaRevisao(self._motivo, self._metricas)


class AgenteDocker:
    """Roda o `claude -p` num container isolado, com até `TENTATIVAS_AGENTE` tentativas."""

    def __init__(self, config: Configuracao, executar: Executar | None = None):
        self._config = config
        self._executar = executar or ContainerDocker().executar

    def rodar(self, prompt: str, nome: str, schema: SchemaDaResposta) -> tuple[dict, Metricas]:
        tentativas = Tentativas()
        numeros = range(1, TENTATIVAS_AGENTE + 1)
        respostas = (self._tentar(f"{nome}-t{numero}", prompt, schema, tentativas) for numero in numeros)
        resposta = next((resposta for resposta in respostas if resposta is not None), None)
        if resposta is None:
            raise tentativas.desistir()
        return resposta

    def _tentar(self, nome: str, prompt: str, schema: SchemaDaResposta,
                tentativas: Tentativas) -> tuple[dict, Metricas] | None:
        ambiente = {**_ambiente_minimo(), "CLAUDE_CODE_OAUTH_TOKEN": self._config.oauth_claude}
        codigo, saida_padrao, saida_erro = self._executar(_comando(self._config, nome, schema), prompt, ambiente)
        if codigo in CODIGOS_ERRO_DOCKER:
            raise ErroDocker(truncar(saida_erro))
        try:
            estruturada, metricas = _interpretada(saida_padrao, schema)
        except TetoPassos as erro:
            raise tentativas.estourou(erro) from None
        except FalhaRevisao as erro:
            tentativas.falhou(erro, codigo, saida_padrao, saida_erro)
            return None
        return estruturada, tentativas.concluiu(metricas)


def _interpretada(saida_padrao: str, schema: SchemaDaResposta) -> tuple[dict, Metricas]:
    resposta = RespostaClaude.de_texto(saida_padrao)
    return resposta.interpretada(schema)


def _comando(config: Configuracao, nome: str, schema: SchemaDaResposta) -> list[str]:
    return [
        "docker", "run", "--rm", "-i", "--name", nome, *ISOLAMENTO_DO_CONTAINER, IMAGEM_AGENTE,
        "claude", "-p", "--model", config.modelo, "--effort", config.effort,
        "--max-turns", str(config.max_turns), "--output-format", "json", *schema.opcoes_do_claude(),
        *RESTRICOES_DO_CLAUDE,
    ]


def _ambiente_minimo() -> dict[str, str]:
```

Como o laço fica sem aninhar: o gerador `respostas` é preguiçoso. O `next` para na primeira tentativa que devolve
resposta, então não roda uma tentativa a mais depois do sucesso, como no `for` com `return` de hoje.

Equivalência do motivo: `str(erro) if saida_padrao.strip() else truncar(saida_erro) or str(erro)` é o mesmo que
`motivo = str(erro); if not saida_padrao.strip(): motivo = truncar(saida_erro) or motivo`, porque o `or` liga mais
forte que o ternário.

- [ ] **Passo 4: rodar as checagens**

Rode os três comandos de checagem.
Esperado: `ruff` limpo, `mypy` com `Found 11 errors in 2 files`, `pytest` com `421 passed`.

- [ ] **Passo 5: commit**

```bash
git add revisor_ia/agente.py tests/test_agente.py
git commit -m "refatoração: AgenteDocker roda o claude -p em até três tentativas e Tentativas soma as que falharam" \
  -m "ContainerDocker, Tentativas e SchemaDaResposta não estão na spec: num AgenteDocker só, o subprocess, a soma e o schema passariam de 50 linhas e de 2 atributos. O ambiente do container passa a ser montado a cada tentativa; ele vem de os.environ e não muda entre elas." \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 6: `Verificador`

Cerca de 20 minutos. Vem antes do `Revisor` porque `verificador.py` importa `carregar_schema`, `executar_agente` e
`executar_docker` de `revisor.py`, que somem na Tarefa 7.

**Arquivos:**
- Modificar: `revisor_ia/verificador.py`, `tests/test_verificador.py`, `tests/test_calistenia.py`

- [ ] **Passo 1: escrever o teste**

Em `tests/test_verificador.py`, troque

```python
import copy
```

por

```python
import copy
import dataclasses
```

e troque

```python
from revisor_ia.verificador import verificar
```

por

```python
from revisor_ia.agente import AgenteDocker
from revisor_ia.verificador import Verificador, verificar
```

Acrescente no fim do arquivo:

```python


def test_verificador_confirma_o_grave_e_devolve_resultado_imutavel():
    executar = ExecutarFalso(resultado_cli(structured_output=vereditos((0, "confirmado"))))
    verificador = Verificador(AgenteDocker(config_teste(), executar))
    resultado = verificador.verificar(CHAMADO, PREPARO, SaidaRevisao.de_dict(saida([achado("grave")])), "n")
    assert (resultado.situacao, achados_do(resultado)[0]["gravidade"]) == ("ok", "grave")
    with pytest.raises(dataclasses.FrozenInstanceError):
        resultado.situacao = "falhou"
```

- [ ] **Passo 2: rodar e ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_verificador.py`.
Esperado: erro de coleta com `ImportError: cannot import name 'Verificador' from 'revisor_ia.verificador'`.

- [ ] **Passo 3: reescrever `revisor_ia/verificador.py`**

Substitua o arquivo inteiro por:

```python
"""A verificação: outro agente tenta refutar os achados graves e médios da revisão."""
from dataclasses import dataclass

from .agente import AgenteDocker, Executar
from .config import Configuracao
from .constantes import SituacaoVerificacao
from .dominio import SaidaRevisao, Vereditos
from .erros import FalhaRevisao, TetoPassos
from .modelos import Chamado, Metricas
from .preparador import Preparo
from .prompt import montar_prompt_verificacao
from .resposta import SchemaDaResposta

SCHEMA_VERIFICACAO = SchemaDaResposta("schema_verificacao.json")


@dataclass(frozen=True)
class ResultadoVerificacao:
    saida: SaidaRevisao
    metricas: Metricas
    situacao: str
    descartados: int = 0
    rebaixados: int = 0


class Verificador:
    def __init__(self, agente: AgenteDocker):
        self._agente = agente

    def verificar(self, chamado: Chamado, preparo: Preparo, saida: SaidaRevisao, nome: str) -> ResultadoVerificacao:
        achados = saida.achados
        quantidade = len(achados.verificaveis())
        if not quantidade:
            return ResultadoVerificacao(saida, Metricas(), SituacaoVerificacao.NAO_RODOU)
        prompt = montar_prompt_verificacao(chamado, preparo, achados.para_verificacao())
        try:
            estruturada, metricas = self._agente.rodar(prompt, nome, SCHEMA_VERIFICACAO)
        except (FalhaRevisao, TetoPassos) as erro:
            return _falhou(saida, erro.metricas)
        return _julgada(saida, Vereditos.de_verificacoes(estruturada["verificacoes"]), metricas, quantidade)


def _julgada(saida: SaidaRevisao, vereditos: Vereditos, metricas: Metricas, quantidade: int) -> ResultadoVerificacao:
    if not vereditos.todos_no_intervalo(quantidade):
        return _falhou(saida, metricas)
    desfecho = saida.achados.aplicar(vereditos)
    return ResultadoVerificacao(saida.com_achados(desfecho.achados), metricas, SituacaoVerificacao.OK,
                                desfecho.descartados, desfecho.rebaixados)


def _falhou(saida: SaidaRevisao, metricas: Metricas) -> ResultadoVerificacao:
    return ResultadoVerificacao(saida.com_graves_rebaixados(), metricas, SituacaoVerificacao.FALHOU,
                                rebaixados=saida.quantidade_de_graves())


def verificar(config: Configuracao, chamado: Chamado, preparo: Preparo, saida: SaidaRevisao, nome: str,
              executar: Executar | None = None) -> ResultadoVerificacao:
    """Ponte para o `Ciclo` e a calibragem, que recebem uma função até a fatia 6."""
    verificador = Verificador(AgenteDocker(config, executar))
    return verificador.verificar(chamado, preparo, saida, nome)
```

- [ ] **Passo 4: pôr `verificador.py` na régua**

Em `tests/test_calistenia.py`, troque

```python
    "revisor_ia/agente.py",
)
```

por

```python
    "revisor_ia/agente.py",
    "revisor_ia/verificador.py",
)
```

- [ ] **Passo 5: rodar as checagens**

Rode os três comandos de checagem.
Esperado: `ruff` limpo, `mypy` com `Found 11 errors in 2 files`, `pytest` com `423 passed`.

- [ ] **Passo 6: commit**

```bash
git add revisor_ia/verificador.py tests/test_verificador.py tests/test_calistenia.py
git commit -m "refatoração: Verificador roda a verificação pelo AgenteDocker e devolve um resultado imutável" \
  -m "verificar continua como ponte de duas linhas até a fatia 6, porque o Ciclo e a calibragem recebem uma função e os dublês seguem essa assinatura. ResultadoVerificacao frozen vira registro isento da regra 8." \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 7: `Revisor`

Cerca de 25 minutos.

**Arquivos:**
- Modificar: `revisor_ia/revisor.py`, `revisor_ia/ciclo.py`, `revisor_ia/calibrar.py`, `tests/test_revisor.py`,
  `tests/test_calistenia.py`

- [ ] **Passo 1: escrever o teste**

Em `tests/test_revisor.py`, troque o cabeçalho

```python
import json
import subprocess
from pathlib import Path
```

por

```python
import dataclasses
import json
import subprocess
from pathlib import Path
```

e troque

```python
from revisor_ia.erros import ErroDocker, FalhaRevisao, LimiteUso, TetoPassos
```

por

```python
from revisor_ia.agente import AgenteDocker
from revisor_ia.erros import ErroDocker, FalhaRevisao, LimiteUso, TetoPassos
from revisor_ia.revisor import Revisor
```

Acrescente no fim do arquivo:

```python


def test_revisor_rebaixa_o_grave_sem_prova():
    resposta = saida([achado("grave", linha=0), achado("grave")])
    agente = AgenteDocker(config_teste(), ExecutarFalso(resultado_cli(structured_output=resposta)))
    resultado = Revisor(agente).revisar("p", "n")
    assert [a["gravidade"] for a in resultado.saida.para_dict()["achados"]] == ["medio", "grave"]
    with pytest.raises(dataclasses.FrozenInstanceError):
        resultado.metricas = None
```

- [ ] **Passo 2: rodar e ver falhar**

Rode `.venv/bin/python -m pytest -q tests/test_revisor.py`.
Esperado: erro de coleta com `ImportError: cannot import name 'Revisor' from 'revisor_ia.revisor'`.

- [ ] **Passo 3: reescrever `revisor_ia/revisor.py`**

Substitua o arquivo inteiro por:

```python
"""A revisão do chamado: roda o agente com o schema da saída e rebaixa o grave sem prova."""
from dataclasses import dataclass

from .agente import AgenteDocker, Executar
from .config import Configuracao
from .dominio import SaidaRevisao
from .modelos import Metricas
from .resposta import SchemaDaResposta

SCHEMA_REVISAO = SchemaDaResposta("schema_saida.json")


@dataclass(frozen=True)
class ResultadoRevisao:
    saida: SaidaRevisao
    metricas: Metricas


class Revisor:
    def __init__(self, agente: AgenteDocker):
        self._agente = agente

    def revisar(self, prompt: str, nome: str) -> ResultadoRevisao:
        estruturada, metricas = self._agente.rodar(prompt, nome, SCHEMA_REVISAO)
        saida = SaidaRevisao.de_dict(estruturada)
        return ResultadoRevisao(saida.com_graves_sem_prova_rebaixados(), metricas)


def revisar(config: Configuracao, prompt: str, nome: str, executar: Executar | None = None) -> ResultadoRevisao:
    """Ponte para o `Ciclo` e a calibragem, que recebem uma função até a fatia 6."""
    revisor = Revisor(AgenteDocker(config, executar))
    return revisor.revisar(prompt, nome)
```

- [ ] **Passo 4: trocar a origem de `remover_orfaos`**

Em `revisor_ia/ciclo.py` e em `revisor_ia/calibrar.py`, troque

```python
from .erros import ErroDocker, FalhaRevisao, LimiteUso, TetoPassos
from .revisor import remover_orfaos, revisar
```

por

```python
from .agente import remover_orfaos
from .erros import ErroDocker, FalhaRevisao, LimiteUso, TetoPassos
from .revisor import revisar
```

- [ ] **Passo 5: tirar de `test_revisor.py` os 6 testes reescritos em `test_agente.py`**

Apague de `tests/test_revisor.py`, inteiros:

- `test_comando_docker_isola_o_agente`
- `test_ambiente_do_docker_leva_so_o_token_oauth`
- `test_timeout_remove_o_container_com_rm_f_e_conta_como_falha`
- `test_timeout_com_docker_ausente_nao_propaga`
- a classe `ComandoFalso`
- `test_remover_orfaos_lista_e_remove_cada_container`
- `test_remover_orfaos_engole_erro_e_timeout`

Depois apague a linha `import subprocess`, que fica sem uso. Os casos continuam em `tests/test_agente.py`, com o mesmo
nome.

- [ ] **Passo 6: conferir que nada usa as funções que sumiram**

Rode
`grep -rn "comando_docker\|ambiente_docker\|executar_docker\|executar_agente\|carregar_schema\|interpretar\|metricas_de\|SCHEMA_COMPACTO\|VALIDADOR" revisor_ia tests`.
Esperado: nenhuma linha.

- [ ] **Passo 7: pôr `revisor.py` na régua**

Em `tests/test_calistenia.py`, troque

```python
    "revisor_ia/agente.py",
    "revisor_ia/verificador.py",
)
```

por

```python
    "revisor_ia/agente.py",
    "revisor_ia/revisor.py",
    "revisor_ia/verificador.py",
)
```

- [ ] **Passo 8: rodar as checagens**

Rode os três comandos de checagem.
Esperado: `ruff` limpo, `mypy` com `Found 11 errors in 2 files`, `pytest` com `419 passed`.

- [ ] **Passo 9: commit**

```bash
git add revisor_ia/revisor.py revisor_ia/ciclo.py revisor_ia/calibrar.py tests/test_revisor.py tests/test_calistenia.py
git commit -m "refatoração: Revisor roda a revisão pelo AgenteDocker e as funções soltas do agente saem de revisor" \
  -m "revisar continua como ponte de duas linhas até a fatia 6. Testes movidos de tests/test_revisor.py para tests/test_agente.py, com o mesmo nome: test_comando_docker_isola_o_agente, test_ambiente_do_docker_leva_so_o_token_oauth, test_timeout_remove_o_container_com_rm_f_e_conta_como_falha, test_timeout_com_docker_ausente_nao_propaga, test_remover_orfaos_lista_e_remove_cada_container e test_remover_orfaos_engole_erro_e_timeout. Nenhum teste foi renomeado." \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Tarefa 8: fechar a fatia

Cerca de 30 minutos, mais o tempo da revisão.

**Arquivos:**
- Modificar: `docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md`

- [ ] **Passo 1: conferir a régua nos dois módulos migrados**

```bash
.venv/bin/python -c "
import sys; sys.path.insert(0, 'tests')
from pathlib import Path
from calistenia import violacoes_do_arquivo
for modulo in ('revisor_ia/revisor.py', 'revisor_ia/verificador.py', 'revisor_ia/agente.py',
               'revisor_ia/resposta.py', 'revisor_ia/erros.py'):
    print(modulo, violacoes_do_arquivo(Path(modulo)))"
```

Esperado: as 5 linhas terminam em `[]`.

- [ ] **Passo 2: conferir a contagem**

Rode `.venv/bin/python -m pytest --collect-only -q | tail -1`.
Esperado: `419 tests collected`.

- [ ] **Passo 3: revisão de conformidade e de qualidade**

Use a skill superpowers:requesting-code-review sobre `git diff 082eee8..HEAD`. A revisão confere:

- que o comportamento não mudou (os testes de caracterização da Tarefa 1 passam sem edição desde o commit deles);
- as regras 3, 5, 6 e 9, que a régua não confere;
- a fronteira de confiança: o comando do container continua com `-v revisor-trabalho:/trabalho:ro`, sem
  `docker.sock`, e o ambiente leva só `CLAUDE_CODE_OAUTH_TOKEN` e as 4 variáveis do Docker.

Corrija o que a revisão achar, cada correção no próprio commit, e rode as três checagens de novo.

- [ ] **Passo 4: atualizar a spec**

Em `docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md`:

1. Na tabela "Estado", troque a linha da fatia 2 por
   `| 2 | Agente | feita e enviada ao GitHub | <hash do último commit de código> | 419 |` e a linha seguinte por
   `| 3 | Preparo | próxima | — | — |` mais `| 4 a 6 | Publicação, Banco, Ciclo | pendentes | — | — |`.
2. Na tabela do ponto de partida, tire as linhas de `calibrar.py, revisor.py` e `config.py, verificador.py` e ponha
   `| calibrar.py | 6 | — |` e `| config.py | 2 | — |`. O total passa de 73 para 65 violações. Antes de escrever,
   confirme o número rodando o verificador nos módulos que ainda faltam.
3. Depois da seção "Fatia 1: domínio (feita)", acrescente uma seção "Fatia 2: agente (feita)" com o caminho deste
   plano, as 6 decisões de "Decisões que ajustam a spec" em uma linha cada e a lista dos 6 testes movidos de
   `tests/test_revisor.py` para `tests/test_agente.py`.

- [ ] **Passo 5: commit da spec**

```bash
git add docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md
git commit -m "docs: spec registra a fatia 2 feita, as trocas em relação ao texto e o ponto de partida da fatia 3" \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Passo 6: enviar a cópia de segurança**

Rode `git push github refatoracao/poo-solid`.
Esperado: o push aceito, sem PR. O PR único para a `main` sai só ao fim da fatia 6.
