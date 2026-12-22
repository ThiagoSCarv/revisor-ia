"""A worktree que o agente lê: sem a config de agente da branch, com a do master e sem os segredos."""
import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager

from .config import DIR_WORKTREE
from .git import Git
from .segredos import SEM_SEGREDOS, Segredos

ARQUIVOS_CONFIG_AGENTE = {"CLAUDE.md", "CLAUDE.local.md", ".mcp.json", "AGENTS.md"}
PASTA_CONFIG_AGENTE = ".claude"
MODOS_DE_ARQUIVO = ("100644", "100755")
MODO_EXECUTAVEL = "100755"


class Worktree:
    def __init__(self, git: Git, segredos: Segredos = SEM_SEGREDOS):
        self._git = git
        self._segredos = segredos

    @contextmanager
    def aberta(self, head: str, caminho: str = DIR_WORKTREE) -> Iterator[str]:
        self._limpar(caminho)
        self._git("worktree", "add", "--detach", caminho, head)
        try:
            self._preparar_para_o_agente(caminho)
            yield caminho
        finally:
            self._limpar(caminho)

    def _limpar(self, caminho: str) -> None:
        if os.path.exists(caminho):
            self._git.codigo("worktree", "remove", "--force", caminho)
            shutil.rmtree(caminho, ignore_errors=True)
        self._git("worktree", "prune")

    def _preparar_para_o_agente(self, caminho: str) -> None:
        _limpar_config_da_branch(caminho)
        self._copiar_config_do_master(caminho)
        _remover_segredos(caminho, self._segredos)

    def _copiar_config_do_master(self, caminho: str) -> None:
        entradas = self._git("ls-tree", "-r", "-z", "origin/master", "--", "CLAUDE.md", PASTA_CONFIG_AGENTE)
        for entrada in filter(None, entradas.split("\0")):
            self._copiar_entrada(caminho, entrada)

    def _copiar_entrada(self, caminho: str, entrada: str) -> None:
        meta, _, relativo = entrada.partition("\t")
        modo, _, sha = meta.split()
        if modo not in MODOS_DE_ARQUIVO:
            return
        destino = os.path.join(caminho, relativo)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino, "wb") as arquivo:
            arquivo.write(self._git.bytes("cat-file", "blob", sha))
        if modo == MODO_EXECUTAVEL:
            os.chmod(destino, 0o755)


def _eh_config(nome: str) -> bool:
    return nome in ARQUIVOS_CONFIG_AGENTE or nome == PASTA_CONFIG_AGENTE


def _limpar_config_da_branch(caminho: str) -> None:
    for raiz, pastas, arquivos in os.walk(caminho):
        _limpar_config_da_pasta(raiz, pastas, arquivos)


def _limpar_config_da_pasta(raiz: str, pastas: list[str], arquivos: list[str]) -> None:
    for nome in [pasta for pasta in pastas if _eh_config(pasta)]:
        _remover_config(os.path.join(raiz, nome))
        pastas.remove(nome)
    for nome in [arquivo for arquivo in arquivos if _eh_config(arquivo)]:
        _remover_config(os.path.join(raiz, nome))


def _remover_config(destino: str) -> None:
    if os.path.islink(destino) or not os.path.isdir(destino):
        os.unlink(destino)
        return
    shutil.rmtree(destino)


def _remover_segredos(caminho: str, segredos: Segredos) -> None:
    for destino in _segredos_da_arvore(caminho, segredos):
        os.unlink(destino)


def _segredos_da_arvore(caminho: str, segredos: Segredos) -> list[str]:
    return [destino for destino in _arquivos_da_arvore(caminho) if segredos.cobre(_relativo(destino, caminho))]


def _arquivos_da_arvore(caminho: str) -> Iterator[str]:
    for raiz, _, arquivos in os.walk(caminho):
        yield from (os.path.join(raiz, nome) for nome in arquivos)


def _relativo(destino: str, caminho: str) -> str:
    return os.path.relpath(destino, caminho).replace(os.sep, "/")
