"""Configuração do painel, lida só de variáveis de ambiente. O erro cita a variável, nunca o valor dela."""
import datetime as dt
import math
from dataclasses import dataclass, field
from typing import Mapping

from .semana import em_utc

SQLITE_PADRAO = "/dados/revisor.sqlite"
PORTA_PADRAO = "8090"
DOLARES_POR_PONTO_PADRAO = "20"
ZERA_EM_PADRAO = "2026-12-27T18:00:00+00:00"
MAIOR_PORTA = 65535


class ConfiguracaoInvalida(ValueError):
    pass


@dataclass(frozen=True)
class ConexaoPostgres:
    host: str = field(repr=False)
    porta: int = field(repr=False)
    banco: str = field(repr=False)
    usuario: str = field(repr=False)
    senha: str = field(repr=False)

    @classmethod
    def de_ambiente(cls, ambiente: Mapping[str, str]) -> "ConexaoPostgres":
        return cls(_obrigatoria(ambiente, "REVISOR_DB_HOST"),
                   _porta("REVISOR_DB_PORTA", _obrigatoria(ambiente, "REVISOR_DB_PORTA")),
                   _obrigatoria(ambiente, "REVISOR_DB_BANCO"),
                   _obrigatoria(ambiente, "REVISOR_DB_USUARIO"),
                   _obrigatoria(ambiente, "REVISOR_DB_SENHA"))


@dataclass(frozen=True)
class Configuracao:
    """`banco` é o caminho do SQLite ou a conexão do PostgreSQL."""

    banco: str | ConexaoPostgres
    porta: int
    dolares_por_ponto: float
    zera_em: dt.datetime
    le_limite: bool

    @classmethod
    def de_ambiente(cls, ambiente: Mapping[str, str]) -> "Configuracao":
        return cls(_banco(ambiente),
                   _porta("PAINEL_PORTA", ambiente.get("PAINEL_PORTA") or PORTA_PADRAO),
                   _dolares(ambiente.get("PAINEL_DOLARES_POR_PONTO") or DOLARES_POR_PONTO_PADRAO),
                   _horario(ambiente.get("PAINEL_ZERA_EM") or ZERA_EM_PADRAO),
                   ambiente.get("PAINEL_LER_LIMITE") == "true")


def _banco(ambiente: Mapping[str, str]) -> str | ConexaoPostgres:
    fonte = ambiente.get("PAINEL_FONTE") or "postgres"
    if fonte == "postgres":
        return ConexaoPostgres.de_ambiente(ambiente)
    if fonte == "sqlite":
        return ambiente.get("PAINEL_SQLITE") or SQLITE_PADRAO
    raise ConfiguracaoInvalida("PAINEL_FONTE precisa ser postgres ou sqlite")


def _obrigatoria(ambiente: Mapping[str, str], nome: str) -> str:
    valor = ambiente.get(nome)
    if not valor:
        raise ConfiguracaoInvalida(f"falta a variável {nome}")
    return valor


def _porta(nome: str, texto: str) -> int:
    if not texto.isdecimal() or not 0 < int(texto) <= MAIOR_PORTA:
        raise ConfiguracaoInvalida(f"{nome} precisa ser um número de 1 a {MAIOR_PORTA}")
    return int(texto)


def _dolares(texto: str) -> float:
    try:
        valor = float(texto)
    except ValueError:
        valor = math.nan
    if not math.isfinite(valor) or valor <= 0:
        raise ConfiguracaoInvalida("PAINEL_DOLARES_POR_PONTO precisa ser um número maior que zero")
    return valor


def _horario(texto: str) -> dt.datetime:
    try:
        return em_utc(texto)
    except ValueError:
        raise ConfiguracaoInvalida("PAINEL_ZERA_EM precisa ser data e hora ISO") from None
