"""Falhas locais de cada passagem do chamado pelo status, até o aviso de erro repetido."""
import sqlite3

CONTAR = ("INSERT INTO tentativas (chave, data_transicao, quantidade, ultimo_erro) VALUES (?, ?, 1, ?) "
          "ON CONFLICT (chave, data_transicao) DO UPDATE SET quantidade = quantidade + 1, "
          "ultimo_erro = excluded.ultimo_erro")
QUANTIDADE = "SELECT quantidade FROM tentativas WHERE chave = ? AND data_transicao = ?"


class TentativasDoChamado:
    def __init__(self, conexao: sqlite3.Connection):
        self._conexao = conexao

    def contar(self, chave: str, data_transicao: str, erro: str) -> int:
        with self._conexao:
            self._conexao.execute(CONTAR, (chave, data_transicao, erro))
        return self.quantidade(chave, data_transicao)

    def quantidade(self, chave: str, data_transicao: str) -> int:
        linha = self._conexao.execute(QUANTIDADE, (chave, data_transicao)).fetchone()
        return linha["quantidade"] if linha else 0
