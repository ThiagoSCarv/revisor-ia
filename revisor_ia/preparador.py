from dataclasses import dataclass

from .branch import EscolhaDeBranch
from .config import LIMITE_DIFF_CARACTERES
from .diff import DiffDaBranch, FiltroDaRevisao
from .git import Git
from .modelos import RevisaoAnterior
from .segredos import Segredos
from .constantes import Modo


@dataclass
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

    @property
    def vazio(self) -> bool:
        return not self.enviados and not self.fora

    def campos_do_registro(self) -> dict:
        return {"branch": self.branch, "commit": self.head, "merge_base": self.merge_base, "modo": self.modo}


def _incremento_valido(git: Git, anterior: RevisaoAnterior, head: str, merge_base: str) -> bool:
    return (bool(anterior.commit) and anterior.merge_base == merge_base
            and git.codigo("merge-base", "--is-ancestor", anterior.commit, head) == 0)


def preparar(git: Git, chave: str, anterior: RevisaoAnterior | None, limite: int = LIMITE_DIFF_CARACTERES,
             base_forcada: str | None = None, segredos: tuple[str, ...] = ()) -> Preparo:
    filtro = FiltroDaRevisao(Segredos(segredos))
    escolhida = EscolhaDeBranch(git).escolher(chave)
    head = escolhida.head
    merge_base = base_forcada or git("merge-base", "origin/master", head).strip()
    diff = DiffDaBranch(git)
    branch_inteira = diff.arquivos(f"{merge_base}..{head}")
    modo, base_incremento, revisados = Modo.COMPLETA, None, branch_inteira
    if anterior is not None and _incremento_valido(git, anterior, head, merge_base):
        modo, base_incremento = Modo.INCREMENTAL, anterior.commit
        revisados = diff.arquivos(f"{anterior.commit}..{head}")
    corte = revisados.revisaveis(filtro).cortados(limite)
    return Preparo(
        branch=escolhida.branch, ignoradas=escolhida.ignoradas,
        head=head, merge_base=merge_base, modo=modo, base_incremento=base_incremento,
        diff=corte.diff, enviados=corte.enviados, fora=corte.fora, removidos=revisados.removidos(filtro),
        mapa=branch_inteira.mapa(corte.fora, filtro),
    )


def base_de_branch_mesclada(git: Git, head: str) -> str | None:
    merges = git("rev-list", "--ancestry-path", "--merges", f"{head}..origin/master").split()
    for merge in reversed(merges):
        if git.codigo("merge-base", "--is-ancestor", head, f"{merge}^1") != 0:
            return git("merge-base", f"{merge}^1", head).strip()
    return None
