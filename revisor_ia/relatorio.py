import os
import re
import sys

from .banco import Banco
from .config import CODIGO_CONFIGURACAO_INVALIDA, ConfiguracaoInvalida, aplicar_arquivo_env, criar_pastas, locais

USO = "uso: python -m revisor_ia.relatorio graves | avaliar <revisão> <índice> certo|errado | mes <AAAA-MM>"
PADRAO_MES = re.compile(r"\d{4}-\d{2}")
MARCAS = {True: "certo", False: "errado", None: "sem avaliação"}


def _graves(banco: Banco, saida) -> None:
    graves = banco.graves()
    for grave in graves:
        achado = grave["achado"]
        print(f"{grave['revisao_id']}:{grave['indice']} {grave['chave']} {achado['arquivo']}:{achado['linha']} "
              f"{achado['problema'][:120]} [{MARCAS[grave['certo']]}]", file=saida)
    avaliados = [g for g in graves if g["certo"] is not None]
    certos = sum(1 for g in avaliados if g["certo"])
    percentual = round(100 * certos / len(avaliados)) if avaliados else 0
    if not avaliados:
        print(f"Graves avaliados: 0 de {len(graves)}; sem avaliações", file=saida)
        return
    print(f"Graves avaliados: {len(avaliados)} de {len(graves)}; certos: {certos} de {len(avaliados)} "
          f"({percentual}%)", file=saida)


def _avaliar(banco: Banco, argumentos: list[str]) -> int:
    try:
        revisao, indice = int(argumentos[1]), int(argumentos[2])
    except ValueError:
        print("revisão e índice precisam ser números inteiros", file=sys.stderr)
        return 2
    if not any(g["revisao_id"] == revisao and g["indice"] == indice for g in banco.graves()):
        print(f"não existe achado grave {revisao}:{indice}; veja o comando graves", file=sys.stderr)
        return 2
    banco.registrar_avaliacao(revisao, indice, argumentos[3] == "certo")
    return 0


def _mes(banco: Banco, ano_mes: str, saida) -> None:
    resumo = banco.resumo_mes(ano_mes)
    print(f"Revisões: {resumo['total']}", file=saida)
    for resultado, quantidade in sorted(resumo["resultados"].items()):
        print(f"  {resultado}: {quantidade}", file=saida)
    print(f"Rodadas: {resumo['rodadas']}", file=saida)
    for decisao, quantidade in sorted(resumo["decisoes"].items()):
        print(f"  {decisao}: {quantidade}", file=saida)
    print(f"Custo equivalente: US$ {resumo['custo']:.2f}", file=saida)
    print(f"Tokens: {resumo['entrada']} de entrada, {resumo['saida']} de saída, {resumo['cache_leitura']} lidos "
          f"do cache, {resumo['cache_gravacao']} gravados no cache", file=saida)
    print(f"Limites de uso atingidos: {resumo['limites']}", file=saida)
    calibragem = resumo["calibragem"]
    print(f"Calibragem: {calibragem['total']} revisões, US$ {calibragem['custo']:.2f}", file=saida)


def main(argumentos=None, banco=None, saida=None) -> int:
    argumentos = sys.argv[1:] if argumentos is None else argumentos
    saida = saida or sys.stdout
    if banco is None:
        try:
            aplicar_arquivo_env(os.environ, None)
            caminho_banco = locais().arquivo_banco
            criar_pastas()
        except ConfiguracaoInvalida as erro:
            print(f"configuração inválida: {erro}", file=sys.stderr)
            return CODIGO_CONFIGURACAO_INVALIDA
        banco = Banco(caminho_banco)
    if argumentos == ["graves"]:
        _graves(banco, saida)
        return 0
    if len(argumentos) == 4 and argumentos[0] == "avaliar" and argumentos[3] in ("certo", "errado"):
        return _avaliar(banco, argumentos)
    if len(argumentos) == 2 and argumentos[0] == "mes" and PADRAO_MES.fullmatch(argumentos[1]):
        _mes(banco, argumentos[1], saida)
        return 0
    print(USO, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
