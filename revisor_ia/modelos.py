from dataclasses import dataclass, field


@dataclass
class Metricas:
    custo_usd: float = 0.0
    tokens_entrada: int = 0
    tokens_saida: int = 0
    cache_leitura: int = 0
    cache_gravacao: int = 0
    passos: int = 0
    duracao_ms: int = 0

    def somar(self, outra: "Metricas") -> None:
        self.custo_usd += outra.custo_usd
        self.tokens_entrada += outra.tokens_entrada
        self.tokens_saida += outra.tokens_saida
        self.cache_leitura += outra.cache_leitura
        self.cache_gravacao += outra.cache_gravacao
        self.passos += outra.passos
        self.duracao_ms += outra.duracao_ms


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
    saida: dict


@dataclass
class RegistroRevisao:
    chave: str
    data_transicao: str
    resultado: str
    branch: str | None = None
    commit: str | None = None
    merge_base: str | None = None
    modo: str | None = None
    saida: dict | None = None
    metricas: Metricas = field(default_factory=Metricas)


@dataclass(frozen=True)
class RegistroTeste:
    """O que a etapa de teste de usuário grava em `testes_usuario`: o resultado publicado e o custo da rodada."""
    chave: str
    data_transicao: str
    commit: str
    resultado: str
    metricas: Metricas


@dataclass(frozen=True)
class DevolucaoPendente:
    """O que a devolução do banco do ERP precisa para rodar depois de um crash: a versão da master, as versões da
    branch (as únicas que ela apaga) e a versão em que o banco estava antes da rodada."""
    chave: str
    data_transicao: str
    versao_master: str
    novas: tuple[str, ...]
    versao_inicial: str
