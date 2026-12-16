"""Executor de agente que mostra cada sessão do Claude numa janela de console (REVISOR_JANELAS=true).

Mesmo contrato de `agente.executar_docker`: (comando, prompt, ambiente) -> (código, stdout, stderr). A janela roda
`python -m revisor_ia.visor`, que grava o fim da sessão num arquivo; o stdout devolvido é o evento `result` em JSON.
"""

import contextlib
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from .agente import executar_docker, mensagem_de_timeout, nome_do_container, para_stream_json, remover_container
from .config import TIMEOUT_AGENTE_S

log = logging.getLogger("revisor_ia")
MSG_SEM_TERMINAL = ("REVISOR_JANELAS=true, mas não há tela ou terminal conhecido (konsole, kitty, alacritty, "
                    "xterm): as sessões rodam sem janela")
CREATE_NEW_CONSOLE = 0x00000010  # subprocess.CREATE_NEW_CONSOLE só existe no Python do Windows
TIMEOUT_TASKKILL_S = 60
RAIZ_DO_PACOTE = str(Path(__file__).resolve().parent.parent)  # cwd do visor: `-m revisor_ia.visor` acha o pacote
# Só terminais que esperam a sessão acabar. O gnome-terminal (e o x-terminal-emulator do Debian, que costuma
# apontar para ele) devolve na hora, e a janela não teria como ser acompanhada.
TERMINAIS_LINUX = (("konsole", ("--nofork", "-e")), ("kitty", ()), ("alacritty", ("-e",)), ("xterm", ("-e",)))
MSG_JANELA_FECHADA = "janela fechada sem resultado"
MSG_SEM_RESULTADO = "a sessão terminou sem o evento result"
VARIAVEIS_QUE_DIZEM_QUE_HA_TELA = ("DISPLAY", "WAYLAND_DISPLAY")
VARIAVEIS_DA_TELA = ("DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
                       "XAUTHORITY")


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
        try:
            return self._desfecho(processo, arquivo_saida)
        finally:
            remover_container(nome, ambiente)  # janela fechada à mão deixa o container vivo; `rm -f` é inofensivo

    def _desfecho(self, processo, arquivo_saida: Path) -> tuple[int | None, str, str]:
        if self._terminou(processo):
            return ler_saida(arquivo_saida)
        self.terminal.encerrar(processo)
        gravado = ler_saida(arquivo_saida)  # terminal que segue aberto (hold) estoura o wait com o result gravado
        return gravado if gravado[1] else (None, "", mensagem_de_timeout(self.timeout_s))

    def _terminou(self, processo) -> bool:
        try:
            processo.wait(timeout=self.timeout_s)
        except subprocess.TimeoutExpired:
            return False
        return True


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
