import pytest

from conftest import FakeJira, textos_dos_comentarios
from revisor_ia.atendimento import Atendimento, AvisosVigiados, FalhasLocais, Fila, TrabalhoVigiado
from revisor_ia.avisos import Avisos
from revisor_ia.bloqueio import Bloqueio
from revisor_ia.erros import ComentarioPublico, ErroJira, FalhaComentario, JiraIndisponivel, LimiteUso, erro_do_jira
from revisor_ia.esquema import abrir
from revisor_ia.passagem import Passagem
from revisor_ia.revisoes import Revisoes
from revisor_ia.tentativas import TentativasDoChamado
from revisor_ia.vigia import Pendente


class RevisaoFalsa:
    def __init__(self, **erros):
        self.erros = erros
        self.executadas = []

    def executar(self, passagem):
        self.executadas.append(passagem.chave)
        if passagem.chave.replace("-", "_") in self.erros:
            raise self.erros[passagem.chave.replace("-", "_")]


class Cenario:
    def __init__(self, tmp_path, **erros):
        self.jira, self.conexao, self.revisao = FakeJira(), abrir(":memory:"), RevisaoFalsa(**erros)
        self.bloqueio = Bloqueio(str(tmp_path / "BLOQUEADO"))
        avisos = AvisosVigiados(Avisos(self.jira, sombra=False), self.bloqueio)
        falhas = FalhasLocais(TentativasDoChamado(self.conexao), avisos)
        self.fila = Fila(Atendimento(TrabalhoVigiado(self.revisao, self.bloqueio), falhas))

    def atender(self, *chaves):
        self.fila.atender([Passagem(Revisoes(self.conexao), Pendente(chave, "d1")) for chave in chaves])

    def resultados(self):
        return [tuple(linha) for linha in self.conexao.execute("SELECT chave, resultado FROM revisoes")]


def test_fila_sem_falha_atende_todas_na_ordem(tmp_path):
    cenario = Cenario(tmp_path)
    cenario.atender("PROJ-1", "PROJ-2")
    assert cenario.revisao.executadas == ["PROJ-1", "PROJ-2"]


def test_falha_local_segue_a_fila_e_a_primeira_e_relancada_no_fim(tmp_path):
    cenario = Cenario(tmp_path, PROJ_1=ValueError("um"), PROJ_2=KeyError("dois"))
    with pytest.raises(ValueError, match="um"):
        cenario.atender("PROJ-1", "PROJ-2", "PROJ-3")
    assert cenario.revisao.executadas == ["PROJ-1", "PROJ-2", "PROJ-3"]


@pytest.mark.parametrize("erro", [LimiteUso("cheio"), erro_do_jira(503, "fora"), ComentarioPublico("público")])
def test_erro_que_interrompe_para_a_fila_sem_contar_tentativa(tmp_path, erro):
    cenario = Cenario(tmp_path, PROJ_1=erro)
    with pytest.raises(type(erro)):
        cenario.atender("PROJ-1", "PROJ-2")
    assert cenario.revisao.executadas == ["PROJ-1"]
    assert cenario.conexao.execute("SELECT COUNT(*) FROM tentativas").fetchone()[0] == 0


def test_recusa_do_jira_e_falha_local(tmp_path):
    cenario = Cenario(tmp_path, PROJ_1=erro_do_jira(404, "sumiu"))
    with pytest.raises(ErroJira):
        cenario.atender("PROJ-1", "PROJ-2")
    assert cenario.revisao.executadas == ["PROJ-1", "PROJ-2"]


def falhar(cenario, vezes, erro=ValueError):
    for _ in range(vezes):
        with pytest.raises(erro):
            cenario.atender("PROJ-1")


def test_terceira_falha_desiste_do_chamado_e_avisa(tmp_path):
    cenario = Cenario(tmp_path, PROJ_1=ValueError("um"))
    falhar(cenario, 2)
    assert cenario.resultados() == [] and cenario.jira.comentarios == []
    falhar(cenario, 1)
    assert cenario.resultados() == [("PROJ-1", "erro_repetido")]
    assert textos_dos_comentarios(cenario.jira) == [
        "Revisão IA\nRevisão não rodou: o mesmo erro se repetiu em 3 ciclos; veja o log do serviço."]


def test_aviso_recusado_nao_esconde_a_falha_do_chamado(tmp_path, caplog):
    cenario = Cenario(tmp_path, PROJ_1=FalhaComentario("um"))
    cenario.jira.falhas_comentario = {0}
    falhar(cenario, 3, FalhaComentario)
    assert cenario.resultados() == [("PROJ-1", "erro_repetido")]
    assert "aviso de erro repetido de PROJ-1 não saiu" in caplog.messages


def test_jira_fora_do_ar_no_aviso_interrompe_depois_de_desistir_do_chamado(tmp_path):
    cenario = Cenario(tmp_path, PROJ_1=ValueError("um"))
    falhar(cenario, 2)
    cenario.jira.falhas_comentario, cenario.jira.status_falha_comentario = {0}, 503
    falhar(cenario, 1, JiraIndisponivel)
    assert cenario.resultados() == [("PROJ-1", "erro_repetido")]


def test_aviso_que_sai_publico_bloqueia_o_servico(tmp_path):
    cenario = Cenario(tmp_path, PROJ_1=ValueError("um"))
    cenario.jira.publico = True
    falhar(cenario, 2)
    falhar(cenario, 1, ComentarioPublico)
    assert cenario.bloqueio.existe()
