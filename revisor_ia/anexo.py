"""Anexo Markdown com os achados técnicos, que o comentário só conta."""
from .constantes import Gravidade
from .contexto import Contexto
from .dominio import Achado, Achados
from .util import commit_curto

TITULOS = ((Gravidade.GRAVE, "Achados graves"), (Gravidade.MEDIO, "Achados médios"),
           (Gravidade.BAIXO, "Achados baixos"))


def _detalhe(rotulo: str, conteudo: str) -> str:
    return f"\n  - {rotulo}: {conteudo}" if conteudo.strip() else ""


def local_do_achado(achado: Achado) -> str:
    return f"{achado.arquivo}:{achado.linha}" if achado.arquivo else "sem arquivo"


def _item(achado: Achado) -> str:
    return (f"- **{local_do_achado(achado)}** — {achado.problema}" + _detalhe("Cenário", achado.cenario)
            + _detalhe("Sugestão", achado.sugestao))


def _secao(titulo: str, achados: Achados) -> list[str]:
    return [f"## {titulo}", "\n".join(_item(achado) for achado in achados)] if achados else []


class AnexoMarkdown:
    def __init__(self, contexto: Contexto, achados: Achados):
        self._contexto = contexto
        self._achados = achados

    def anexar_em(self, canal) -> None:
        if self._achados:
            canal.anexar(self._contexto.para_nome_do_anexo(), self.conteudo())

    def conteudo(self) -> str:
        partes = [f"# {self._contexto.para_titulo()} — {self._contexto.chave}", self._branch()]
        for gravidade, titulo in TITULOS:
            partes += _secao(titulo, self._achados.de_gravidade(gravidade))
        return "\n\n".join(partes) + "\n"

    def _branch(self) -> str:
        commit = self._contexto.commit
        return f"Branch revisada: {self._contexto.branch}" + (f" · commit {commit_curto(commit)}" if commit else "")
