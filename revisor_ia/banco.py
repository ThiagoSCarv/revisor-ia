import json
import sqlite3
from datetime import datetime, timezone
from typing import cast

from .modelos import RegistroRevisao, RevisaoAnterior
from .constantes import Gravidade, Modo, Resultado
from .dominio import SaidaRevisao

MODO_CALIBRAGEM = Modo.CALIBRAGEM
RESULTADOS_BASE = (Resultado.OK, Resultado.DEVOLVIDO, Resultado.GRAVE_SEM_DEVOLUCAO, Resultado.DEVOLUCAO_FALHOU)

ESQUEMA = """
CREATE TABLE IF NOT EXISTS ciclos (
    id INTEGER PRIMARY KEY,
    inicio TEXT NOT NULL,
    fim TEXT NOT NULL,
    ok INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS revisoes (
    id INTEGER PRIMARY KEY,
    chave TEXT NOT NULL,
    data_transicao TEXT NOT NULL,
    branch TEXT,
    commit_revisado TEXT,
    merge_base TEXT,
    modo TEXT,
    resultado TEXT NOT NULL,
    saida_json TEXT,
    custo_usd REAL,
    tokens_entrada INTEGER,
    tokens_saida INTEGER,
    tokens_cache_leitura INTEGER,
    tokens_cache_gravacao INTEGER,
    passos INTEGER,
    duracao_ms INTEGER,
    criado_em TEXT NOT NULL,
    UNIQUE (chave, data_transicao)
);
CREATE TABLE IF NOT EXISTS limites (
    id INTEGER PRIMARY KEY,
    chave TEXT NOT NULL,
    quando TEXT NOT NULL,
    mensagem TEXT
);
CREATE TABLE IF NOT EXISTS tentativas (
    chave TEXT NOT NULL,
    data_transicao TEXT NOT NULL,
    quantidade INTEGER NOT NULL,
    ultimo_erro TEXT,
    PRIMARY KEY (chave, data_transicao)
);
CREATE TABLE IF NOT EXISTS avaliacoes (
    revisao_id INTEGER NOT NULL,
    indice INTEGER NOT NULL,
    certo INTEGER NOT NULL,
    PRIMARY KEY (revisao_id, indice)
);
"""


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Banco:
    def __init__(self, caminho: str):
        self.con = sqlite3.connect(caminho)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(ESQUEMA)

    def ultimo_ciclo_ok(self) -> datetime | None:
        linha = self.con.execute("SELECT inicio FROM ciclos WHERE ok = 1 ORDER BY id DESC LIMIT 1").fetchone()
        return datetime.fromisoformat(linha["inicio"]) if linha else None

    def inicio_da_janela(self) -> datetime | None:
        linha = self.con.execute("SELECT inicio FROM ciclos WHERE ok = 1 ORDER BY id DESC LIMIT 1").fetchone()
        linha = linha or self.con.execute("SELECT inicio FROM ciclos ORDER BY id LIMIT 1").fetchone()
        return datetime.fromisoformat(linha["inicio"]) if linha else None

    def registrar_ciclo(self, inicio: datetime, fim: datetime, ok: bool) -> None:
        with self.con:
            self.con.execute("INSERT INTO ciclos (inicio, fim, ok) VALUES (?, ?, ?)",
                             (inicio.isoformat(), fim.isoformat(), int(ok)))

    def ja_revisado(self, chave: str, data_transicao: str) -> bool:
        linha = self.con.execute("SELECT 1 FROM revisoes WHERE chave = ? AND data_transicao = ?",
                                 (chave, data_transicao)).fetchone()
        return linha is not None

    def ultima_revisao_base(self, chave: str) -> RevisaoAnterior | None:
        marcadores = ", ".join("?" * len(RESULTADOS_BASE))
        linha = self.con.execute(
            "SELECT id, resultado, branch, commit_revisado, merge_base, saida_json FROM revisoes "
            f"WHERE chave = ? AND resultado IN ({marcadores}) ORDER BY id DESC LIMIT 1",
            (chave, *RESULTADOS_BASE)).fetchone()
        if linha is None:
            return None
        return RevisaoAnterior(linha["id"], linha["resultado"], linha["branch"], linha["commit_revisado"],
                               linha["merge_base"], SaidaRevisao.de_dict(json.loads(linha["saida_json"])))

    def registrar_revisao(self, registro: RegistroRevisao) -> int:
        m = registro.metricas
        saida_json = None if registro.saida is None else json.dumps(registro.saida.para_dict(), ensure_ascii=False)
        with self.con:
            cursor = self.con.execute(
                "INSERT INTO revisoes (chave, data_transicao, branch, commit_revisado, merge_base, modo, resultado, "
                "saida_json, custo_usd, tokens_entrada, tokens_saida, tokens_cache_leitura, tokens_cache_gravacao, "
                "passos, duracao_ms, criado_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (registro.chave, registro.data_transicao, registro.branch, registro.commit, registro.merge_base,
                 registro.modo, registro.resultado, saida_json, m.custo_usd, m.tokens_entrada, m.tokens_saida,
                 m.cache_leitura, m.cache_gravacao, m.passos, m.duracao_ms, agora_iso()))
        return cast(int, cursor.lastrowid)

    def registrar_limite(self, chave: str, mensagem: str) -> None:
        with self.con:
            self.con.execute("INSERT INTO limites (chave, quando, mensagem) VALUES (?, ?, ?)",
                             (chave, agora_iso(), mensagem))

    def contar_tentativa(self, chave: str, data_transicao: str, erro: str) -> int:
        with self.con:
            self.con.execute(
                "INSERT INTO tentativas (chave, data_transicao, quantidade, ultimo_erro) VALUES (?, ?, 1, ?) "
                "ON CONFLICT (chave, data_transicao) DO UPDATE SET quantidade = quantidade + 1, "
                "ultimo_erro = excluded.ultimo_erro", (chave, data_transicao, erro))
        return self.tentativas(chave, data_transicao)

    def tentativas(self, chave: str, data_transicao: str) -> int:
        linha = self.con.execute("SELECT quantidade FROM tentativas WHERE chave = ? AND data_transicao = ?",
                                 (chave, data_transicao)).fetchone()
        return linha["quantidade"] if linha else 0

    def registrar_avaliacao(self, revisao_id: int, indice: int, certo: bool) -> None:
        with self.con:
            self.con.execute("INSERT OR REPLACE INTO avaliacoes (revisao_id, indice, certo) VALUES (?, ?, ?)",
                             (revisao_id, indice, int(certo)))

    def graves(self) -> list[dict]:
        avaliacoes = {(linha["revisao_id"], linha["indice"]): bool(linha["certo"])
                      for linha in self.con.execute("SELECT revisao_id, indice, certo FROM avaliacoes")}
        linhas = self.con.execute(
            "SELECT id, chave, saida_json FROM revisoes "
            "WHERE saida_json IS NOT NULL AND COALESCE(modo, '') != ? ORDER BY id", (MODO_CALIBRAGEM,)).fetchall()
        graves, vistos = [], set()
        for linha in linhas:
            for indice, achado in enumerate(json.loads(linha["saida_json"])["achados"]):
                identidade = (linha["chave"], achado["arquivo"], achado["problema"])
                if achado["gravidade"] == Gravidade.GRAVE and identidade not in vistos:
                    vistos.add(identidade)
                    graves.append({"revisao_id": linha["id"], "chave": linha["chave"], "indice": indice,
                                   "achado": achado, "certo": avaliacoes.get((linha["id"], indice))})
        return graves

    def resumo_mes(self, ano_mes: str) -> dict:
        filtro = f"{ano_mes}%"
        resultados = {linha["resultado"]: linha["n"] for linha in self.con.execute(
            "SELECT resultado, COUNT(*) AS n FROM revisoes WHERE criado_em LIKE ? AND COALESCE(modo, '') != ? "
            "GROUP BY resultado", (filtro, MODO_CALIBRAGEM))}
        somas = self.con.execute(
            "SELECT COALESCE(SUM(custo_usd), 0) AS custo, COALESCE(SUM(tokens_entrada), 0) AS entrada, "
            "COALESCE(SUM(tokens_saida), 0) AS saida, COALESCE(SUM(tokens_cache_leitura), 0) AS cache_leitura, "
            "COALESCE(SUM(tokens_cache_gravacao), 0) AS cache_gravacao FROM revisoes "
            "WHERE criado_em LIKE ? AND COALESCE(modo, '') != ?", (filtro, MODO_CALIBRAGEM)).fetchone()
        calibragem = self.con.execute(
            "SELECT COUNT(*) AS total, COALESCE(SUM(custo_usd), 0) AS custo FROM revisoes "
            "WHERE criado_em LIKE ? AND modo = ?", (filtro, MODO_CALIBRAGEM)).fetchone()
        limites = self.con.execute("SELECT COUNT(*) FROM limites WHERE quando LIKE ?", (filtro,)).fetchone()[0]
        return {"total": sum(resultados.values()), "resultados": resultados, **dict(somas), "limites": limites,
                "calibragem": dict(calibragem)}
