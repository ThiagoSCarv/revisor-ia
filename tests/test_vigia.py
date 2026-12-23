from datetime import datetime, timedelta, timezone

import pytest

from conftest import Banco, FakeJira, historico, saida_revisao
from revisor_ia import vigia
from revisor_ia.config import STATUS_TESTE
from revisor_ia.modelos import RegistroRevisao
from revisor_ia.pdfs import Pdfs, RegistroPdf
from revisor_ia.vigia import (IDA_PARA_PRODUCAO, Pendente, Recorte, _data, jql, minutos_da_janela,
                              ultima_transicao)

RECORTE = Recorte("PROJ", "SafeERP")
PRODUCAO = Recorte("PROJ", "SafeERP", gatilho=IDA_PARA_PRODUCAO)
AGORA = datetime(2026, 12, 14, 13, 0, tzinfo=timezone.utc)
D1 = "2026-12-14T09:50:00.000-0300"
D2 = "2026-12-14T09:58:00.000-0300"


def pendentes(jira, banco, *argumentos):
    return vigia.pendentes(jira, banco.historico, banco.revisoes, *argumentos)


def test_primeira_execucao_usa_15_minutos():
    assert minutos_da_janela(None, AGORA) == 15


def test_janela_parte_do_ultimo_ciclo_ok_com_5_minutos_de_folga():
    assert minutos_da_janela(AGORA - timedelta(minutes=10, seconds=20), AGORA) == 16


def test_jql_usa_data_relativa_e_so_o_software_do_recorte():
    assert jql(RECORTE, 16) == (
        'project = PROJ AND "Software" = "SafeERP" AND status changed to "Para Lançar em Teste" after "-16m" '
        'AND status = "Para Lançar em Teste" ORDER BY updated ASC')


def test_janela_nunca_fica_menor_que_a_folga():
    futuro = AGORA + timedelta(minutes=10)
    assert minutos_da_janela(futuro, AGORA) == 5
    assert '"-5m"' in jql(RECORTE, minutos_da_janela(futuro, AGORA))


def test_data_aceita_com_e_sem_milissegundos():
    assert _data("2026-12-14T10:00:00-0300") == _data("2026-12-14T10:00:00.000-0300")


def test_ultima_transicao_pega_a_mais_recente_e_ignora_outros_status():
    entradas = historico(D1, D2) + historico("2026-12-14T10:30:00.000-0300", status="Em teste")
    assert ultima_transicao(entradas, "Para lançar em teste") == D2


def test_ultima_transicao_compara_instantes_com_offsets_diferentes():
    mais_nova = "2026-12-14T10:00:00.000-0300"
    mais_antiga = "2026-12-14T12:00:00.000+0000"
    assert ultima_transicao(historico(mais_antiga, mais_nova), "Para lançar em teste") == mais_nova


def test_pendentes_pula_transicao_ja_revisada():
    jira, banco = FakeJira(), Banco(":memory:")
    jira.busca = ["PROJ-1", "PROJ-2"]
    jira.historicos = {"PROJ-1": historico(D1), "PROJ-2": historico(D2)}
    banco.registrar_revisao(RegistroRevisao("PROJ-1", D1, "ok", saida=saida_revisao()))
    assert pendentes(jira, banco, AGORA, RECORTE) == [Pendente("PROJ-2", D2)]
    assert '"-15m"' in jira.ultima_jql


def test_pendentes_pula_chamado_sem_a_transicao_no_historico():
    jira = FakeJira()
    jira.busca = ["PROJ-1", "PROJ-2"]
    jira.historicos = {"PROJ-1": historico(D1, status="Em teste"), "PROJ-2": historico(D2)}
    assert pendentes(jira, Banco(":memory:"), AGORA, RECORTE) == [Pendente("PROJ-2", D2)]


def test_nova_passagem_pela_transicao_revisa_de_novo():
    jira, banco = FakeJira(), Banco(":memory:")
    jira.busca = ["PROJ-1"]
    jira.historicos = {"PROJ-1": historico(D1, D2)}
    banco.registrar_revisao(RegistroRevisao("PROJ-1", D1, "ok", saida=saida_revisao()))
    assert pendentes(jira, banco, AGORA, RECORTE) == [Pendente("PROJ-1", D2)]


def test_janela_vem_do_ultimo_ciclo_ok_do_banco():
    jira, banco = FakeJira(), Banco(":memory:")
    banco.registrar_ciclo(AGORA - timedelta(minutes=3), AGORA - timedelta(minutes=2), True)
    pendentes(jira, banco, AGORA, RECORTE)
    assert '"-8m"' in jira.ultima_jql


def test_sem_ciclo_ok_janela_parte_do_primeiro_ciclo_tentado():
    jira, banco = FakeJira(), Banco(":memory:")
    banco.registrar_ciclo(AGORA - timedelta(minutes=40), AGORA - timedelta(minutes=39), False)
    pendentes(jira, banco, AGORA, RECORTE)
    assert '"-45m"' in jira.ultima_jql


def test_jql_restringe_as_chaves_do_filtro():
    assert jql(Recorte("PROJ", "SafeERP", ("PROJ-1", "PROJ-22")), 16) == (
        'project = PROJ AND "Software" = "SafeERP" AND status changed to "Para Lançar em Teste" after "-16m" '
        'AND status = "Para Lançar em Teste" AND key in (PROJ-1, PROJ-22) ORDER BY updated ASC')


def test_pendentes_repassa_o_filtro_de_chaves():
    jira, banco = FakeJira(), Banco(":memory:")
    pendentes(jira, banco, AGORA, Recorte("PROJ", "SafeERP", ("PROJ-7",)))
    assert "AND key in (PROJ-7) ORDER BY" in jira.ultima_jql


def test_status_do_jira_vale_sem_diferenciar_maiusculas():
    assert STATUS_TESTE == "Para Lançar em Teste"
    assert ultima_transicao(historico(D1, status="Para Lançar em Teste"), STATUS_TESTE) == D1
    assert ultima_transicao(historico(D2, status="PARA LANÇAR EM TESTE"), STATUS_TESTE) == D2


def test_pendentes_acha_o_status_com_a_caixa_do_jira():
    jira, banco = FakeJira(), Banco(":memory:")
    jira.busca = ["PROJ-2524"]
    jira.historicos = {"PROJ-2524": historico(D1, status="Para Lançar em Teste")}
    assert pendentes(jira, banco, AGORA, RECORTE) == [Pendente("PROJ-2524", D1)]


def ida_para_producao(data, origem):
    return {"created": data, "items": [{"field": "status", "fromString": origem,
                                        "toString": "Para Lançar em Produção"}]}


def pendentes_do_pdf(*idas, feitas=()):
    jira, banco = FakeJira(), Banco(":memory:")
    jira.busca, jira.historicos = ["PROJ-1"], {"PROJ-1": list(idas)}
    pdfs = Pdfs(banco.con)
    for data in feitas:
        pdfs.registrar(RegistroPdf("PROJ-1", data, "ok"))
    return vigia.pendentes(jira, banco.historico, pdfs, AGORA, PRODUCAO), jira


def test_ida_para_producao_busca_o_status_de_producao_no_mesmo_recorte():
    _, jira = pendentes_do_pdf()
    assert jira.ultima_jql == (
        'project = PROJ AND "Software" = "SafeERP" AND status changed to "Para Lançar em Produção" after "-15m" '
        'AND status = "Para Lançar em Produção" ORDER BY updated ASC')


@pytest.mark.parametrize("origem", ["Em Teste", "Em teste", "VALIDAÇÃO", "Validação"])
def test_saida_de_teste_ou_validacao_para_producao_pede_o_pdf(origem):
    assert pendentes_do_pdf(ida_para_producao(D1, origem))[0] == [Pendente("PROJ-1", D1)]


def test_ida_para_producao_vinda_de_outro_status_nao_pede_pdf():
    assert pendentes_do_pdf(ida_para_producao(D1, "Em Desenvolvimento"))[0] == []


def test_so_a_ultima_ida_para_producao_vale():
    idas = ida_para_producao(D1, "Em Teste"), ida_para_producao(D2, "Em Desenvolvimento")
    assert pendentes_do_pdf(*idas)[0] == []


def test_ida_para_producao_com_pdf_gravado_nao_repete():
    assert pendentes_do_pdf(ida_para_producao(D1, "Em Teste"), feitas=[D1])[0] == []
