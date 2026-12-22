import pytest

from conftest import achado, saida_revisao
from revisor_ia.constantes import Resultado
from revisor_ia.esquema import abrir
from revisor_ia.modelos import RegistroRevisao, RevisaoAnterior
from revisor_ia.revisoes import Revisoes

BASES = {Resultado.OK, Resultado.DEVOLVIDO, Resultado.GRAVE_SEM_DEVOLUCAO, Resultado.DEVOLUCAO_FALHOU}


def test_revisao_registrada_volta_como_base():
    revisoes = Revisoes(abrir(":memory:"))
    resposta = saida_revisao([achado("grave")])
    numero = revisoes.registrar(RegistroRevisao("PROJ-1", "d1", "ok", "feature/PROJ-1", "c1", "m1", saida=resposta))
    assert revisoes.ja_feita("PROJ-1", "d1") and not revisoes.ja_feita("PROJ-1", "d2")
    assert revisoes.ultima_base("PROJ-1") == RevisaoAnterior(numero, "ok", "feature/PROJ-1", "c1", "m1", resposta)


@pytest.mark.parametrize("resultado", Resultado)
def test_so_revisao_publicada_serve_de_base(resultado):
    revisoes = Revisoes(abrir(":memory:"))
    revisoes.registrar(RegistroRevisao("PROJ-1", "d1", resultado, saida=saida_revisao()))
    assert (revisoes.ultima_base("PROJ-1") is not None) == (resultado in BASES)


def test_revisao_leva_o_instante_em_que_foi_gravada(monkeypatch):
    monkeypatch.setattr("revisor_ia.revisoes.agora_iso", lambda: "2026-12-14T13:00:00+00:00")
    conexao = abrir(":memory:")
    Revisoes(conexao).registrar(RegistroRevisao("PROJ-1", "d1", "sem_branch"))
    assert conexao.execute("SELECT criado_em FROM revisoes").fetchone()[0] == "2026-12-14T13:00:00+00:00"
