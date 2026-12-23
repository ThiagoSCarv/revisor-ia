import http.client
import json
import re
import threading
from pathlib import Path

import pytest

from painel.__main__ import principal
from painel.fontes import FonteIndisponivel
from painel.servidor import ServidorDoPainel

PAGINA = (Path(__file__).resolve().parent.parent / "painel" / "pagina.html").read_text(encoding="utf-8")
DADOS = {"semanas": [], "texto": "ação"}


def _indisponivel():
    raise FonteIndisponivel("PostgreSQL: OperationalError")


@pytest.fixture
def no_ar():
    servidores = []

    def subir(montar_quadro=lambda: DADOS):
        servidor = ServidorDoPainel(0, montar_quadro)
        threading.Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        servidores.append(servidor)
        return servidor

    yield subir
    for servidor in servidores:
        servidor.shutdown()
        servidor.server_close()


def _pedir(servidor, rota, host=None, metodo="GET"):
    porta = servidor.server_address[1]
    conexao = http.client.HTTPConnection("127.0.0.1", porta, timeout=5)
    conexao.request(metodo, rota, headers={"Host": host or f"127.0.0.1:{porta}"})
    resposta = conexao.getresponse()
    corpo = resposta.read().decode("utf-8")
    conexao.close()
    return resposta, corpo


def test_escuta_so_na_propria_maquina(no_ar):
    assert no_ar().server_address[0] == "127.0.0.1"


def test_pagina_na_raiz(no_ar):
    resposta, corpo = _pedir(no_ar(), "/")
    assert (resposta.status, resposta.headers["Content-Type"]) == (200, "text/html; charset=utf-8")
    assert corpo.replace("\r\n", "\n") == PAGINA


def test_pagina_aceita_parametros_no_endereco(no_ar):
    assert _pedir(no_ar(), "/?tema=dark")[0].status == 200


def test_quadro_em_json_sem_cache(no_ar):
    resposta, corpo = _pedir(no_ar(), "/api/quadro")
    assert (resposta.status, json.loads(corpo)) == (200, DADOS)
    assert resposta.headers["Content-Type"] == "application/json; charset=utf-8"
    assert resposta.headers["Cache-Control"] == "no-store"


def test_navegador_so_fala_com_o_proprio_painel(no_ar):
    resposta, _ = _pedir(no_ar(), "/")
    politica = resposta.headers["Content-Security-Policy"]
    assert "default-src 'none'" in politica
    assert "connect-src 'self'" in politica


@pytest.mark.parametrize("rota", ["/outra", "/api/quadro/", "/api", "/../painel/fontes.py"])
def test_outra_rota_e_404(no_ar, rota):
    assert _pedir(no_ar(), rota)[0].status == 404


@pytest.mark.parametrize("rota", ["/", "/api/quadro"])
@pytest.mark.parametrize("host", ["exemplo.invalid", "127.0.0.1", "localhost:1", "exemplo.invalid:{porta}"])
def test_host_estranho_e_403(no_ar, rota, host):
    servidor = no_ar()
    resposta, corpo = _pedir(servidor, rota, host.format(porta=servidor.server_address[1]))
    assert resposta.status == 403
    assert "semanas" not in corpo


def test_localhost_com_a_porta_e_aceito(no_ar):
    servidor = no_ar()
    assert _pedir(servidor, "/", f"localhost:{servidor.server_address[1]}")[0].status == 200


def test_banco_indisponivel_e_503_com_mensagem_fixa(no_ar, capsys):
    resposta, corpo = _pedir(no_ar(_indisponivel), "/api/quadro")
    assert (resposta.status, json.loads(corpo)) == (503, {"erro": "Banco indisponível"})
    assert "PostgreSQL: OperationalError" in capsys.readouterr().err


def test_pagina_abre_com_o_banco_indisponivel(no_ar):
    assert _pedir(no_ar(_indisponivel), "/")[0].status == 200


@pytest.mark.parametrize("metodo", ["POST", "PUT", "DELETE"])
def test_painel_so_aceita_leitura(no_ar, metodo):
    assert _pedir(no_ar(), "/api/quadro", metodo=metodo)[0].status == 501


def test_duas_instancias_nao_dividem_a_porta(no_ar):
    with pytest.raises(OSError):
        ServidorDoPainel(no_ar().server_address[1], lambda: DADOS)


def test_pagina_nao_usa_endereco_externo():
    assert not re.search(r"https?://|\bsrc=|<link|@import|url\(", PAGINA)


def test_pagina_nunca_poe_texto_como_html():
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(", PAGINA)


def test_partida_sem_configuracao_diz_o_que_falta():
    with pytest.raises(SystemExit, match="REVISOR_DB_HOST"):
        principal({})
