from dataclasses import dataclass, field

from .dominio import SaidaRevisao


@dataclass(frozen=True)
class Metricas:
    custo_usd: float = 0.0
    tokens_entrada: int = 0
    tokens_saida: int = 0
    cache_leitura: int = 0
    cache_gravacao: int = 0
    passos: int = 0
    duracao_ms: int = 0

    def __add__(self, outra: "Metricas") -> "Metricas":
        return Metricas(
            custo_usd=self.custo_usd + outra.custo_usd,
            tokens_entrada=self.tokens_entrada + outra.tokens_entrada,
            tokens_saida=self.tokens_saida + outra.tokens_saida,
            cache_leitura=self.cache_leitura + outra.cache_leitura,
            cache_gravacao=self.cache_gravacao + outra.cache_gravacao,
            passos=self.passos + outra.passos,
            duracao_ms=self.duracao_ms + outra.duracao_ms,
        )


SEM_METRICAS = Metricas()


@dataclass(frozen=True)
class Chamado:
    chave: str
    resumo: str
    descricao: str


@dataclass(frozen=True)
class RevisaoAnterior:
    id: int
    resultado: str
    branch: str
    commit: str
    merge_base: str
    saida: SaidaRevisao


@dataclass(frozen=True)
class RegistroRevisao:
    chave: str
    data_transicao: str
    resultado: str
    branch: str | None = None
    commit: str | None = None
    merge_base: str | None = None
    modo: str | None = None
    saida: SaidaRevisao | None = None
    metricas: Metricas = field(default_factory=Metricas)
