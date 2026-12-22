import pytest

from revisor_ia.bloqueio import Bloqueio
from revisor_ia.erros import ComentarioPublico, LimiteUso


def test_comentario_publico_grava_a_chave_e_o_motivo_e_propaga(tmp_path):
    arquivo = tmp_path / "BLOQUEADO"
    with pytest.raises(ComentarioPublico, match="saiu público"):
        with Bloqueio(str(arquivo)).se_sair_publico("PROJ-1"):
            raise ComentarioPublico("saiu público")
    assert arquivo.read_text(encoding="utf-8") == "PROJ-1: saiu público\n"


def test_outro_erro_propaga_sem_bloquear(tmp_path):
    bloqueio = Bloqueio(str(tmp_path / "BLOQUEADO"))
    with pytest.raises(LimiteUso):
        with bloqueio.se_sair_publico("PROJ-1"):
            raise LimiteUso("cheio")
    assert not bloqueio.existe()


def test_bloqueio_existente_avisa_no_log(tmp_path, caplog):
    arquivo = tmp_path / "BLOQUEADO"
    arquivo.write_text("PROJ-1: motivo\n", encoding="utf-8")
    assert Bloqueio(str(arquivo)).existe()
    assert caplog.messages == [f"serviço bloqueado por {arquivo}: corrija a causa e apague o arquivo"]
