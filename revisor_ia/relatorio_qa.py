"""Fechamento do teste de usuário: relatório em Markdown, comentário curto e se o teste reprova.

O relatório junta o preparo do banco e os achados dos testers (admin e permissões), ordenados por gravidade, e, se
a revisão de código rodou antes, os achados dela como contexto; casos que passaram entram só como contagem. O
comentário traz o veredito do teste, a contagem por gravidade, os achados mais sérios e aponta o anexo. Quem decide
a devolução é `decisao.fechar`.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from . import adf
from .constantes import GRAVIDADES_QUE_DEVOLVEM, GravidadeTeste, StatusCaso
from .modelos import Metricas
from .preparar_banco import PreparoBanco
from .publicador import GRAVIDADES_DO_ANEXO, Contexto
from .publicador_teste import nome_da_evidencia, nome_do_relatorio_qa
from .util import achados_de, commit_curto

MAX_ACHADOS_NO_COMENTARIO = 5
LIMITE_TITULO_NO_COMENTARIO = 200
NOMES_DA_GRAVIDADE = {GravidadeTeste.BLOQUEANTE: "Bloqueante", GravidadeTeste.ALTA: "Alta",
                      GravidadeTeste.MEDIA: "Média", GravidadeTeste.BAIXA: "Baixa"}
ORDEM_DA_GRAVIDADE = {gravidade: indice for indice, gravidade in enumerate(GravidadeTeste)}
STATUS_LISTADOS = (StatusCaso.FALHOU, StatusCaso.BLOQUEADO, StatusCaso.DIVERGENCIA)
NOMES_DO_STATUS = {StatusCaso.FALHOU: "falhou", StatusCaso.BLOQUEADO: "bloqueado",
                   StatusCaso.DIVERGENCIA: "divergência"}
VEREDITO_REPROVADO = "Reprovado no teste de usuário. {aviso}"
VEREDITO_APROVADO = "Aprovado no teste de usuário: nenhum achado bloqueante ou de gravidade alta."
VEREDITO_INCOMPLETO = "Teste de usuário sem resultado completo: ele não reprova o chamado."


@dataclass
class ExecucaoDoTester:
    papel: str
    saida: dict | None
    falha: str | None
    metricas: Metricas


def _achados_do_teste(teste: ExecucaoDoTester) -> list[dict]:
    return (teste.saida or {}).get("achados") or []


def _casos_do_teste(teste: ExecucaoDoTester) -> list[dict]:
    return (teste.saida or {}).get("casos") or []


def reprova(testes: list[ExecucaoDoTester]) -> bool:
    """Algum tester achou algo bloqueante ou de gravidade alta."""
    return any(achado["gravidade"] in GRAVIDADES_QUE_DEVOLVEM
               for teste in testes for achado in _achados_do_teste(teste))


def resultado_completo(testes: list[ExecucaoDoTester]) -> bool:
    """Falso sem tester, com tester que não deu saída ou com resultado incompleto: aí não se aprova."""
    return bool(testes) and all(teste.saida is not None and not teste.saida.get("incompleto") for teste in testes)


def evidencias_validas(testes: list[ExecucaoDoTester], pasta: Path) -> list[Path]:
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


@dataclass
class ExecucoesDoTeste:
    """As sessões do teste de usuário da rodada (os testers, ou o ERP que não subiu), na ordem em que rodaram."""
    itens: list[ExecucaoDoTester] = field(default_factory=list)

    def reprova(self) -> bool:
        return reprova(self.itens)

    def completo(self) -> bool:
        return resultado_completo(self.itens)

    def evidencias(self, pasta: Path) -> list[Path]:
        return evidencias_validas(self.itens, pasta)

    def __iter__(self) -> Iterator[ExecucaoDoTester]:
        return iter(self.itens)


def _achados_ordenados(testes: list[ExecucaoDoTester]) -> list[tuple[str, dict]]:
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


def _secao_achados_dos_testes(testes: list[ExecucaoDoTester]) -> list[str]:
    achados = _achados_ordenados(testes)
    corpo = "\n".join(_achado_do_teste_md(papel, achado) for papel, achado in achados) or "Sem achados."
    return ["## Achados do teste de usuário", corpo]


def _contagem_de_casos(casos: list[dict]) -> str:
    def contar(status):
        return sum(1 for caso in casos if caso["status"] == status)
    return (f"{contar(StatusCaso.PASSOU)} passaram, {contar(StatusCaso.FALHOU)} falharam, "
            f"{contar(StatusCaso.BLOQUEADO)} bloqueados, {contar(StatusCaso.DIVERGENCIA)} com divergência")


def _secao_casos(testes: list[ExecucaoDoTester]) -> list[str]:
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
                     testes: list[ExecucaoDoTester], nao_anexados: list[str], ctx: Contexto | None = None, *,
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


def _resumo_curto(texto: str) -> str:
    texto = " ".join(texto.split())
    if len(texto) <= LIMITE_TITULO_NO_COMENTARIO:
        return texto
    return texto[:LIMITE_TITULO_NO_COMENTARIO - 1] + "…"


def _veredito(testes: list[ExecucaoDoTester], aviso_devolucao: str) -> str:
    if reprova(testes):
        return VEREDITO_REPROVADO.format(aviso=aviso_devolucao)
    return VEREDITO_APROVADO if resultado_completo(testes) else VEREDITO_INCOMPLETO


def montar_comentario_qa(chave: str, sombra: bool, testes: list[ExecucaoDoTester], *, aviso_devolucao: str,
                         preparo_banco: PreparoBanco | None) -> dict:
    """`aviso_devolucao` (de `decisao.aviso_de_devolucao`) entra no veredito só quando o teste reprova; é obrigatório
    e só por nome, para o comentário não prometer devolução com ela desligada. Banco que não voltou à master é o
    1º parágrafo."""
    achados = _achados_ordenados(testes)
    contagem = {gravidade: sum(1 for _, achado in achados if achado["gravidade"] == gravidade)
                for gravidade in GravidadeTeste}
    blocos = [adf.titulo(f"{adf.prefixo(sombra)} · teste de usuário")]
    if preparo_banco and preparo_banco.falha_ao_devolver:
        blocos.append(adf.paragrafo(adf.texto(preparo_banco.falha_ao_devolver, negrito=True)))
    blocos += [adf.paragrafo(adf.texto(_veredito(testes, aviso_devolucao), negrito=True)),
               adf.paragrafo(adf.texto(f"Achados do teste: {contagem[GravidadeTeste.BLOQUEANTE]} bloqueante(s), "
                                       f"{contagem[GravidadeTeste.ALTA]} alta(s), {contagem[GravidadeTeste.MEDIA]} "
                                       f"média(s), {contagem[GravidadeTeste.BAIXA]} baixa(s)."))]
    for teste in testes:
        if teste.saida is None:
            blocos.append(adf.paragrafo(adf.texto(f"O tester {teste.papel} não rodou: "
                                                  f"{_resumo_curto(teste.falha or '')}")))
        elif teste.saida.get("incompleto"):
            blocos.append(adf.paragrafo(adf.texto(f"O resultado do tester {teste.papel} está incompleto.")))
    if achados:
        itens = [adf.paragrafo(adf.texto(f"[{NOMES_DA_GRAVIDADE.get(a['gravidade'], a['gravidade'])}]",
                                         negrito=True),
                               adf.texto(f" {_resumo_curto(a['titulo'])} (caso {a['caso']})"))
                 for _, a in achados[:MAX_ACHADOS_NO_COMENTARIO]]
        blocos.append(adf.lista(itens))
    blocos.append(adf.paragrafo(adf.texto("Detalhes no anexo "), adf.texto(nome_do_relatorio_qa(chave), negrito=True),
                                adf.texto(".")))
    return adf.documento(blocos)
