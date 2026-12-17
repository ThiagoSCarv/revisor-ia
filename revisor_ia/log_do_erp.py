"""O fim do log do ERP que não subiu, antes de virar achado no Jira.

O log é texto da branch: um `pom.xml` hostil pode imprimir o token do Artifactory (o `settings.xml` está montado no
build) ou a senha do banco e falhar de propósito. Por isso ele é conferido também contra o `<username>` e o
`<password>` de cada `<server>` do `settings.xml`, que a conferência da publicação não conhece. Com credencial, ou
sem dar para ler o `settings.xml`, o log some inteiro do achado.
"""

from xml.etree import ElementTree

from .config import Configuracao
from .credenciais import alvos_da_conferencia, procurar_credencial
from .util import neutralizar

MSG_LOG_OMITIDO = "O fim do log do ERP foi omitido: ele continha a credencial \"{nome}\"."
MSG_LOG_SEM_CONFERENCIA = ("O fim do log do ERP foi omitido: o settings.xml do Maven não pôde ser lido, ou tem "
                           "usuário ou senha que não se confere pelo texto (placeholder ${...} ou senha cifrada "
                           "{...}).")
CAMPOS_DO_SERVIDOR = {"username": "usuário", "password": "senha"}


def _local(tag: str) -> str:
    """O nome sem o namespace do Maven: `{http://maven.apache.org/SETTINGS/1.0.0}server` vira `server`."""
    return tag.rsplit("}", 1)[-1]


def _campos(servidor: ElementTree.Element) -> list[tuple[str, str]]:
    return [(CAMPOS_DO_SERVIDOR[_local(filho.tag)], (filho.text or "").strip()) for filho in servidor
            if _local(filho.tag) in CAMPOS_DO_SERVIDOR and (filho.text or "").strip()]


def _conferivel(valor: str) -> bool:
    """Placeholder `${...}` e senha cifrada `{...}` não são o segredo: o que vazaria é o valor que eles escondem."""
    return not valor.startswith(("${", "{"))


def credenciais_do_maven(caminho: str) -> dict[str, str] | None:
    """O usuário e a senha de cada `<server>`, pelo número dele; None se o arquivo não pôde ser lido ou se um valor
    é placeholder `${...}` ou senha cifrada `{...}`, que não se confere pelo texto."""
    try:
        raiz = ElementTree.parse(caminho).getroot()
    except (OSError, ElementTree.ParseError):
        return None
    servidores = [elemento for elemento in raiz.iter() if _local(elemento.tag) == "server"]
    credenciais = {f"{campo} do servidor {numero} do settings.xml": valor
                   for numero, servidor in enumerate(servidores, start=1) for campo, valor in _campos(servidor)}
    if all(_conferivel(valor) for valor in credenciais.values()):
        return credenciais
    return None


def credenciais_do_teste(config: Configuracao) -> dict[str, str] | None:
    """As credenciais do serviço mais as do `settings.xml`: o que nenhum texto do teste de usuário pode levar ao
    Jira. None se o `settings.xml` não se confere pelo texto: aí nada do teste se publica."""
    do_maven = credenciais_do_maven(config.maven_settings)
    if do_maven is None:
        return None
    return {**config.credenciais(), **do_maven}


def log_publicavel(log: str, config: Configuracao) -> str:
    """O log neutralizado, ou a frase que diz por que ele foi omitido."""
    credenciais = credenciais_do_teste(config)
    if credenciais is None:
        return MSG_LOG_SEM_CONFERENCIA
    vazada = procurar_credencial(log, alvos_da_conferencia(credenciais, config.credenciais_teste()))
    if vazada:
        return MSG_LOG_OMITIDO.format(nome=vazada)
    return neutralizar(log)
