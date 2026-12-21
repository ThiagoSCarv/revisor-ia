"""Prepara a revisão de um chamado: a branch, o modo e o diff que o agente recebe."""
from dataclasses import dataclass, field

from .branch import EscolhaDeBranch
from .config import LIMITE_DIFF_CARACTERES
from .constantes import Modo
from .diff import DiffDaBranch, FiltroDaRevisao
from .git import Git
from .modelos import RevisaoAnterior
from .segredos import SEM_SEGREDOS, Segredos


@dataclass(frozen=True)
class Preparo:
    branch: str
    ignoradas: list[str]
    head: str
    merge_base: str
    modo: str
    base_incremento: str | None
    diff: str
    enviados: list[str]
    fora: list[str]
    removidos: list[str]
    mapa: str
    vazio: bool = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "vazio", not self.enviados and not self.fora)

    def para_registro(self) -> dict:
        return {"branch": self.branch, "commit": self.head, "merge_base": self.merge_base, "modo": self.modo}


class Preparador:
    def __init__(self, git: Git, segredos: Segredos = SEM_SEGREDOS):
        self._git = git
        self._filtro = FiltroDaRevisao(segredos)

    def preparar(self, chave: str, anterior: RevisaoAnterior | None, limite: int = LIMITE_DIFF_CARACTERES,
                 base_forcada: str | None = None) -> Preparo:
        escolhida = EscolhaDeBranch(self._git).escolher(chave)
        merge_base = base_forcada or self._git("merge-base", "origin/master", escolhida.head).strip()
        diff = DiffDaBranch(self._git)
        branch_inteira = diff.arquivos(f"{merge_base}..{escolhida.head}")
        base_incremento = self._base_incremento(anterior, escolhida.head, merge_base)
        revisados = diff.arquivos(f"{base_incremento}..{escolhida.head}") if base_incremento else branch_inteira
        corte = revisados.revisaveis(self._filtro).cortados(limite)
        return Preparo(branch=escolhida.branch, ignoradas=escolhida.ignoradas, head=escolhida.head,
                       merge_base=merge_base, modo=Modo.INCREMENTAL if base_incremento else Modo.COMPLETA,
                       base_incremento=base_incremento, diff=corte.diff, enviados=corte.enviados, fora=corte.fora,
                       removidos=revisados.removidos(self._filtro), mapa=branch_inteira.mapa(corte.fora, self._filtro))

    def base_mesclada(self, head: str) -> str | None:
        merges = self._git("rev-list", "--ancestry-path", "--merges", f"{head}..origin/master").split()
        entrada = next((merge for merge in reversed(merges) if self._fora_do_pai(head, merge)), None)
        return None if entrada is None else self._git("merge-base", f"{entrada}^1", head).strip()

    def _base_incremento(self, anterior: RevisaoAnterior | None, head: str, merge_base: str) -> str | None:
        if anterior is None or not anterior.commit or anterior.merge_base != merge_base:
            return None
        ancestral = self._git.codigo("merge-base", "--is-ancestor", anterior.commit, head) == 0
        return anterior.commit if ancestral else None

    def _fora_do_pai(self, head: str, merge: str) -> bool:
        return self._git.codigo("merge-base", "--is-ancestor", head, f"{merge}^1") != 0


def preparar(git: Git, chave: str, anterior: RevisaoAnterior | None, segredos: tuple[str, ...] = ()) -> Preparo:
    """Ponte para o `Ciclo` até a fatia 6: o `test_ciclo.py` troca esta função para simular um erro do git."""
    return Preparador(git, Segredos(segredos)).preparar(chave, anterior)
