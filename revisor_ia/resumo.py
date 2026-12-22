"""Resumo de um mês: resultados, custo e tokens das revisões, com a calibragem à parte."""
import sqlite3

from .constantes import Modo

RESULTADOS = ("SELECT resultado, COUNT(*) AS quantidade FROM revisoes "
              "WHERE criado_em LIKE ? AND COALESCE(modo, '') != ? GROUP BY resultado")
SOMAS = ("SELECT COALESCE(SUM(custo_usd), 0) AS custo, COALESCE(SUM(tokens_entrada), 0) AS entrada, "
         "COALESCE(SUM(tokens_saida), 0) AS saida, COALESCE(SUM(tokens_cache_leitura), 0) AS cache_leitura, "
         "COALESCE(SUM(tokens_cache_gravacao), 0) AS cache_gravacao FROM revisoes "
         "WHERE criado_em LIKE ? AND COALESCE(modo, '') != ?")
CALIBRAGEM = ("SELECT COUNT(*) AS total, COALESCE(SUM(custo_usd), 0) AS custo FROM revisoes "
              "WHERE criado_em LIKE ? AND modo = ?")
LIMITES = "SELECT COUNT(*) AS limites FROM limites WHERE quando LIKE ?"


class ResumoDoMes:
    def __init__(self, conexao: sqlite3.Connection, ano_mes: str):
        self._conexao = conexao
        self._filtro = f"{ano_mes}%"

    def para_dict(self) -> dict:
        resultados = self._resultados()
        return {"total": sum(resultados.values()), "resultados": resultados,
                **self._linha(SOMAS, Modo.CALIBRAGEM), **self._linha(LIMITES),
                "calibragem": self._linha(CALIBRAGEM, Modo.CALIBRAGEM)}

    def _resultados(self) -> dict[str, int]:
        linhas = self._conexao.execute(RESULTADOS, (self._filtro, Modo.CALIBRAGEM))
        return {linha["resultado"]: linha["quantidade"] for linha in linhas}

    def _linha(self, consulta: str, *parametros: str) -> dict:
        return dict(self._conexao.execute(consulta, (self._filtro, *parametros)).fetchone())
