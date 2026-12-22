"""Histórico dos ciclos: de onde parte a janela da próxima busca no Jira."""
import sqlite3
from datetime import datetime

ULTIMO_OK = "SELECT inicio FROM ciclos WHERE ok = 1 ORDER BY id DESC LIMIT 1"
PRIMEIRO = "SELECT inicio FROM ciclos ORDER BY id LIMIT 1"


class HistoricoDeCiclos:
    def __init__(self, conexao: sqlite3.Connection):
        self._conexao = conexao

    def ultimo_ok(self) -> datetime | None:
        return self._inicio(ULTIMO_OK)

    def inicio_da_janela(self) -> datetime | None:
        return self.ultimo_ok() or self._inicio(PRIMEIRO)

    def registrar(self, inicio: datetime, fim: datetime, ok: bool) -> None:
        with self._conexao:
            self._conexao.execute("INSERT INTO ciclos (inicio, fim, ok) VALUES (?, ?, ?)",
                                  (inicio.isoformat(), fim.isoformat(), int(ok)))

    def _inicio(self, consulta: str) -> datetime | None:
        linha = self._conexao.execute(consulta).fetchone()
        return datetime.fromisoformat(linha["inicio"]) if linha else None
