from functools import partial

from conftest import config_qa, config_teste
from test_preparar_banco import _BancoFalso

from revisor_ia.banco import Banco
from revisor_ia.devolucao_pendente import PendenciaDaRodada, devolucao_do_ciclo, devolver_pendentes
from revisor_ia.migracao import AnaliseMigracao
from revisor_ia.modelos import DevolucaoPendente
from revisor_ia.preparar_banco import PreparoBanco
from revisor_ia.vigia import Pendente

PENDENTE = Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300")
DEVOLUCAO = DevolucaoPendente(PENDENTE.chave, PENDENTE.data_transicao, "206.1", ("206.2",), "206.1")


def _preparo(versao_inicial="206.1"):
    return PreparoBanco(AnaliseMigracao("206.1", ["206.2"], None, ""), versao_inicial=versao_inicial)


def test_pendencia_da_rodada_anota_e_esquece_no_banco():
    banco = Banco(":memory:")
    pendencia = PendenciaDaRodada(banco, PENDENTE)
    pendencia.anotar(_preparo())
    assert banco.devolucoes_pendentes() == [DEVOLUCAO]
    pendencia.esquecer()
    assert banco.devolucoes_pendentes() == []


def test_sem_versao_inicial_nada_e_anotado():
    banco = Banco(":memory:")
    PendenciaDaRodada(banco, PENDENTE).anotar(_preparo(versao_inicial=None))
    assert banco.devolucoes_pendentes() == []


def test_devolve_a_pendente_e_esquece_a_anotacao():
    banco = Banco(":memory:")
    banco.anotar_devolucao(DEVOLUCAO)
    banco_erp = _BancoFalso(["206.0", "206.1", "206.2"])
    devolver_pendentes(banco, banco_erp)
    assert [linha.versao for linha in banco_erp.linhas] == ["206.0", "206.1"]
    assert banco.devolucoes_pendentes() == []


def test_devolucao_que_falha_fica_anotada_para_o_proximo_ciclo(caplog):
    banco = Banco(":memory:")
    banco.anotar_devolucao(DEVOLUCAO)
    devolver_pendentes(banco, _BancoFalso(["206.1", "206.2"], falhar_leitura=True))
    assert banco.devolucoes_pendentes() == [DEVOLUCAO]
    assert "NÃO voltou para a versão da master" in caplog.text


def test_sem_o_teste_de_usuario_o_ciclo_nem_olha_o_banco_do_erp():
    banco = Banco(":memory:")
    banco.anotar_devolucao(DEVOLUCAO)
    devolucao_do_ciclo(config_teste(), banco)()
    assert banco.devolucoes_pendentes() == [DEVOLUCAO]


def test_com_o_teste_de_usuario_o_ciclo_devolve_pelo_banco_do_erp():
    banco = Banco(":memory:")
    devolver = devolucao_do_ciclo(config_qa(), banco)
    assert isinstance(devolver, partial) and devolver.func is devolver_pendentes and devolver.args[0] is banco
