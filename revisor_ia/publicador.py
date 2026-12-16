import base64
import html
import json
import math
import posixpath
import re
import urllib.parse
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from . import adf
from .config import LIMITE_COMENTARIO_JSON, Configuracao
from .constantes import Gravidade, Modo, Resultado, SituacaoVerificacao
from .jira import ErroJira
from .modelos import Metricas
from .util import achados_de, commit_curto

if TYPE_CHECKING:
    from .verificador import ResultadoVerificacao

MSG_CREDENCIAL = ("Revisão descartada: a saída do agente continha o {nome}. Responsável pelo revisor: revogue esse "
                  "token e gere outro.")
MSG_CREDENCIAL_TESTE = ("Teste de usuário descartado: o relatório, o comentário ou uma evidência continha a credencial "
                        "\"{nome}\". Nada foi anexado. Responsável pelo revisor: troque essa credencial.")
MSG_EVIDENCIAS_RECUSADAS = "Evidências que não puderam ser anexadas (recusadas pelo Jira ou ilegíveis): {nomes}."
MSG_VERIFICACAO_FALHOU = ("A verificação dos achados não rodou: os graves foram rebaixados para médio e o chamado não "
                          "foi devolvido.")
TAMANHO_MINIMO_CREDENCIAL = 8
TAMANHO_MINIMO_MIOLO = 8
AVISO_CORTE = "Atenção: comentário cortado pelo limite do Jira: "
AVISO_CORTE_LISTAS = AVISO_CORTE + "itens de regressão, falta do chamado e fora do escopo foram omitidos."
AVISO_CORTE_MINIMO = AVISO_CORTE + "só o resultado foi mantido."
GRAVIDADES_DO_ANEXO = ((Gravidade.GRAVE, "Achados graves"), (Gravidade.MEDIO, "Achados médios"),
                       (Gravidade.BAIXO, "Achados baixos"))


class FalhaComentario(Exception):
    pass


class ComentarioPublico(Exception):
    def __init__(self, mensagem: str, resultado: str | None = None):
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
        return f"{adf.prefixo(ctx.sombra)} · revisão incremental desde {commit_curto(ctx.base_incremento)}"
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

    def documento(corrente, n_roteiro, avisos=(), minimo=False):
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


def _textos(valor):
    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, dict):
        for item in valor.values():
            yield from _textos(item)
    elif isinstance(valor, list):
        for item in valor:
            yield from _textos(item)


def _variantes_da_credencial(valor: str) -> set[str]:
    bruto = valor.encode("utf-8")
    variantes = {valor, urllib.parse.quote(valor, safe=""), bruto.hex(), bruto.hex().upper()}
    # Trace e relatório do Playwright são JSON e HTML: a senha aparece escapada (\" \\ é &quot; &amp;).
    variantes |= {json.dumps(valor, ensure_ascii=True)[1:-1], json.dumps(valor, ensure_ascii=False)[1:-1],
                  html.escape(valor, quote=True), html.escape(valor, quote=False)}
    for codificar in (base64.b64encode, base64.urlsafe_b64encode):
        variantes.add(codificar(bruto).decode("ascii").rstrip("="))
        for deslocamento in (0, 1, 2):
            codificado = codificar(b"\0" * deslocamento + bruto).decode("ascii").rstrip("=")
            miolo = codificado[math.ceil(4 * deslocamento / 3):-3]
            if len(miolo) >= TAMANHO_MINIMO_MIOLO:
                variantes.add(miolo)
    return variantes


def _alvos_da_conferencia(credenciais: dict[str, str],
                          exatas: dict[str, str] | None = None) -> list[tuple[str, set[str]]]:
    """[(nome, variantes)] na ordem de conferência: monte uma vez e procure em quantos textos for preciso."""
    candidatas = [(nome, valor) for nome, valor in credenciais.items() if len(valor) >= TAMANHO_MINIMO_CREDENCIAL]
    candidatas += [(nome, valor) for nome, valor in (exatas or {}).items() if valor]
    return [(nome, _variantes_da_credencial(valor)) for nome, valor in candidatas]


def _procurar_credencial(texto: str, alvos: list[tuple[str, set[str]]]) -> str | None:
    compacto = re.sub(r"\s", "", texto)
    for nome, variantes in alvos:
        if any(variante in texto or variante in compacto for variante in variantes):
            return nome
    return None


def credencial_vazada(saida: dict, credenciais: dict[str, str], exatas: dict[str, str] | None = None) -> str | None:
    return _procurar_credencial("\n".join(_textos(saida)), _alvos_da_conferencia(credenciais, exatas))


@contextmanager
def _recusa_vira_falha_comentario():
    try:
        yield
    except ErroJira as erro:
        if erro.indisponivel:
            raise
        raise FalhaComentario(str(erro)) from erro


def comentar(jira, chave: str, adf: dict) -> None:
    with _recusa_vira_falha_comentario():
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
    with _recusa_vira_falha_comentario():
        jira.anexar(chave, nome, conteudo)


LIMITE_ANEXO_BYTES = 20_000_000
LIMITE_ZIP_DESCOMPACTADO = 200_000_000
TIPOS_DE_EVIDENCIA = {".png": "image/png", ".jpg": "image/jpeg", ".webm": "video/webm", ".zip": "application/zip",
                      ".md": "text/markdown; charset=utf-8"}


SEPARADOR_NO_NOME = "__"


def nome_da_evidencia(relativo: str) -> str:
    """Nome no Jira da evidência no caminho `relativo` à pasta da rodada: admin/x.png vira admin__x.png, para que
    admin/x.png e permissoes/x.png não colidam. O relatório cita as evidências por este mesmo nome."""
    normalizado = posixpath.normpath(relativo.replace("\\", "/"))
    return SEPARADOR_NO_NOME.join(parte for parte in normalizado.split("/") if parte not in ("", "."))


def _nome_no_jira(caminho: Path, pasta: Path) -> str:
    try:
        return nome_da_evidencia(caminho.resolve().relative_to(pasta.resolve()).as_posix())
    except (OSError, ValueError):
        return caminho.name


def _dentro_da_pasta(caminhos: list[Path], pasta: Path) -> list[Path]:
    raiz = pasta.resolve()
    dentro = []
    for caminho in caminhos:
        try:
            if caminho.resolve().is_relative_to(raiz):
                dentro.append(caminho)
        except (OSError, ValueError):
            pass
    return dentro


def separar_evidencias(caminhos: list[Path], *, pasta: Path) -> tuple[list[Path], list[str]]:
    """(anexáveis, nomes que não vão: tamanho acima do limite ou sufixo desconhecido); nomes de `nome_da_evidencia`."""
    anexaveis, recusados = [], []
    for caminho in caminhos:
        try:
            cabe = caminho.suffix.lower() in TIPOS_DE_EVIDENCIA and caminho.stat().st_size <= LIMITE_ANEXO_BYTES
        except OSError:
            cabe = False
        if cabe:
            anexaveis.append(caminho)
        else:
            recusados.append(_nome_no_jira(caminho, pasta))
    return anexaveis, recusados


def anexar_evidencias(jira, chave: str, caminhos: list[Path], *, pasta: Path) -> list[str]:
    """Anexa uma a uma; a que não vai (tamanho, tipo, ilegível ou recusada pelo Jira) volta na lista, sem parar as
    outras. Jira fora do ar (ErroJira indisponível) ainda sobe."""
    anexaveis, recusados = separar_evidencias(caminhos, pasta=pasta)
    for caminho in anexaveis:
        nome = _nome_no_jira(caminho, pasta)
        try:
            dados = caminho.read_bytes()
        except OSError:
            recusados.append(nome)
            continue
        try:
            with _recusa_vira_falha_comentario():
                jira.anexar_arquivo(chave, nome, dados, TIPOS_DE_EVIDENCIA[caminho.suffix.lower()])
        except FalhaComentario:
            recusados.append(nome)
    return recusados


def publicar_revisao(jira, config: Configuracao, ctx: Contexto, saida: dict, aviso_devolucao: str) -> str:
    """Publica o resultado da revisão (anexo e comentário), sem transicionar: quem devolve é `decisao.fechar`.

    Devolve CREDENCIAL (nada publicado além do aviso), GRAVE ou OK."""
    vazada = credencial_vazada(saida, config.credenciais())
    if vazada:
        comentar(jira, ctx.chave, comentario_aviso(ctx.sombra, MSG_CREDENCIAL.format(nome=vazada)))
        return Resultado.CREDENCIAL
    conteudo = montar_anexo(ctx, saida)
    if conteudo:
        anexar(jira, ctx.chave, nome_do_anexo(ctx), conteudo)
    comentar(jira, ctx.chave, montar_comentario(ctx, saida, aviso_devolucao))
    return Resultado.GRAVE if achados_de(saida, Gravidade.GRAVE) else Resultado.OK


def nome_do_relatorio_qa(chave: str) -> str:
    return f"relatorio-qa-{chave}.md"


SUFIXOS_SEM_TEXTO = (".png", ".jpg", ".jpeg", ".webp", ".webm")


class _EvidenciaIlegivel(Exception):
    pass


def _credencial_no_zip(caminho: Path, alvos: list[tuple[str, set[str]]]) -> str | None:
    """Confere um membro por vez, descartando o texto antes do próximo; print e vídeo nem são lidos. A soma declarada
    de todos os membros (prints incluídos) passa do limite: ilegível, antes de ler qualquer um (a leitura de cada
    membro para no tamanho declarado). Credencial dividida entre dois membros não é procurada.
    O pico de memória é o de um membro (até o limite declarado do zip), não o do zip inteiro.
    Risco aceito: membro de texto com nome de mídia não é conferido; os zips vêm do Playwright do próprio sistema,
    que nomeia os recursos pelo content-type."""
    with zipfile.ZipFile(caminho) as arquivo:
        membros = arquivo.infolist()
        if sum(membro.file_size for membro in membros) > LIMITE_ZIP_DESCOMPACTADO:
            raise _EvidenciaIlegivel
        for membro in membros:
            if membro.is_dir() or posixpath.splitext(membro.filename)[1].lower() in SUFIXOS_SEM_TEXTO:
                continue
            vazada = _procurar_credencial(arquivo.read(membro).decode("utf-8", errors="replace"), alvos)
            if vazada:
                return vazada
    return None


def _credencial_na_evidencia(caminho: Path, alvos: list[tuple[str, set[str]]]) -> str | None:
    """Nome da credencial achada na evidência, ou None; print e vídeo soltos não têm texto (nem são lidos).
    Levanta _EvidenciaIlegivel se o texto ou o zip não pôde ser lido."""
    sufixo = caminho.suffix.lower()
    try:
        if sufixo == ".md":
            return _procurar_credencial(caminho.read_text(encoding="utf-8", errors="replace"), alvos)
        if sufixo == ".zip":
            return _credencial_no_zip(caminho, alvos)
    except _EvidenciaIlegivel:
        raise
    except Exception as erro:  # zip corrompido sobe zlib.error, EOFError, NotImplementedError...: falha fechada
        raise _EvidenciaIlegivel from erro
    return None


def _conferir_evidencias(caminhos: list[Path], pasta: Path,
                         alvos: list[tuple[str, set[str]]]) -> tuple[list[tuple[Path, str | None]], list[str]]:
    """Filtro de tamanho e tipo primeiro (um zip grande nem é aberto); depois a conferência, evidência por evidência,
    sem juntar o texto de uma com o de outra.

    Devolve ((caminho, credencial achada ou None) das legíveis, nomes das que não vão por tamanho, tipo ou leitura).
    """
    anexaveis, recusadas = separar_evidencias(caminhos, pasta=pasta)
    legiveis = []
    for caminho in anexaveis:
        try:
            legiveis.append((caminho, _credencial_na_evidencia(caminho, alvos)))
        except _EvidenciaIlegivel:
            recusadas.append(_nome_no_jira(caminho, pasta))
    return legiveis, recusadas


def evidencias_publicaveis(caminhos: list[Path], credenciais: dict[str, str], exatas: dict[str, str] | None = None,
                           *, pasta: Path) -> tuple[list[Path], list[str]]:
    """(evidências que podem ir ao Jira, nomes das que não vão: tamanho, tipo, ilegível ou com credencial).

    Rode antes de montar o relatório, para que as recusadas apareçam nele como não anexadas.
    """
    legiveis, recusadas = _conferir_evidencias(caminhos, pasta, _alvos_da_conferencia(credenciais, exatas))
    publicaveis = []
    for caminho, vazada in legiveis:
        if vazada:
            recusadas.append(_nome_no_jira(caminho, pasta))
        else:
            publicaveis.append(caminho)
    return publicaveis, recusadas


def publicar_teste_usuario(jira, config: Configuracao, ctx: Contexto, relatorio: str, comentario: dict,
                           evidencias: list[Path], reprova: bool, *, completo: bool, aviso_banco: str | None,
                           pasta: Path) -> str:
    """Publica o teste de usuário (evidências, relatório e comentário), sem transicionar: quem devolve é
    `decisao.fechar`. Devolve CREDENCIAL, TESTE_REPROVADO (se `reprova`), TESTE_OK ou TESTE_INCOMPLETO.

    `evidencias` já deve vir de `evidencias_publicaveis`; a conferência se repete aqui como defesa, uma evidência por
    vez (e um membro de zip por vez), sem juntar os textos: evidência ilegível não vai, e credencial em qualquer parte
    descarta a publicação inteira; a credencial reportada é a primeira na ordem de conferência entre as achadas.
    `completo` é falso quando algum tester não rodou ou parou no meio: sem reprovação, o resultado é TESTE_INCOMPLETO,
    nunca TESTE_OK.
    `aviso_banco` é o falha_ao_devolver do preparo (sem segredo): vai também no aviso de credencial, que descarta o
    comentário normal. `pasta` é a da rodada: evidência que resolve para fora dela nem é lida (defesa, como em
    `evidencias_validas`), e o nome no Jira é o caminho relativo a ela (`nome_da_evidencia`).
    """
    alvos = _alvos_da_conferencia(config.credenciais(), config.credenciais_teste())
    legiveis, _ = _conferir_evidencias(_dentro_da_pasta(evidencias, pasta), pasta, alvos)
    no_texto = _procurar_credencial("\n".join(_textos({
        "relatorio": relatorio, "comentario": comentario,
        "nomes": [_nome_no_jira(caminho, pasta) for caminho, _ in legiveis]})), alvos)
    achadas = [vazada for vazada in [no_texto, *(vazada for _, vazada in legiveis)] if vazada]
    if achadas:
        ordem = [nome for nome, _ in alvos]
        vazada = min(achadas, key=ordem.index)
        comentar(jira, ctx.chave, comentario_aviso(ctx.sombra, MSG_CREDENCIAL_TESTE.format(nome=vazada), aviso_banco))
        return Resultado.CREDENCIAL
    # Evidências antes do relatório: uma recusada não deixa o relatório anexado sem o comentário que o explica.
    nao_anexadas = anexar_evidencias(jira, ctx.chave, [caminho for caminho, _ in legiveis], pasta=pasta)
    anexar(jira, ctx.chave, nome_do_relatorio_qa(ctx.chave), relatorio)
    if nao_anexadas:
        comentario = {**comentario, "content": comentario["content"] + [adf.paragrafo(adf.texto(
            MSG_EVIDENCIAS_RECUSADAS.format(nomes=", ".join(nao_anexadas))))]}
    comentar(jira, ctx.chave, comentario)
    if reprova:
        return Resultado.TESTE_REPROVADO
    return Resultado.TESTE_OK if completo else Resultado.TESTE_INCOMPLETO
