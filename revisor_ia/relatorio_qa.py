"""Fechamento do teste de usuário: relatório em Markdown, comentário curto e decisão de devolver.

O relatório junta o preparo do banco, os achados da revisão de código e os dos testers (admin e permissões),
ordenados por gravidade; casos que passaram entram só como contagem. O comentário traz o veredito, a contagem
por gravidade, os achados mais sérios e aponta o anexo.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .config import STATUS_DEVOLUCAO
from .constantes import GRAVIDADES_QUE_DEVOLVEM, Gravidade, GravidadeTeste, StatusCaso
from .modelos import Metricas
from .preparar_banco import PreparoBanco
from .publicador import (GRAVIDADES_DO_ANEXO, Contexto, _documento, _lista, _paragrafo, _prefixo, _texto, _titulo,
                         nome_da_evidencia, nome_do_relatorio_qa)
from .util import achados_de, commit_curto

MAX_ACHADOS_NO_COMENTARIO = 5
LIMITE_TITULO_NO_COMENTARIO = 200
NOMES_DA_GRAVIDADE = {GravidadeTeste.BLOQUEANTE: "Bloqueante", GravidadeTeste.ALTA: "Alta",
                      GravidadeTeste.MEDIA: "Média", GravidadeTeste.BAIXA: "Baixa"}
ORDEM_DA_GRAVIDADE = {gravidade: indice for indice, gravidade in enumerate(GravidadeTeste)}
STATUS_LISTADOS = (StatusCaso.FALHOU, StatusCaso.BLOQUEADO, StatusCaso.DIVERGENCIA)
NOMES_DO_STATUS = {StatusCaso.FALHOU: "falhou", StatusCaso.BLOQUEADO: "bloqueado",
                   StatusCaso.DIVERGENCIA: "divergência"}
VEREDITO_DEVOLVIDO = f"Reprovado no teste de usuário: o chamado será devolvido para {STATUS_DEVOLUCAO}."
VEREDITO_SOMBRA = "Reprovado no teste de usuário. Modo sombra: o chamado não foi devolvido."
VEREDITO_DESLIGADA = "Reprovado no teste de usuário. Devolução automática desligada: o chamado não foi devolvido."
VEREDITO_REVISAO_DEVOLVIDO = f"Reprovado pela revisão de código: o chamado será devolvido para {STATUS_DEVOLUCAO}."
VEREDITO_REVISAO_SOMBRA = "Reprovado pela revisão de código. Modo sombra: o chamado não foi devolvido."
VEREDITO_REVISAO_DESLIGADA = ("Reprovado pela revisão de código. Devolução automática desligada: o chamado não foi "
                              "devolvido.")
VEREDITO_APROVADO = ("Aprovado no teste de usuário: nenhum achado bloqueante ou de gravidade alta, nem grave na "
                     "revisão de código.")
VEREDITO_INCOMPLETO = "Teste de usuário sem resultado completo: o chamado não foi devolvido."


@dataclass
class ResultadoTeste:
    papel: str
    saida: dict | None
    falha: str | None
    metricas: Metricas


def _achados_do_teste(teste: ResultadoTeste) -> list[dict]:
    return (teste.saida or {}).get("achados") or []


def _casos_do_teste(teste: ResultadoTeste) -> list[dict]:
    return (teste.saida or {}).get("casos") or []


def deve_devolver(saida_revisao: dict | None, testes: list[ResultadoTeste]) -> bool:
    if saida_revisao and achados_de(saida_revisao, Gravidade.GRAVE):
        return True
    return any(achado["gravidade"] in GRAVIDADES_QUE_DEVOLVEM
               for teste in testes for achado in _achados_do_teste(teste))


def resultado_completo(testes: list[ResultadoTeste]) -> bool:
    """Falso sem tester, com tester que não deu saída ou com resultado incompleto: aí não se aprova."""
    return bool(testes) and all(teste.saida is not None and not teste.saida.get("incompleto") for teste in testes)


def evidencias_validas(testes: list[ResultadoTeste], pasta: Path) -> list[Path]:
    """Evidências dos achados e dos casos que falharam que existem como arquivo dentro de `pasta`, sem repetir."""
    raiz = pasta.resolve()
    validas = []
    for teste in testes:
        nomes = [nome for achado in _achados_do_teste(teste) for nome in achado["evidencias"]]
        nomes += [nome for caso in _casos_do_teste(teste) if caso["status"] == StatusCaso.FALHOU
                  for nome in caso["evidencias"]]
        for nome in nomes:
            try:
                caminho = (raiz / nome).resolve()
                dentro = caminho.is_relative_to(raiz) and caminho.is_file()
            except (OSError, ValueError):
                dentro = False
            if dentro and caminho not in validas:
                validas.append(caminho)
    return validas


def _achados_ordenados(testes: list[ResultadoTeste]) -> list[tuple[str, dict]]:
    achados = [(teste.papel, achado) for teste in testes for achado in _achados_do_teste(teste)]
    return sorted(achados, key=lambda par: ORDEM_DA_GRAVIDADE.get(par[1]["gravidade"], len(ORDEM_DA_GRAVIDADE)))


def _local(arquivo: str, linha: int) -> str:
    if not arquivo:
        return ""
    return f"{arquivo}:{linha}" if linha and linha > 0 else arquivo


def _duracao(ms: int) -> str:
    minutos = round(ms / 60_000)
    return f"{minutos} min" if minutos else "menos de 1 min"


def _cabecalho(chave, preparo_banco, testes, ctx) -> list[str]:
    partes = [f"# Teste de usuário — {chave}"]
    if preparo_banco and preparo_banco.falha_ao_devolver:
        partes.append(f"> **{preparo_banco.falha_ao_devolver}**")
    linhas = []
    if ctx and ctx.branch:
        linhas.append(f"- Branch: {ctx.branch}" + (f" · commit {commit_curto(ctx.commit)}" if ctx.commit else ""))
    if preparo_banco:
        analise = preparo_banco.analise
        novas = ", ".join(analise.novas) or "nenhuma"
        linhas.append(f"- Banco: versão da master {analise.versao_master}; migrações novas da branch: {novas}; "
                      f"{'resetado para a master antes de subir' if preparo_banco.resetou else 'não resetado'}")
    total = Metricas()
    if ctx:
        total.somar(ctx.metricas)
    for teste in testes:
        total.somar(teste.metricas)
    linhas.append(f"- Duração: {_duracao(total.duracao_ms)} · custo equivalente US$ {total.custo_usd:.2f}")
    partes.append("\n".join(linhas))
    return partes


def _versoes(linhas) -> str:
    return ", ".join(linha.versao for linha in linhas) or "nenhuma"


def _secao_banco(preparo_banco: PreparoBanco | None) -> list[str]:
    if preparo_banco is None:
        return []
    linhas = [f"- Linhas de versão apagadas antes de subir: {_versoes(preparo_banco.excluidas_antes)}",
              f"- Linhas de versão apagadas no fim: {_versoes(preparo_banco.excluidas_depois)}"]
    linhas += [f"- {achado}" for achado in preparo_banco.achados]
    return ["## Banco", "\n".join(linhas)]


def _achado_da_revisao_md(achado: dict) -> str:
    local = _local(achado["arquivo"], achado["linha"]) or "sem arquivo"
    linhas = [f"- **{local}** — {achado['problema']}"]
    if achado["cenario"].strip():
        linhas.append(f"  - Cenário: {achado['cenario']}")
    if achado["sugestao"].strip():
        linhas.append(f"  - Sugestão: {achado['sugestao']}")
    return "\n".join(linhas)


def _secao_revisao(saida_revisao: dict | None) -> list[str]:
    if saida_revisao is None:
        return ["## Revisão de código", "A revisão de código não rodou: não há achados dela neste relatório."]
    partes = ["## Revisão de código"]
    if not saida_revisao["achados"]:
        partes.append("Sem achados.")
    for gravidade, titulo in GRAVIDADES_DO_ANEXO:
        achados = achados_de(saida_revisao, gravidade)
        if achados:
            partes += [f"### {titulo}", "\n".join(_achado_da_revisao_md(a) for a in achados)]
    return partes


def _achado_do_teste_md(papel: str, achado: dict) -> str:
    nome = NOMES_DA_GRAVIDADE.get(achado["gravidade"], achado["gravidade"])
    linhas = [f"- **[{nome}] {achado['titulo']}** (tester {papel}, caso {achado['caso']})"]
    local = _local(achado["arquivo"], achado["linha"])
    if local:
        linhas.append(f"  - Código: {local}")
    linhas += [f"  - Cenário: {achado['cenario']}", f"  - Esperado: {achado['esperado']}",
               f"  - Obtido: {achado['obtido']}"]
    if achado["evidencias"]:
        linhas.append(f"  - Evidências: {', '.join(nome_da_evidencia(nome) for nome in achado['evidencias'])}")
    return "\n".join(linhas)


def _secao_achados_dos_testes(testes: list[ResultadoTeste]) -> list[str]:
    achados = _achados_ordenados(testes)
    corpo = "\n".join(_achado_do_teste_md(papel, achado) for papel, achado in achados) or "Sem achados."
    return ["## Achados do teste de usuário", corpo]


def _contagem_de_casos(casos: list[dict]) -> str:
    def contar(status):
        return sum(1 for caso in casos if caso["status"] == status)
    return (f"{contar(StatusCaso.PASSOU)} passaram, {contar(StatusCaso.FALHOU)} falharam, "
            f"{contar(StatusCaso.BLOQUEADO)} bloqueados, {contar(StatusCaso.DIVERGENCIA)} com divergência")


def _secao_casos(testes: list[ResultadoTeste]) -> list[str]:
    if not testes:
        return []
    partes = ["## Casos"]
    for teste in testes:
        if teste.saida is None:
            partes.append(f"### Tester {teste.papel}\nNão rodou: {teste.falha or 'sem saída'}")
            continue
        casos = _casos_do_teste(teste)
        linhas = [f"Casos: {_contagem_de_casos(casos)}."]
        if teste.saida.get("incompleto"):
            linhas.append("Resultado incompleto: o tester parou antes do fim; casos não rodados contam como "
                          "bloqueados.")
        if teste.falha:
            linhas.append(f"Falha: {teste.falha}")
        linhas += [f"- {caso['id']} ({NOMES_DO_STATUS[caso['status']]}): {caso['obtido']}" for caso in casos
                   if caso["status"] in STATUS_LISTADOS]
        partes.append(f"### Tester {teste.papel}\n" + "\n".join(linhas))
    return partes


def _secao_lista(titulo: str, itens: list[str]) -> list[str]:
    if not itens:
        return []
    return [f"## {titulo}", "\n".join(f"- {item}" for item in itens)]


def montar_relatorio(chave: str, preparo_banco: PreparoBanco | None, saida_revisao: dict | None,
                     testes: list[ResultadoTeste], nao_anexados: list[str], ctx: Contexto | None = None, *,
                     perguntas: Sequence[str] = ()) -> str:
    """`perguntas`: as do plano de teste que ficaram sem gabarito (o chamado não diz o comportamento esperado)."""
    nao_limpos = [f"{item} (tester {teste.papel})" for teste in testes
                  for item in (teste.saida or {}).get("dados_nao_limpos") or []]
    partes = (_cabecalho(chave, preparo_banco, testes, ctx) + _secao_banco(preparo_banco)
              + _secao_achados_dos_testes(testes) + _secao_revisao(saida_revisao) + _secao_casos(testes)
              + _secao_lista("Perguntas sem gabarito", list(perguntas))
              + _secao_lista("Dados não limpos", nao_limpos)
              + _secao_lista("Evidências não anexadas (tamanho, tipo, ilegível ou com credencial)", nao_anexados))
    return "\n\n".join(partes) + "\n"


def _veredito(sombra: bool, devolve: bool, devolucao_ligada: bool, completo: bool, pelo_teste: bool) -> str:
    """`pelo_teste` falso com `devolve`: só o grave da revisão de código reprova (os testers não acharam nada sério)."""
    if not devolve:
        return VEREDITO_APROVADO if completo else VEREDITO_INCOMPLETO
    if sombra:
        return VEREDITO_SOMBRA if pelo_teste else VEREDITO_REVISAO_SOMBRA
    if not devolucao_ligada:
        return VEREDITO_DESLIGADA if pelo_teste else VEREDITO_REVISAO_DESLIGADA
    return VEREDITO_DEVOLVIDO if pelo_teste else VEREDITO_REVISAO_DEVOLVIDO


def _resumo_curto(texto: str) -> str:
    texto = " ".join(texto.split())
    if len(texto) <= LIMITE_TITULO_NO_COMENTARIO:
        return texto
    return texto[:LIMITE_TITULO_NO_COMENTARIO - 1] + "…"


def montar_comentario_qa(chave: str, sombra: bool, testes: list[ResultadoTeste], devolve: bool, *,
                         devolucao_ligada: bool, preparo_banco: PreparoBanco | None) -> dict:
    """`devolve` é a decisão de `deve_devolver`; `devolucao_ligada` é o REVISOR_DEVOLVER (obrigatório: sem ele o
    comentário podia dizer que devolve com a devolução desligada). Banco que não voltou à master é o 1º parágrafo."""
    achados = _achados_ordenados(testes)
    contagem = {gravidade: sum(1 for _, achado in achados if achado["gravidade"] == gravidade)
                for gravidade in GravidadeTeste}
    pelo_teste = any(achado["gravidade"] in GRAVIDADES_QUE_DEVOLVEM for _, achado in achados)
    veredito = _veredito(sombra, devolve, devolucao_ligada, resultado_completo(testes), pelo_teste)
    blocos = [_titulo(f"{_prefixo(sombra)} · teste de usuário")]
    if preparo_banco and preparo_banco.falha_ao_devolver:
        blocos.append(_paragrafo(_texto(preparo_banco.falha_ao_devolver, negrito=True)))
    blocos += [_paragrafo(_texto(veredito, negrito=True)),
               _paragrafo(_texto(f"Achados do teste: {contagem[GravidadeTeste.BLOQUEANTE]} bloqueante(s), "
                                 f"{contagem[GravidadeTeste.ALTA]} alta(s), {contagem[GravidadeTeste.MEDIA]} "
                                 f"média(s), {contagem[GravidadeTeste.BAIXA]} baixa(s)."))]
    for teste in testes:
        if teste.saida is None:
            blocos.append(_paragrafo(_texto(f"O tester {teste.papel} não rodou: {_resumo_curto(teste.falha or '')}")))
        elif teste.saida.get("incompleto"):
            blocos.append(_paragrafo(_texto(f"O resultado do tester {teste.papel} está incompleto.")))
    if achados:
        itens = [_paragrafo(_texto(f"[{NOMES_DA_GRAVIDADE.get(a['gravidade'], a['gravidade'])}]", negrito=True),
                            _texto(f" {_resumo_curto(a['titulo'])} (caso {a['caso']})"))
                 for _, a in achados[:MAX_ACHADOS_NO_COMENTARIO]]
        blocos.append(_lista(itens))
    blocos.append(_paragrafo(_texto("Detalhes no anexo "), _texto(nome_do_relatorio_qa(chave), negrito=True),
                             _texto(".")))
    return _documento(blocos)
