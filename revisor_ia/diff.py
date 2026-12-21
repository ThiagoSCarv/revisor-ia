"""O diff da branch: lê os arquivos do `git diff`, separa os que ficam fora, corta no limite e faz o mapa."""
import os
import re
from dataclasses import dataclass

from .git import ErroGit, Git
from .segredos import Segredos

NOMES_FORA_DA_REVISAO = {"package-lock.json", "bun.lock", "cidades.txt"}
EXTENSOES_FORA_DA_REVISAO = (".jasper",)
OPCOES_DIFF = ("--no-renames", "--no-ext-diff", "--no-color")
MARCA_BINARIO = "-"
MARCA_FORA = "  [fora do diff enviado: leia com Read]"
MARCA_FORA_DA_REVISAO = " [fora da revisão: binário ou gerado]"


@dataclass(frozen=True)
class ArquivoDiff:
    caminho: str
    adicionadas: str
    removidas: str
    texto: str


@dataclass(frozen=True)
class Corte:
    diff: str
    enviados: list[str]
    fora: list[str]


class FiltroDaRevisao:
    def __init__(self, segredos: Segredos):
        self._segredos = segredos

    def deixa_de_fora(self, arquivo: ArquivoDiff) -> bool:
        nome = os.path.basename(arquivo.caminho)
        return (arquivo.adicionadas == MARCA_BINARIO or self._segredos.cobre(arquivo.caminho)
                or nome in NOMES_FORA_DA_REVISAO or nome.endswith(EXTENSOES_FORA_DA_REVISAO))


@dataclass(frozen=True)
class ArquivosDoDiff:
    itens: tuple[ArquivoDiff, ...]

    def fora_da_revisao(self, filtro: FiltroDaRevisao) -> list[str]:
        return [arquivo.caminho for arquivo in self.itens if filtro.deixa_de_fora(arquivo)]

    def revisaveis(self, filtro: FiltroDaRevisao) -> "ArquivosDoDiff":
        return ArquivosDoDiff(tuple(arquivo for arquivo in self.itens if not filtro.deixa_de_fora(arquivo)))

    def cortados(self, limite: int) -> Corte:
        cabem: list[ArquivoDiff] = []
        for arquivo in self.itens:
            cabem.extend(_se_couber(arquivo, cabem, limite))
        enviados = [arquivo.caminho for arquivo in cabem]
        entraram = {id(arquivo) for arquivo in cabem}
        fora = [arquivo.caminho for arquivo in self.itens if id(arquivo) not in entraram]
        return Corte("".join(arquivo.texto for arquivo in cabem), enviados, fora)

    def mapa(self, fora: list[str], filtro: FiltroDaRevisao) -> str:
        de_fora = set(fora)
        return "\n".join(f"{arquivo.caminho} | +{arquivo.adicionadas} -{arquivo.removidas}"
                         f"{_marca(arquivo, de_fora, filtro)}" for arquivo in self.itens)


class DiffDaBranch:
    def __init__(self, git: Git):
        self._git = git

    def arquivos(self, intervalo: str) -> ArquivosDoDiff:
        numstat = self._git("diff", *OPCOES_DIFF, "--numstat", "-z", intervalo)
        estatisticas = [estatistica for estatistica in numstat.split("\0") if estatistica]
        blocos = _blocos(self._git("diff", *OPCOES_DIFF, intervalo))
        if len(blocos) != len(estatisticas):
            raise ErroGit(f"diff com {len(blocos)} arquivos e numstat com {len(estatisticas)} em {intervalo}")
        return ArquivosDoDiff(tuple(_arquivo(estatistica, bloco)
                                    for estatistica, bloco in zip(estatisticas, blocos, strict=True)))


def _se_couber(arquivo: ArquivoDiff, cabem: list[ArquivoDiff], limite: int) -> list[ArquivoDiff]:
    ocupado = sum(len(cabe.texto) for cabe in cabem)
    return [arquivo] if ocupado + len(arquivo.texto) <= limite else []


def _marca(arquivo: ArquivoDiff, de_fora: set[str], filtro: FiltroDaRevisao) -> str:
    if filtro.deixa_de_fora(arquivo):
        return MARCA_FORA_DA_REVISAO
    return MARCA_FORA if arquivo.caminho in de_fora else ""


def _blocos(texto: str) -> list[str]:
    blocos: list[str] = []
    for bloco in filter(None, re.split(r"(?m)^(?=diff --git )", texto)):
        _juntar(blocos, bloco)
    return blocos


def _juntar(blocos: list[str], bloco: str) -> None:
    if blocos and _cabecalho(blocos[-1]) == _cabecalho(bloco):
        blocos[-1] += bloco
        return
    blocos.append(bloco)


def _cabecalho(bloco: str) -> str:
    return bloco.partition("\n")[0]


def _arquivo(estatistica: str, bloco: str) -> ArquivoDiff:
    adicionadas, removidas, caminho = estatistica.split("\t", 2)
    return ArquivoDiff(caminho, adicionadas, removidas, bloco)
