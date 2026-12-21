import textwrap
from pathlib import Path

import pytest

from calistenia import violacoes, violacoes_do_arquivo

RAIZ = Path(__file__).resolve().parent.parent
MODULOS_MIGRADOS = ("tests/calistenia.py",)


def _codigo(texto: str) -> str:
    return textwrap.dedent(texto)


def _funcao_de(linhas: int) -> str:
    return "def funcao():\n" + "    valor = 1\n" * (linhas - 1)


def _classe_de(linhas: int) -> str:
    return "class Classe:\n" + "    VALOR = 1\n" * (linhas - 1)


def _regras(codigo: str) -> list[str]:
    return [violacao.regra for violacao in violacoes(codigo)]


def test_funcao_de_15_linhas_passa():
    assert violacoes(_funcao_de(15)) == []


def test_funcao_de_16_linhas_acusa():
    assert _regras(_funcao_de(16)) == ["função funcao com 16 linhas"]


def test_classe_de_50_linhas_passa():
    assert violacoes(_classe_de(50)) == []


def test_classe_de_51_linhas_acusa():
    assert _regras(_classe_de(51)) == ["classe Classe com 51 linhas"]


@pytest.mark.parametrize("bloco", [
    "if a:\n        pass\n    else:\n        pass",
    "if a:\n        pass\n    elif b:\n        pass",
    "for item in itens:\n        pass\n    else:\n        pass",
    "while a:\n        pass\n    else:\n        pass",
    "try:\n        pass\n    except Exception:\n        pass\n    else:\n        pass",
])
def test_else_acusa(bloco):
    assert "else" in _regras(f"def funcao():\n    {bloco}\n")


def test_ternario_nao_conta_como_else():
    assert violacoes("def funcao(a):\n    return 1 if a else 2\n") == []


def test_bloco_dentro_de_bloco_acusa():
    codigo = _codigo("""
        def funcao(itens):
            for item in itens:
                if item:
                    return item
    """)
    assert _regras(codigo) == ["função funcao com mais de um nível de indentação"]


def test_blocos_em_sequencia_passam():
    codigo = _codigo("""
        def funcao(a, b):
            if a:
                return 1
            with abrir() as arquivo:
                arquivo.ler()
            try:
                b()
            except ValueError:
                return 2
    """)
    assert violacoes(codigo) == []


def test_funcao_aninhada_conta_a_parte():
    codigo = _codigo("""
        def externa(itens):
            def interna(item):
                if item:
                    return item
            return [interna(item) for item in itens]
    """)
    assert violacoes(codigo) == []


def test_tres_atributos_de_instancia_acusam():
    codigo = _codigo("""
        class Servico:
            def __init__(self, a, b, c):
                self.a = a
                self.b = b
                self.c = c
    """)
    assert _regras(codigo) == ["classe Servico com 3 atributos: a, b, c"]


def test_dois_atributos_de_instancia_passam():
    codigo = _codigo("""
        class Servico:
            def __init__(self, a, b):
                self.a = a
                self.b = b
    """)
    assert violacoes(codigo) == []


def test_dataclass_frozen_fica_fora_do_limite_de_atributos():
    codigo = _codigo("""
        @dataclass(frozen=True)
        class Registro:
            a: int
            b: int
            c: int
    """)
    assert violacoes(codigo) == []


def test_dataclass_mutavel_entra_no_limite_de_atributos():
    codigo = _codigo("""
        @dataclass
        class Registro:
            a: int
            b: int
            c: int
    """)
    assert _regras(codigo) == ["classe Registro com 3 atributos: a, b, c"]


@pytest.mark.parametrize("modulo", MODULOS_MIGRADOS)
def test_modulo_migrado_segue_as_regras(modulo):
    assert violacoes_do_arquivo(RAIZ / modulo) == []
