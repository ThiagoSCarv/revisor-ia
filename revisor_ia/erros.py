"""Exceções do revisor, agrupadas pelo alcance: a família diz o que o ciclo faz com o erro."""
from .modelos import Metricas


class InterrompeCiclo(Exception):
    """O ciclo para inteiro, é registrado como falho e a janela não avança."""


class LimiteUso(InterrompeCiclo):
    pass


class ErroDocker(InterrompeCiclo):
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
