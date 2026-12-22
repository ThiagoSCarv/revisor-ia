"""Vezes em que o limite de uso da assinatura interrompeu o ciclo."""
import sqlite3

from .util import agora_iso


class LimitesDeUso:
    def __init__(self, conexao: sqlite3.Connection):
        self._conexao = conexao

    def registrar(self, chave: str, mensagem: str) -> None:
        with self._conexao:
            self._conexao.execute("INSERT INTO limites (chave, quando, mensagem) VALUES (?, ?, ?)",
                                  (chave, agora_iso(), mensagem))
