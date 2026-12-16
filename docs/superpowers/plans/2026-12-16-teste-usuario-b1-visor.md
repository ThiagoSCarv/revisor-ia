# Teste de usuário B1 — cada sessão do Claude numa janela — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Com `REVISOR_JANELAS=true`, cada `claude -p` (revisão e verificação hoje; planejador e testers depois)
abre numa janela de console que mostra o fluxo da sessão, e o resultado volta ao orquestrador igual ao modo sem
janela.

**Architecture:** Um executor novo, `janela.ExecutarEmJanela`, cumpre o mesmo contrato de
`agente.executar_docker`: `(comando, prompt, ambiente) -> (código, stdout, stderr)`. Ele troca o comando para
`--output-format stream-json --verbose` e abre um terminal que roda `python -m revisor_ia.visor`. O visor mostra
os eventos legíveis e grava `{"codigo", "resultado", "erro"}` num arquivo. O executor devolve o evento `result`
como stdout, e `agente.interpretar` lê esse stdout sem mudança. Sem a variável, o executor é o
`executar_docker` de hoje.

**Tech Stack:** Python 3.12, só biblioteca padrão (`subprocess`, `tempfile`, `ctypes` no Windows), pytest.

**Spec:** `docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md` (B-D6, B-D7; seção 3, "Execução das
sessões").

---

## Antes de começar

- Branch: `feature/teste-usuario-b1`, a partir de `main`.
- Leia `CLAUDE.md`, `revisor_ia/CLAUDE.md` e `tests/CLAUDE.md`. Valem TDD e object calisthenics: um nível de
  indentação por função, sem `else`, função com até 15 linhas, no máximo 2 variáveis de instância por classe
  com comportamento.
- Comandos de checagem (rodar do diretório do repo):

```bash
.venv/bin/ruff check revisor_ia/agente.py revisor_ia/visor.py revisor_ia/janela.py revisor_ia/config.py revisor_ia/__main__.py tests/test_agente.py tests/test_visor.py tests/test_janela.py tests/test_config.py tests/test_main.py
.venv/bin/mypy
.venv/bin/python -m pytest -q
```

- O `mypy` acusa erros antigos em outros arquivos: os arquivos deste plano precisam ficar sem erro, e os outros
  não se corrigem aqui.

## Decisões deste plano (diferenças em relação à spec, já corrigidas nela)

1. **O formato `stream-json` fica no executor, não em `comando_docker`.** `agente.para_stream_json(comando)`
   troca `--output-format json` por `--output-format stream-json --verbose`. Assim `executar_agente`,
   `revisar`, `verificar` e `migracao` não mudam: quem roda em janela é quem pede o fluxo.
2. **O visor grava `{"codigo", "resultado", "erro"}`, não só o `result`.** No Linux, o processo acompanhado é o
   terminal, cujo código de saída não é o do `docker`. O código do `docker` (125, 126, 127 viram `ErroDocker`)
   precisa vir pelo arquivo.
3. **Linux: lista fixa de terminais que esperam a sessão acabar,** na ordem `konsole --nofork -e`, `kitty`,
   `alacritty -e`, `xterm -e`. O `x-terminal-emulator` não existe no CachyOS e, no Debian, costuma apontar para o
   `gnome-terminal`, que devolve na hora. Sem `DISPLAY`/`WAYLAND_DISPLAY` ou sem nenhum desses terminais, o
   serviço loga um aviso e roda sem janela.
4. **Janela fechada à mão:** sem arquivo de saída, o executor devolve `(None, "", "janela fechada sem
   resultado")`. `executar_agente` trata como `FalhaAgente` e tenta de novo, como faz hoje com qualquer falha do
   agente (até `TENTATIVAS_AGENTE`).

## Arquivos

| Arquivo | Muda | Responsabilidade |
|---|---|---|
| `revisor_ia/config.py` | `janelas: bool` de `REVISOR_JANELAS` | configuração |
| `revisor_ia/agente.py` | `para_stream_json`, `nome_do_container`, `mensagem_de_timeout`, `remover_container` | comando e execução do `claude -p` |
| `revisor_ia/visor.py` (novo) | ponto de entrada `python -m revisor_ia.visor` | o que roda dentro da janela |
| `revisor_ia/janela.py` (novo) | `ConsoleDoWindows`, `TerminalDoLinux`, `terminal_disponivel`, `ExecutarEmJanela`, `ler_saida`, `executor_de` | abrir a janela e devolver o resultado |
| `revisor_ia/__main__.py` | `executores(config, banco, jira, git)` | montar as etapas com o executor certo |
| `revisor.env.exemplo` | `REVISOR_JANELAS=false` | exemplo de configuração |
| `tests/test_config.py`, `tests/test_agente.py`, `tests/test_visor.py` (novo), `tests/test_janela.py` (novo), `tests/test_main.py` | testes | — |

---

### Task 1: `REVISOR_JANELAS` na configuração

**Files:**
- Modify: `revisor_ia/config.py` (dataclass `Configuracao`, depois de `max_turns_teste`; função `carregar`)
- Modify: `revisor.env.exemplo` (depois da linha `REVISOR_TESTE_USUARIO=false`)
- Test: `tests/test_config.py`

- [ ] **Step 1: Escrever o teste que falha**

Acrescentar em `tests/test_config.py`, logo depois de `test_teste_usuario_so_liga_com_true`:

```python
@pytest.mark.parametrize(("valor", "esperado"), [("true", True), ("TRUE", True), ("1", False), (None, False)])
def test_janelas_so_liga_com_true(valor, esperado):
    ambiente = {} if valor is None else {"REVISOR_JANELAS": valor}
    assert carregar(ambiente).janelas is esperado
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_config.py -q -k janelas`
Expected: FAIL com `AttributeError: 'Configuracao' object has no attribute 'janelas'`

- [ ] **Step 3: Implementar**

Em `revisor_ia/config.py`, no fim dos campos de `Configuracao` (depois de
`max_turns_teste: int = MAX_TURNS_TESTE_PADRAO`):

```python
    janelas: bool = False
```

Em `carregar`, depois da linha `max_turns_teste=...`:

```python
        janelas=_so_true_liga(amb, "REVISOR_JANELAS"),
```

Em `revisor.env.exemplo`, logo depois de `REVISOR_TESTE_USUARIO=false`:

```
# true: cada sessão do Claude abre numa janela de console (Windows; no Linux, konsole, kitty, alacritty ou xterm).
REVISOR_JANELAS=false
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_config.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/config.py revisor.env.exemplo tests/test_config.py
git commit -m "teste de usuário: REVISOR_JANELAS liga as janelas das sessões do Claude

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: comando em `stream-json` e remoção do container reaproveitável

**Files:**
- Modify: `revisor_ia/agente.py` (perto de `comando_docker` e `executar_docker`, linhas 64–100)
- Test: `tests/test_agente.py`

- [ ] **Step 1: Escrever os testes que falham**

Acrescentar em `tests/test_agente.py`, depois de `test_comando_docker_isola_o_agente`:

```python
def test_para_stream_json_troca_o_formato_e_acrescenta_verbose():
    original = comando()
    linha = agente.para_stream_json(original)
    texto = " ".join(linha)
    assert "--output-format stream-json --verbose" in texto
    assert "--output-format json" not in texto
    assert len(linha) == len(original) + 1
    assert " ".join(original).count("--output-format json") == 1


def test_nome_do_container_sai_do_comando():
    assert agente.nome_do_container(comando("revisor-agente-PROJ-1-t2")) == "revisor-agente-PROJ-1-t2"
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_agente.py -q -k "stream_json or nome_do_container"`
Expected: FAIL com `AttributeError: module 'revisor_ia.agente' has no attribute 'para_stream_json'`

- [ ] **Step 3: Implementar**

Em `revisor_ia/agente.py`, logo depois de `comando_docker`:

```python
def para_stream_json(comando: list[str]) -> list[str]:
    """O mesmo comando com o fluxo de eventos no lugar do JSON único; o CLI só aceita `stream-json` com `--verbose`."""
    posicao = comando.index("--output-format")
    return [*comando[:posicao], "--output-format", "stream-json", "--verbose", *comando[posicao + 2:]]


def nome_do_container(comando: list[str]) -> str:
    return comando[comando.index("--name") + 1]


def mensagem_de_timeout(segundos: int) -> str:
    return f"agente passou de {segundos} s"


def remover_container(nome: str, ambiente: dict[str, str]) -> None:
    with contextlib.suppress(subprocess.TimeoutExpired, OSError):
        subprocess.run(["docker", "rm", "-f", nome], capture_output=True, encoding="utf-8", env=ambiente,
                       timeout=TIMEOUT_REMOCAO_S)
```

E trocar o corpo de `executar_docker` por:

```python
def executar_docker(comando: list[str], prompt: str, ambiente: dict[str, str]):
    nome = nome_do_container(comando)
    try:
        resultado = subprocess.run(comando, input=prompt, capture_output=True, encoding="utf-8", errors="replace",
                                   env=ambiente, timeout=TIMEOUT_AGENTE_S)
    except subprocess.TimeoutExpired:
        remover_container(nome, ambiente)
        return None, "", mensagem_de_timeout(TIMEOUT_AGENTE_S)
    return resultado.returncode, resultado.stdout, resultado.stderr
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_agente.py -q`
Expected: PASS, incluindo os dois testes de timeout que já existiam (`docker rm -f` com timeout 60 e o texto com
`1800`)

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/agente.py tests/test_agente.py
git commit -m "refatoração: comando do agente passa a stream-json e a remoção do container é reaproveitável

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: visor — linhas legíveis dos eventos

**Files:**
- Create: `revisor_ia/visor.py`
- Test: `tests/test_visor.py`

Formato dos eventos do `stream-json` (um JSON por linha): `{"type": "assistant", "message": {"content": [...]}}`
com blocos `text` e `tool_use`; `{"type": "user", "message": {"content": [...]}}` com blocos `tool_result`; no fim,
`{"type": "result", ...}`, o mesmo objeto do `--output-format json` (com `structured_output`, `usage`,
`total_cost_usd`, `num_turns`, `subtype`).

- [ ] **Step 1: Escrever os testes que falham**

Criar `tests/test_visor.py`:

```python
from revisor_ia import visor


def test_texto_do_assistente_vira_a_linha():
    evento = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Lendo o diff."}]}}
    assert visor.linhas_legiveis(evento) == ["Lendo o diff."]


def test_chamada_de_ferramenta_mostra_o_nome_e_a_entrada_resumida():
    entrada = {"file_path": "x" * 300}
    evento = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read", "input": entrada}]}}
    [linha] = visor.linhas_legiveis(evento)
    assert linha.startswith('▶ Read {"file_path": "xxx')
    assert len(linha) == len("▶ Read ") + visor.TAMANHO_RESUMO


def test_so_resultado_de_ferramenta_com_erro_aparece():
    erro = {"type": "tool_result", "is_error": True, "content": "arquivo não existe"}
    certo = {"type": "tool_result", "content": "conteúdo do arquivo"}
    evento = {"type": "user", "message": {"content": [erro, certo]}}
    assert visor.linhas_legiveis(evento) == ["✖ arquivo não existe"]


def test_fim_mostra_o_subtipo_os_passos_e_o_custo():
    evento = {"type": "result", "subtype": "success", "num_turns": 7, "total_cost_usd": 0.42}
    assert visor.linhas_legiveis(evento) == ["■ fim: success, 7 passos, US$ 0.42"]


def test_evento_sem_mensagem_nao_mostra_nada():
    assert visor.linhas_legiveis({"type": "system", "subtype": "init"}) == []
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_visor.py -q`
Expected: FAIL com `ImportError: cannot import name 'visor' from 'revisor_ia'`

- [ ] **Step 3: Implementar**

Criar `revisor_ia/visor.py`:

```python
"""Janela de uma sessão do Claude: roda o comando, mostra o `stream-json` legível e grava o fim num arquivo.

Uso: python -m revisor_ia.visor <titulo> <arquivo_prompt> <arquivo_saida> -- <comando...>

O arquivo de saída recebe {"codigo", "resultado", "erro"}. "resultado" é o evento `result` do fluxo, o mesmo objeto
que o `claude -p --output-format json` imprime e que `agente.interpretar` lê.
"""

import json

TAMANHO_RESUMO = 120


def _resumo(valor) -> str:
    texto = valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False)
    return texto[:TAMANHO_RESUMO]


def _linha_do_bloco(bloco: dict) -> str | None:
    tipo = bloco.get("type")
    if tipo == "text":
        return str(bloco.get("text") or "") or None
    if tipo == "tool_use":
        return f"▶ {bloco.get('name')} {_resumo(bloco.get('input'))}"
    if tipo == "tool_result" and bloco.get("is_error"):
        return f"✖ {_resumo(bloco.get('content'))}"
    return None


def _linha_do_fim(evento: dict) -> str:
    return f"■ fim: {evento.get('subtype')}, {evento.get('num_turns')} passos, US$ {evento.get('total_cost_usd')}"


def linhas_legiveis(evento: dict) -> list[str]:
    if evento.get("type") == "result":
        return [_linha_do_fim(evento)]
    conteudo = (evento.get("message") or {}).get("content")
    if not isinstance(conteudo, list):
        return []
    linhas = (_linha_do_bloco(bloco) for bloco in conteudo if isinstance(bloco, dict))
    return [linha for linha in linhas if linha]
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_visor.py -q`
Expected: PASS (5 testes)

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/visor.py tests/test_visor.py
git commit -m "teste de usuário: visor mostra os eventos da sessão do Claude em linhas legíveis

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: visor — rodar o comando e gravar o fim

**Files:**
- Modify: `revisor_ia/visor.py`
- Test: `tests/test_visor.py`

- [ ] **Step 1: Escrever os testes que falham**

Acrescentar em `tests/test_visor.py` (e `import json`, `import sys` e `import pytest` no topo):

```python
SCRIPT = (
    "import json, sys\n"
    "prompt = sys.stdin.read()\n"
    "print(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': prompt}]}}))\n"
    "print('linha que não é JSON')\n"
    "print(json.dumps({'type': 'result', 'subtype': 'success', 'num_turns': 2, 'total_cost_usd': 0.1,"
    " 'structured_output': {'ok': True}}))\n"
    "print('aviso no stderr', file=sys.stderr)\n"
    "sys.exit(3)\n"
)


def rodar_visor(tmp_path, *comando):
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("revise isto", encoding="utf-8")
    saida = tmp_path / "saida.json"
    codigo = visor.main(["revisor-agente-x", str(prompt), str(saida), "--", *comando], esperar=lambda _: None)
    return codigo, json.loads(saida.read_text(encoding="utf-8"))


def test_acompanhar_mostra_os_eventos_e_devolve_o_ultimo_result():
    linhas = ['{"type": "assistant", "message": {"content": [{"type": "text", "text": "oi"}]}}\n',
              "texto que não é JSON\n",
              '{"type": "result", "subtype": "success", "num_turns": 1, "total_cost_usd": 0}\n']
    mostradas = []
    resultado = visor.acompanhar(linhas, mostradas.append)
    assert resultado["subtype"] == "success"
    assert mostradas == ["oi", "■ fim: success, 1 passos, US$ 0"]


def test_main_grava_o_result_e_devolve_o_codigo_do_comando(tmp_path, capsys):
    codigo, fim = rodar_visor(tmp_path, sys.executable, "-c", SCRIPT)
    assert codigo == 3 and fim["codigo"] == 3
    assert fim["resultado"]["structured_output"] == {"ok": True}
    assert "aviso no stderr" in fim["erro"]
    mostrado = capsys.readouterr().out
    assert "revise isto" in mostrado and "■ fim: success, 2 passos" in mostrado


def test_main_sem_o_comando_grava_127_sem_resultado(tmp_path):
    codigo, fim = rodar_visor(tmp_path, "comando-que-nao-existe-no-path")
    assert codigo == 127 and fim["codigo"] == 127
    assert fim["resultado"] is None and fim["erro"]


def test_main_sem_o_separador_mostra_o_uso():
    with pytest.raises(SystemExit) as saida:
        visor.main(["titulo", "prompt.txt", "saida.json", "docker"])
    assert "uso:" in str(saida.value)
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_visor.py -q`
Expected: FAIL com `AttributeError: module 'revisor_ia.visor' has no attribute 'acompanhar'`

- [ ] **Step 3: Implementar**

Em `revisor_ia/visor.py`, trocar o bloco de imports e constantes do topo por:

```python
import contextlib
import ctypes
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TAMANHO_RESUMO = 120
TAMANHO_ERRO = 2000
ESPERA_NO_FIM_S = 5
CODIGO_SEM_COMANDO = 127
SEPARADOR = "--"
POSICAO_DO_SEPARADOR = 3
USO = "uso: python -m revisor_ia.visor <titulo> <arquivo_prompt> <arquivo_saida> -- <comando...>"
```

E acrescentar no fim do arquivo:

```python
def _evento(linha: str) -> dict:
    try:
        evento = json.loads(linha)
    except json.JSONDecodeError:
        return {}
    return evento if isinstance(evento, dict) else {}


def _mostrar(evento: dict, mostrar) -> None:
    for texto in linhas_legiveis(evento):
        mostrar(texto)


def acompanhar(linhas, mostrar=print) -> dict | None:
    """Mostra cada evento legível e devolve o último `result` (None se o fluxo acabou sem ele)."""
    resultado = None
    for evento in filter(None, map(_evento, linhas)):
        _mostrar(evento, mostrar)
        resultado = evento if evento.get("type") == "result" else resultado
    return resultado


def _enviar(processo, prompt: str) -> None:
    """O comando pode morrer antes de ler o prompt (imagem ausente, por exemplo): o código dele conta, não o pipe."""
    with contextlib.suppress(OSError):
        processo.stdin.write(prompt)
        processo.stdin.close()


def _rodar(comando: list[str], prompt: str, mostrar, erros) -> tuple[int, dict | None]:
    processo = subprocess.Popen(comando, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=erros,
                                encoding="utf-8", errors="replace")
    _enviar(processo, prompt)
    resultado = acompanhar(processo.stdout, mostrar)
    return processo.wait(), resultado


def _rodar_guardando_erros(comando: list[str], prompt: str, mostrar) -> tuple[int, dict | None, str]:
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as erros:
        codigo, resultado = _rodar(comando, prompt, mostrar, erros)
        erros.seek(0)
        return codigo, resultado, erros.read()


def executar(comando: list[str], prompt: str, mostrar=print) -> dict:
    try:
        codigo, resultado, texto_erro = _rodar_guardando_erros(comando, prompt, mostrar)
    except OSError as erro:
        return {"codigo": CODIGO_SEM_COMANDO, "resultado": None, "erro": str(erro)}
    if texto_erro:
        mostrar(texto_erro)
    return {"codigo": codigo, "resultado": resultado, "erro": texto_erro[-TAMANHO_ERRO:]}


def mudar_titulo(titulo: str) -> None:
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetConsoleTitleW(titulo)
        return
    print(f"\033]0;{titulo}\007", end="", flush=True)


def _argumentos(argv: list[str]) -> tuple[str, Path, Path, list[str]]:
    if len(argv) <= POSICAO_DO_SEPARADOR + 1 or argv[POSICAO_DO_SEPARADOR] != SEPARADOR:
        raise SystemExit(USO)
    titulo, prompt, saida = argv[:POSICAO_DO_SEPARADOR]
    return titulo, Path(prompt), Path(saida), argv[POSICAO_DO_SEPARADOR + 1:]


def main(argv: list[str] | None = None, esperar=time.sleep) -> int:
    titulo, arquivo_prompt, arquivo_saida, comando = _argumentos(sys.argv[1:] if argv is None else argv)
    mudar_titulo(titulo)
    fim = executar(comando, arquivo_prompt.read_text(encoding="utf-8"))
    arquivo_saida.write_text(json.dumps(fim, ensure_ascii=False), encoding="utf-8")
    esperar(ESPERA_NO_FIM_S)  # deixa a última linha na tela antes de a janela fechar
    return int(fim["codigo"])


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_visor.py -q && .venv/bin/mypy`
Expected: PASS (9 testes); o `mypy` sem erro em `revisor_ia/visor.py` (o ramo `win32` não é checado no Linux)

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/visor.py tests/test_visor.py
git commit -m "teste de usuário: visor roda a sessão, mostra o fluxo e grava código, resultado e erro

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: janela — terminal de cada sistema

**Files:**
- Create: `revisor_ia/janela.py`
- Test: `tests/test_janela.py`

- [ ] **Step 1: Escrever os testes que falham**

Criar `tests/test_janela.py`:

```python
from revisor_ia import janela


def test_no_windows_a_janela_e_um_console_novo():
    assert isinstance(janela.terminal_disponivel("nt", lambda _: None, {}), janela.ConsoleDoWindows)


def test_console_do_windows_abre_com_a_flag_de_console_novo(monkeypatch):
    abertos = []
    monkeypatch.setattr(janela.subprocess, "Popen", lambda argumentos, **opcoes: abertos.append(opcoes))
    janela.ConsoleDoWindows().abrir(["python"], {"SYSTEMROOT": "C:\\Windows"})
    assert abertos[0]["creationflags"] == janela.CREATE_NEW_CONSOLE
    assert abertos[0]["env"] == {"SYSTEMROOT": "C:\\Windows"}
    assert abertos[0]["cwd"] == janela.RAIZ_DO_PACOTE


def test_linux_sem_tela_roda_sem_janela():
    assert janela.terminal_disponivel("posix", lambda nome: f"/usr/bin/{nome}", {}) is None


def test_linux_sem_terminal_conhecido_roda_sem_janela():
    assert janela.terminal_disponivel("posix", lambda _: None, {"DISPLAY": ":0"}) is None


def test_linux_com_tela_usa_o_primeiro_terminal_que_espera():
    procurar = {"kitty": "/usr/bin/kitty", "xterm": "/usr/bin/xterm"}.get
    terminal = janela.terminal_disponivel("posix", procurar, {"WAYLAND_DISPLAY": "wayland-0"})
    assert terminal == janela.TerminalDoLinux(("/usr/bin/kitty",))


def test_konsole_roda_sem_se_desligar_do_processo():
    terminal = janela.terminal_disponivel("posix", {"konsole": "/usr/bin/konsole"}.get, {"DISPLAY": ":0"})
    assert terminal == janela.TerminalDoLinux(("/usr/bin/konsole", "--nofork", "-e"))


def test_terminal_do_linux_passa_as_variaveis_da_tela(monkeypatch):
    for nome in ("DISPLAY", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):
        monkeypatch.delenv(nome, raising=False)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    abertos = []
    monkeypatch.setattr(janela.subprocess, "Popen", lambda argumentos, **opcoes: abertos.append((argumentos, opcoes)))
    janela.TerminalDoLinux(("/usr/bin/xterm", "-e")).abrir(["python", "-m", "revisor_ia.visor"], {"PATH": "/usr/bin"})
    argumentos, opcoes = abertos[0]
    assert argumentos == ["/usr/bin/xterm", "-e", "python", "-m", "revisor_ia.visor"]
    assert opcoes["env"] == {"PATH": "/usr/bin", "WAYLAND_DISPLAY": "wayland-0"}
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_janela.py -q`
Expected: FAIL com `ImportError: cannot import name 'janela' from 'revisor_ia'`

- [ ] **Step 3: Implementar**

Criar `revisor_ia/janela.py`:

```python
"""Executor de agente que mostra cada sessão do Claude numa janela de console (REVISOR_JANELAS=true).

Mesmo contrato de `agente.executar_docker`: (comando, prompt, ambiente) -> (código, stdout, stderr). A janela roda
`python -m revisor_ia.visor`, que grava o fim da sessão num arquivo; o stdout devolvido é o evento `result` em JSON.
"""

import contextlib
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

CREATE_NEW_CONSOLE = 0x00000010  # subprocess.CREATE_NEW_CONSOLE só existe no Python do Windows
TIMEOUT_TASKKILL_S = 60
RAIZ_DO_PACOTE = str(Path(__file__).resolve().parent.parent)  # cwd do visor: `-m revisor_ia.visor` acha o pacote
# Só terminais que esperam a sessão acabar. O gnome-terminal (e o x-terminal-emulator do Debian, que costuma
# apontar para ele) devolve na hora, e a janela não teria como ser acompanhada.
TERMINAIS_LINUX = (("konsole", ("--nofork", "-e")), ("kitty", ()), ("alacritty", ("-e",)), ("xterm", ("-e",)))
VARIAVEIS_QUE_DIZEM_QUE_HA_TELA = ("DISPLAY", "WAYLAND_DISPLAY")
VARIAVEIS_DA_TELA = ("DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")


def _variaveis_da_tela() -> dict[str, str]:
    return {nome: os.environ[nome] for nome in VARIAVEIS_DA_TELA if nome in os.environ}


class ConsoleDoWindows:
    def abrir(self, argumentos: list[str], ambiente: dict[str, str]) -> subprocess.Popen:
        return subprocess.Popen(argumentos, env=ambiente, cwd=RAIZ_DO_PACOTE, creationflags=CREATE_NEW_CONSOLE)

    def encerrar(self, processo: subprocess.Popen) -> None:
        """Mata a árvore inteira: o visor e o docker que ele abriu."""
        with contextlib.suppress(subprocess.SubprocessError, OSError):
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(processo.pid)], capture_output=True,
                           timeout=TIMEOUT_TASKKILL_S)


@dataclass(frozen=True)
class TerminalDoLinux:
    prefixo: tuple[str, ...]

    def abrir(self, argumentos: list[str], ambiente: dict[str, str]) -> subprocess.Popen:
        return subprocess.Popen([*self.prefixo, *argumentos], env={**ambiente, **_variaveis_da_tela()},
                                cwd=RAIZ_DO_PACOTE)

    def encerrar(self, processo: subprocess.Popen) -> None:
        """Fechar o terminal derruba o visor; o container, que segue vivo, sai pelo `docker rm -f`."""
        processo.kill()


def terminal_disponivel(sistema: str = os.name, procurar=shutil.which, ambiente=os.environ):
    """O console do Windows, o primeiro terminal conhecido do Linux com tela, ou None (roda sem janela)."""
    if sistema == "nt":
        return ConsoleDoWindows()
    if not any(ambiente.get(nome) for nome in VARIAVEIS_QUE_DIZEM_QUE_HA_TELA):
        return None
    encontrados = ((procurar(nome), argumentos) for nome, argumentos in TERMINAIS_LINUX)
    return next((TerminalDoLinux((caminho, *argumentos)) for caminho, argumentos in encontrados if caminho), None)
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_janela.py -q`
Expected: PASS (7 testes)

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/janela.py tests/test_janela.py
git commit -m "teste de usuário: janela escolhe o console do Windows ou um terminal do Linux que espera a sessão

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: janela — executor com o mesmo contrato do docker

**Files:**
- Modify: `revisor_ia/janela.py`
- Test: `tests/test_janela.py`

- [ ] **Step 1: Escrever os testes que falham**

Acrescentar no topo de `tests/test_janela.py`:

```python
import json
import subprocess
from pathlib import Path

import pytest
from conftest import config_teste
from jsonschema import Draft202012Validator

from revisor_ia import agente
from revisor_ia.revisor import SCHEMA_COMPACTO

RESULTADO = {"type": "result", "subtype": "success", "num_turns": 3, "total_cost_usd": 0.2,
             "structured_output": {"ok": True}}
POSICAO_PROMPT, POSICAO_SAIDA = 4, 5  # [python, -m, revisor_ia.visor, titulo, prompt, saida, --, comando...]


class ProcessoFalso:
    def __init__(self, demora):
        self.demora = demora

    def wait(self, timeout=None):
        if self.demora:
            raise subprocess.TimeoutExpired("visor", timeout)
        return 0


class TerminalFalso:
    """Faz o papel da janela: grava no arquivo de saída o que o visor gravaria."""

    def __init__(self, fim=None, demora=False):
        self.fim = fim
        self.demora = demora
        self.abertos = []
        self.prompts = []
        self.encerrados = []

    def abrir(self, argumentos, ambiente):
        self.abertos.append((argumentos, ambiente))
        self.prompts.append(Path(argumentos[POSICAO_PROMPT]).read_text(encoding="utf-8"))
        if self.fim is not None:
            Path(argumentos[POSICAO_SAIDA]).write_text(json.dumps(self.fim), encoding="utf-8")
        return ProcessoFalso(self.demora)

    def encerrar(self, processo):
        self.encerrados.append(processo)


def comando(nome="revisor-agente-x-t1"):
    return agente.comando_docker(config_teste(), nome, SCHEMA_COMPACTO)


def executar(terminal, timeout_s=60):
    return janela.ExecutarEmJanela(terminal, timeout_s)(comando(), "revise isto", {"CLAUDE_CODE_OAUTH_TOKEN": "t"})
```

E no fim do arquivo:

```python
def test_janela_roda_o_visor_com_o_titulo_o_prompt_e_o_comando_em_stream_json():
    terminal = TerminalFalso(fim={"codigo": 0, "resultado": RESULTADO, "erro": ""})
    executar(terminal)
    [(argumentos, ambiente)] = terminal.abertos
    assert argumentos[1:4] == ["-m", "revisor_ia.visor", "revisor-agente-x-t1"]
    assert argumentos[6] == "--"
    assert "--output-format stream-json --verbose" in " ".join(argumentos[7:])
    assert terminal.prompts == ["revise isto"]
    assert ambiente == {"CLAUDE_CODE_OAUTH_TOKEN": "t"}


def test_janela_devolve_o_result_como_o_stdout_do_modo_sem_janela():
    codigo, saida_padrao, _ = executar(TerminalFalso(fim={"codigo": 0, "resultado": RESULTADO, "erro": ""}))
    estruturada, metricas = agente.interpretar(saida_padrao, Draft202012Validator({}))
    assert codigo == 0 and estruturada == {"ok": True} and metricas.passos == 3


def test_janela_fechada_a_mao_vira_falha_do_agente_sem_travar():
    assert executar(TerminalFalso(fim=None)) == (None, "", janela.MSG_JANELA_FECHADA)


def test_sessao_sem_result_devolve_o_codigo_e_o_erro_do_visor():
    terminal = TerminalFalso(fim={"codigo": 125, "resultado": None, "erro": "Unable to find image"})
    assert executar(terminal) == (125, "", "Unable to find image")


def test_sessao_sem_result_e_sem_erro_diz_que_faltou_o_result():
    terminal = TerminalFalso(fim={"codigo": 0, "resultado": None, "erro": ""})
    assert executar(terminal) == (0, "", janela.MSG_SEM_RESULTADO)


def test_timeout_encerra_a_janela_e_remove_o_container(monkeypatch):
    removidos = []
    monkeypatch.setattr(janela, "remover_container", lambda nome, ambiente: removidos.append(nome))
    terminal = TerminalFalso(demora=True)
    codigo, saida_padrao, saida_erro = executar(terminal, timeout_s=60)
    assert codigo is None and saida_padrao == "" and saida_erro == agente.mensagem_de_timeout(60)
    assert len(terminal.encerrados) == 1 and removidos == ["revisor-agente-x-t1"]


def test_executar_agente_com_janela_e_imagem_ausente_sobe_erro_docker():
    terminal = TerminalFalso(fim={"codigo": 125, "resultado": None, "erro": "Unable to find image"})
    with pytest.raises(agente.ErroDocker):
        agente.executar_agente(config_teste(), "p", "revisor-agente-x", SCHEMA_COMPACTO, Draft202012Validator({}),
                               janela.ExecutarEmJanela(terminal, 60))
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_janela.py -q`
Expected: FAIL com `AttributeError: module 'revisor_ia.janela' has no attribute 'ExecutarEmJanela'`

- [ ] **Step 3: Implementar**

Em `revisor_ia/janela.py`, acrescentar aos imports:

```python
import json
import sys
import tempfile

from .agente import mensagem_de_timeout, nome_do_container, para_stream_json, remover_container
```

(com `json`, `sys` e `tempfile` em ordem alfabética entre os imports da biblioteca padrão; o `ruff check --fix`
ordena se precisar).

Acrescentar às constantes:

```python
MSG_JANELA_FECHADA = "janela fechada sem resultado"
MSG_SEM_RESULTADO = "a sessão terminou sem o evento result"
```

E no fim do arquivo:

```python
def ler_saida(arquivo: Path) -> tuple[int | None, str, str]:
    """O que o visor gravou. Sem arquivo (janela fechada à mão), a sessão conta como falha do agente."""
    try:
        fim = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None, "", MSG_JANELA_FECHADA
    resultado = fim.get("resultado")
    if resultado is None:
        return fim.get("codigo"), "", fim.get("erro") or MSG_SEM_RESULTADO
    return fim.get("codigo"), json.dumps(resultado, ensure_ascii=False), fim.get("erro") or ""


class ExecutarEmJanela:
    """Mesmo contrato de `agente.executar_docker`, com a sessão visível numa janela."""

    def __init__(self, terminal, timeout_s: int):
        self.terminal = terminal
        self.timeout_s = timeout_s

    def __call__(self, comando: list[str], prompt: str, ambiente: dict[str, str]) -> tuple[int | None, str, str]:
        with tempfile.TemporaryDirectory(prefix="revisor-janela-", ignore_cleanup_errors=True) as pasta:
            return self._rodar(comando, prompt, ambiente, Path(pasta))

    def _rodar(self, comando: list[str], prompt: str, ambiente: dict[str, str],
               pasta: Path) -> tuple[int | None, str, str]:
        nome = nome_do_container(comando)
        arquivo_prompt, arquivo_saida = pasta / "prompt.txt", pasta / "saida.json"
        arquivo_prompt.write_text(prompt, encoding="utf-8")
        visor = [sys.executable, "-m", "revisor_ia.visor", nome, str(arquivo_prompt), str(arquivo_saida),
                 "--", *para_stream_json(comando)]
        processo = self.terminal.abrir(visor, ambiente)
        if not self._terminou(processo):
            return self._expirou(processo, nome, ambiente)
        return ler_saida(arquivo_saida)

    def _terminou(self, processo) -> bool:
        try:
            processo.wait(timeout=self.timeout_s)
        except subprocess.TimeoutExpired:
            return False
        return True

    def _expirou(self, processo, nome: str, ambiente: dict[str, str]) -> tuple[None, str, str]:
        self.terminal.encerrar(processo)
        remover_container(nome, ambiente)
        return None, "", mensagem_de_timeout(self.timeout_s)
```

- [ ] **Step 4: Rodar e ver passar**

Run: `.venv/bin/python -m pytest tests/test_janela.py -q`
Expected: PASS (14 testes)

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/janela.py tests/test_janela.py
git commit -m "teste de usuário: sessão do Claude roda numa janela e devolve o mesmo resultado do modo sem janela

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: escolha do executor e montagem da revisão

**Files:**
- Modify: `revisor_ia/janela.py` (`executor_de`)
- Modify: `revisor_ia/__main__.py` (função `executores`; linha `ciclo = Ciclo(...)`)
- Test: `tests/test_janela.py`, `tests/test_main.py`

- [ ] **Step 1: Escrever os testes que falham**

No fim de `tests/test_janela.py`:

```python
def test_sem_janelas_o_executor_e_o_docker_direto():
    assert janela.executor_de(config_teste(janelas=False)) is agente.executar_docker


def test_com_janelas_e_terminal_o_executor_abre_janela():
    assert isinstance(janela.executor_de(config_teste(janelas=True), TerminalFalso), janela.ExecutarEmJanela)


def test_com_janelas_e_sem_terminal_avisa_e_roda_sem_janela(caplog):
    assert janela.executor_de(config_teste(janelas=True), lambda: None) is agente.executar_docker
    assert "sem janela" in caplog.text
```

No fim de `tests/test_main.py` (e `from revisor_ia.constantes import Etapa` nos imports):

```python
def test_revisao_e_verificacao_usam_o_executor_escolhido(monkeypatch):
    executor = object()
    monkeypatch.setattr(principal, "executor_de", lambda config: executor)
    etapa = principal.executores(config_teste(), None, None, None)[Etapa.REVISAO]
    assert etapa.revisar.keywords == {"executar": executor}
    assert etapa.verificar.keywords == {"executar": executor}
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `.venv/bin/python -m pytest tests/test_janela.py tests/test_main.py -q`
Expected: FAIL com `AttributeError: module 'revisor_ia.janela' has no attribute 'executor_de'` e
`AttributeError: module 'revisor_ia.__main__' has no attribute 'executores'`

- [ ] **Step 3: Implementar**

Em `revisor_ia/janela.py`, acrescentar `import logging` aos imports, mudar o import do agente para:

```python
from .agente import executar_docker, mensagem_de_timeout, nome_do_container, para_stream_json, remover_container
from .config import TIMEOUT_AGENTE_S
```

Acrescentar às constantes:

```python
log = logging.getLogger("revisor_ia")
MSG_SEM_TERMINAL = ("REVISOR_JANELAS=true, mas não há tela ou terminal conhecido (konsole, kitty, alacritty, "
                    "xterm): as sessões rodam sem janela")
```

E no fim do arquivo:

```python
def executor_de(config, terminal_encontrado=terminal_disponivel):
    """`executar_docker` sem janelas; com REVISOR_JANELAS=true e um terminal, cada sessão abre numa janela."""
    if not config.janelas:
        return executar_docker
    terminal = terminal_encontrado()
    if terminal is None:
        log.warning("%s", MSG_SEM_TERMINAL)
        return executar_docker
    return ExecutarEmJanela(terminal, TIMEOUT_AGENTE_S)
```

Em `revisor_ia/__main__.py`, acrescentar aos imports:

```python
from functools import partial

from .janela import executor_de
from .revisor import revisar
from .rodada import ExecutorDeEtapa
from .verificador import verificar
```

(nas posições que o `ruff` pede: `functools` junto da biblioteca padrão, os outros entre os imports relativos).
Acrescentar a função, antes de `main`:

```python
def executores(config, banco, jira, git) -> dict[Etapa, ExecutorDeEtapa]:
    """As etapas da rodada, com o executor do `claude -p` que a configuração pede (com ou sem janela)."""
    executar = executor_de(config)
    revisao = EtapaRevisao(config, banco, jira, git, revisar=partial(revisar, executar=executar),
                           verificar=partial(verificar, executar=executar))
    return {Etapa.REVISAO: revisao}
```

E trocar a linha

```python
    ciclo = Ciclo(config, banco, jira, git, {Etapa.REVISAO: EtapaRevisao(config, banco, jira, git)})
```

por

```python
    ciclo = Ciclo(config, banco, jira, git, executores(config, banco, jira, git))
```

- [ ] **Step 4: Rodar a suíte inteira e as checagens**

Run:

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check revisor_ia/agente.py revisor_ia/visor.py revisor_ia/janela.py revisor_ia/config.py revisor_ia/__main__.py tests/test_agente.py tests/test_visor.py tests/test_janela.py tests/test_config.py tests/test_main.py
.venv/bin/mypy
```

Expected: todos os testes passam (571 de antes + 33 novos: 4 de config, 2 de agente, 9 do visor, 17 da janela,
1 do main); `ruff` limpo nos arquivos listados; `mypy` sem erro
em `agente.py`, `visor.py`, `janela.py`, `config.py` e `__main__.py`.

- [ ] **Step 5: Commit**

```bash
git add revisor_ia/janela.py revisor_ia/__main__.py tests/test_janela.py tests/test_main.py
git commit -m "teste de usuário: revisão e verificação abrem numa janela quando REVISOR_JANELAS=true

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: conferência manual na máquina (Linux com tela)

Não é TDD: confere que a janela abre de verdade. Leva uns 5 minutos e não toca o Jira.

- [ ] **Step 1:** Com a imagem `revisor-ia-agente:fase1` montada e `CLAUDE_CODE_OAUTH_TOKEN` no ambiente, rodar:

```bash
.venv/bin/python - <<'EOF'
from revisor_ia import agente, janela
from revisor_ia.config import carregar
from revisor_ia.revisor import SCHEMA_COMPACTO
config = carregar()
executor = janela.ExecutarEmJanela(janela.terminal_disponivel(), 600)
comando = agente.comando_docker(config, "revisor-agente-manual-t1", SCHEMA_COMPACTO)
print(executor(comando, "Responda com um JSON vazio no schema.", agente.ambiente_docker(config)))
EOF
```

Expected: abre uma janela com o título `revisor-agente-manual-t1`, as linhas `▶ ...` aparecem, a última é
`■ fim: ...`, a janela fecha em 5 s e o terminal de origem imprime `(0, '{"type": "result", ...', '')`.

- [ ] **Step 2:** Rodar de novo e fechar a janela à mão no meio. Expected: imprime
`(None, '', 'janela fechada sem resultado')`; `docker ps --filter name=revisor-agente-manual` não lista nada
depois de alguns segundos. Se o container continuar vivo, anote no PR: a remoção depois de janela fechada fica
para o `remover_orfaos` da partida seguinte (B3).

- [ ] **Step 3:** Anotar no PR o resultado dos dois passos e o terminal usado.
