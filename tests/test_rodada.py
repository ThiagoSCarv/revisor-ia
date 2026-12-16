from revisor_ia.constantes import Etapa, ResultadoRevisao, ResultadoTeste
from revisor_ia.rodada import Veredito, Vereditos


def test_vereditos_respondem_o_que_a_decisao_pergunta():
    revisao = Veredito(Etapa.REVISAO, ResultadoRevisao.GRAVE, reprova=True)
    teste = Veredito(Etapa.TESTE_USUARIO, ResultadoTeste.TESTE_INCOMPLETO, reprova=False, completo=False)
    vereditos = Vereditos([revisao, teste])
    assert vereditos.reprovados() == [revisao] and not vereditos.completos()
    assert vereditos.etapas() == (Etapa.REVISAO, Etapa.TESTE_USUARIO) and len(vereditos) == 2
    assert vereditos.da_etapa(Etapa.TESTE_USUARIO) is teste and list(vereditos) == [revisao, teste]


def test_vereditos_vazios():
    vazios = Vereditos()
    assert vazios.reprovados() == [] and vazios.completos() and vazios.etapas() == () and len(vazios) == 0
    assert vazios.da_etapa(Etapa.REVISAO) is None


def test_adicionar_guarda_na_ordem():
    vereditos = Vereditos()
    vereditos.adicionar(Veredito(Etapa.REVISAO, ResultadoRevisao.OK, reprova=False))
    assert vereditos.etapas() == (Etapa.REVISAO,)
