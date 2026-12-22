"""Exceções do revisor, agrupadas pelo alcance: a família diz o que o ciclo faz com o erro."""
from .constantes import STATUS_HTTP_ERRO_SERVIDOR, STATUS_HTTP_LIMITE
from .modelos import Metricas
from .util import truncar


class InterrompeCiclo(Exception):
    """O ciclo para inteiro, é registrado como falho e a janela não avança."""


class LimiteUso(InterrompeCiclo):
    pass


class ErroDocker(InterrompeCiclo):
    pass


class ComentarioPublico(InterrompeCiclo):
    def __init__(self, mensagem: str, resultado: str | None = None):
        super().__init__(mensagem)
        self.resultado = resultado


class ErroJira(Exception):
    def __init__(self, status: int, corpo: str):
        super().__init__(f"Jira respondeu {status}: {truncar(corpo)}")
        self.status = status

    @property
    def indisponivel(self) -> bool:
        return self.status in (0, STATUS_HTTP_LIMITE) or self.status >= STATUS_HTTP_ERRO_SERVIDOR


class JiraIndisponivel(ErroJira, InterrompeCiclo):
    """O Jira não respondeu, limitou o uso ou falhou: tentar de novo no próximo ciclo pode funcionar."""


def erro_do_jira(status: int, corpo: str) -> ErroJira:
    erro = ErroJira(status, corpo)
    return JiraIndisponivel(status, corpo) if erro.indisponivel else erro


class FalhaComentario(Exception):
    """O Jira recusou o comentário ou o anexo."""


class TransicaoInexistente(Exception):
    pass


class DesfechoSemRevisao(Exception):
    """O chamado fica sem revisão: o ciclo avisa no Jira e grava o registro."""

    def __init__(self, motivo: str, metricas: Metricas):
        super().__init__(motivo)
        self.metricas = metricas


class TetoPassos(DesfechoSemRevisao):
    def __init__(self, metricas: Metricas):
        super().__init__("teto de passos atingido", metricas)


class FalhaRevisao(DesfechoSemRevisao):
    pass


class BranchNaoEncontrada(DesfechoSemRevisao):
    def __init__(self, chave: str):
        super().__init__(chave, Metricas())


class BranchAmbigua(DesfechoSemRevisao):
    def __init__(self, branches: list[str]):
        super().__init__(", ".join(branches), Metricas())
        self.branches = branches
