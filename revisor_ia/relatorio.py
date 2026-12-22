"""Linha de comando do relatório: os graves, a avaliação de cada um e o resumo do mês."""
import re
import sqlite3
import sys
from collections.abc import Sequence
from typing import TextIO

from .avaliacoes import Avaliacoes
from .config import ARQUIVO_BANCO
from .esquema import abrir
from .resumo import ResumoDoMes

USO = "uso: python -m revisor_ia.relatorio graves | avaliar <revisão> <índice> certo|errado | mes <AAAA-MM>"
PADRAO_MES = re.compile(r"\d{4}-\d{2}")
MARCAS = {True: "certo", False: "errado", None: "sem avaliação"}


def _graves(avaliacoes: Avaliacoes, saida: TextIO) -> None:
    graves = avaliacoes.graves()
    for grave in graves:
        achado = grave["achado"]
        print(f"{grave['revisao_id']}:{grave['indice']} {grave['chave']} {achado['arquivo']}:{achado['linha']} "
              f"{achado['problema'][:120]} [{MARCAS[grave['certo']]}]", file=saida)
    print(_taxa_de_acerto(graves), file=saida)


def _taxa_de_acerto(graves: list[dict]) -> str:
    notas = [grave["certo"] for grave in graves if grave["certo"] is not None]
    if not notas:
        return f"Graves avaliados: 0 de {len(graves)}; sem avaliações"
    certos = sum(notas)
    percentual = round(100 * certos / len(notas))
    return f"Graves avaliados: {len(notas)} de {len(graves)}; certos: {certos} de {len(notas)} ({percentual}%)"


def _avaliar(avaliacoes: Avaliacoes, argumentos: Sequence[str]) -> int:
    try:
        revisao, indice = int(argumentos[1]), int(argumentos[2])
    except ValueError:
        print("revisão e índice precisam ser números inteiros", file=sys.stderr)
        return 2
    if not any(grave["revisao_id"] == revisao and grave["indice"] == indice for grave in avaliacoes.graves()):
        print(f"não existe achado grave {revisao}:{indice}; veja o comando graves", file=sys.stderr)
        return 2
    avaliacoes.registrar(revisao, indice, argumentos[3] == "certo")
    return 0


def _mes(do_mes: ResumoDoMes, saida: TextIO) -> None:
    resumo = do_mes.para_dict()
    print(f"Revisões: {resumo['total']}", file=saida)
    for resultado, quantidade in sorted(resumo["resultados"].items()):
        print(f"  {resultado}: {quantidade}", file=saida)
    print(f"Custo equivalente: US$ {resumo['custo']:.2f}", file=saida)
    print(f"Tokens: {resumo['entrada']} de entrada, {resumo['saida']} de saída, {resumo['cache_leitura']} lidos "
          f"do cache, {resumo['cache_gravacao']} gravados no cache", file=saida)
    print(f"Limites de uso atingidos: {resumo['limites']}", file=saida)
    calibragem = resumo["calibragem"]
    print(f"Calibragem: {calibragem['total']} revisões, US$ {calibragem['custo']:.2f}", file=saida)


def main(argumentos: Sequence[str] | None = None, conexao: sqlite3.Connection | None = None,
         saida: TextIO | None = None) -> int:
    pedido = list(sys.argv[1:] if argumentos is None else argumentos)
    return _executar(pedido, abrir(ARQUIVO_BANCO) if conexao is None else conexao, saida or sys.stdout)


def _executar(pedido: list[str], conexao: sqlite3.Connection, saida: TextIO) -> int:
    if pedido == ["graves"]:
        _graves(Avaliacoes(conexao), saida)
        return 0
    if len(pedido) == 4 and pedido[0] == "avaliar" and pedido[3] in ("certo", "errado"):
        return _avaliar(Avaliacoes(conexao), pedido)
    if len(pedido) == 2 and pedido[0] == "mes" and PADRAO_MES.fullmatch(pedido[1]):
        _mes(ResumoDoMes(conexao, pedido[1]), saida)
        return 0
    print(USO, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
