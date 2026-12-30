"""Exceções do revisor, agrupadas pelo alcance: a família diz o que o ciclo faz com o erro."""
from typing import ClassVar

from .config import TENTATIVAS_AGENTE
from .constantes import STATUS_HTTP_ERRO_SERVIDOR, STATUS_HTTP_LIMITE, STATUS_HTTP_RECUSA, Resultado
from .modelos import Metricas
from .util import truncar

MSG_SEM_BRANCH = "Revisão não rodou: branch não encontrada (feature/, bugfix/ ou hotfix/{chave})."
MSG_BRANCH_AMBIGUA = ("Revisão não rodou: mais de uma branch aberta com a chave do chamado ({branches}). Deixe só "
                      "uma (apague ou mescle as outras) e mova o chamado de novo para teste.")
MSG_DIFF_VAZIO = "Revisão não rodou: diff vazio."
MSG_SO_FORA_DA_REVISAO = " O diff só tinha arquivos que não entram na revisão: {arquivos}."
MSG_TETO = "Revisão não concluiu: teto de passos atingido ({passos} passos, custo equivalente US$ {custo:.2f})."
MSG_FALHA = (f"Revisão falhou: o agente não devolveu um resultado válido em {TENTATIVAS_AGENTE} tentativas. O chamado "
             "segue sem revisão.")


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


class JiraIndisponivel(ErroJira, InterrompeCiclo):
    """O Jira não respondeu, limitou o uso ou falhou: tentar de novo no próximo ciclo pode funcionar."""


def erro_do_jira(status: int, corpo: str) -> ErroJira:
    indisponivel = status in (0, STATUS_HTTP_LIMITE) or status >= STATUS_HTTP_ERRO_SERVIDOR
    return JiraIndisponivel(status, corpo) if indisponivel else ErroJira(status, corpo)


def recusa_clara(status: int) -> bool:
    return STATUS_HTTP_RECUSA <= status < STATUS_HTTP_ERRO_SERVIDOR


class FalhaComentario(Exception):
    """O Jira recusou o comentário ou o anexo."""


class PedidoRecusado(FalhaComentario):
    """Recusa clara (4xx): o Jira não gravou nada, e reenviar não duplica."""


class TransicaoInexistente(Exception):
    pass


class DesfechoSemRevisao(Exception):
    """O chamado fica sem revisão: o ciclo publica a `mensagem()` no Jira e grava o `resultado`."""

    resultado: ClassVar[Resultado]

    def __init__(self, motivo: str, metricas: Metricas):
        super().__init__(motivo)
        self.metricas = metricas

    def mensagem(self) -> str:
        raise NotImplementedError


class TetoPassos(DesfechoSemRevisao):
    resultado = Resultado.TETO_PASSOS

    def __init__(self, metricas: Metricas):
        super().__init__("teto de passos atingido", metricas)

    def mensagem(self) -> str:
        return MSG_TETO.format(passos=self.metricas.passos, custo=self.metricas.custo_usd)


class FalhaRevisao(DesfechoSemRevisao):
    resultado = Resultado.FALHA

    def mensagem(self) -> str:
        return MSG_FALHA


class BranchNaoEncontrada(DesfechoSemRevisao):
    resultado = Resultado.SEM_BRANCH

    def __init__(self, chave: str):
        super().__init__(chave, Metricas())

    def mensagem(self) -> str:
        return MSG_SEM_BRANCH.format(chave=self)


class BranchAmbigua(DesfechoSemRevisao):
    resultado = Resultado.BRANCH_AMBIGUA

    def __init__(self, branches: list[str]):
        super().__init__(", ".join(branches), Metricas())
        self.branches = branches

    def mensagem(self) -> str:
        return MSG_BRANCH_AMBIGUA.format(branches=self)


class DiffVazio(DesfechoSemRevisao):
    """A branch não traz nada a revisar; os removidos são os arquivos que não entram na revisão."""

    resultado = Resultado.DIFF_VAZIO

    def __init__(self, removidos: list[str]):
        super().__init__(", ".join(removidos), Metricas())

    def mensagem(self) -> str:
        removidos = str(self)
        return MSG_DIFF_VAZIO + (MSG_SO_FORA_DA_REVISAO.format(arquivos=removidos) if removidos else "")
