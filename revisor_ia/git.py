"""O `git` do clone do serviço: roda os comandos e prepara o clone."""
import base64
import os
import subprocess
from collections.abc import Sequence
from typing import Any, cast

from .constantes import TIMEOUT_GIT_S
from .util import truncar

USUARIO_DO_TOKEN = "x-token-auth"


class ErroGit(Exception):
    pass


class Git:
    def __init__(self, diretorio: str, ambiente_extra: dict[str, str] | None = None):
        self._diretorio = diretorio
        self._ambiente = {**os.environ, "GIT_TERMINAL_PROMPT": "0", **(ambiente_extra or {})}

    def _rodar(self, args: Sequence[str], texto: bool = True) -> subprocess.CompletedProcess[Any]:
        codificacao, tratamento = ("utf-8", "replace") if texto else (None, None)
        try:
            return subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=self._diretorio,
                                  env=self._ambiente, capture_output=True, timeout=TIMEOUT_GIT_S,
                                  encoding=codificacao, errors=tratamento)
        except subprocess.TimeoutExpired:
            raise ErroGit(f"git {' '.join(args[:2])} passou de {TIMEOUT_GIT_S} s") from None

    def _exigir(self, args: Sequence[str], texto: bool = True) -> Any:
        resultado = self._rodar(args, texto)
        if resultado.returncode != 0:
            erro = resultado.stderr if texto else resultado.stderr.decode("utf-8", "replace")
            raise ErroGit(f"git {' '.join(args[:2])} falhou: {truncar(erro)}")
        return resultado.stdout

    def __call__(self, *args: str) -> str:
        return cast(str, self._exigir(args))

    def linha(self, *args: str) -> str:
        return self(*args).strip()

    def eh_ancestral(self, commit: str, de: str) -> bool:
        return self.codigo("merge-base", "--is-ancestor", commit, de) == 0

    def bytes(self, *args: str) -> bytes:
        return cast(bytes, self._exigir(args, texto=False))

    def codigo(self, *args: str) -> int:
        return self._rodar(args).returncode


def ambiente_git(token_bitbucket: str) -> dict[str, str]:
    """O Bitbucket pede Basic com este usuário fixo, para token de conta e de repositório."""
    credencial = base64.b64encode(f"{USUARIO_DO_TOKEN}:{token_bitbucket}".encode("utf-8")).decode("ascii")
    return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.extraHeader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Basic {credencial}"}


def garantir_clone(diretorio: str, url: str, ambiente_extra: dict[str, str]) -> None:
    if not os.path.isdir(os.path.join(diretorio, ".git")):
        Git("/", ambiente_extra)("clone", "--no-checkout", url, diretorio)
    git = Git(diretorio, ambiente_extra)
    git("remote", "set-url", "origin", url)
    git("config", "core.symlinks", "false")


def buscar(git: Git) -> None:
    git("fetch", "--prune", "origin")
