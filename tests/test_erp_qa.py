import pytest

from revisor_ia import erp_qa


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
