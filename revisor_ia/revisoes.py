"""Revisões gravadas: o que já foi feito e qual delas serve de base para a incremental."""
import json
import sqlite3
from typing import cast

from .constantes import Resultado
from .dominio import SaidaRevisao
from .modelos import Metricas, RegistroRevisao, RevisaoAnterior
from .util import agora_iso

RESULTADOS_BASE = (Resultado.OK, Resultado.DEVOLVIDO, Resultado.GRAVE_SEM_DEVOLUCAO, Resultado.DEVOLUCAO_FALHOU)
MARCADORES_BASE = ", ".join("?" * len(RESULTADOS_BASE))
JA_FEITA = "SELECT 1 FROM revisoes WHERE chave = ? AND data_transicao = ?"
ULTIMA_BASE = ("SELECT id, resultado, branch, commit_revisado, merge_base, saida_json FROM revisoes "
               f"WHERE chave = ? AND resultado IN ({MARCADORES_BASE}) ORDER BY id DESC LIMIT 1")
INSERIR = ("INSERT INTO revisoes (chave, data_transicao, branch, commit_revisado, merge_base, modo, resultado, "
           "saida_json, custo_usd, tokens_entrada, tokens_saida, tokens_cache_leitura, tokens_cache_gravacao, "
           "passos, duracao_ms, criado_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)")


def _json_da_saida(saida: SaidaRevisao | None) -> str | None:
    return None if saida is None else json.dumps(saida.para_dict(), ensure_ascii=False)


def _colunas_da_revisao(registro: RegistroRevisao) -> tuple:
    return (registro.chave, registro.data_transicao, registro.branch, registro.commit, registro.merge_base,
            registro.modo, registro.resultado, _json_da_saida(registro.saida))


def _colunas_das_metricas(metricas: Metricas) -> tuple:
    return (metricas.custo_usd, metricas.tokens_entrada, metricas.tokens_saida, metricas.cache_leitura,
            metricas.cache_gravacao, metricas.passos, metricas.duracao_ms)


def _anterior(linha: sqlite3.Row) -> RevisaoAnterior:
    return RevisaoAnterior(linha["id"], linha["resultado"], linha["branch"], linha["commit_revisado"],
                           linha["merge_base"], SaidaRevisao.de_dict(json.loads(linha["saida_json"])))


class Revisoes:
    def __init__(self, conexao: sqlite3.Connection):
        self._conexao = conexao

    def ja_feita(self, chave: str, data_transicao: str) -> bool:
        return self._conexao.execute(JA_FEITA, (chave, data_transicao)).fetchone() is not None

    def ultima_base(self, chave: str) -> RevisaoAnterior | None:
        linha = self._conexao.execute(ULTIMA_BASE, (chave, *RESULTADOS_BASE)).fetchone()
        return None if linha is None else _anterior(linha)

    def registrar(self, registro: RegistroRevisao) -> int:
        colunas = (*_colunas_da_revisao(registro), *_colunas_das_metricas(registro.metricas), agora_iso())
        with self._conexao:
            cursor = self._conexao.execute(INSERIR, colunas)
        return cast(int, cursor.lastrowid)
