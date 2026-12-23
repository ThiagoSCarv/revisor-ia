"""Semanas do limite: blocos de 7 dias contados a partir de um horário em que ele zera."""
import datetime as dt

SEMANA = dt.timedelta(days=7)


def em_utc(texto: str) -> dt.datetime:
    quando = dt.datetime.fromisoformat(texto)
    if quando.tzinfo is None:
        return quando.replace(tzinfo=dt.timezone.utc)
    return quando.astimezone(dt.timezone.utc)


def inicio_da_semana(quando: dt.datetime, zera_em: dt.datetime) -> dt.datetime:
    """O horário em que o limite zera já pertence à semana nova."""
    return zera_em + (quando - zera_em) // SEMANA * SEMANA


def ultimas_semanas(quantidade: int, agora: dt.datetime, zera_em: dt.datetime) -> list[dt.datetime]:
    atual = inicio_da_semana(agora, zera_em)
    return [atual - SEMANA * recuo for recuo in reversed(range(quantidade))]
