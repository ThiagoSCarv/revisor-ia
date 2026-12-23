"""Monta o JSON da página: as últimas semanas com gasto, issues, média e revisões."""
import datetime as dt
from collections import Counter
from dataclasses import dataclass

from .fontes import RevisaoGravada
from .laudo import Gravidade, Issue, issues_do_laudo
from .leitura import LeituraDoLimite
from .limite import pontos, promocao_vigente
from .semana import SEMANA, em_utc, inicio_da_semana, ultimas_semanas

SEMANAS_NO_QUADRO = 6
CALIBRAGEM = "calibragem"


@dataclass(frozen=True)
class RevisaoContada:
    gravada: RevisaoGravada
    quando: dt.datetime
    gasto: float
    issues: list[Issue] | None

    @classmethod
    def de_gravada(cls, gravada: RevisaoGravada, dolares_por_ponto: float) -> "RevisaoContada":
        quando = em_utc(gravada.criado_em)
        return cls(gravada, quando, pontos(gravada.custo_usd, quando, dolares_por_ponto),
                   issues_do_laudo(gravada.saida_json))

    def para_dict(self) -> dict:
        gravada = self.gravada
        issues = None if self.issues is None else [issue.para_dict() for issue in self.issues]
        return {"id": gravada.id, "chave": gravada.chave, "branch": gravada.branch,
                "quando": self.quando.isoformat(), "modo": gravada.modo, "resultado": gravada.resultado,
                "duracao_ms": gravada.duracao_ms, "gasto": self.gasto, "issues": issues}


class RevisoesDaSemana:
    def __init__(self, contadas: list[RevisaoContada]):
        self._calibragens = [contada for contada in contadas if contada.gravada.modo == CALIBRAGEM]
        self._revisoes = [contada for contada in contadas if contada.gravada.modo != CALIBRAGEM]

    def resumo(self) -> dict:
        calibragem = _gasto(self._calibragens)
        return {"gasto_revisor": _gasto(self._revisoes) + calibragem,
                "gasto_calibragem": calibragem, **self._contagem(),
                "revisoes": [contada.para_dict() for contada in self._revisoes]}

    def _contagem(self) -> dict:
        por_gravidade = Counter(self._gravidade_por_issue().values())
        tarefas = len({contada.gravada.chave for contada in self._revisoes if contada.issues is not None})
        return {"issues": {str(gravidade): por_gravidade[gravidade] for gravidade in Gravidade},
                "tarefas": tarefas, "media": por_gravidade.total() / tarefas if tarefas else None}

    def _gravidade_por_issue(self) -> dict[tuple[str, str, str], Gravidade]:
        """A mesma issue em duas revisões da tarefa conta uma vez, com a gravidade da revisão mais recente."""
        return {(contada.gravada.chave, issue.arquivo, issue.problema): issue.gravidade
                for contada in self._revisoes for issue in contada.issues or []}


def _gasto(contadas: list[RevisaoContada]) -> float:
    return sum(contada.gasto for contada in contadas)


def quadro(revisoes: list[RevisaoGravada], agora: dt.datetime, zera_em: dt.datetime, dolares_por_ponto: float,
           leitura: LeituraDoLimite | None = None) -> dict:
    contadas = [RevisaoContada.de_gravada(revisao, dolares_por_ponto) for revisao in revisoes]
    inicios = ultimas_semanas(SEMANAS_NO_QUADRO, agora, zera_em)
    semanas = [_semana(inicio, [contada for contada in contadas if inicio_da_semana(contada.quando, zera_em) == inicio])
               for inicio in inicios]
    semanas[-1].update({"atual": True, **_total_da_conta(leitura, agora)})
    return {"gerado_em": agora.isoformat(), "dolares_por_ponto": dolares_por_ponto,
            "promocao": promocao_vigente(agora), "semanas": semanas}


def _total_da_conta(leitura: LeituraDoLimite | None, agora: dt.datetime) -> dict:
    if leitura is None or leitura.zera_em <= agora:
        return {"total_da_conta": None, "total_lido_em": None}
    return {"total_da_conta": leitura.total, "total_lido_em": leitura.lida_em.isoformat()}


def _semana(inicio: dt.datetime, contadas: list[RevisaoContada]) -> dict:
    return {"inicio": inicio.isoformat(), "fim": (inicio + SEMANA).isoformat(), "atual": False,
            "total_da_conta": None, "total_lido_em": None, **RevisoesDaSemana(contadas).resumo()}
