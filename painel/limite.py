"""Quanto do limite semanal um custo representa. A promoção dobra os dólares que valem 1 ponto (1%)."""
import datetime as dt

PROMOCAO = (dt.datetime(2026, 12, 21, 19, tzinfo=dt.timezone.utc), dt.datetime(2027, 1, 4, tzinfo=dt.timezone.utc))
FATOR_DA_PROMOCAO = 2


def promocao_vigente(quando: dt.datetime) -> bool:
    inicio, fim = PROMOCAO
    return inicio <= quando < fim


def pontos(custo_usd: float | None, quando: dt.datetime, dolares_por_ponto: float) -> float:
    fator = FATOR_DA_PROMOCAO if promocao_vigente(quando) else 1
    return (custo_usd or 0) / (dolares_por_ponto * fator)
