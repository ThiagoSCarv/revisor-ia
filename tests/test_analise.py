from contextlib import contextmanager

import pytest

from conftest import saida_revisao
from revisor_ia.analise import Agentes, AnaliseNaWorktree, AnaliseRegistrada, Mudanca
from revisor_ia.constantes import Modo
from revisor_ia.erros import ErroDocker, FalhaRevisao, LimiteUso
from revisor_ia.modelos import Chamado, Metricas
from revisor_ia.preparador import Preparo
from revisor_ia.revisor import ResultadoRevisao
from revisor_ia.verificador import ResultadoVerificacao

PREPARO = Preparo("feature/PROJ-1", [], "h" * 40, "m" * 40, Modo.COMPLETA, None, "diff", ["a"], [], [], "mapa")
MUDANCA = Mudanca(Chamado("PROJ-1", "resumo", "descrição"), PREPARO, None)


class AgentesFalsos:
    """Revisor e verificador num dublê só, que anota a ordem das chamadas."""

    def __init__(self, eventos):
        self.eventos = eventos

    def revisar(self, prompt, nome):
        self.eventos.append(("revisar", nome))
        return ResultadoRevisao(saida_revisao(resumo="revisão"), Metricas(passos=8))

    def verificar(self, chamado, preparo, saida, nome):
        self.eventos.append(("verificar", nome, saida.para_dict()["resumo"]))
        return ResultadoVerificacao(saida_revisao(resumo="final"), Metricas(passos=2), "ok", descartados=1)


def analise(eventos):
    @contextmanager
    def abrir(head):
        eventos.append(("abriu", head))
        yield "/wt"
        eventos.append("fechou")

    falsos = AgentesFalsos(eventos)
    return AnaliseNaWorktree(abrir, Agentes(falsos, falsos))


def test_analise_revisa_e_verifica_dentro_da_worktree_e_soma_as_metricas(monkeypatch):
    monkeypatch.setattr("revisor_ia.analise.time.time", lambda: 1700.9)
    eventos = []
    resultado = analise(eventos).analisar(MUDANCA)
    nome = "revisor-agente-proj-1-1700"
    assert eventos == [("abriu", "h" * 40), ("revisar", nome), ("verificar", f"{nome}-verificacao", "revisão"),
                       "fechou"]
    assert resultado == ResultadoVerificacao(saida_revisao(resumo="final"), Metricas(passos=10), "ok", descartados=1)


class AnaliseQueFalha:
    def __init__(self, erro):
        self.erro = erro

    def analisar(self, mudanca):
        raise self.erro


class LimitesFalsos:
    def __init__(self):
        self.registros = []

    def registrar(self, chave, mensagem):
        self.registros.append((chave, mensagem))


@pytest.mark.parametrize("erro, registros, mensagens", [
    (LimiteUso("cheio"), [("PROJ-1", "cheio")], []),
    (FalhaRevisao("código 1", Metricas()), [], ["revisão de PROJ-1 falhou: código 1"]),
    (ErroDocker("parado"), [], []),
])
def test_erro_da_analise_deixa_o_rastro_certo_e_propaga(erro, registros, mensagens, caplog):
    limites = LimitesFalsos()
    with pytest.raises(type(erro)):
        AnaliseRegistrada(AnaliseQueFalha(erro), limites).analisar(MUDANCA)
    assert (limites.registros, caplog.messages) == (registros, mensagens)
