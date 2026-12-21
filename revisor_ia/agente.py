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
