"""Avaliação humana dos achados graves: cada grave do chamado aparece uma vez, pela revisão mais antiga."""
import json
import sqlite3

from .constantes import Gravidade, Modo

REGISTRAR = "INSERT OR REPLACE INTO avaliacoes (revisao_id, indice, certo) VALUES (?, ?, ?)"
COM_SAIDA = ("SELECT id, chave, saida_json FROM revisoes "
             "WHERE saida_json IS NOT NULL AND COALESCE(modo, '') != ? ORDER BY id")


def _graves_da_revisao(linha: sqlite3.Row) -> list[dict]:
    achados = json.loads(linha["saida_json"])["achados"]
    return [{"revisao_id": linha["id"], "chave": linha["chave"], "indice": indice, "achado": achado}
            for indice, achado in enumerate(achados) if achado["gravidade"] == Gravidade.GRAVE]


def _identidade(grave: dict) -> tuple[str, str, str]:
    achado = grave["achado"]
    return grave["chave"], achado["arquivo"], achado["problema"]


def _sem_repetidos(graves: list[dict]) -> list[dict]:
    primeiros: dict[tuple[str, str, str], dict] = {}
    for grave in graves:
        primeiros.setdefault(_identidade(grave), grave)
    return list(primeiros.values())


class Avaliacoes:
    def __init__(self, conexao: sqlite3.Connection):
        self._conexao = conexao

    def registrar(self, revisao_id: int, indice: int, certo: bool) -> None:
        with self._conexao:
            self._conexao.execute(REGISTRAR, (revisao_id, indice, int(certo)))

    def graves(self) -> list[dict]:
        notas = self._notas()
        linhas = self._conexao.execute(COM_SAIDA, (Modo.CALIBRAGEM,)).fetchall()
        graves = _sem_repetidos([grave for linha in linhas for grave in _graves_da_revisao(linha)])
        return [{**grave, "certo": notas.get((grave["revisao_id"], grave["indice"]))} for grave in graves]

    def _notas(self) -> dict[tuple[int, int], bool]:
        linhas = self._conexao.execute("SELECT revisao_id, indice, certo FROM avaliacoes")
        return {(linha["revisao_id"], linha["indice"]): bool(linha["certo"]) for linha in linhas}
