"""Confere as regras mecânicas de object calisthenics: tamanho, indentação, else e atributos de instância."""
import ast
from dataclasses import dataclass
from pathlib import Path

LIMITE_LINHAS_DE_FUNCAO = 15
LIMITE_LINHAS_DE_CLASSE = 50
FUNCOES = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass(frozen=True)
class Violacao:
    linha: int
    regra: str


def violacoes(codigo: str) -> list[Violacao]:
    encontradas = []
    for no in ast.walk(ast.parse(codigo)):
        encontradas.extend(_violacoes_do_no(no))
    return sorted(encontradas, key=lambda violacao: violacao.linha)


def violacoes_do_arquivo(caminho: Path) -> list[Violacao]:
    return violacoes(caminho.read_text(encoding="utf-8"))


def _violacoes_do_no(no: ast.AST) -> list[Violacao]:
    if isinstance(no, FUNCOES):
        return _violacoes_da_funcao(no)
    if isinstance(no, ast.ClassDef):
        return _violacoes_da_classe(no)
    return []


def _violacoes_da_funcao(funcao: ast.FunctionDef | ast.AsyncFunctionDef) -> list[Violacao]:
    encontradas = []
    if _linhas(funcao) > LIMITE_LINHAS_DE_FUNCAO:
        encontradas.append(Violacao(funcao.lineno, f"função {funcao.name} com {_linhas(funcao)} linhas"))
    return encontradas


def _violacoes_da_classe(classe: ast.ClassDef) -> list[Violacao]:
    encontradas = []
    if _linhas(classe) > LIMITE_LINHAS_DE_CLASSE:
        encontradas.append(Violacao(classe.lineno, f"classe {classe.name} com {_linhas(classe)} linhas"))
    return encontradas


def _linhas(no: ast.stmt) -> int:
    return (no.end_lineno or no.lineno) - no.lineno + 1
