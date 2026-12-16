"""Uma rodada: o par chamado + data da transição, as etapas que o classificador escolheu e o veredito de cada uma.

O contrato de uma etapa (`ExecutorDeEtapa`) fica aqui; quem decide a rodada é `decisao.fechar`.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Protocol

from .constantes import Etapa, ResultadoRevisao, ResultadoTeste
from .modelos import Chamado, RevisaoAnterior
from .preparador import Preparo
from .vigia import Pendente


@dataclass(frozen=True)
class Veredito:
    """O que uma etapa decidiu. `resultado` é o da etapa (gravado por ela); `completo` falso quando ela não chegou
    a um resultado (falha, teto de passos, credencial na saída): sem reprovação, a rodada fica INCOMPLETO."""
    etapa: Etapa
    resultado: ResultadoRevisao | ResultadoTeste
    reprova: bool
    completo: bool = True
    saida: dict | None = None


@dataclass
class Vereditos:
    """Os vereditos das etapas que já rodaram, na ordem em que rodaram."""
    itens: list[Veredito] = field(default_factory=list)

    def adicionar(self, veredito: Veredito) -> None:
        self.itens.append(veredito)

    def da_etapa(self, etapa: Etapa) -> Veredito | None:
        return next((v for v in self.itens if v.etapa == etapa), None)

    def reprovados(self) -> list[Veredito]:
        return [v for v in self.itens if v.reprova]

    def completos(self) -> bool:
        return all(v.completo for v in self.itens)

    def etapas(self) -> tuple[Etapa, ...]:
        return tuple(v.etapa for v in self.itens)

    def __iter__(self) -> Iterator[Veredito]:
        return iter(self.itens)

    def __len__(self) -> int:
        return len(self.itens)


@dataclass
class Rodada:
    """O que toda etapa recebe. `etapas` é a escolha do classificador; `vereditos` guarda os das etapas que já
    rodaram nesta rodada (uma etapa pode usá-los como contexto, nunca como pré-requisito)."""
    pendente: Pendente
    chamado: Chamado
    preparo: Preparo
    anterior: RevisaoAnterior | None
    etapas: tuple[Etapa, ...]
    vereditos: Vereditos = field(default_factory=Vereditos)

    @property
    def decide_agora(self) -> bool:
        """Só uma etapa na rodada: o comentário dela já diz o que acontece com o chamado."""
        return len(self.etapas) == 1

    def veredito(self, etapa: Etapa) -> Veredito | None:
        return self.vereditos.da_etapa(etapa)


class ExecutorDeEtapa(Protocol):
    """Uma etapa da rodada: publica o que achou e grava o próprio resultado, sem transicionar o chamado."""

    def __call__(self, rodada: Rodada) -> Veredito:
        """Roda a etapa e devolve o veredito dela. Numa rodada retomada, a etapa que já gravou devolve o veredito
        gravado sem publicar de novo."""

    def gravado(self, pendente: Pendente) -> Veredito | None:
        """O veredito que a etapa já gravou nesta rodada (retomada e desistência), ou None."""
