import json
import sqlite3
from datetime import UTC, datetime

from .constantes import Decisao, Etapa, Gravidade, Modo, ResultadoRevisao
from .modelos import DevolucaoPendente, RegistroRevisao, RegistroTeste, RevisaoAnterior

# OK e GRAVE são o que a revisão grava desde que a decisão saiu dela; os outros três são decisões, que as linhas
# gravadas antes das rodadas guardavam em `revisoes.resultado`.
RESULTADOS_BASE = (ResultadoRevisao.OK, ResultadoRevisao.GRAVE, Decisao.DEVOLVIDO, Decisao.REPROVADO_SEM_DEVOLUCAO,
                   Decisao.DEVOLUCAO_FALHOU)
VERSAO_DO_ESQUEMA = 1
# Antes das rodadas, a linha em revisoes já tirava o chamado da fila: cada uma vira uma rodada fechada, uma vez só,
# no vocabulário de hoje: sem resultado da revisão é INCOMPLETO, e quem parou antes da revisão não tem etapa.
MIGRACAO_RODADAS = """
INSERT OR IGNORE INTO rodadas (chave, data_transicao, etapas, decisao, criado_em)
SELECT chave, data_transicao,
       CASE WHEN resultado IN ('sem_branch', 'diff_vazio', 'branch_ambigua', 'erro_repetido') THEN ''
            ELSE 'revisao' END,
       CASE WHEN resultado IN ('falha', 'teto_passos', 'credencial') THEN 'incompleto' ELSE resultado END,
       criado_em
FROM revisoes WHERE COALESCE(modo, '') != 'calibragem';
"""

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
CREATE TABLE IF NOT EXISTS rodadas (
    id INTEGER PRIMARY KEY,
    chave TEXT NOT NULL,
    data_transicao TEXT NOT NULL,
    etapas TEXT NOT NULL,
    decisao TEXT NOT NULL,
    criado_em TEXT NOT NULL,
    UNIQUE (chave, data_transicao)
);
CREATE TABLE IF NOT EXISTS avaliacoes (
    revisao_id INTEGER NOT NULL,
    indice INTEGER NOT NULL,
    certo INTEGER NOT NULL,
    PRIMARY KEY (revisao_id, indice)
);
CREATE TABLE IF NOT EXISTS testes_usuario (
    id INTEGER PRIMARY KEY,
    chave TEXT NOT NULL,
    data_transicao TEXT NOT NULL,
    commit_testado TEXT,
    resultado TEXT NOT NULL,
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
CREATE TABLE IF NOT EXISTS devolucoes_pendentes (
    chave TEXT NOT NULL,
    data_transicao TEXT NOT NULL,
    versao_master TEXT NOT NULL,
    novas TEXT NOT NULL,
    versao_inicial TEXT NOT NULL,
    criado_em TEXT NOT NULL,
    PRIMARY KEY (chave, data_transicao)
);
"""


def agora_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Banco:
    def __init__(self, caminho: str):
        self.con = sqlite3.connect(caminho)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(ESQUEMA)
        self._migrar()

    def _migrar(self) -> None:
        if self.con.execute("PRAGMA user_version").fetchone()[0] >= VERSAO_DO_ESQUEMA:
            return
        with self.con:
            self.con.execute(MIGRACAO_RODADAS.strip())
            self.con.execute(f"PRAGMA user_version = {VERSAO_DO_ESQUEMA}")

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

    def rodada_fechada(self, chave: str, data_transicao: str) -> bool:
        """A rodada do par terminou (decisão gravada): o chamado sai da fila. Etapa gravada sem decisão (crash, Stop,
        erro numa etapa seguinte) deixa o chamado pendente."""
        linha = self.con.execute("SELECT 1 FROM rodadas WHERE chave = ? AND data_transicao = ?",
                                 (chave, data_transicao)).fetchone()
        return linha is not None

    def registrar_rodada(self, chave: str, data_transicao: str, etapas: tuple[Etapa, ...],
                         decisao: Decisao) -> None:
        with self.con:
            self.con.execute("INSERT INTO rodadas (chave, data_transicao, etapas, decisao, criado_em) "
                             "VALUES (?, ?, ?, ?, ?)", (chave, data_transicao, ",".join(etapas), decisao, agora_iso()))

    def revisao_da_rodada(self, chave: str, data_transicao: str) -> tuple[str, dict | None] | None:
        """(resultado, saida) da revisão já gravada para o par, para a rodada retomada não revisar de novo."""
        linha = self.con.execute("SELECT resultado, saida_json FROM revisoes WHERE chave = ? AND data_transicao = ?",
                                 (chave, data_transicao)).fetchone()
        if linha is None:
            return None
        return linha["resultado"], None if linha["saida_json"] is None else json.loads(linha["saida_json"])

    def ultima_revisao_base(self, chave: str) -> RevisaoAnterior | None:
        marcadores = ", ".join("?" * len(RESULTADOS_BASE))
        linha = self.con.execute(
            "SELECT id, resultado, branch, commit_revisado, merge_base, saida_json FROM revisoes "
            f"WHERE chave = ? AND resultado IN ({marcadores}) ORDER BY id DESC LIMIT 1",
            (chave, *RESULTADOS_BASE)).fetchone()
        if linha is None:
            return None
        return RevisaoAnterior(linha["id"], linha["resultado"], linha["branch"], linha["commit_revisado"],
                               linha["merge_base"], json.loads(linha["saida_json"]))

    def registrar_revisao(self, registro: RegistroRevisao) -> int:
        m = registro.metricas
        saida_json = None if registro.saida is None else json.dumps(registro.saida, ensure_ascii=False)
        with self.con:
            cursor = self.con.execute(
                "INSERT INTO revisoes (chave, data_transicao, branch, commit_revisado, merge_base, modo, resultado, "
                "saida_json, custo_usd, tokens_entrada, tokens_saida, tokens_cache_leitura, tokens_cache_gravacao, "
                "passos, duracao_ms, criado_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (registro.chave, registro.data_transicao, registro.branch, registro.commit, registro.merge_base,
                 registro.modo, registro.resultado, saida_json, m.custo_usd, m.tokens_entrada, m.tokens_saida,
                 m.cache_leitura, m.cache_gravacao, m.passos, m.duracao_ms, agora_iso()))
        if cursor.lastrowid is None:  # após um INSERT bem-sucedido o sqlite sempre informa o id
            raise RuntimeError("sqlite não informou o id da revisão gravada")
        return cursor.lastrowid

    def registrar_teste_usuario(self, registro: RegistroTeste) -> None:
        metricas = registro.metricas
        with self.con:
            self.con.execute(
                "INSERT INTO testes_usuario (chave, data_transicao, commit_testado, resultado, custo_usd, "
                "tokens_entrada, tokens_saida, tokens_cache_leitura, tokens_cache_gravacao, passos, duracao_ms, "
                "criado_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (registro.chave, registro.data_transicao, registro.commit, registro.resultado, metricas.custo_usd,
                 metricas.tokens_entrada, metricas.tokens_saida, metricas.cache_leitura, metricas.cache_gravacao,
                 metricas.passos, metricas.duracao_ms, agora_iso()))

    def teste_da_rodada(self, chave: str, data_transicao: str) -> str | None:
        """O resultado do teste de usuário já gravado para o par, para a rodada retomada não testar de novo."""
        linha = self.con.execute("SELECT resultado FROM testes_usuario WHERE chave = ? AND data_transicao = ?",
                                 (chave, data_transicao)).fetchone()
        if linha is None:
            return None
        return str(linha["resultado"])

    def anotar_devolucao(self, devolucao: DevolucaoPendente) -> None:
        """O banco do ERP saiu da versão inicial: até `esquecer_devolucao`, um crash deixa a devolução por fazer."""
        with self.con:
            self.con.execute(
                "INSERT OR REPLACE INTO devolucoes_pendentes (chave, data_transicao, versao_master, novas, "
                "versao_inicial, criado_em) VALUES (?, ?, ?, ?, ?, ?)",
                (devolucao.chave, devolucao.data_transicao, devolucao.versao_master, ",".join(devolucao.novas),
                 devolucao.versao_inicial, agora_iso()))

    def devolucoes_pendentes(self) -> list[DevolucaoPendente]:
        linhas = self.con.execute("SELECT chave, data_transicao, versao_master, novas, versao_inicial "
                                  "FROM devolucoes_pendentes ORDER BY criado_em").fetchall()
        return [DevolucaoPendente(linha["chave"], linha["data_transicao"], linha["versao_master"],
                                  tuple(versao for versao in linha["novas"].split(",") if versao),
                                  linha["versao_inicial"]) for linha in linhas]

    def esquecer_devolucao(self, chave: str, data_transicao: str) -> None:
        with self.con:
            self.con.execute("DELETE FROM devolucoes_pendentes WHERE chave = ? AND data_transicao = ?",
                             (chave, data_transicao))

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
            "WHERE saida_json IS NOT NULL AND COALESCE(modo, '') != ? ORDER BY id", (Modo.CALIBRAGEM,)).fetchall()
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
            "GROUP BY resultado", (filtro, Modo.CALIBRAGEM))}
        somas = self.con.execute(
            "SELECT COALESCE(SUM(custo_usd), 0) AS custo, COALESCE(SUM(tokens_entrada), 0) AS entrada, "
            "COALESCE(SUM(tokens_saida), 0) AS saida, COALESCE(SUM(tokens_cache_leitura), 0) AS cache_leitura, "
            "COALESCE(SUM(tokens_cache_gravacao), 0) AS cache_gravacao FROM revisoes "
            "WHERE criado_em LIKE ? AND COALESCE(modo, '') != ?", (filtro, Modo.CALIBRAGEM)).fetchone()
        calibragem = self.con.execute(
            "SELECT COUNT(*) AS total, COALESCE(SUM(custo_usd), 0) AS custo FROM revisoes "
            "WHERE criado_em LIKE ? AND modo = ?", (filtro, Modo.CALIBRAGEM)).fetchone()
        limites = self.con.execute("SELECT COUNT(*) FROM limites WHERE quando LIKE ?", (filtro,)).fetchone()[0]
        decisoes = {linha["decisao"]: linha["n"] for linha in self.con.execute(
            "SELECT decisao, COUNT(*) AS n FROM rodadas WHERE criado_em LIKE ? GROUP BY decisao", (filtro,))}
        return {"total": sum(resultados.values()), "resultados": resultados, **dict(somas), "limites": limites,
                "calibragem": dict(calibragem), "rodadas": sum(decisoes.values()), "decisoes": decisoes}
