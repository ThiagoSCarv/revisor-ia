"""Publicação do teste de usuário: evidências, relatório e comentário, sem transicionar (quem devolve é
`decisao.fechar`)."""
import posixpath
import zipfile
from pathlib import Path

from . import adf
from .config import Configuracao
from .constantes import ResultadoTeste
from .credenciais import alvos_da_conferencia, procurar_credencial, textos
from .log_do_erp import credenciais_do_teste
from .publicador import Contexto, FalhaComentario, anexar, comentar, comentario_aviso, recusa_vira_falha_comentario

MSG_CREDENCIAL_TESTE = ("Teste de usuário descartado: o relatório, o comentário ou uma evidência continha a credencial "
                        "\"{nome}\". Nada foi anexado. Responsável pelo revisor: troque essa credencial.")
MSG_SEM_CONFERENCIA_TESTE = ("Teste de usuário não publicado: o settings.xml do Maven (REVISOR_MAVEN_SETTINGS) não "
                             "pôde ser lido, ou tem usuário ou senha que não se confere pelo texto (placeholder "
                             "${...} ou senha cifrada {...}). Nada foi anexado.")
MSG_EVIDENCIAS_RECUSADAS = "Evidências que não puderam ser anexadas (recusadas pelo Jira ou ilegíveis): {nomes}."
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
            with recusa_vira_falha_comentario():
                jira.anexar_arquivo(chave, nome, dados, TIPOS_DE_EVIDENCIA[caminho.suffix.lower()])
        except FalhaComentario:
            recusados.append(nome)
    return recusados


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
            vazada = procurar_credencial(arquivo.read(membro).decode("utf-8", errors="replace"), alvos)
            if vazada:
                return vazada
    return None


def _credencial_na_evidencia(caminho: Path, alvos: list[tuple[str, set[str]]]) -> str | None:
    """Nome da credencial achada na evidência, ou None; print e vídeo soltos não têm texto (nem são lidos).
    Levanta _EvidenciaIlegivel se o texto ou o zip não pôde ser lido."""
    sufixo = caminho.suffix.lower()
    try:
        if sufixo == ".md":
            return procurar_credencial(caminho.read_text(encoding="utf-8", errors="replace"), alvos)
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
    legiveis, recusadas = _conferir_evidencias(caminhos, pasta, alvos_da_conferencia(credenciais, exatas))
    publicaveis = []
    for caminho, vazada in legiveis:
        if vazada:
            recusadas.append(_nome_no_jira(caminho, pasta))
        else:
            publicaveis.append(caminho)
    return publicaveis, recusadas


def publicar_teste_usuario(jira, config: Configuracao, ctx: Contexto, relatorio: str, comentario: dict,
                           evidencias: list[Path], reprova: bool, *, completo: bool, aviso_banco: str | None,
                           pasta: Path) -> ResultadoTeste:
    """Publica o teste de usuário (evidências, relatório e comentário), sem transicionar: quem devolve é
    `decisao.fechar`. Devolve CREDENCIAL, TESTE_REPROVADO (se `reprova`), TESTE_OK ou TESTE_INCOMPLETO.

    `evidencias` já deve vir de `evidencias_publicaveis`; a conferência se repete aqui como defesa, uma evidência por
    vez (e um membro de zip por vez), sem juntar os textos: evidência ilegível não vai, e credencial em qualquer parte
    descarta a publicação inteira; a credencial reportada é a primeira na ordem de conferência entre as achadas.
    `completo` é falso quando algum tester não rodou ou parou no meio: sem reprovação, o resultado é TESTE_INCOMPLETO,
    nunca TESTE_OK.
    As credenciais conferidas são as de `log_do_erp.credenciais_do_teste`, que incluem as do `settings.xml`; sem ele
    legível, só o aviso sai.
    `aviso_banco` é o falha_ao_devolver do preparo (sem segredo): vai também no aviso de credencial, que descarta o
    comentário normal. `pasta` é a da rodada: evidência que resolve para fora dela nem é lida (defesa, como em
    `evidencias_validas`), e o nome no Jira é o caminho relativo a ela (`nome_da_evidencia`).
    """
    credenciais = credenciais_do_teste(config)
    if credenciais is None:  # sem conferir o token do Artifactory, nada sai
        comentar(jira, ctx.chave, comentario_aviso(ctx.sombra, MSG_SEM_CONFERENCIA_TESTE, aviso_banco))
        return ResultadoTeste.CREDENCIAL
    alvos = alvos_da_conferencia(credenciais, config.credenciais_teste())
    legiveis, _ = _conferir_evidencias(_dentro_da_pasta(evidencias, pasta), pasta, alvos)
    no_texto = procurar_credencial("\n".join(textos({
        "relatorio": relatorio, "comentario": comentario,
        "nomes": [_nome_no_jira(caminho, pasta) for caminho, _ in legiveis]})), alvos)
    achadas = [vazada for vazada in [no_texto, *(vazada for _, vazada in legiveis)] if vazada]
    if achadas:
        ordem = [nome for nome, _ in alvos]
        vazada = min(achadas, key=ordem.index)
        comentar(jira, ctx.chave, comentario_aviso(ctx.sombra, MSG_CREDENCIAL_TESTE.format(nome=vazada), aviso_banco))
        return ResultadoTeste.CREDENCIAL
    # Evidências antes do relatório: uma recusada não deixa o relatório anexado sem o comentário que o explica.
    nao_anexadas = anexar_evidencias(jira, ctx.chave, [caminho for caminho, _ in legiveis], pasta=pasta)
    anexar(jira, ctx.chave, nome_do_relatorio_qa(ctx.chave), relatorio)
    if nao_anexadas:
        comentario = {**comentario, "content": comentario["content"] + [adf.paragrafo(adf.texto(
            MSG_EVIDENCIAS_RECUSADAS.format(nomes=", ".join(nao_anexadas))))]}
    comentar(jira, ctx.chave, comentario)
    if reprova:
        return ResultadoTeste.TESTE_REPROVADO
    return ResultadoTeste.TESTE_OK if completo else ResultadoTeste.TESTE_INCOMPLETO
