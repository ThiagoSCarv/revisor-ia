"""Confere as regras mecânicas de object calisthenics: tamanho, indentação, else e atributos de instância."""
import ast
from dataclasses import dataclass
from pathlib import Path
from typing import TypeGuard

LIMITE_LINHAS_DE_FUNCAO = 15
LIMITE_LINHAS_DE_CLASSE = 50
LIMITE_ATRIBUTOS_DE_INSTANCIA = 2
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
    atributos = _atributos_de_instancia(classe)
    if len(atributos) > LIMITE_ATRIBUTOS_DE_INSTANCIA and not _registro_imutavel(classe):
        nomes = ", ".join(sorted(atributos))
        encontradas.append(Violacao(classe.lineno, f"classe {classe.name} com {len(atributos)} atributos: {nomes}"))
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


def _atributos_de_instancia(classe: ast.ClassDef) -> set[str]:
    em_self = {alvo.attr for no in ast.walk(classe) for alvo in _alvos(no) if _eh_de_self(alvo)}
    campos = {no.target.id for no in classe.body if isinstance(no, ast.AnnAssign) and isinstance(no.target, ast.Name)}
    return em_self | campos


def _alvos(no: ast.AST) -> list[ast.expr]:
    if isinstance(no, ast.Assign):
        return no.targets
    if isinstance(no, (ast.AnnAssign, ast.AugAssign)):
        return [no.target]
    return []


def _eh_de_self(alvo: ast.expr) -> TypeGuard[ast.Attribute]:
    return isinstance(alvo, ast.Attribute) and isinstance(alvo.value, ast.Name) and alvo.value.id == "self"


def _registro_imutavel(classe: ast.ClassDef) -> bool:
    return any(_eh_dataclass_frozen(decorador) for decorador in classe.decorator_list)


def _eh_dataclass_frozen(decorador: ast.expr) -> bool:
    if not isinstance(decorador, ast.Call) or _nome(decorador.func) != "dataclass":
        return False
    return any(_eh_frozen_verdadeiro(argumento) for argumento in decorador.keywords)


def _eh_frozen_verdadeiro(argumento: ast.keyword) -> bool:
    return argumento.arg == "frozen" and isinstance(argumento.value, ast.Constant) and argumento.value.value is True


def _nome(expressao: ast.expr) -> str:
    return getattr(expressao, "id", getattr(expressao, "attr", ""))
