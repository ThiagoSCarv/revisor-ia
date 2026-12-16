import pytest
from conftest import FakeJira, config_teste, textos_dos_comentarios

from revisor_ia import decisao
from revisor_ia.constantes import Etapa, Resultado
from revisor_ia.decisao import fechar
from revisor_ia.publicador import ComentarioPublico
from revisor_ia.rodada import Veredito, Vereditos


def revisao(reprova=False, completo=True):
    return Veredito(Etapa.REVISAO, Resultado.GRAVE if reprova else Resultado.OK, reprova, completo)


def do_teste(reprova=False, completo=True):
    return Veredito(Etapa.TESTE_USUARIO, Resultado.TESTE_REPROVADO if reprova else Resultado.TESTE_OK, reprova,
                    completo)


def test_sem_reprovacao_e_ok_sem_comentar_nem_transicionar():
    jira = FakeJira()
    assert fechar(jira, config_teste(devolver=True), "PROJ-1",
                  Vereditos([revisao(), do_teste()])) == Resultado.OK
    assert jira.comentarios == [] and jira.transicionados == []


def test_etapa_incompleta_sem_reprovacao_e_incompleto():
    jira = FakeJira()
    assert fechar(jira, config_teste(devolver=True), "PROJ-1",
                  Vereditos([revisao(), do_teste(completo=False)])) == Resultado.INCOMPLETO
    assert jira.transicionados == []


def test_uma_etapa_so_reprova_e_devolve_sem_comentario_proprio():
    jira = FakeJira()
    assert fechar(jira, config_teste(devolver=True), "PROJ-1",
                  Vereditos([revisao(reprova=True)])) == Resultado.DEVOLVIDO
    assert jira.transicionados == [("PROJ-1", "31")] and jira.comentarios == []


@pytest.mark.parametrize(("reprovam", "nomes"), [((True, False), "revisão de código"),
                                             ((False, True), "teste de usuário"),
                                             ((True, True), "revisão de código e teste de usuário")])
def test_varias_etapas_comentam_a_decisao_e_devolvem_uma_vez(reprovam, nomes):
    jira = FakeJira()
    vereditos = Vereditos([revisao(reprova=reprovam[0]), do_teste(reprova=reprovam[1])])
    assert fechar(jira, config_teste(devolver=True), "PROJ-1", vereditos) == Resultado.DEVOLVIDO
    [texto] = textos_dos_comentarios(jira)
    assert f"reprovado por {nomes}" in texto and decisao.MSG_SERA_DEVOLVIDO in texto
    assert jira.transicionados == [("PROJ-1", "31")]


@pytest.mark.parametrize(("devolver", "sombra", "aviso"), [(False, False, decisao.MSG_DESLIGADA),
                                                     (True, True, decisao.MSG_SOMBRA)])
def test_reprovado_com_devolucao_desligada_ou_na_sombra_nao_transiciona(devolver, sombra, aviso):
    jira = FakeJira()
    resultado = fechar(jira, config_teste(devolver=devolver, sombra=sombra), "PROJ-1",
                       Vereditos([revisao(reprova=True), do_teste()]))
    assert resultado == Resultado.REPROVADO_SEM_DEVOLUCAO
    assert jira.transicionados == [] and aviso in textos_dos_comentarios(jira)[0]


def test_transicao_que_falha_avisa_e_e_devolucao_falhou():
    jira = FakeJira()
    jira.erro_transicao = True
    assert fechar(jira, config_teste(devolver=True), "PROJ-1",
                  Vereditos([revisao(reprova=True)])) == Resultado.DEVOLUCAO_FALHOU
    assert "devolva à mão" in textos_dos_comentarios(jira)[-1]


def test_sem_transicao_para_o_status_de_volta_e_devolucao_falhou():
    jira = FakeJira()
    jira.lista_transicoes = [{"id": "41", "to": {"name": "Em teste"}}]
    assert fechar(jira, config_teste(devolver=True), "PROJ-1",
                  Vereditos([revisao(reprova=True)])) == Resultado.DEVOLUCAO_FALHOU


def test_aviso_de_devolucao_publico_sobe_com_o_resultado_devolucao_falhou():
    jira = FakeJira()
    jira.erro_transicao = True
    jira.publico = True
    with pytest.raises(ComentarioPublico) as erro:
        fechar(jira, config_teste(devolver=True), "PROJ-1", Vereditos([revisao(reprova=True)]))
    assert erro.value.resultado == Resultado.DEVOLUCAO_FALHOU


@pytest.mark.parametrize(("devolver", "sombra", "decide_agora", "esperado"), [
    (True, False, True, decisao.MSG_SERA_DEVOLVIDO),
    (True, False, False, decisao.MSG_DECISAO_NO_FIM),
    (True, True, False, decisao.MSG_SOMBRA),
    (False, False, False, decisao.MSG_DESLIGADA),
])
def test_aviso_de_devolucao(devolver, sombra, decide_agora, esperado):
    assert decisao.aviso_de_devolucao(config_teste(devolver=devolver, sombra=sombra), decide_agora) == esperado


def test_comentario_da_decisao_que_falha_nao_impede_a_devolucao():
    jira = FakeJira()
    jira.falhas_comentario = {0}
    assert fechar(jira, config_teste(devolver=True), "PROJ-1",
                  Vereditos([revisao(reprova=True), do_teste()])) == Resultado.DEVOLVIDO
    assert jira.transicionados == [("PROJ-1", "31")] and jira.comentarios == []
