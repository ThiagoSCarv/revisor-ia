import logging
import sqlite3

import pytest
from test_migracao import HEAD, GitFalso, atualizar_erp, bloco

from revisor_ia import migracao
from revisor_ia.banco_erp import ExclusaoDivergente, LinhaVersao, SemLinhaDaMaster, VersaoAlheia
from revisor_ia.migracao import AnaliseMigracao
from revisor_ia.modelos import DevolucaoPendente
from revisor_ia.preparar_banco import (
    MSG_BANCO_NAO_DEVOLVIDO,
    PreparoBanco,
    banco_preparado,
    conferir_versao,
    devolver_anotada,
)
from revisor_ia.relatorio_qa import montar_relatorio

IDEMPOTENTE = {"idempotente": True, "mysql_e_oracle": True, "motivos": []}
NAO_IDEMPOTENTE = {"idempotente": False, "mysql_e_oracle": True,
                   "motivos": [{"versao": "206.2", "motivo": "ALTER TABLE fora do existeColunaTabela"}]}


class _BancoFalso:
    """CF_VERSAO_ERP em memória, com as mesmas regras do BancoErp.

    erros: um item por chamada de excluir_acima_de, na ordem; None deixa a chamada passar.
    """

    def __init__(self, versoes, erros=(), falhar_leitura=False):
        self.linhas = [LinhaVersao(i, versao, f"2026-12-{i:02d}") for i, versao in enumerate(versoes, start=1)]
        self.erros = list(erros)
        self.falhar_leitura = falhar_leitura
        self.exclusoes = 0
        self.leituras = 0
        self.permitidas = []  # o `permitidas` recebido em cada chamada de excluir_acima_de

    def acrescentar(self, versao):
        self.linhas.append(LinhaVersao(self.linhas[-1].id + 1, versao, "2026-12-15"))

    def versao_atual(self):
        self.leituras += 1
        if self.falhar_leitura:
            raise ConnectionError("banco fora do ar")
        return self.linhas[-1].versao if self.linhas else ""

    def excluir_acima_de(self, versao, permitidas=None):
        chamada = self.exclusoes
        self.exclusoes += 1
        self.permitidas.append(permitidas)
        if chamada < len(self.erros) and self.erros[chamada] is not None:
            raise self.erros[chamada]
        ids = [linha.id for linha in self.linhas if linha.versao == versao]
        if not ids:
            raise SemLinhaDaMaster(f"Não há linha da versão {versao}")
        acima = [linha for linha in self.linhas if linha.id > max(ids)]
        if permitidas is not None:
            alheias = list(dict.fromkeys(linha.versao for linha in acima if linha.versao not in permitidas))
            if alheias:
                raise VersaoAlheia(alheias)
        self.linhas = [linha for linha in self.linhas if linha.id <= max(ids)]
        return acima


def _analise(novas=("206.2", "206.3"), problema=None, master="206.1"):
    return AnaliseMigracao(master, list(novas), problema, "diff")


def test_preparo_descreve_a_analise_das_migracoes():
    assert PreparoBanco(_analise()).descrever_analise() == _analise().descrever()


def _falha_no_fim():
    return [None, ConnectionError("banco fora do ar")]


def _subir_o_erp_e_falhar(banco, erro):
    """Corpo do `with banco_preparado`: o ERP da branch acrescenta uma versão e quebra."""
    banco.acrescentar("206.2")
    raise erro


class PendenciaFalsa:
    """Grava o que `banco_preparado` anotou e quando esqueceu."""

    def __init__(self):
        self.eventos = []

    def anotar(self, preparo):
        self.eventos.append(("anotar", preparo.devolucao("PROJ-1", "d")))

    def esquecer(self):
        self.eventos.append(("esquecer", None))


DEVOLUCAO_DA_MASTER = DevolucaoPendente("PROJ-1", "d", "206.1", ("206.2", "206.3"), "206.1")


def test_anota_a_devolucao_depois_do_reset_e_esquece_depois_de_devolver():
    banco = _BancoFalso(["206.0", "206.1", "206.2"])
    pendencia = PendenciaFalsa()
    with banco_preparado(_analise(), banco, IDEMPOTENTE, pendencia):
        assert pendencia.eventos == [("anotar", DEVOLUCAO_DA_MASTER)]
        banco.acrescentar("206.2")
    assert pendencia.eventos[-1] == ("esquecer", None)
    assert [linha.versao for linha in banco.linhas] == ["206.0", "206.1"]


def test_devolucao_interrompida_deixa_a_anotacao():
    banco = _BancoFalso(["206.0", "206.1"], erros=[None, KeyboardInterrupt()])
    pendencia = PendenciaFalsa()
    with pytest.raises(KeyboardInterrupt), banco_preparado(_analise(), banco, IDEMPOTENTE, pendencia):
        banco.acrescentar("206.2")
    assert [evento for evento, _ in pendencia.eventos] == ["anotar"]


def test_devolucao_que_falha_deixa_a_anotacao():
    banco = _BancoFalso(["206.0", "206.1"], erros=[None, RuntimeError("caiu")])
    pendencia = PendenciaFalsa()
    with banco_preparado(_analise(), banco, IDEMPOTENTE, pendencia) as preparo:
        banco.acrescentar("206.2")
    assert [evento for evento, _ in pendencia.eventos] == ["anotar"]
    assert preparo.falha_ao_devolver


class PendenciaQueNaoAnota(PendenciaFalsa):
    def anotar(self, preparo):
        raise sqlite3.OperationalError("database is locked")


def test_anotacao_que_falha_ainda_devolve_o_banco_do_erp():
    banco = _BancoFalso(["206.0", "206.1", "206.2"])
    with pytest.raises(sqlite3.OperationalError), banco_preparado(_analise(), banco, IDEMPOTENTE,
                                                                  PendenciaQueNaoAnota()):
        pass
    assert [linha.versao for linha in banco.linhas] == ["206.0", "206.1"]
    assert banco.leituras == 1  # a devolução rodou: o reset não lê, só o fim lê a versão


def test_sem_versao_inicial_nao_ha_devolucao_a_anotar():
    assert PreparoBanco(_analise()).devolucao("PROJ-1", "d") is None


def test_devolver_anotada_apaga_so_as_versoes_da_branch():
    banco = _BancoFalso(["206.0", "206.1", "206.2"])
    assert devolver_anotada(DEVOLUCAO_DA_MASTER, banco) is None
    assert [linha.versao for linha in banco.linhas] == ["206.0", "206.1"]


def test_devolver_anotada_com_versao_alheia_nao_apaga_e_avisa():
    banco = _BancoFalso(["206.1", "206.2", "300.0"])
    assert "NÃO foi devolvido" in devolver_anotada(DEVOLUCAO_DA_MASTER, banco)
    assert len(banco.linhas) == 3


def test_reset_exclui_antes_do_yield_e_devolve_no_fim():
    banco = _BancoFalso(["206.0", "206.1", "206.2"])
    with banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo:
        assert preparo.resetou is True
        assert preparo.blocos_rodam is True
        assert preparo.devolucao_tentada is False
        assert [linha.versao for linha in preparo.excluidas_antes] == ["206.2"]
        assert preparo.excluidas_depois == []
        assert banco.versao_atual() == "206.1"
        banco.acrescentar("206.2")
        banco.acrescentar("206.3")
    assert [linha.versao for linha in preparo.excluidas_depois] == ["206.2", "206.3"]
    assert preparo.devolucao_tentada is True
    assert banco.versao_atual() == "206.1"
    assert preparo.falha_ao_devolver is None
    assert preparo.achados == []


def test_excecao_dentro_do_with_ainda_devolve_e_propaga():
    banco = _BancoFalso(["206.1"])
    with (
        pytest.raises(RuntimeError, match="ERP não subiu"),
        banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo,
    ):
        _subir_o_erp_e_falhar(banco, RuntimeError("ERP não subiu"))
    assert [linha.versao for linha in preparo.excluidas_depois] == ["206.2"]
    assert banco.versao_atual() == "206.1"


def test_falha_ao_devolver_vira_aviso_sem_excecao(caplog):
    banco = _BancoFalso(["206.1"], erros=_falha_no_fim())
    with (
        caplog.at_level(logging.WARNING, logger="revisor_ia"),
        banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo,
    ):
        banco.acrescentar("206.2")
    assert preparo.falha_ao_devolver is not None
    assert "206.1" in preparo.falha_ao_devolver
    assert "206.2" in preparo.falha_ao_devolver
    assert "CF_VERSAO_ERP" in preparo.falha_ao_devolver
    assert preparo.excluidas_depois == []
    assert preparo.falha_ao_devolver in caplog.text


def test_falha_ao_devolver_com_leitura_falhando_diz_desconhecida():
    banco = _BancoFalso(["206.1"], erros=_falha_no_fim())
    with banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo:
        banco.falhar_leitura = True
    assert "206.1" in preparo.falha_ao_devolver
    assert "desconhecida" in preparo.falha_ao_devolver


def test_falha_ao_devolver_nao_engole_a_excecao_do_with():
    banco = _BancoFalso(["206.1"], erros=_falha_no_fim())
    with (
        pytest.raises(RuntimeError, match="ERP não subiu"),
        banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo,
    ):
        _subir_o_erp_e_falhar(banco, RuntimeError("ERP não subiu"))
    assert "206.1" in preparo.falha_ao_devolver


def test_ctrl_c_na_devolucao_avisa_e_propaga(caplog):
    banco = _BancoFalso(["206.1"], erros=[None, KeyboardInterrupt()])
    with (
        caplog.at_level(logging.WARNING, logger="revisor_ia"),
        pytest.raises(KeyboardInterrupt),
        banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo,
    ):
        banco.acrescentar("206.2")
    assert preparo.falha_ao_devolver is not None
    assert "206.1" in preparo.falha_ao_devolver
    assert preparo.falha_ao_devolver in caplog.text


def test_mensagem_de_banco_nao_devolvido_tem_as_versoes():
    texto = MSG_BANCO_NAO_DEVOLVIDO.format(master="206.1", atual="206.3")
    assert "206.1" in texto and "206.3" in texto


def test_idempotencia_falsa_nao_reseta_e_explica():
    banco = _BancoFalso(["206.1", "206.5"])
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        assert preparo.resetou is False
    assert banco.exclusoes == 0
    assert preparo.excluidas_antes == [] and preparo.excluidas_depois == []
    assert any("ALTER TABLE fora do existeColunaTabela" in achado and "206.2" in achado for achado in preparo.achados)
    assert banco.versao_atual() == "206.5"


def test_sem_reset_com_banco_na_master_devolve_no_fim():
    banco = _BancoFalso(["206.0", "206.1"])
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        assert preparo.resetou is False
        assert preparo.blocos_rodam is True
        assert banco.exclusoes == 0
        banco.acrescentar("206.2")
        banco.acrescentar("206.3")
    assert [linha.versao for linha in preparo.excluidas_depois] == ["206.2", "206.3"]
    assert preparo.devolucao_tentada is True
    assert banco.versao_atual() == "206.1"
    assert preparo.achados


def test_sem_reset_os_achados_dizem_que_o_reset_foi_pulado_e_nao_que_o_banco_nao_foi_preparado():
    banco = _BancoFalso(["206.1"])
    for idempotencia, analise in ((NAO_IDEMPOTENTE, _analise()), (None, _analise()),
                                  (IDEMPOTENTE, _analise(problema="Buraco na sequência"))):
        with banco_preparado(analise, banco, idempotencia) as preparo:
            assert preparo.blocos_rodam is True
        assert preparo.achados
        assert all("não foi resetado para a versão da master" in achado for achado in preparo.achados)
        assert not any("não foi preparado" in achado for achado in preparo.achados)


@pytest.mark.parametrize("idempotencia", [IDEMPOTENTE, NAO_IDEMPOTENTE])
def test_banco_abaixo_da_master_que_sobe_ate_a_ultima_nova_e_devolvido(idempotencia):
    banco = _BancoFalso(["205.9"])
    with banco_preparado(_analise(), banco, idempotencia) as preparo:
        assert preparo.resetou is False and preparo.blocos_rodam is True
        for versao in ("206.0", "206.1", "206.2", "206.3"):  # o ERP da branch sobe pelos blocos da master e os dela
            banco.acrescentar(versao)
        assert conferir_versao(preparo, banco) is None
    assert [linha.versao for linha in preparo.excluidas_depois] == ["206.2", "206.3"]
    assert banco.versao_atual() == "206.1"
    assert preparo.devolucao_tentada is True and preparo.falha_ao_devolver is None


def test_banco_abaixo_da_master_que_parou_antes_dos_blocos_novos_nao_e_mexido():
    banco = _BancoFalso(["205.9"])
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        banco.acrescentar("206.0")
        achado = conferir_versao(preparo, banco)
    assert achado is not None and "206.0" in achado and "206.3" in achado
    assert banco.exclusoes == 0 and preparo.devolucao_tentada is False
    assert [linha.versao for linha in banco.linhas] == ["205.9", "206.0"]
    assert preparo.falha_ao_devolver is None


def test_banco_a_frente_com_versao_de_outra_branch_nao_e_mexido():
    banco = _BancoFalso(["206.1", "206.5"])
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        assert preparo.blocos_rodam is False
    assert banco.exclusoes == 0 and preparo.devolucao_tentada is False
    assert preparo.excluidas_depois == [] and preparo.falha_ao_devolver is None
    assert [linha.versao for linha in banco.linhas] == ["206.1", "206.5"]
    assert any("206.5" in achado and "volta a ela" in achado for achado in preparo.achados)


def test_bloco_da_branch_que_roda_sobre_versao_de_outra_branch_volta_so_ate_ela():
    banco = _BancoFalso(["206.1", "206.5"])
    analise = _analise(novas=("206.6",), problema='Nenhum bloco novo parte da master: falta equals("206.1").')
    with banco_preparado(analise, banco, IDEMPOTENTE) as preparo:
        assert preparo.resetou is False and preparo.versao_inicial == "206.5"
        banco.acrescentar("206.6")  # o bloco da branch parte de 206.5, a versão da outra branch
        assert conferir_versao(preparo, banco) is None
        assert preparo.blocos_rodam is True
    assert [linha.versao for linha in preparo.excluidas_depois] == ["206.6"]
    assert [linha.versao for linha in banco.linhas] == ["206.1", "206.5"]
    assert preparo.devolucao_tentada is True and preparo.falha_ao_devolver is None


def test_bloco_sobre_versao_de_outra_branch_que_parou_no_meio_vira_achado():
    banco = _BancoFalso(["206.1", "206.5"])
    with banco_preparado(_analise(novas=("206.6", "206.7"), problema="sem equals da master"), banco,
                         IDEMPOTENTE) as preparo:
        banco.acrescentar("206.6")
        achado = conferir_versao(preparo, banco)
    assert achado is not None and "206.7" in achado
    assert [linha.versao for linha in banco.linhas] == ["206.1", "206.5"]


def test_falha_ao_voltar_a_versao_de_outra_branch_avisa_com_ela():
    banco = _BancoFalso(["206.1", "206.5"], erros=[ConnectionError("banco fora do ar")])
    with banco_preparado(_analise(novas=("206.6",), problema="sem equals da master"), banco, IDEMPOTENTE) as preparo:
        banco.acrescentar("206.6")
    assert "206.5" in preparo.falha_ao_devolver and "206.6" in preparo.falha_ao_devolver
    assert "CF_VERSAO_ERP" in preparo.falha_ao_devolver


def test_banco_a_frente_numa_versao_nova_desta_branch_e_devolvido():
    banco = _BancoFalso(["206.1", "206.2"])
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        assert preparo.blocos_rodam is True  # o bloco 206.2 -> 206.3 ainda roda
        banco.acrescentar("206.3")
    assert [linha.versao for linha in preparo.excluidas_depois] == ["206.2", "206.3"]
    assert banco.versao_atual() == "206.1"


def test_ctrl_c_no_corpo_ainda_devolve_e_propaga():
    banco = _BancoFalso(["206.1"])
    with pytest.raises(KeyboardInterrupt), banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo:
        _subir_o_erp_e_falhar(banco, KeyboardInterrupt())
    assert [linha.versao for linha in preparo.excluidas_depois] == ["206.2"]
    assert banco.versao_atual() == "206.1"
    assert preparo.falha_ao_devolver is None


def test_leitura_da_versao_falhando_no_fim_vira_aviso_sem_excluir():
    banco = _BancoFalso(["206.1"])
    with banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo:
        banco.acrescentar("206.2")
        banco.falhar_leitura = True
    assert banco.exclusoes == 1
    assert "206.1" in preparo.falha_ao_devolver and "desconhecida" in preparo.falha_ao_devolver


def test_sem_linha_da_master_no_fim_vira_aviso():
    banco = _BancoFalso(["205.9"])
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        banco.acrescentar("206.2")
    assert banco.exclusoes == 1
    assert "206.1" in preparo.falha_ao_devolver and "206.2" in preparo.falha_ao_devolver
    assert [linha.versao for linha in banco.linhas] == ["205.9", "206.2"]


def test_sem_reset_com_banco_na_master_devolve_mesmo_com_excecao():
    banco = _BancoFalso(["206.1"])
    with (
        pytest.raises(RuntimeError),
        banco_preparado(_analise(problema="Buraco na sequência"), banco, IDEMPOTENTE) as preparo,
    ):
        _subir_o_erp_e_falhar(banco, RuntimeError("ERP não subiu"))
    assert [linha.versao for linha in preparo.excluidas_depois] == ["206.2"]


def test_sem_reset_com_leitura_falhando_vira_achado_e_aviso_de_nao_devolvido():
    banco = _BancoFalso(["206.1"], falhar_leitura=True)
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        assert preparo.blocos_rodam is False
    assert banco.exclusoes == 0
    assert any("ler a versão" in achado and "206.1" in achado for achado in preparo.achados)
    assert "desconhecida" in preparo.falha_ao_devolver


def test_leitura_inicial_falhando_e_fim_numa_versao_da_branch_nao_apaga_e_avisa():
    banco = _BancoFalso(["206.1"], falhar_leitura=True)
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        assert preparo.versao_inicial is None
        banco.falhar_leitura = False
        banco.acrescentar("206.2")
    assert banco.exclusoes == 0
    assert [linha.versao for linha in banco.linhas] == ["206.1", "206.2"]
    assert preparo.devolucao_tentada is False
    assert "206.2" in preparo.falha_ao_devolver and "não pôde ser lida" in preparo.falha_ao_devolver


def test_leitura_inicial_falhando_e_fim_na_master_nao_avisa():
    banco = _BancoFalso(["206.1"], falhar_leitura=True)
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        banco.falhar_leitura = False
    assert banco.exclusoes == 0
    assert preparo.falha_ao_devolver is None


def test_leitura_inicial_falhando_o_achado_nao_promete_devolver():
    banco = _BancoFalso(["206.1"], falhar_leitura=True)
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        pass
    (achado_da_leitura,) = [achado for achado in preparo.achados if "ler a versão" in achado]
    assert "não é devolvido" in achado_da_leitura


def test_sem_mysql_e_oracle_nao_reseta():
    banco = _BancoFalso(["206.1", "206.5"])
    idempotencia = {"idempotente": True, "mysql_e_oracle": False,
                    "motivos": [{"versao": "206.3", "motivo": "falta a variante Oracle"}]}
    with banco_preparado(_analise(), banco, idempotencia) as preparo:
        pass
    assert preparo.resetou is False
    assert banco.exclusoes == 0
    assert any("falta a variante Oracle" in achado for achado in preparo.achados)


def test_idempotencia_nao_verificada_nao_reseta():
    banco = _BancoFalso(["206.1", "206.5"])
    with banco_preparado(_analise(), banco, None) as preparo:
        pass
    assert preparo.resetou is False
    assert banco.exclusoes == 0
    assert any("idempotência" in achado for achado in preparo.achados)


def test_problema_da_analise_nao_reseta():
    banco = _BancoFalso(["206.1", "206.5"])
    problema = "Buraco na sequência do AtualizarErp: depois de 206.2 vem 206.4, falta 206.3."
    with banco_preparado(_analise(problema=problema), banco, IDEMPOTENTE) as preparo:
        pass
    assert preparo.resetou is False
    assert banco.exclusoes == 0
    assert any(problema in achado for achado in preparo.achados)


def test_sem_novas_nao_toca_no_banco():
    banco = _BancoFalso(["206.1"], falhar_leitura=True)
    with banco_preparado(_analise(novas=()), banco, None) as preparo:
        pass
    assert preparo.resetou is False and preparo.blocos_rodam is False and preparo.devolucao_tentada is False
    assert banco.exclusoes == 0 and banco.leituras == 0
    assert preparo.achados == [] and preparo.falha_ao_devolver is None


def test_sem_linha_da_master_nao_reseta_e_vira_achado():
    banco = _BancoFalso(["205.9"])
    with banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo:
        pass
    assert preparo.resetou is False and preparo.devolucao_tentada is False
    assert banco.exclusoes == 1
    assert any("206.1" in achado for achado in preparo.achados)
    assert preparo.falha_ao_devolver is None


def test_sem_linha_da_master_nao_encadeia_a_excecao_no_corpo():
    banco = _BancoFalso(["205.9"])
    with pytest.raises(RuntimeError) as erro, banco_preparado(_analise(), banco, IDEMPOTENTE):
        raise RuntimeError("ERP não subiu")
    assert erro.value.__context__ is None


@pytest.mark.parametrize("erro", [ConnectionError("sem rede"), ExclusaoDivergente("atingiria 3, listadas 2")])
def test_erro_no_reset_vira_achado_e_segue_sem_reset(erro):
    banco = _BancoFalso(["206.1"], erros=[erro])
    with banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo:
        assert preparo.resetou is False
        assert preparo.versao_inicial == "206.1" and preparo.blocos_rodam is True
        banco.acrescentar("206.2")
    assert any("reset" in achado and type(erro).__name__ in achado and "206.1" in achado
               for achado in preparo.achados)
    assert all("não foi resetado para a versão da master" in achado for achado in preparo.achados)
    assert [linha.versao for linha in preparo.excluidas_depois] == ["206.2"]
    assert banco.versao_atual() == "206.1"


def test_erro_no_reset_nao_encadeia_a_excecao_no_corpo():
    banco = _BancoFalso(["206.1"], erros=[ConnectionError("sem rede")])
    with pytest.raises(RuntimeError) as erro, banco_preparado(_analise(), banco, IDEMPOTENTE):
        raise RuntimeError("ERP não subiu")
    assert erro.value.__context__ is None


def test_ctrl_c_no_reset_propaga_sem_seguir():
    banco = _BancoFalso(["206.1"], erros=[KeyboardInterrupt()])
    with pytest.raises(KeyboardInterrupt), banco_preparado(_analise(), banco, IDEMPOTENTE):
        pytest.fail("o corpo não pode rodar depois de Ctrl-C no reset")
    assert banco.exclusoes == 1 and banco.leituras == 0


def test_devolucao_so_permite_as_versoes_novas_e_o_reset_nao_restringe():
    banco = _BancoFalso(["206.1"])
    with banco_preparado(_analise(), banco, IDEMPOTENTE):
        banco.acrescentar("206.2")
    assert banco.permitidas == [None, {"206.2", "206.3"}]


def test_versao_de_outra_pessoa_durante_o_teste_nao_e_apagada():
    banco = _BancoFalso(["206.1", "206.5"])  # 206.5 é de outra branch e sai no reset, como hoje
    with banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo:
        assert preparo.resetou is True
        banco.acrescentar("206.2")
        banco.acrescentar("207.3")  # outro ERP ligado no mesmo banco migrou durante o teste
    assert [linha.versao for linha in banco.linhas] == ["206.1", "206.2", "207.3"]
    assert preparo.excluidas_depois == []
    assert preparo.devolucao_tentada is True
    assert "207.3" in preparo.falha_ao_devolver and "206.1" in preparo.falha_ao_devolver
    assert "206.2, 206.3" in preparo.falha_ao_devolver


def test_sem_reset_versao_de_outra_pessoa_durante_o_teste_nao_e_apagada():
    banco = _BancoFalso(["206.1"])
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        banco.acrescentar("206.2")
        banco.acrescentar("207.3")
    assert [linha.versao for linha in banco.linhas] == ["206.1", "206.2", "207.3"]
    assert "207.3" in preparo.falha_ao_devolver


def test_sobre_versao_de_outra_branch_versao_alheia_tambem_nao_e_apagada():
    banco = _BancoFalso(["206.1", "206.5"])
    with banco_preparado(_analise(novas=("206.6",), problema="sem equals da master"), banco, IDEMPOTENTE) as preparo:
        assert preparo.versao_inicial == "206.5"
        banco.acrescentar("206.6")
        banco.acrescentar("207.3")
    assert [linha.versao for linha in banco.linhas] == ["206.1", "206.5", "206.6", "207.3"]
    assert "207.3" in preparo.falha_ao_devolver and "206.5" in preparo.falha_ao_devolver


def test_banco_numa_nova_por_cima_de_outra_branch_nao_apaga_a_outra():
    banco = _BancoFalso(["206.1", "206.5", "206.2"])  # rodada anterior desta branch rodou por cima da 206.5
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        assert preparo.versao_inicial == "206.2"
        banco.acrescentar("206.3")
    assert [linha.versao for linha in banco.linhas] == ["206.1", "206.5", "206.2", "206.3"]
    assert preparo.excluidas_depois == []
    assert "206.5" in preparo.falha_ao_devolver


def test_conferir_versao_aponta_a_ultima_nova():
    banco = _BancoFalso(["206.1", "206.2"])
    with banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo:
        banco.acrescentar("206.2")
        achado = conferir_versao(preparo, banco)
    assert achado is not None
    assert "206.3" in achado and "206.2" in achado


def test_conferir_versao_sem_achado_quando_chegou_na_ultima():
    banco = _BancoFalso(["206.1"])
    with banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo:
        banco.acrescentar("206.2")
        banco.acrescentar("206.3")
        assert conferir_versao(preparo, banco) is None


def test_conferir_versao_sem_novas_nao_le_o_banco():
    banco = _BancoFalso(["206.1"], falhar_leitura=True)
    with banco_preparado(_analise(novas=()), banco, None) as preparo:
        assert conferir_versao(preparo, banco) is None


def test_conferir_versao_sem_os_blocos_novos_rodarem_nao_confere():
    banco = _BancoFalso(["206.1", "206.5"])
    with banco_preparado(_analise(), banco, NAO_IDEMPOTENTE) as preparo:
        assert conferir_versao(preparo, banco) is None
        assert preparo.blocos_rodam is False
    assert banco.exclusoes == 0


def test_colisao_com_a_master_sem_versao_nova_chega_ao_relatorio():
    master = atualizar_erp(("206.0", "206.1"), ("206.1", "206.2"), ("206.2", "206.3"))
    branch = atualizar_erp(("206.0", "206.1"), ("206.1", "206.2"))
    diff = ("--- a/AtualizarErp.java\n+++ b/AtualizarErp.java\n@@ -3,0 +4,4 @@\n"
            + "".join(f"+{linha}\n" for linha in bloco("206.1", "206.2").splitlines()))
    analise = migracao.analisar(GitFalso(master=master, branch=branch, diff=diff), HEAD)
    assert analise.novas == [] and analise.problema
    banco = _BancoFalso(["206.3"], falhar_leitura=True)
    with banco_preparado(analise, banco, None) as preparo:
        pass
    assert banco.exclusoes == 0 and banco.leituras == 0
    assert any("renumere para 206.4" in achado for achado in preparo.achados)
    assert "renumere para 206.4" in montar_relatorio("PROJ-1", preparo, None, [], [])


def test_conferir_versao_com_leitura_falhando_vira_achado():
    banco = _BancoFalso(["206.1"])
    with banco_preparado(_analise(), banco, IDEMPOTENTE) as preparo:
        banco.falhar_leitura = True
        achado = conferir_versao(preparo, banco)
        banco.falhar_leitura = False
    assert achado is not None and "206.3" in achado
