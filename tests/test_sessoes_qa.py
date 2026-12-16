import pytest
from conftest import PLANO_QA, ExecutarFalso, config_qa, resultado_cli, saida
from test_relatorio_qa import saida_teste

from revisor_ia import agente, erp_qa
from revisor_ia.constantes import Etapa, ResultadoRevisao
from revisor_ia.migracao import AnaliseMigracao
from revisor_ia.modelos import Chamado, Metricas
from revisor_ia.preparador import Preparo
from revisor_ia.preparar_banco import PreparoBanco
from revisor_ia.rodada import Rodada, Veredito
from revisor_ia.sessoes_qa import MSG_ADMIN_NAO_TERMINOU, AlvoDoTeste, Executores, SessoesDoTeste
from revisor_ia.vigia import Pendente

PENDENTE = Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300")
RODADA = erp_qa.NomeDaRodada.da_pendente(PENDENTE)
CHAMADO = Chamado("PROJ-1", "Cadastro de produto", "Ao salvar, gravar o NCM.")
PREPARO = Preparo(branch="feature/PROJ-1", ignoradas=[], head="abc123", merge_base="def456", modo="completa",
                  base_incremento=None, diff="diff --git a/src/B.java b/src/B.java\n+linha\n",
                  enviados=["src/B.java"], fora=[], removidos=[], mapa="")
SEM_MIGRACAO = AnaliseMigracao("", [], None, "")
COM_MIGRACAO = AnaliseMigracao("206.1", ["206.2"], None, "diff do AtualizarErp")
IDEMPOTENTE = {"idempotente": True, "mysql_e_oracle": True, "motivos": []}
FALHA = resultado_cli(subtype="error_during_execution", is_error=True, result="quebrou", total_cost_usd=0.1)


def alvo(tmp_path, vereditos=()):
    rodada = Rodada(PENDENTE, CHAMADO, PREPARO, None, (Etapa.REVISAO, Etapa.TESTE_USUARIO))
    for veredito in vereditos:
        rodada.vereditos.adicionar(veredito)
    return AlvoDoTeste(rodada, RODADA, tmp_path, PREPARO.head)


def sessoes(executar=None, tester=None, mostrar=lambda: None):
    return SessoesDoTeste(config_qa(), Executores(executar or ExecutarFalso(), tester or ExecutarFalso(), mostrar))


def test_sem_bloco_novo_a_idempotencia_nem_roda():
    executar = ExecutarFalso()
    assert sessoes(executar).idempotencia(SEM_MIGRACAO, RODADA) == (None, Metricas())
    assert executar.chamadas == []


def test_idempotencia_roda_no_container_do_revisor_com_o_diff_da_migracao():
    executar = ExecutarFalso(resultado_cli(structured_output=IDEMPOTENTE))
    idempotencia, _ = sessoes(executar).idempotencia(COM_MIGRACAO, RODADA)
    comando, prompt, _ = executar.chamadas[0]
    assert idempotencia == IDEMPOTENTE and "diff do AtualizarErp" in prompt
    assert agente.nome_do_container(comando) == "revisor-agente-proj-1-20261214100000-migracao-t1"


def test_idempotencia_que_falha_volta_sem_resposta_e_com_o_custo():
    idempotencia, metricas = sessoes(ExecutarFalso(FALHA, FALHA, FALHA)).idempotencia(COM_MIGRACAO, RODADA)
    assert idempotencia is None and metricas.custo_usd == pytest.approx(0.3)


def test_planejador_le_os_catalogos_e_grava_o_plano_na_pasta(tmp_path):
    executar = ExecutarFalso(resultado_cli(structured_output=PLANO_QA))
    plano = sessoes(executar).planejar(alvo(tmp_path), PreparoBanco(SEM_MIGRACAO))
    comando, prompt, _ = executar.chamadas[0]
    assert plano.saida == PLANO_QA and plano.falha is None
    assert (tmp_path / "plano.md").read_text(encoding="utf-8") == PLANO_QA["plano_md"]
    assert "/srv/catalogos:/catalogos:ro" in " ".join(comando)
    assert agente.nome_do_container(comando) == "revisor-agente-proj-1-20261214100000-planejador-t1"
    assert "Ao salvar, gravar o NCM." in prompt and "+linha" in prompt


def test_planejador_recebe_a_revisao_da_rodada_como_contexto(tmp_path):
    revisao = Veredito(Etapa.REVISAO, ResultadoRevisao.OK, reprova=False, saida=saida(resumo="Resumo da revisão X."))
    executar = ExecutarFalso(resultado_cli(structured_output=PLANO_QA))
    sessoes(executar).planejar(alvo(tmp_path, [revisao]), PreparoBanco(SEM_MIGRACAO))
    assert "Resumo da revisão X." in executar.chamadas[0][1]


def test_planejador_que_falha_nao_grava_plano(tmp_path):
    plano = sessoes(ExecutarFalso(FALHA, FALHA, FALHA)).planejar(alvo(tmp_path), PreparoBanco(SEM_MIGRACAO))
    assert plano.saida is None and "quebrou" in plano.falha and plano.metricas.custo_usd == pytest.approx(0.3)
    assert not (tmp_path / "plano.md").exists()


class ExecutarQueAnotaOPapel(ExecutarFalso):
    """Grava o papel de cada sessão em `eventos`, para provar a ordem entre a tela e os testers."""

    def __init__(self, eventos, *respostas):
        super().__init__(*respostas)
        self.eventos = eventos

    def __call__(self, comando, prompt, ambiente):
        self.eventos.append(agente.nome_do_container(comando).rsplit("-", 1)[1])
        return super().__call__(comando, prompt, ambiente)


def test_testers_rodam_admin_e_depois_permissoes_cada_um_com_o_seu_login(tmp_path):
    eventos = []
    tester = ExecutarQueAnotaOPapel(eventos, resultado_cli(structured_output=saida_teste()),
                                    resultado_cli(structured_output=saida_teste()))
    execucoes = sessoes(tester=tester, mostrar=lambda: eventos.append("mostrar")).rodar_testers(
        alvo(tmp_path), "http://erp:8080")
    assert [teste.papel for teste in execucoes] == ["admin", "permissoes"] and execucoes.completo()
    assert [agente.nome_do_container(comando) for comando, _, _ in tester.chamadas] == [
        "revisor-tester-proj-1-20261214100000-admin", "revisor-tester-proj-1-20261214100000-permissoes"]
    assert [ambiente["QA_LOGIN"] for _, _, ambiente in tester.chamadas] == ["admin.qa", "persona.qa"]
    assert "Fase 2" in tester.chamadas[0][1] and "persona de teste" in tester.chamadas[1][1]
    assert eventos == ["mostrar", "admin", "mostrar", "permissoes"]


def test_admin_que_falha_deixa_o_tester_de_permissoes_sem_rodar(tmp_path):
    tester = ExecutarFalso(FALHA, resultado_cli(structured_output=saida_teste()))
    admin, permissoes = sessoes(tester=tester).rodar_testers(alvo(tmp_path), "http://erp:8080")
    assert len(tester.chamadas) == 1
    assert admin.saida is None and "quebrou" in admin.falha
    assert (permissoes.saida, permissoes.falha) == (None, MSG_ADMIN_NAO_TERMINOU)


def test_tester_no_teto_de_passos_vira_falha_sem_saida(tmp_path):
    tester = ExecutarFalso(resultado_cli(subtype="error_max_turns", structured_output=None, num_turns=200))
    admin, _ = sessoes(tester=tester).rodar_testers(alvo(tmp_path), "http://erp:8080")
    assert admin.saida is None and admin.falha == "teto de passos atingido" and admin.metricas.passos == 200


def test_imagem_do_docker_ausente_no_tester_sobe_erro_do_docker(tmp_path):
    tester = ExecutarFalso((125, "", "Unable to find image"))
    with pytest.raises(agente.ErroDocker):
        sessoes(tester=tester).rodar_testers(alvo(tmp_path), "http://erp:8080")


def test_limite_de_uso_no_tester_sobe(tmp_path):
    tester = ExecutarFalso(resultado_cli(is_error=True, api_error_status=429, result="limit reached"))
    with pytest.raises(agente.LimiteUso):
        sessoes(tester=tester).rodar_testers(alvo(tmp_path), "http://erp:8080")
