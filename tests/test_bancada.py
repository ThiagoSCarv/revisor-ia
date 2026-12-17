import os
import stat
from functools import partial
from pathlib import Path

import pytest
from conftest import PLANO_QA, ExecutarFalso, RepoTeste, SubirErpFalso, config_qa, resultado_cli
from test_migracao import atualizar_erp
from test_preparar_banco import _BancoFalso
from test_relatorio_qa import saida_teste

from revisor_ia import agente, erp_qa, novnc_qa, preparador
from revisor_ia.bancada import Bancada, Recursos, recursos_padrao
from revisor_ia.banco import Banco
from revisor_ia.banco_erp import BancoErp
from revisor_ia.config import locais
from revisor_ia.constantes import Etapa, GravidadeTeste
from revisor_ia.devolucao_pendente import PendenciaDaRodada
from revisor_ia.erp_qa import ErpNaoSubiu, Infra
from revisor_ia.migracao import ARQUIVO_ATUALIZAR_ERP
from revisor_ia.modelos import Chamado
from revisor_ia.rodada import Rodada
from revisor_ia.sessoes_qa import Executores, nada
from revisor_ia.vigia import Pendente

PENDENTE = Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300")
RODADA = erp_qa.NomeDaRodada.da_pendente(PENDENTE)
IDEMPOTENTE = {"idempotente": True, "mysql_e_oracle": True, "motivos": []}
FALHA = resultado_cli(subtype="error_during_execution", is_error=True, result="quebrou")


class Observado(ExecutarFalso):
    """Um `ExecutarFalso` que anota, a cada sessão, se o ERP estava no ar e se o plano já estava gravado."""

    def __init__(self, subir, pasta, *respostas):
        super().__init__(*respostas)
        self.subir = subir
        self.pasta = pasta
        self.vistos = []

    def __call__(self, comando, prompt, ambiente):
        self.vistos.append((self.subir.no_ar, (self.pasta / "plano.md").exists()))
        return super().__call__(comando, prompt, ambiente)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setenv("REVISOR_DIR_BASE", str(tmp_path / "base"))
    return RepoTeste(tmp_path)


def pasta_do_teste():
    return Path(RODADA.pasta_do_teste(locais().dir_trabalho))


def rodada_da_branch(repo, *versoes_novas):
    """A branch PROJ-1 com um arquivo novo e, se pedido, blocos novos no AtualizarErp a partir da 206.1."""
    if versoes_novas:
        repo.escrever(ARQUIVO_ATUALIZAR_ERP, atualizar_erp(("206.0", "206.1")))
        repo.commit("AtualizarErp da master")
    repo.branch("feature/PROJ-1")
    repo.escrever("src/B.java", "class B {}\n")
    pares = list(zip(("206.1", *versoes_novas), versoes_novas, strict=False))
    if versoes_novas:
        repo.escrever(ARQUIVO_ATUALIZAR_ERP, atualizar_erp(("206.0", "206.1"), *pares))
    repo.commit("PROJ-1")
    repo.master()
    repo.buscar()
    preparo = preparador.preparar(repo.git, "PROJ-1", None, segredos=())
    return Rodada(PENDENTE, Chamado("PROJ-1", "Cadastro", "Gravar o NCM."), preparo, None,
                  (Etapa.REVISAO, Etapa.TESTE_USUARIO))


def bancada(repo, executar, tester, subir, banco=None, **campos):
    executores = Executores(executar, tester)
    return Bancada(config_qa(**campos), Recursos(repo.git, banco or _BancoFalso(["206.1"]), executores, subir))


def test_planeja_sobe_o_erp_e_roda_os_testers_nessa_ordem(repo):
    rodada = rodada_da_branch(repo)
    subir = SubirErpFalso()
    pasta = pasta_do_teste()
    planejador = Observado(subir, pasta, resultado_cli(structured_output=PLANO_QA))
    tester = Observado(subir, pasta, *[resultado_cli(structured_output=saida_teste())] * 2)
    teste = bancada(repo, planejador, tester, subir).testar(rodada)
    assert planejador.vistos == [(False, False)]
    assert tester.vistos == [(True, True), (True, True)]
    assert subir.chamadas == [(rodada.preparo.head, RODADA)]
    assert [execucao.papel for execucao in teste.execucoes] == ["admin", "permissoes"]
    assert teste.perguntas == ("O NCM é obrigatório?",) and teste.pasta == pasta
    assert teste.metricas.custo_usd == pytest.approx(0.5)
    assert stat.S_IMODE(os.stat(pasta).st_mode) == 0o777
    assert not os.path.exists(locais().dir_worktree)


def test_sem_plano_o_erp_nem_sobe_e_os_testers_nao_rodam(repo):
    subir, tester = SubirErpFalso(), ExecutarFalso()
    teste = bancada(repo, ExecutarFalso(FALHA, FALHA, FALHA), tester, subir).testar(rodada_da_branch(repo))
    assert subir.chamadas == [] and tester.chamadas == []
    assert not teste.execucoes.completo() and not teste.execucoes.reprova()
    assert all(execucao.falha.startswith("não rodou: o planejador") for execucao in teste.execucoes)
    assert teste.perguntas == ()


def test_erp_que_nao_subiu_vira_achado_bloqueante_com_o_fim_do_log(repo, tmp_path):
    settings = tmp_path / "settings.xml"
    settings.write_text("<settings/>", encoding="utf-8")
    subir = SubirErpFalso(erro=ErpNaoSubiu("[ERROR] COMPILATION ERROR\nProduto.java:[10] cannot find symbol"))
    tester = ExecutarFalso()
    teste = bancada(repo, ExecutarFalso(resultado_cli(structured_output=PLANO_QA)), tester, subir,
                    maven_settings=str(settings)).testar(rodada_da_branch(repo))
    (erp,) = list(teste.execucoes)
    (achado,) = erp.saida["achados"]
    assert tester.chamadas == [] and teste.execucoes.reprova() and teste.execucoes.completo()
    assert erp.papel == "ERP" and achado["gravidade"] == GravidadeTeste.BLOQUEANTE
    assert "cannot find symbol" in achado["obtido"]


def test_log_do_erp_com_o_token_do_settings_nao_vai_para_o_achado(repo, tmp_path):
    settings = tmp_path / "settings.xml"
    settings.write_text("<settings><servers><server><password>token-artifactory-segredo</password></server>"
                        "</servers></settings>", encoding="utf-8")
    subir = SubirErpFalso(erro=ErpNaoSubiu("token-artifactory-segredo\n[ERROR] falhou"))
    teste = bancada(repo, ExecutarFalso(resultado_cli(structured_output=PLANO_QA)), ExecutarFalso(), subir,
                    maven_settings=str(settings)).testar(rodada_da_branch(repo))
    (erp,) = list(teste.execucoes)
    assert "token-artifactory-segredo" not in str(erp.saida)
    assert "senha do servidor 1 do settings.xml" in erp.saida["achados"][0]["obtido"]


def test_com_migracao_reseta_confere_a_versao_e_devolve_o_banco(repo):
    rodada = rodada_da_branch(repo, "206.2", "206.3")
    banco = _BancoFalso(["206.0", "206.1", "206.2"])
    subir = SubirErpFalso(ao_subir=lambda: banco.acrescentar("206.2"))
    planejador = ExecutarFalso(resultado_cli(structured_output=IDEMPOTENTE),
                               resultado_cli(structured_output=PLANO_QA))
    tester = ExecutarFalso(*[resultado_cli(structured_output=saida_teste())] * 2)
    teste = bancada(repo, planejador, tester, subir, banco).testar(rodada)
    assert agente.nome_do_container(planejador.chamadas[0][0]).endswith("-migracao-t1")
    assert teste.preparo_banco.resetou and [linha.versao for linha in teste.preparo_banco.excluidas_antes] == ["206.2"]
    assert any("206.3" in achado for achado in teste.preparo_banco.achados)
    assert [linha.versao for linha in banco.linhas] == ["206.0", "206.1"]
    assert teste.metricas.custo_usd == pytest.approx(1.0)


def test_a_devolucao_fica_anotada_enquanto_o_erp_esta_no_ar(repo):
    rodada = rodada_da_branch(repo, "206.2")
    banco = Banco(":memory:")
    vistas = []
    subir = SubirErpFalso(ao_subir=lambda: vistas.append(banco.devolucoes_pendentes()))
    planejador = ExecutarFalso(resultado_cli(structured_output=IDEMPOTENTE),
                               resultado_cli(structured_output=PLANO_QA))
    tester = ExecutarFalso(*[resultado_cli(structured_output=saida_teste())] * 2)
    recursos = Recursos(repo.git, _BancoFalso(["206.0", "206.1"]), Executores(planejador, tester), subir,
                        partial(PendenciaDaRodada, banco))
    Bancada(config_qa(), recursos).testar(rodada)
    (anotadas,) = vistas
    assert [(devolucao.chave, devolucao.versao_inicial) for devolucao in anotadas] == [("PROJ-1", "206.1")]
    assert banco.devolucoes_pendentes() == []


def test_infra_sobe_depois_de_devolver_o_banco_com_o_aviso_da_devolucao(repo):
    rodada = rodada_da_branch(repo, "206.2")
    banco = _BancoFalso(["206.0", "206.1"], erros=[None, RuntimeError("caiu")])
    subir = SubirErpFalso(erro=Infra("Could not transfer artifact"), ao_subir=lambda: banco.acrescentar("206.2"))
    planejador = ExecutarFalso(resultado_cli(structured_output=IDEMPOTENTE),
                               resultado_cli(structured_output=PLANO_QA))
    with pytest.raises(Infra) as erro:
        bancada(repo, planejador, ExecutarFalso(), subir, banco).testar(rodada)
    assert "NÃO voltou para a versão da master" in erro.value.aviso_banco
    assert not os.path.exists(locais().dir_worktree)


def test_infra_sem_migracao_sobe_sem_aviso(repo):
    subir = SubirErpFalso(erro=Infra("Could not transfer artifact"))
    with pytest.raises(Infra) as erro:
        bancada(repo, ExecutarFalso(resultado_cli(structured_output=PLANO_QA)), ExecutarFalso(), subir,
                ).testar(rodada_da_branch(repo))
    assert erro.value.aviso_banco is None


def _sem_plano():
    return ({"planejador": (IDEMPOTENTE, FALHA, FALHA, FALHA)}, None, None)


def _erp_nao_subiu():
    return ({"planejador": (IDEMPOTENTE, PLANO_QA)}, ErpNaoSubiu("[ERROR] falhou"), None)


def _limite_de_uso():
    limite = resultado_cli(is_error=True, api_error_status=429, result="limit reached")
    return ({"planejador": (IDEMPOTENTE, PLANO_QA), "tester": (limite,)}, None, agente.LimiteUso)


def _erro_do_docker():
    return ({"planejador": (IDEMPOTENTE, PLANO_QA), "tester": ((125, "", "Unable to find image"),)}, None,
            agente.ErroDocker)


def _resposta(item):
    return resultado_cli(structured_output=item) if isinstance(item, dict) else item


@pytest.mark.parametrize("caminho", [_sem_plano, _erp_nao_subiu, _limite_de_uso, _erro_do_docker],
                         ids=["sem-plano", "erp-nao-subiu", "limite-de-uso", "erro-do-docker"])
def test_o_banco_volta_a_master_em_todo_caminho_da_bancada(repo, tmp_path, caminho):
    respostas, erro_do_erp, excecao = caminho()
    settings = tmp_path / "settings.xml"
    settings.write_text("<settings/>", encoding="utf-8")
    banco = _BancoFalso(["206.0", "206.1"])
    subir = SubirErpFalso(erro=erro_do_erp, ao_subir=lambda: banco.acrescentar("206.2"))
    planejador = ExecutarFalso(*map(_resposta, respostas["planejador"]))
    tester = ExecutarFalso(*map(_resposta, respostas.get("tester", ())))
    testar = bancada(repo, planejador, tester, subir, banco, maven_settings=str(settings)).testar
    rodada = rodada_da_branch(repo, "206.2")
    if excecao:
        with pytest.raises(excecao):
            testar(rodada)
    else:
        testar(rodada)
    assert (subir.chamadas == []) == (caminho is _sem_plano)
    assert [linha.versao for linha in banco.linhas] == ["206.0", "206.1"]
    assert not os.path.exists(locais().dir_worktree)


def test_recursos_padrao_sem_janelas_nao_mostram_a_tela(repo):
    recursos = recursos_padrao(config_qa(janelas=False), repo.git, Banco(":memory:"))
    assert recursos.pendencia.func is PendenciaDaRodada
    assert recursos.subir_erp is erp_qa.erp_no_ar and isinstance(recursos.banco_erp, BancoErp)
    assert recursos.executores.executar is agente.executar_docker
    assert recursos.executores.executar_tester.keywords == {"timeout_s": 3600}
    assert recursos.executores.mostrar is nada


def test_recursos_padrao_com_janelas_abrem_o_novnc_so_de_olhar(repo):
    mostrar = recursos_padrao(config_qa(janelas=True), repo.git, Banco(":memory:")).executores.mostrar
    assert mostrar.func is novnc_qa.mostrar_em_segundo_plano
    assert mostrar.args == ("http://127.0.0.1:6080/vnc.html?autoconnect=1&view_only=1", erp_qa.aguardar_pronto)
