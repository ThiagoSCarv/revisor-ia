"""Escolhe, entre as branches remotas, a do chamado."""
import re
from dataclasses import dataclass

from .config import PADRAO_CHAVE
from .erros import BranchAmbigua, BranchNaoEncontrada
from .git import Git

PREFIXOS = ("feature", "bugfix", "hotfix")


@dataclass(frozen=True, order=True)
class Candidata:
    antiguidade: int
    prioridade: int
    nome: str


@dataclass(frozen=True)
class BranchEscolhida:
    branch: str
    ignoradas: list[str]
    head: str


class EscolhaDeBranch:
    def __init__(self, git: Git):
        self._git = git

    def escolher(self, chave: str) -> BranchEscolhida:
        candidatas = self._candidatas(chave)
        abertas = [candidata for candidata in candidatas if self._aberta(candidata)]
        if len(abertas) > 1:
            raise BranchAmbigua([_curto(candidata) for candidata in abertas])
        escolhida = abertas[0] if abertas else candidatas[0]
        ignoradas = [_curto(candidata) for candidata in candidatas if candidata is not escolhida]
        head = self._git("rev-parse", f"refs/remotes/{escolhida.nome}")
        return BranchEscolhida(_curto(escolhida), ignoradas, head.strip())

    def _candidatas(self, chave: str) -> list[Candidata]:
        if not PADRAO_CHAVE.fullmatch(chave):
            raise BranchNaoEncontrada(chave)
        padrao = re.compile(rf"^origin/({'|'.join(PREFIXOS)})/{re.escape(chave)}(?![0-9])")
        saida = self._git("for-each-ref", "--format=%(refname:lstrip=2)%09%(committerdate:unix)",
                          *(f"refs/remotes/origin/{prefixo}/" for prefixo in PREFIXOS))
        candidatas = sorted(filter(None, (_candidata(padrao, linha) for linha in saida.splitlines())))
        if not candidatas:
            raise BranchNaoEncontrada(chave)
        return candidatas

    def _aberta(self, candidata: Candidata) -> bool:
        return self._git.codigo("merge-base", "--is-ancestor", f"refs/remotes/{candidata.nome}",
                                "origin/master") != 0


def _candidata(padrao: re.Pattern[str], linha: str) -> Candidata | None:
    nome, _, data = linha.partition("\t")
    achado = padrao.match(nome)
    if not achado:
        return None
    return Candidata(-int(data), PREFIXOS.index(achado.group(1)), nome)


def _curto(candidata: Candidata) -> str:
    return candidata.nome.removeprefix("origin/")
