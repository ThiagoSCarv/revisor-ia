import textwrap
from pathlib import Path

import pytest

from calistenia import violacoes, violacoes_do_arquivo

RAIZ = Path(__file__).resolve().parent.parent
MODULOS_MIGRADOS = (
    "tests/calistenia.py",
    "revisor_ia/constantes.py",
    "revisor_ia/dominio.py",
    "revisor_ia/modelos.py",
    "revisor_ia/util.py",
    "revisor_ia/erros.py",
    "revisor_ia/resposta.py",
    "revisor_ia/agente.py",
    "revisor_ia/revisor.py",
    "revisor_ia/verificador.py",
    "revisor_ia/git.py",
    "revisor_ia/segredos.py",
    "revisor_ia/branch.py",
    "revisor_ia/diff.py",
    "revisor_ia/worktree.py",
    "revisor_ia/preparador.py",
    "revisor_ia/adf.py",
    "revisor_ia/conexao.py",
    "revisor_ia/jira.py",
    "revisor_ia/credenciais.py",
    "revisor_ia/contexto.py",
    "revisor_ia/anexo.py",
    "revisor_ia/anexo_pdf.py",
    "revisor_ia/anexo_publicado.py",
    "revisor_ia/midia.py",
    "revisor_ia/anexo_da_revisao.py",
    "revisor_ia/capa.py",
    "revisor_ia/folha.py",
    "revisor_ia/texto_do_cliente.py",
    "revisor_ia/redator.py",
    "revisor_ia/conferencia_do_texto.py",
    "revisor_ia/pdfs.py",
    "revisor_ia/passagem_do_pdf.py",
    "revisor_ia/emissao_do_pdf.py",
    "revisor_ia/montagem_do_pdf.py",
    "revisor_ia/frases.py",
    "revisor_ia/corpo.py",
    "revisor_ia/comentario.py",
    "revisor_ia/comentario_curto.py",
    "revisor_ia/material.py",
    "revisor_ia/canal.py",
    "revisor_ia/publicador.py",
    "revisor_ia/esquema.py",
    "revisor_ia/historico.py",
    "revisor_ia/revisoes.py",
    "revisor_ia/tentativas.py",
    "revisor_ia/limites.py",
    "revisor_ia/avaliacoes.py",
    "revisor_ia/resumo.py",
    "revisor_ia/vigia.py",
    "revisor_ia/config.py",
    "revisor_ia/trava.py",
    "revisor_ia/bloqueio.py",
    "revisor_ia/avisos.py",
    "revisor_ia/passagem.py",
    "revisor_ia/analise.py",
    "revisor_ia/parecer.py",
    "revisor_ia/revisao_do_chamado.py",
    "revisor_ia/atendimento.py",
    "revisor_ia/ciclo.py",
    "revisor_ia/composicao.py",
    "revisor_ia/__main__.py",
    "revisor_ia/laudo.py",
    "revisor_ia/calibragem.py",
    "revisor_ia/calibrar.py",
    "revisor_ia/relatorio.py",
    "revisor_ia/prompt.py",
    "revisor_ia/__init__.py",
    "painel/__init__.py",
    "painel/__main__.py",
    "painel/configuracao.py",
    "painel/fontes.py",
    "painel/laudo.py",
    "painel/leitura.py",
    "painel/limite.py",
    "painel/quadro.py",
    "painel/semana.py",
    "painel/servidor.py",
)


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


def test_classe_aninhada_nao_soma_na_externa():
    codigo = _codigo("""
        class Externa:
            def __init__(self):
                self.a = 1

            class Interna:
                def __init__(self):
                    self.b = 1
                    self.c = 2
    """)
    assert violacoes(codigo) == []


def test_desempacotamento_conta_cada_atributo():
    codigo = _codigo("""
        class A:
            def __init__(self):
                self.a, self.b, self.c = 1, 2, 3
    """)
    assert _regras(codigo) == ["classe A com 3 atributos: a, b, c"]


def test_atributo_atribuido_fora_do_init_conta():
    codigo = _codigo("""
        class A:
            def __init__(self):
                self.a = 1
                self.b = 2

            def mudar(self):
                self.c = 3
    """)
    assert _regras(codigo) == ["classe A com 3 atributos: a, b, c"]


def test_atribuicao_em_for_e_with_conta():
    codigo = _codigo("""
        class A:
            def __init__(self, itens):
                self.a = 1
                for self.b in itens:
                    pass
                with abrir() as self.c:
                    pass
    """)
    assert _regras(codigo) == ["classe A com 3 atributos: a, b, c"]


@pytest.mark.parametrize("anotacao", ["ClassVar[int]", "typing.ClassVar[int]", "ClassVar"])
def test_classvar_nao_conta(anotacao):
    codigo = _codigo(f"""
        class A:
            LIMITE: {anotacao} = 3

            def __init__(self):
                self.a = 1
                self.b = 2
    """)
    assert violacoes(codigo) == []


def test_classvar_em_dataclass_nao_conta():
    codigo = _codigo("""
        @dataclass
        class Registro:
            X: ClassVar[int] = 1
            Y: typing.ClassVar[int] = 1
            a: int
            b: int
    """)
    assert violacoes(codigo) == []


def test_classvar_em_dataclass_fica_fora_da_contagem_que_acusa():
    codigo = _codigo("""
        @dataclass
        class Registro:
            X: ClassVar[int] = 1
            a: int
            b: int
            c: int
    """)
    assert _regras(codigo) == ["classe Registro com 3 atributos: a, b, c"]


def test_leitura_de_self_nao_conta():
    codigo = _codigo("""
        class A:
            def __init__(self):
                self.a = 1
                self.b = 2

            def m(self):
                return self.c + self.d
    """)
    assert violacoes(codigo) == []


def test_dataclasses_dataclass_mutavel_acusa():
    codigo = _codigo("""
        @dataclasses.dataclass
        class Registro:
            a: int
            b: int
            c: int
    """)
    assert _regras(codigo) == ["classe Registro com 3 atributos: a, b, c"]


def test_campo_anotado_fora_de_dataclass_e_atributo_de_classe():
    codigo = _codigo("""
        class A:
            LIMITE: int = 3

            def __init__(self):
                self.a = 1
                self.b = 2
    """)
    assert violacoes(codigo) == []


def test_dataclass_frozen_com_conversoes_e_dunders_passa():
    codigo = _codigo("""
        @dataclass(frozen=True)
        class Registro:
            a: int
            b: int
            c: int

            def __str__(self):
                return "registro"

            def para_dict(self):
                return {}

            @classmethod
            def de_dict(cls, dados):
                return cls(**dados)
    """)
    assert violacoes(codigo) == []


def test_dataclass_frozen_com_comportamento_acusa():
    codigo = _codigo("""
        @dataclass(frozen=True)
        class Registro:
            a: int
            b: int
            c: int

            def executar(self):
                return self.a
    """)
    assert _regras(codigo) == ["classe Registro com 3 atributos: a, b, c"]


def test_dataclasses_dataclass_frozen_passa():
    codigo = _codigo("""
        @dataclasses.dataclass(frozen=True)
        class Registro:
            a: int
            b: int
            c: int
    """)
    assert violacoes(codigo) == []


@pytest.mark.parametrize("decorador", ["@dataclass(frozen=False)", "@dataclass(eq=True)"])
def test_dataclass_sem_frozen_verdadeiro_acusa(decorador):
    codigo = _codigo(f"""
        {decorador}
        class Registro:
            a: int
            b: int
            c: int
    """)
    assert _regras(codigo) == ["classe Registro com 3 atributos: a, b, c"]


@pytest.mark.parametrize("bloco", [
    "while a:\n        if b:\n            pass",
    "with abrir():\n        if b:\n            pass",
    "try:\n        pass\n    except Exception:\n        if b:\n            pass",
    "try:\n        pass\n    finally:\n        if b:\n            pass",
    "match a:\n        case 1:\n            if b:\n                pass",
])
def test_bloco_aninhado_em_cada_tipo_de_bloco_acusa(bloco):
    codigo = f"def funcao(a, b):\n    {bloco}\n"
    assert _regras(codigo) == ["função funcao com mais de um nível de indentação"]


def test_bloco_aninhado_em_funcao_assincrona_acusa():
    codigo = _codigo("""
        async def funcao(itens):
            for item in itens:
                if item:
                    pass
    """)
    assert _regras(codigo) == ["função funcao com mais de um nível de indentação"]


def test_bloco_aninhado_em_metodo_acusa():
    codigo = _codigo("""
        class A:
            def metodo(self, itens):
                for item in itens:
                    if item:
                        pass
    """)
    assert _regras(codigo) == ["função metodo com mais de um nível de indentação"]


def test_funcao_assincrona_de_16_linhas_acusa_o_tamanho():
    assert _regras(_funcao_de(16).replace("def", "async def", 1)) == ["função funcao com 16 linhas"]


def test_decorador_nao_conta_no_tamanho():
    codigo = "@um\n@outro\n" + _funcao_de(15)
    assert violacoes(codigo) == []


def test_todo_modulo_do_pacote_segue_a_regua():
    do_pacote = {f"{pacote}/{arquivo.name}" for pacote in ("revisor_ia", "painel")
                 for arquivo in (RAIZ / pacote).glob("*.py")}
    assert do_pacote == set(MODULOS_MIGRADOS) - {"tests/calistenia.py"}


@pytest.mark.parametrize("modulo", MODULOS_MIGRADOS)
def test_modulo_migrado_segue_as_regras(modulo):
    assert violacoes_do_arquivo(RAIZ / modulo) == []
