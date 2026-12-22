from conftest import saida_revisao
from revisor_ia.constantes import Modo, Resultado
from revisor_ia.esquema import abrir
from revisor_ia.modelos import Metricas, RegistroRevisao
from revisor_ia.passagem import Passagem
from revisor_ia.preparador import Preparo
from revisor_ia.revisoes import Revisoes
from revisor_ia.tentativas import TentativasDoChamado
from revisor_ia.vigia import Pendente

PREPARO = Preparo("feature/PROJ-1", [], "h" * 40, "m" * 40, Modo.COMPLETA, None, "diff", ["a"], [], [], "mapa")


class RevisoesFalsas:
    def __init__(self):
        self.registros = []

    def registrar(self, registro):
        self.registros.append(registro)


def test_conclusao_sem_preparo_grava_so_a_chave_a_data_e_o_resultado(caplog):
    caplog.set_level("INFO")
    revisoes = RevisoesFalsas()
    Passagem(revisoes, Pendente("PROJ-1", "d1")).concluir(Resultado.SEM_BRANCH)
    assert revisoes.registros == [RegistroRevisao("PROJ-1", "d1", "sem_branch")]
    assert caplog.messages == ["PROJ-1: sem_branch"]


def test_conclusao_depois_do_preparo_leva_a_branch_a_saida_e_as_metricas():
    revisoes, saida = RevisoesFalsas(), saida_revisao()
    passagem = Passagem(revisoes, Pendente("PROJ-1", "d1"))
    passagem.preparada(PREPARO)
    passagem.concluir(Resultado.OK, saida, Metricas(passos=3))
    assert revisoes.registros == [RegistroRevisao("PROJ-1", "d1", "ok", "feature/PROJ-1", "h" * 40, "m" * 40,
                                                  "completa", saida, Metricas(passos=3))]


def test_desistencia_esquece_o_preparo():
    revisoes = RevisoesFalsas()
    passagem = Passagem(revisoes, Pendente("PROJ-1", "d1"))
    passagem.preparada(PREPARO)
    passagem.desistir()
    assert revisoes.registros == [RegistroRevisao("PROJ-1", "d1", "erro_repetido")]


def test_anterior_e_a_ultima_base_do_mesmo_chamado():
    revisoes = Revisoes(abrir(":memory:"))
    assert Passagem(revisoes, Pendente("PROJ-1", "d2")).anterior() is None
    revisoes.registrar(RegistroRevisao("PROJ-1", "d1", "ok", commit="abc", saida=saida_revisao()))
    assert Passagem(revisoes, Pendente("PROJ-1", "d2")).anterior().commit == "abc"
    assert Passagem(revisoes, Pendente("PROJ-2", "d2")).anterior() is None


def test_falha_conta_pela_chave_e_pela_data_com_o_nome_do_erro():
    conexao = abrir(":memory:")
    tentativas, passagem = TentativasDoChamado(conexao), Passagem(RevisoesFalsas(), Pendente("PROJ-1", "d1"))
    assert [passagem.contar_falha(tentativas, ValueError("x")) for _ in range(2)] == [1, 2]
    assert Passagem(RevisoesFalsas(), Pendente("PROJ-1", "d2")).contar_falha(tentativas, KeyError("y")) == 1
    assert [linha["ultimo_erro"] for linha in conexao.execute("SELECT ultimo_erro FROM tentativas")] == \
           ["ValueError", "KeyError"]
