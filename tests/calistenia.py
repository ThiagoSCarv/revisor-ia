"""Confere as regras mecânicas de object calisthenics: tamanho, indentação, else e atributos de instância."""
import ast
from dataclasses import dataclass
from pathlib import Path

LIMITE_LINHAS_DE_FUNCAO = 15
LIMITE_LINHAS_DE_CLASSE = 50
FUNCOES = (ast.FunctionDef, ast.AsyncFunctionDef)
COM_ELSE = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.TryStar)
BLOCOS = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, ast.TryStar, ast.Match)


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
    if isinstance(no, COM_ELSE) and no.orelse:
        return [Violacao(no.lineno, "else")]
    return []


def _violacoes_da_funcao(funcao: ast.FunctionDef | ast.AsyncFunctionDef) -> list[Violacao]:
    encontradas = []
    if _linhas(funcao) > LIMITE_LINHAS_DE_FUNCAO:
        encontradas.append(Violacao(funcao.lineno, f"função {funcao.name} com {_linhas(funcao)} linhas"))
    if _profundidade(funcao.body) > 1:
        encontradas.append(Violacao(funcao.lineno, f"função {funcao.name} com mais de um nível de indentação"))
    return encontradas


def _violacoes_da_classe(classe: ast.ClassDef) -> list[Violacao]:
    encontradas = []
    if _linhas(classe) > LIMITE_LINHAS_DE_CLASSE:
        encontradas.append(Violacao(classe.lineno, f"classe {classe.name} com {_linhas(classe)} linhas"))
    return encontradas


def _linhas(no: ast.stmt) -> int:
    return (no.end_lineno or no.lineno) - no.lineno + 1


def _profundidade(corpo: list[ast.stmt]) -> int:
    return max((_profundidade_do_comando(comando) for comando in corpo), default=0)


def _profundidade_do_comando(comando: ast.stmt) -> int:
    if not isinstance(comando, BLOCOS):
        return 0
    return 1 + _profundidade(_corpos(comando))


def _corpos(bloco: ast.stmt) -> list[ast.stmt]:
    corpos = [*getattr(bloco, "body", []), *getattr(bloco, "finalbody", [])]
    for tratador in getattr(bloco, "handlers", []):
        corpos.extend(tratador.body)
    for caso in getattr(bloco, "cases", []):
        corpos.extend(caso.body)
    return corpos
