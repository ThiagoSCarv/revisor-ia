import json

import pytest

from painel.fontes import RevisaoGravada
from painel.limite import pontos, promocao_vigente
from painel.quadro import quadro
from painel.semana import em_utc, inicio_da_semana

ZERA_EM = em_utc("2026-12-27T18:00:00+00:00")
AGORA = em_utc("2026-12-23T12:00:00+00:00")
ANTES = em_utc("2026-12-21T18:59:59+00:00")
NA_PROMOCAO = "2026-12-22T10:00:00+00:00"


def _achado(gravidade="grave", arquivo="a.py", problema="texto", linha=3):
    return {"gravidade": gravidade, "arquivo": arquivo, "linha": linha, "problema": problema,
            "cenario": "c", "sugestao": "s"}


def _saida(*achados):
    return json.dumps({"achados": list(achados)})


def _revisao(identificador=1, chave="PROJ-1", saida=None, custo=4.0, quando=NA_PROMOCAO, modo="completa"):
    return RevisaoGravada(identificador, chave, "feature/x", modo, "ok", saida, custo, 60000, quando)


def _semana_atual(*revisoes):
    return quadro(list(revisoes), AGORA, ZERA_EM, 20.0)["semanas"][-1]


@pytest.mark.parametrize(("quando", "esperado"), [
    ("2026-12-21T18:59:59+00:00", 0.20),
    ("2026-12-21T19:00:00+00:00", 0.10),
    ("2027-01-03T23:59:59+00:00", 0.10),
    ("2027-01-04T00:00:00+00:00", 0.20),
])
def test_quatro_dolares_viram_pontos_conforme_a_promocao(quando, esperado):
    assert pontos(4, em_utc(quando), 20.0) == pytest.approx(esperado)


def test_custo_nulo_conta_como_zero():
    assert pontos(None, ANTES, 20.0) == 0


def test_dolares_por_ponto_vem_da_configuracao():
    assert pontos(4, ANTES, 40.0) == pytest.approx(0.10)


def test_promocao_vigente():
    assert promocao_vigente(AGORA)
    assert not promocao_vigente(ANTES)


@pytest.mark.parametrize(("quando", "inicio"), [
    ("2026-12-27T17:59:59+00:00", "2026-12-20T18:00:00+00:00"),
    ("2026-12-27T18:00:00+00:00", "2026-12-27T18:00:00+00:00"),
    ("2026-12-27T15:00:00-03:00", "2026-12-27T18:00:00+00:00"),
    ("2027-01-10T18:00:00", "2027-01-10T18:00:00+00:00"),
    ("2026-11-15T17:00:00", "2026-11-08T18:00:00+00:00"),
])
def test_semana_vira_domingo_as_18_utc(quando, inicio):
    assert inicio_da_semana(em_utc(quando), ZERA_EM) == em_utc(inicio)


def test_quadro_vazio_tem_as_seis_ultimas_semanas_da_mais_antiga_para_a_atual():
    dados = quadro([], AGORA, ZERA_EM, 20.0)
    semanas = dados["semanas"]
    assert [semana["inicio"][:10] for semana in semanas] == [
        "2026-11-15", "2026-11-22", "2026-11-29", "2026-12-06", "2026-12-13", "2026-12-20"]
    assert [semana["atual"] for semana in semanas] == [False] * 5 + [True]
    assert dados["gerado_em"] == "2026-12-23T12:00:00+00:00"
    assert (dados["dolares_por_ponto"], dados["promocao"]) == (20.0, True)


def test_semana_vazia_tem_media_nula_e_nenhum_gasto():
    assert _semana_atual() == {
        "inicio": "2026-12-20T18:00:00+00:00", "fim": "2026-12-27T18:00:00+00:00", "atual": True,
        "total_da_conta": None, "total_lido_em": None, "gasto_revisor": 0, "gasto_calibragem": 0,
        "issues": {"grave": 0, "medio": 0, "baixo": 0}, "tarefas": 0, "media": None, "revisoes": []}


def test_revisao_aparece_no_formato_do_contrato():
    [revisao] = _semana_atual(_revisao(saida=_saida(_achado())))["revisoes"]
    assert revisao == {
        "id": 1, "chave": "PROJ-1", "branch": "feature/x", "quando": NA_PROMOCAO, "modo": "completa",
        "resultado": "ok", "duracao_ms": 60000, "gasto": pytest.approx(0.1),
        "issues": [{"gravidade": "grave", "arquivo": "a.py", "linha": 3, "problema": "texto"}]}


def test_revisao_fora_das_seis_semanas_nao_entra():
    dados = quadro([_revisao(quando="2026-11-15T17:59:59")], AGORA, ZERA_EM, 20.0)
    assert not any(semana["revisoes"] or semana["gasto_revisor"] for semana in dados["semanas"])


def test_calibragem_entra_so_no_gasto():
    semana = _semana_atual(
        _revisao(1, saida=_saida(_achado())),
        _revisao(2, "PROJ-2", _saida(_achado(), _achado(problema="outro")), modo="calibragem"))
    assert semana["gasto_revisor"] == pytest.approx(0.2)
    assert semana["gasto_calibragem"] == pytest.approx(0.1)
    assert [revisao["id"] for revisao in semana["revisoes"]] == [1]
    assert (semana["issues"]["grave"], semana["tarefas"], semana["media"]) == (1, 1, 1)


def test_issue_repetida_na_mesma_tarefa_conta_uma_vez_com_a_gravidade_mais_recente():
    semana = _semana_atual(_revisao(1, saida=_saida(_achado("grave"))), _revisao(2, saida=_saida(_achado("medio"))))
    assert semana["issues"] == {"grave": 0, "medio": 1, "baixo": 0}
    assert (semana["tarefas"], semana["media"]) == (1, 1)


def test_mesma_issue_em_outra_tarefa_conta_de_novo():
    semana = _semana_atual(_revisao(1, "PROJ-1", _saida(_achado())), _revisao(2, "PROJ-2", _saida(_achado())))
    assert (semana["issues"]["grave"], semana["tarefas"], semana["media"]) == (2, 2, 1)


def test_laudo_sem_achado_entra_na_media():
    semana = _semana_atual(_revisao(1, "PROJ-1", _saida(_achado())), _revisao(2, "PROJ-2", _saida()))
    assert (semana["tarefas"], semana["media"]) == (2, 0.5)
    assert semana["revisoes"][1]["issues"] == []


@pytest.mark.parametrize("saida", [
    None, "", "{quebrado", "[]", "7", "{}", '{"achados": null}', '{"achados": {}}', '{"achados": ["texto"]}',
    '{"achados": [{"gravidade": "grave"}]}', _saida(_achado("critico")), _saida(_achado(linha=None)),
    _saida(_achado(linha=float("nan"))), _saida(_achado(problema=["x"])), _saida(_achado(gravidade=[])),
    pytest.param("[" * 100_000, id="aninhado_demais"),
])
def test_laudo_ilegivel_aparece_sem_contagem_e_nao_derruba_o_quadro(saida):
    semana = _semana_atual(_revisao(saida=saida))
    assert semana["revisoes"][0]["issues"] is None
    assert (semana["tarefas"], semana["media"]) == (0, None)
    assert semana["gasto_revisor"] == pytest.approx(0.1)


def test_quadro_vira_json():
    json.dumps(quadro([_revisao(saida=_saida(_achado()))], AGORA, ZERA_EM, 20.0), allow_nan=False)
