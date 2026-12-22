"""Laudo da calibragem de um chamado: o que se grava no banco e no JSON, nunca com uma credencial dentro."""
import json
import os
from dataclasses import dataclass, replace
from typing import Any

from .constantes import Modo, Resultado
from .credenciais import ConferenciaDeCredenciais
from .dominio import SaidaRevisao
from .modelos import SEM_METRICAS, Metricas, RegistroRevisao
from .preparador import Preparo
from .revisoes import Revisoes
from .revisor import ResultadoRevisao
from .util import agora_iso
from .verificador import ResultadoVerificacao


@dataclass(frozen=True)
class Amostra:
    """O chamado que se calibra, com a branch preparada e o nome do JSON que ele gera."""

    chave: str
    preparo: Preparo
    arquivo: str

    def para_dict(self) -> dict[str, Any]:
        return {"chave": self.chave, "branch": self.preparo.branch, "commit": self.preparo.head}

    def para_registro(self) -> dict[str, Any]:
        return {**self.preparo.para_registro(), "modo": Modo.CALIBRAGEM}


@dataclass(frozen=True)
class Laudo:
    resultado: Resultado
    metricas: Metricas = SEM_METRICAS
    saida: SaidaRevisao | None = None
    saida_revisao: SaidaRevisao | None = None
    verificacao: str | None = None
    descartados: int = 0
    rebaixados: int = 0
    custo_verificacao: float = 0.0

    @classmethod
    def de_analise(cls, revisado: ResultadoRevisao, verificado: ResultadoVerificacao) -> "Laudo":
        return cls(Resultado.CALIBRAGEM, revisado.metricas + verificado.metricas, verificado.saida, revisado.saida,
                   verificado.situacao, verificado.descartados, verificado.rebaixados, verificado.metricas.custo_usd)

    def para_dict(self) -> dict[str, Any]:
        return {"resultado": self.resultado, "saida": _dict_da_saida(self.saida),
                "saida_revisao": _dict_da_saida(self.saida_revisao), "verificacao": self.verificacao,
                "descartados": self.descartados, "rebaixados": self.rebaixados,
                "custo_verificacao": self.custo_verificacao, "metricas": vars(self.metricas)}


def _dict_da_saida(saida: SaidaRevisao | None) -> dict | None:
    return None if saida is None else saida.para_dict()


def _sem_a_saida_vazada(laudo: Laudo) -> Laudo:
    return replace(laudo, resultado=Resultado.CREDENCIAL, saida=None, saida_revisao=None)


class GravacaoDosLaudos:
    def __init__(self, revisoes: Revisoes, dir_saida: str):
        self._revisoes = revisoes
        self._dir_saida = dir_saida

    def parcial(self, amostra: Amostra, revisado: ResultadoRevisao) -> None:
        self._gravar(amostra, {"resultado": Resultado.PARCIAL, "saida_revisao": revisado.saida.para_dict(),
                               "metricas": vars(revisado.metricas)})

    def registrar(self, amostra: Amostra, laudo: Laudo) -> None:
        self._revisoes.registrar(RegistroRevisao(
            chave=amostra.chave, data_transicao=f"calibragem-{agora_iso()}", resultado=laudo.resultado,
            saida=laudo.saida, metricas=laudo.metricas, **amostra.para_registro()))

    def completa(self, amostra: Amostra, laudo: Laudo) -> None:
        self.registrar(amostra, laudo)
        self._gravar(amostra, laudo.para_dict())

    def _gravar(self, amostra: Amostra, dados: dict[str, Any]) -> None:
        """Troca o arquivo de uma vez: quem lê nunca vê um JSON pela metade."""
        os.makedirs(self._dir_saida, exist_ok=True)
        destino = os.path.join(self._dir_saida, amostra.arquivo)
        temporario = f"{destino}.tmp"
        with open(temporario, "w", encoding="utf-8") as arquivo:
            json.dump({**amostra.para_dict(), **dados}, arquivo, ensure_ascii=False, indent=2)
        os.replace(temporario, destino)


class LaudosConferidos:
    """Só deixa gravar a saída de agente que passou pela conferência de credenciais."""

    def __init__(self, conferencia: ConferenciaDeCredenciais, gravacao: GravacaoDosLaudos):
        self._conferencia = conferencia
        self._gravacao = gravacao

    def parcial(self, amostra: Amostra, revisado: ResultadoRevisao) -> None:
        if not self._vazou(revisado.saida):
            self._gravacao.parcial(amostra, revisado)

    def interrompido(self, amostra: Amostra, metricas: Metricas) -> None:
        self._gravacao.registrar(amostra, Laudo(Resultado.FALHA, metricas))

    def concluir(self, amostra: Amostra, laudo: Laudo) -> Resultado:
        vazou = self._vazou(laudo.saida, laudo.saida_revisao)
        gravado = _sem_a_saida_vazada(laudo) if vazou else laudo
        self._gravacao.completa(amostra, gravado)
        return gravado.resultado

    def _vazou(self, *saidas: SaidaRevisao | None) -> bool:
        return any(self._conferencia.vazada_em(saida.para_dict()) for saida in saidas if saida is not None)
