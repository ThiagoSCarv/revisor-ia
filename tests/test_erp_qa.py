import os

import pytest
from conftest import config_teste

from revisor_ia import erp_qa
from revisor_ia.vigia import Pendente

RODADA = erp_qa.NomeDaRodada.da_pendente(Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300"))


@pytest.mark.parametrize("sinal", [
    "[ERROR] Failed to execute goal on project erp: Could not resolve dependencies for project br.com:erp:war:1.0",
    "[ERROR] Could not transfer artifact br.com:lib:pom:2.1 from/to artifactory: status code: 401",
    "Caused by: java.net.ConnectException: Connection refused",
    "Caused by: java.net.UnknownHostException: artifactory.interno",
    "npm ERR! nospc ENOSPC: No space left on device, write",
])
def test_sinal_de_infra_no_log_e_infra(sinal):
    assert erp_qa.classificar_falha(f"linha antes\n{sinal}\nlinha depois") is erp_qa.Infra


@pytest.mark.parametrize("log", ["[ERROR] COMPILATION ERROR :\n[ERROR] A.java:[3,5] cannot find symbol", ""])
def test_sem_sinal_de_infra_a_culpa_e_da_branch(log):
    assert erp_qa.classificar_falha(log) is erp_qa.ErpNaoSubiu


def test_falha_guarda_o_log_inteiro_e_mostra_so_o_fim():
    log = "início " * 200 + "BUILD FAILURE"
    erro = erp_qa.ErpNaoSubiu(log)
    assert erro.log == log
    assert str(erro).endswith("BUILD FAILURE") and len(str(erro)) <= 500


def test_nome_da_rodada_vem_da_chave_e_da_data_da_transicao():
    assert RODADA.valor == "proj-1-20261214100000"
    assert RODADA.container() == "revisor-erp-proj-1-20261214100000"
    assert RODADA.rede() == "revisor-qa-proj-1-20261214100000"
    assert RODADA.pasta_do_erp("/b/trabalho") == os.path.join("/b/trabalho", "qa", "proj-1-20261214100000", "erp")


@pytest.mark.parametrize("valor", ["", "PROJ-1", "proj 1", "../proj-1", "-proj-1", "proj_1"])
def test_nome_da_rodada_fora_do_padrao_e_recusado(valor):
    with pytest.raises(ValueError, match="nome de rodada"):
        erp_qa.NomeDaRodada(valor)


def test_urls_do_erp_dentro_da_rede_e_no_host():
    assert erp_qa.urls_do_erp(config_teste()) == erp_qa.UrlsDoErp(interna="http://erp:8080",
                                                                   externa="http://127.0.0.1:8090")
    assert erp_qa.urls_do_erp(config_teste(porta_erp_qa=8191)).externa == "http://127.0.0.1:8191"
