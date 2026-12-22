from revisor_ia.esquema import abrir
from revisor_ia.limites import LimitesDeUso
from revisor_ia.modelos import Metricas, RegistroRevisao
from revisor_ia.resumo import ResumoDoMes
from revisor_ia.revisoes import Revisoes
from revisor_ia.util import agora_iso


def test_resumo_junta_revisoes_limites_e_calibragem_do_mes(monkeypatch):
    for modulo in ("revisoes", "limites"):
        monkeypatch.setattr(f"revisor_ia.{modulo}.agora_iso", lambda: "2026-12-14T13:00:00+00:00")
    conexao = abrir(":memory:")
    revisoes = Revisoes(conexao)
    metricas = Metricas(custo_usd=0.5, tokens_entrada=1, tokens_saida=2, cache_leitura=3, cache_gravacao=4)
    revisoes.registrar(RegistroRevisao("PROJ-1", "d1", "ok", metricas=metricas))
    revisoes.registrar(RegistroRevisao("PROJ-1", "d2", "calibragem", modo="calibragem", metricas=metricas))
    LimitesDeUso(conexao).registrar("PROJ-1", "usage limit")
    assert ResumoDoMes(conexao, "2026-12").para_dict() == {
        "total": 1, "resultados": {"ok": 1}, "custo": 0.5, "entrada": 1, "saida": 2, "cache_leitura": 3,
        "cache_gravacao": 4, "limites": 1, "calibragem": {"total": 1, "custo": 0.5}}
    assert ResumoDoMes(conexao, "2026-11").para_dict()["total"] == 0


def test_agora_iso_sai_em_utc_e_sem_fracao_de_segundo():
    assert len(agora_iso()) == len("2026-12-14T13:00:00+00:00") and agora_iso().endswith("+00:00")
