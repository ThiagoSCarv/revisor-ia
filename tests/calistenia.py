"""Confere as regras mecânicas de object calisthenics: tamanho, indentação, else e atributos de instância.

Limitações: o verificador reconhece `dataclass` pelo nome (`dataclass` ou `dataclasses.dataclass`, sem alias),
aceita só `frozen=True` literal e conta os atributos de instância pelo nome `self`.
"""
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
    return _atributos_de_self(classe) | _campos_de_dataclass(classe)


def _atributos_de_self(classe: ast.ClassDef) -> set[str]:
    metodos = [no for no in classe.body if isinstance(no, FUNCOES)]
    return {no.attr for metodo in metodos for no in ast.walk(metodo) if _grava_em_self(no)}


def _grava_em_self(no: ast.AST) -> TypeGuard[ast.Attribute]:
    if not isinstance(no, ast.Attribute) or not isinstance(no.ctx, ast.Store):
        return False
    return isinstance(no.value, ast.Name) and no.value.id == "self"


def _campos_de_dataclass(classe: ast.ClassDef) -> set[str]:
    if not _eh_dataclass(classe):
        return set()
    campos = [no for no in classe.body if isinstance(no, ast.AnnAssign)]
    nomeados = [campo for campo in campos if isinstance(campo.target, ast.Name)]
    return {_nome(campo.target) for campo in nomeados if not _eh_classvar(campo.annotation)}


def _eh_classvar(anotacao: ast.expr) -> bool:
    alvo = anotacao.value if isinstance(anotacao, ast.Subscript) else anotacao
    return _nome(alvo) == "ClassVar"


def _eh_dataclass(classe: ast.ClassDef) -> bool:
    chamados = [decorador.func if isinstance(decorador, ast.Call) else decorador for decorador in classe.decorator_list]
    return any(_nome(chamado) == "dataclass" for chamado in chamados)


def _registro_imutavel(classe: ast.ClassDef) -> bool:
    frozen = any(_eh_dataclass_frozen(decorador) for decorador in classe.decorator_list)
    return frozen and all(_eh_conversao(no.name) for no in classe.body if isinstance(no, FUNCOES))


def _eh_conversao(nome: str) -> bool:
    return (nome.startswith("__") and nome.endswith("__")) or nome.startswith(("de_", "para_"))


def _eh_dataclass_frozen(decorador: ast.expr) -> bool:
    if not isinstance(decorador, ast.Call) or _nome(decorador.func) != "dataclass":
        return False
    return any(_eh_frozen_verdadeiro(argumento) for argumento in decorador.keywords)


def _eh_frozen_verdadeiro(argumento: ast.keyword) -> bool:
    return argumento.arg == "frozen" and isinstance(argumento.value, ast.Constant) and argumento.value.value is True


def _nome(expressao: ast.expr) -> str:
    return getattr(expressao, "id", getattr(expressao, "attr", ""))
