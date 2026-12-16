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
