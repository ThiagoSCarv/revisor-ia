import pytest

from revisor_ia.trava import trava


def test_so_o_primeiro_obtem_a_trava(tmp_path):
    caminho = str(tmp_path / "trava")
    with trava(caminho) as primeira, trava(caminho) as segunda:
        assert (primeira, segunda) == (True, False)


def test_quem_nao_obteve_nao_solta_a_trava_do_outro(tmp_path):
    caminho = str(tmp_path / "trava")
    with trava(caminho):
        with trava(caminho):
            pass
        with trava(caminho) as terceira:
            assert terceira is False


def test_excecao_dentro_da_trava_solta_a_trava(tmp_path):
    caminho = str(tmp_path / "trava")
    with pytest.raises(RuntimeError):
        with trava(caminho):
            raise RuntimeError("quebrou")
    with trava(caminho) as depois:
        assert depois is True
