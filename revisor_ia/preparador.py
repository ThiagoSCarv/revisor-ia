import fnmatch
import os
import re
import shutil
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass

from .config import LIMITE_DIFF_CARACTERES, PADRAO_CHAVE, locais
from .constantes import TIMEOUT_GIT_S, Modo
from .modelos import RevisaoAnterior
from .util import truncar

PREFIXOS = ("feature", "bugfix", "hotfix")
NOMES_FORA_DA_REVISAO = {"package-lock.json", "bun.lock", "cidades.txt"}
EXTENSOES_FORA_DA_REVISAO = (".jasper",)
OPCOES_DIFF = ("--no-renames", "--no-ext-diff", "--no-color")
MARCA_FORA = "  [fora do diff enviado: leia com Read]"
MARCA_FORA_DA_REVISAO = " [fora da revisão: binário ou gerado]"
ARQUIVOS_CONFIG_AGENTE = {"CLAUDE.md", "CLAUDE.local.md", ".mcp.json", "AGENTS.md"}
PASTA_CONFIG_AGENTE = ".claude"


class ErroGit(Exception):
    pass


class BranchNaoEncontrada(Exception):
    pass


class BranchAmbigua(Exception):
    def __init__(self, branches: list[str]):
        super().__init__(", ".join(branches))
        self.branches = branches


class Git:
    def __init__(self, diretorio: str, ambiente_extra: dict[str, str] | None = None):
        self.diretorio = diretorio
        self.ambiente = {**os.environ, "GIT_TERMINAL_PROMPT": "0", **(ambiente_extra or {})}

    def _rodar_texto(self, args: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
        try:
            return subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=self.diretorio,
                                  env=self.ambiente, capture_output=True, timeout=TIMEOUT_GIT_S,
                                  encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            raise ErroGit(f"git {' '.join(args[:2])} passou de {TIMEOUT_GIT_S} s") from None

    def _rodar_bytes(self, args: tuple[str, ...]) -> subprocess.CompletedProcess[bytes]:
        try:
            return subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=self.diretorio,
                                  env=self.ambiente, capture_output=True, timeout=TIMEOUT_GIT_S)
        except subprocess.TimeoutExpired:
            raise ErroGit(f"git {' '.join(args[:2])} passou de {TIMEOUT_GIT_S} s") from None

    def __call__(self, *args: str) -> str:
        resultado = self._rodar_texto(args)
        if resultado.returncode != 0:
            raise ErroGit(f"git {' '.join(args[:2])} falhou: {truncar(resultado.stderr)}")
        return resultado.stdout

    def bytes(self, *args: str) -> bytes:
        resultado = self._rodar_bytes(args)
        if resultado.returncode != 0:
            erro = resultado.stderr.decode("utf-8", "replace")
            raise ErroGit(f"git {' '.join(args[:2])} falhou: {truncar(erro)}")
        return resultado.stdout

    def codigo(self, *args: str) -> int:
        return self._rodar_texto(args).returncode


def eh_segredo(caminho: str, padroes: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatchcase(caminho, padrao) for padrao in padroes)


def ambiente_git(token_bitbucket: str) -> dict[str, str]:
    return {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.extraHeader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Bearer {token_bitbucket}"}


def garantir_clone(diretorio: str, url: str, ambiente_extra: dict[str, str]) -> None:
    if not os.path.isdir(os.path.join(diretorio, ".git")):
        Git("/", ambiente_extra)("clone", "--no-checkout", url, diretorio)
    Git(diretorio, ambiente_extra)("config", "core.symlinks", "false")


def buscar(git: Git) -> None:
    git("fetch", "--prune", "origin")


@dataclass(frozen=True)
class ArquivoDiff:
    caminho: str
    adicionadas: str
    removidas: str
    texto: str

    @property
    def binario(self) -> bool:
        return self.adicionadas == "-"

    def fora_da_revisao(self, segredos: tuple[str, ...] = ()) -> bool:
        nome = os.path.basename(self.caminho)
        return (self.binario or eh_segredo(self.caminho, segredos) or nome in NOMES_FORA_DA_REVISAO
                or nome.endswith(EXTENSOES_FORA_DA_REVISAO))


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


def escolher_branch(git: Git, chave: str) -> tuple[str, list[str]]:
    if not PADRAO_CHAVE.fullmatch(chave):
        raise BranchNaoEncontrada(chave)
    padrao = re.compile(rf"^origin/({'|'.join(PREFIXOS)})/{re.escape(chave)}(?![0-9])")
    saida = git("for-each-ref", "--format=%(refname:lstrip=2)%09%(committerdate:unix)",
                *(f"refs/remotes/origin/{prefixo}/" for prefixo in PREFIXOS))
    candidatas = []
    for linha in saida.splitlines():
        nome, _, data = linha.partition("\t")
        achado = padrao.match(nome)
        if achado:
            candidatas.append((-int(data), PREFIXOS.index(achado.group(1)), nome))
    if not candidatas:
        raise BranchNaoEncontrada(chave)
    candidatas.sort()
    abertas = [c for c in candidatas if git.codigo("merge-base", "--is-ancestor", f"refs/remotes/{c[2]}",
                                                   "origin/master") != 0]
    if len(abertas) > 1:
        raise BranchAmbigua([nome.removeprefix("origin/") for _, _, nome in abertas])
    escolhida = abertas[0] if abertas else candidatas[0]
    return escolhida[2], [c[2] for c in candidatas if c is not escolhida]


def arquivos_do_diff(git: Git, intervalo: str) -> list[ArquivoDiff]:
    estatistica = [e for e in git("diff", *OPCOES_DIFF, "--numstat", "-z", intervalo).split("\0") if e]
    blocos: list[str] = []
    for bloco in re.split(r"(?m)^(?=diff --git )", git("diff", *OPCOES_DIFF, intervalo)):
        if not bloco:
            continue
        if blocos and blocos[-1].partition("\n")[0] == bloco.partition("\n")[0]:
            blocos[-1] += bloco
        else:
            blocos.append(bloco)
    if len(blocos) != len(estatistica):
        raise ErroGit(f"diff com {len(blocos)} arquivos e numstat com {len(estatistica)} em {intervalo}")
    arquivos = []
    for linha, bloco in zip(estatistica, blocos, strict=True):
        adicionadas, removidas, caminho = linha.split("\t", 2)
        arquivos.append(ArquivoDiff(caminho, adicionadas, removidas, bloco))
    return arquivos


def cortar(arquivos: list[ArquivoDiff], limite: int) -> tuple[str, list[str], list[str]]:
    partes, enviados, fora, total = [], [], [], 0
    for arquivo in arquivos:
        if total + len(arquivo.texto) > limite:
            fora.append(arquivo.caminho)
            continue
        partes.append(arquivo.texto)
        enviados.append(arquivo.caminho)
        total += len(arquivo.texto)
    return "".join(partes), enviados, fora


def mapa_da_branch(arquivos: list[ArquivoDiff], fora: list[str], segredos: tuple[str, ...] = ()) -> str:
    de_fora = set(fora)
    return "\n".join(f"{a.caminho} | +{a.adicionadas} -{a.removidas}{_marca(a, de_fora, segredos)}"
                     for a in arquivos)


def _marca(arquivo: ArquivoDiff, de_fora: set[str], segredos: tuple[str, ...]) -> str:
    if arquivo.fora_da_revisao(segredos):
        return MARCA_FORA_DA_REVISAO
    return MARCA_FORA if arquivo.caminho in de_fora else ""


def _incremento_valido(git: Git, anterior: RevisaoAnterior, head: str, merge_base: str) -> bool:
    return (bool(anterior.commit) and anterior.merge_base == merge_base
            and git.codigo("merge-base", "--is-ancestor", anterior.commit, head) == 0)


def head_da_branch(git: Git, chave: str) -> tuple[str, list[str], str]:
    ref, ignoradas = escolher_branch(git, chave)
    return ref, ignoradas, git("rev-parse", f"refs/remotes/{ref}").strip()


def preparar(git: Git, chave: str, anterior: RevisaoAnterior | None, limite: int = LIMITE_DIFF_CARACTERES,
             base_forcada: str | None = None, segredos: tuple[str, ...] = ()) -> Preparo:
    ref, ignoradas, head = head_da_branch(git, chave)
    merge_base = base_forcada or git("merge-base", "origin/master", head).strip()
    branch_inteira = arquivos_do_diff(git, f"{merge_base}..{head}")
    modo, base_incremento, revisados = Modo.COMPLETA, None, branch_inteira
    if anterior is not None and _incremento_valido(git, anterior, head, merge_base):
        modo, base_incremento = Modo.INCREMENTAL, anterior.commit
        revisados = arquivos_do_diff(git, f"{anterior.commit}..{head}")
    removidos = [a.caminho for a in revisados if a.fora_da_revisao(segredos)]
    diff, enviados, fora = cortar([a for a in revisados if not a.fora_da_revisao(segredos)], limite)
    return Preparo(
        branch=ref.removeprefix("origin/"),
        ignoradas=[nome.removeprefix("origin/") for nome in ignoradas],
        head=head, merge_base=merge_base, modo=modo, base_incremento=base_incremento,
        diff=diff, enviados=enviados, fora=fora, removidos=removidos,
        mapa=mapa_da_branch(branch_inteira, fora, segredos),
    )


def base_de_branch_mesclada(git: Git, head: str) -> str | None:
    merges = git("rev-list", "--ancestry-path", "--merges", f"{head}..origin/master").split()
    for merge in reversed(merges):
        if git.codigo("merge-base", "--is-ancestor", head, f"{merge}^1") != 0:
            return git("merge-base", f"{merge}^1", head).strip()
    return None


def limpar_worktree(git: Git, caminho: str) -> None:
    if os.path.exists(caminho):
        git.codigo("worktree", "remove", "--force", caminho)
        shutil.rmtree(caminho, ignore_errors=True)
    git("worktree", "prune")


def _remover_config(destino: str) -> None:
    if os.path.islink(destino) or not os.path.isdir(destino):
        os.unlink(destino)
    else:
        shutil.rmtree(destino)


def limpar_config_da_branch(caminho: str) -> None:
    for raiz, pastas, arquivos in os.walk(caminho):
        for nome in [n for n in pastas if n == PASTA_CONFIG_AGENTE or n in ARQUIVOS_CONFIG_AGENTE]:
            _remover_config(os.path.join(raiz, nome))
            pastas.remove(nome)
        for nome in arquivos:
            if nome in ARQUIVOS_CONFIG_AGENTE or nome == PASTA_CONFIG_AGENTE:
                _remover_config(os.path.join(raiz, nome))


def copiar_config_do_master(git: Git, caminho: str) -> None:
    entradas = git("ls-tree", "-r", "-z", "origin/master", "--", "CLAUDE.md", PASTA_CONFIG_AGENTE)
    for entrada in filter(None, entradas.split("\0")):
        meta, _, relativo = entrada.partition("\t")
        modo, _, sha = meta.split()
        if modo not in ("100644", "100755"):
            continue
        destino = os.path.join(caminho, relativo)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with open(destino, "wb") as arquivo:
            arquivo.write(git.bytes("cat-file", "blob", sha))
        if modo == "100755":
            os.chmod(destino, 0o755)


def remover_segredos(caminho: str, segredos: tuple[str, ...]) -> None:
    for raiz, _, arquivos in os.walk(caminho):
        for nome in arquivos:
            destino = os.path.join(raiz, nome)
            if eh_segredo(os.path.relpath(destino, caminho).replace(os.sep, "/"), segredos):
                os.unlink(destino)


def preparar_worktree_do_agente(git: Git, caminho: str, segredos: tuple[str, ...]) -> None:
    limpar_config_da_branch(caminho)
    copiar_config_do_master(git, caminho)
    remover_segredos(caminho, segredos)


@contextmanager
def worktree(git: Git, head: str, caminho: str | None = None, segredos: tuple[str, ...] = ()):
    caminho = caminho or locais().dir_worktree
    limpar_worktree(git, caminho)
    git("worktree", "add", "--detach", caminho, head)
    try:
        preparar_worktree_do_agente(git, caminho, segredos)
        yield caminho
    finally:
        limpar_worktree(git, caminho)
