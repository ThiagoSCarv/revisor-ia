from datetime import datetime, timedelta, timezone

from revisor_ia.esquema import abrir
from revisor_ia.historico import HistoricoDeCiclos

AGORA = datetime(2026, 12, 14, 13, 0, tzinfo=timezone.utc)
DEPOIS = AGORA + timedelta(minutes=3)


def test_historico_vazio_nao_tem_ultimo_nem_janela():
    historico = HistoricoDeCiclos(abrir(":memory:"))
    assert historico.ultimo_ok() is None and historico.inicio_da_janela() is None


def test_janela_parte_do_primeiro_ciclo_ate_haver_um_ok():
    historico = HistoricoDeCiclos(abrir(":memory:"))
    historico.registrar(AGORA, AGORA, False)
    historico.registrar(DEPOIS, DEPOIS, False)
    assert historico.ultimo_ok() is None and historico.inicio_da_janela() == AGORA
    historico.registrar(DEPOIS, DEPOIS, True)
    assert historico.ultimo_ok() == DEPOIS and historico.inicio_da_janela() == DEPOIS


def test_janela_avanca_a_cada_ciclo_ok():
    historico = HistoricoDeCiclos(abrir(":memory:"))
    historico.registrar(AGORA, AGORA, True)
    historico.registrar(DEPOIS, DEPOIS, True)
    assert historico.ultimo_ok() == DEPOIS and historico.inicio_da_janela() == DEPOIS
