from conftest import achado, saida_revisao
from revisor_ia.avaliacoes import Avaliacoes
from revisor_ia.esquema import abrir
from revisor_ia.modelos import RegistroRevisao
from revisor_ia.revisoes import Revisoes


def test_reavaliar_troca_a_avaliacao_do_grave():
    conexao = abrir(":memory:")
    revisao = Revisoes(conexao).registrar(
        RegistroRevisao("PROJ-1", "d1", "devolvido", saida=saida_revisao([achado("grave")])))
    avaliacoes = Avaliacoes(conexao)
    vistas = [avaliacoes.graves()[0]["certo"]]
    for certo in (True, False):
        avaliacoes.registrar(revisao, 0, certo)
        vistas.append(avaliacoes.graves()[0]["certo"])
    assert vistas == [None, True, False]


def test_grave_repetido_usa_a_avaliacao_da_revisao_mais_antiga():
    conexao = abrir(":memory:")
    revisoes, avaliacoes = Revisoes(conexao), Avaliacoes(conexao)
    primeira, segunda = (revisoes.registrar(RegistroRevisao("PROJ-1", data, "devolvido",
                                                            saida=saida_revisao([achado("grave")])))
                         for data in ("d1", "d2"))
    avaliacoes.registrar(segunda, 0, True)
    assert [(grave["revisao_id"], grave["certo"]) for grave in avaliacoes.graves()] == [(primeira, None)]


def test_mesmo_problema_em_dois_arquivos_sao_dois_graves():
    conexao = abrir(":memory:")
    graves = [achado("grave", arquivo=arquivo) for arquivo in ("src/A.java", "src/B.java")]
    Revisoes(conexao).registrar(RegistroRevisao("PROJ-1", "d1", "devolvido", saida=saida_revisao(graves)))
    assert [grave["achado"] for grave in Avaliacoes(conexao).graves()] == graves
