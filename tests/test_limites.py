from revisor_ia.esquema import abrir
from revisor_ia.limites import LimitesDeUso


def test_limite_registra_chamado_instante_e_mensagem(monkeypatch):
    monkeypatch.setattr("revisor_ia.limites.agora_iso", lambda: "2026-12-14T13:00:00+00:00")
    conexao = abrir(":memory:")
    LimitesDeUso(conexao).registrar("PROJ-1", "usage limit")
    linhas = [tuple(linha) for linha in conexao.execute("SELECT chave, quando, mensagem FROM limites")]
    assert linhas == [("PROJ-1", "2026-12-14T13:00:00+00:00", "usage limit")]
