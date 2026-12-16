import json
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from . import adf
from .config import LIMITE_COMENTARIO_JSON, Configuracao
from .constantes import Decisao, Gravidade, Modo, ResultadoRevisao, SituacaoVerificacao
from .credenciais import credencial_vazada
from .jira import ErroJira
from .modelos import Metricas
from .util import achados_de, commit_curto, commit_da_base

if TYPE_CHECKING:
    from .verificador import ResultadoVerificacao

MSG_CREDENCIAL = ("Revisão descartada: a saída do agente continha o {nome}. Responsável pelo revisor: revogue esse "
                  "token e gere outro.")
MSG_VERIFICACAO_FALHOU = ("A verificação dos achados não rodou: os graves foram rebaixados para médio e o chamado não "
                          "foi devolvido.")
AVISO_CORTE = "Atenção: comentário cortado pelo limite do Jira: "
AVISO_CORTE_LISTAS = AVISO_CORTE + "itens de regressão, falta do chamado e fora do escopo foram omitidos."
AVISO_CORTE_MINIMO = AVISO_CORTE + "só o resultado foi mantido."
GRAVIDADES_DO_ANEXO = ((Gravidade.GRAVE, "Achados graves"), (Gravidade.MEDIO, "Achados médios"),
                       (Gravidade.BAIXO, "Achados baixos"))


class FalhaComentario(Exception):
    pass


class ComentarioPublico(Exception):
    def __init__(self, mensagem: str, resultado: Decisao | None = None):
        super().__init__(mensagem)
        self.resultado = resultado


@dataclass
class Contexto:
    chave: str
    sombra: bool
    modo: str = Modo.COMPLETA
    base_incremento: str | None = None
    commit: str = ""
    branch: str = ""
    ignoradas: list[str] = field(default_factory=list)
    metricas: Metricas = field(default_factory=Metricas)
    arquivos_fora: int = 0
    sem_mudanca: bool = False
    verificacao: str = SituacaoVerificacao.NAO_RODOU
    descartados: int = 0
    rebaixados: int = 0

    def aplicar_verificacao(self, metricas_da_revisao: Metricas, verificacao: "ResultadoVerificacao") -> None:
        """Junta o custo da revisão e o da verificação, e o que a verificação mudou nos achados."""
        self.metricas.somar(metricas_da_revisao)
        self.metricas.somar(verificacao.metricas)
        self.verificacao = verificacao.situacao
        self.descartados = verificacao.descartados
        self.rebaixados = verificacao.rebaixados


def _cabecalho(ctx: Contexto) -> str:
    if ctx.modo == Modo.INCREMENTAL:
        return f"{adf.prefixo(ctx.sombra)} · revisão incremental desde {commit_da_base(ctx.base_incremento)}"
    return f"{adf.prefixo(ctx.sombra)} · revisão completa"


def nome_do_anexo(ctx: Contexto) -> str:
    if ctx.commit:
        return f"revisao-ia-{ctx.chave}-{commit_curto(ctx.commit)}.md"
    return f"revisao-ia-{ctx.chave}.md"


def _achado_md(achado: dict) -> str:
    local = f"{achado['arquivo']}:{achado['linha']}" if achado["arquivo"] else "sem arquivo"
    linhas = [f"- **{local}** — {achado['problema']}"]
    if achado["cenario"].strip():
        linhas.append(f"  - Cenário: {achado['cenario']}")
    if achado["sugestao"].strip():
        linhas.append(f"  - Sugestão: {achado['sugestao']}")
    return "\n".join(linhas)


def montar_anexo(ctx: Contexto, saida: dict) -> str | None:
    if not saida["achados"]:
        return None
    partes = [f"# {_cabecalho(ctx)} — {ctx.chave}", f"Branch revisada: {ctx.branch}"]
    if ctx.commit:
        partes[-1] += f" · commit {commit_curto(ctx.commit)}"
    for gravidade, titulo in GRAVIDADES_DO_ANEXO:
        achados = achados_de(saida, gravidade)
        if achados:
            partes += [f"## {titulo}", "\n".join(_achado_md(a) for a in achados)]
    return "\n\n".join(partes) + "\n"


def _passo_qa(item: dict) -> dict:
    return adf.paragrafo(adf.texto(item["tela"], negrito=True),
                         adf.texto(f" — {'; '.join(item['passos'])}. Esperado: {item['esperado']}"))


def _blocos_do_anexo(ctx, saida, graves, aviso_devolucao) -> list[dict]:
    blocos = []
    if saida["achados"]:
        contagem = {gravidade: len(achados_de(saida, gravidade)) for gravidade, _ in GRAVIDADES_DO_ANEXO}
        blocos.append(adf.paragrafo(adf.texto(f"Achados técnicos ({contagem[Gravidade.GRAVE]} grave(s), "
                                              f"{contagem[Gravidade.MEDIO]} médio(s), "
                                              f"{contagem[Gravidade.BAIXO]} baixo(s)) no anexo "),
                                    adf.texto(nome_do_anexo(ctx), negrito=True), adf.texto(".")))
    if graves:
        blocos.append(adf.paragrafo(adf.texto(aviso_devolucao, negrito=True)))
    return blocos


def _blocos_do_cabecalho(ctx, saida, graves, avisos) -> list[dict]:
    m = ctx.metricas
    resultado = f"Resultado: {len(graves)} achado(s) grave(s)" if graves else "Resultado: sem achado grave"
    branch = f"Branch revisada: {ctx.branch}"
    if ctx.ignoradas:
        branch += f" (ignoradas: {', '.join(ctx.ignoradas)})"
    blocos = [
        adf.titulo(_cabecalho(ctx)),
        adf.paragrafo(adf.texto(resultado, negrito=True)),
        adf.paragrafo(adf.texto(branch)),
        adf.paragrafo(adf.texto(f"Tokens: {m.tokens_entrada} de entrada, {m.tokens_saida} de saída, "
                                f"{m.cache_leitura} lidos do cache · custo equivalente US$ {m.custo_usd:.2f} · "
                                f"{m.passos} passos")),
    ]
    if ctx.sem_mudanca:
        blocos.append(adf.paragrafo(adf.texto("Nada mudou desde a revisão anterior: o resultado dela se repete.")))
    if ctx.arquivos_fora:
        blocos.append(adf.paragrafo(adf.texto(f"O diff passou do limite e foi cortado: {ctx.arquivos_fora} "
                                              "arquivo(s) ficaram fora do diff enviado e foram lidos sob demanda.")))
    if ctx.verificacao == SituacaoVerificacao.FALHOU:
        blocos.append(adf.paragrafo(adf.texto(MSG_VERIFICACAO_FALHOU)))
    elif ctx.verificacao == SituacaoVerificacao.OK and (ctx.descartados or ctx.rebaixados):
        blocos.append(adf.paragrafo(adf.texto(f"Verificação: {ctx.descartados} achado(s) descartado(s) e "
                                              f"{ctx.rebaixados} grave(s) rebaixado(s) para médio.")))
    blocos += [adf.paragrafo(adf.texto(aviso)) for aviso in avisos]
    blocos.append(adf.paragrafo(adf.texto("Atende ao chamado:", negrito=True),
                                adf.texto(" sim" if saida["atende_chamado"] else " não")))
    return blocos


def _secao_em_lista(titulo: str, itens: list[str]) -> list[dict]:
    if not itens:
        return []
    return [adf.titulo(titulo, 4), adf.lista([adf.paragrafo(adf.texto(item)) for item in itens])]


def _blocos_do_chamado(saida) -> list[dict]:
    return (_secao_em_lista("Falta do chamado", saida["faltando"])
            + _secao_em_lista("Fora do escopo", saida["fora_do_escopo"])
            + [adf.paragrafo(adf.texto(saida["resumo"]))])


def _blocos_de_qa(roteiro, roteiro_omitido, regressao) -> list[dict]:
    blocos = []
    if roteiro:
        blocos += [adf.titulo("Roteiro de QA", 4), adf.lista([_passo_qa(item) for item in roteiro], ordenada=True)]
    if roteiro_omitido:
        blocos.append(adf.paragrafo(adf.texto(f"{roteiro_omitido} passo(s) do roteiro omitido(s) pelo limite do "
                                              "comentário.")))
    return blocos + _secao_em_lista("Regressão", regressao)


def _blocos(ctx, saida, graves, roteiro, roteiro_omitido, aviso_devolucao, avisos=(), minimo=False) -> list[dict]:
    blocos = _blocos_do_cabecalho(ctx, saida, graves, avisos)
    if not minimo:
        blocos += _blocos_do_chamado(saida)
    blocos += _blocos_do_anexo(ctx, saida, graves, aviso_devolucao)
    if not graves and not minimo:
        blocos += _blocos_de_qa(roteiro, roteiro_omitido, saida["regressao"])
    return blocos


def _tamanho_json(documento: dict) -> int:
    return len(json.dumps(documento, ensure_ascii=False))


def _maior_que_cabe(maximo: int, cabe) -> int:
    menor, maior = 0, maximo
    while menor < maior:
        meio = (menor + maior + 1) // 2
        if cabe(meio):
            menor = meio
        else:
            maior = meio - 1
    return menor


def montar_comentario(ctx: Contexto, saida: dict, aviso_devolucao: str, limite: int = LIMITE_COMENTARIO_JSON) -> dict:
    """`aviso_devolucao` (de `decisao.aviso_de_devolucao`) só aparece quando há grave."""
    graves = achados_de(saida, Gravidade.GRAVE)
    roteiro = [] if graves else saida["roteiro_qa"]

    def documento(corrente: dict, n_roteiro: int, avisos: tuple[str, ...] = (), minimo: bool = False) -> dict:
        return adf.documento(_blocos(ctx, corrente, graves, roteiro[:n_roteiro], len(roteiro) - n_roteiro,
                                     aviso_devolucao, avisos, minimo))

    def cabe(candidato):
        return _tamanho_json(candidato) <= limite

    n_roteiro = _maior_que_cabe(len(roteiro), lambda k: cabe(documento(saida, k)))
    if cabe(documento(saida, n_roteiro)):
        return documento(saida, n_roteiro)
    corrente = saida
    for campo in ("regressao", "faltando", "fora_do_escopo"):
        itens = corrente[campo]
        manter = _maior_que_cabe(len(itens), lambda k: cabe(documento({**corrente, campo: itens[:k]}, 0,
                                                                      (AVISO_CORTE_LISTAS,))))
        corrente = {**corrente, campo: itens[:manter]}
        if cabe(documento(corrente, 0, (AVISO_CORTE_LISTAS,))):
            return documento(corrente, 0, (AVISO_CORTE_LISTAS,))
    return documento(corrente, 0, (AVISO_CORTE_MINIMO,), minimo=True)


def comentario_aviso(sombra: bool, mensagem: str, destaque: str | None = None) -> dict:
    """`destaque`, se houver, vem depois da mensagem, em negrito."""
    blocos = [adf.titulo(adf.prefixo(sombra)), adf.paragrafo(adf.texto(mensagem))]
    if destaque:
        blocos.append(adf.paragrafo(adf.texto(destaque, negrito=True)))
    return adf.documento(blocos)


@contextmanager
def recusa_vira_falha_comentario():
    try:
        yield
    except ErroJira as erro:
        if erro.indisponivel:
            raise
        raise FalhaComentario(str(erro)) from erro


def comentar(jira, chave: str, adf: dict) -> None:
    with recusa_vira_falha_comentario():
        interno = jira.service_desk(chave.split("-")[0])
        resposta = jira.comentar(chave, adf, interno) or {}
    if interno and resposta.get("jsdPublic") is True:
        try:
            jira.excluir_comentario(chave, resposta["id"])
        except ErroJira as erro:
            raise ComentarioPublico(f"o Jira gravou o comentário {resposta['id']} como público e a exclusão falhou "
                                    f"({erro.status}): exclua à mão") from None
        raise ComentarioPublico("o Jira gravou o comentário como público; ele foi excluído")


def anexar(jira, chave: str, nome: str, conteudo: str) -> None:
    with recusa_vira_falha_comentario():
        jira.anexar(chave, nome, conteudo)


def publicar_revisao(jira, config: Configuracao, ctx: Contexto, saida: dict,
                     aviso_devolucao: str) -> ResultadoRevisao:
    """Publica o resultado da revisão (anexo e comentário), sem transicionar: quem devolve é `decisao.fechar`.

    Devolve CREDENCIAL (nada publicado além do aviso), GRAVE ou OK."""
    vazada = credencial_vazada(saida, config.credenciais())
    if vazada:
        comentar(jira, ctx.chave, comentario_aviso(ctx.sombra, MSG_CREDENCIAL.format(nome=vazada)))
        return ResultadoRevisao.CREDENCIAL
    conteudo = montar_anexo(ctx, saida)
    if conteudo:
        anexar(jira, ctx.chave, nome_do_anexo(ctx), conteudo)
    comentar(jira, ctx.chave, montar_comentario(ctx, saida, aviso_devolucao))
    return ResultadoRevisao.GRAVE if achados_de(saida, Gravidade.GRAVE) else ResultadoRevisao.OK
