import shutil
from pathlib import Path

import pytest
from conftest import BancadaFalsa, FakeJira, config_qa, textos_dos_comentarios
from test_preparar_banco import _analise
from test_relatorio_qa import saida_teste

from revisor_ia import etapa_teste_usuario
from revisor_ia.agente import LimiteUso
from revisor_ia.bancada import TesteDaRodada
from revisor_ia.banco import Banco
from revisor_ia.config import locais
from revisor_ia.constantes import Etapa, GravidadeTeste, ResultadoTeste
from revisor_ia.erp_qa import Infra
from revisor_ia.etapa_teste_usuario import (
    Destino,
    EtapaTesteUsuario,
    PublicacaoDoTeste,
    arquivar,
    veredito_do_teste,
)
from revisor_ia.modelos import Chamado, Metricas
from revisor_ia.preparador import Preparo
from revisor_ia.preparar_banco import PreparoBanco
from revisor_ia.publicador import ComentarioPublico
from revisor_ia.relatorio_qa import ExecucaoDoTester, ExecucoesDoTeste
from revisor_ia.rodada import Rodada
from revisor_ia.vigia import Pendente

PENDENTE = Pendente("PROJ-1", "2026-12-14T10:00:00.000-0300")
BLOQUEANTE = {"caso": "C01", "gravidade": GravidadeTeste.BLOQUEANTE, "titulo": "Não salva o NCM",
              "cenario": "Salvar o produto", "esperado": "Salva", "obtido": "Erro 500", "arquivo": "", "linha": 0,
              "evidencias": ["admin/erro.png"]}


def rodada_de_teste(etapas=(Etapa.REVISAO, Etapa.TESTE_USUARIO)):
    preparo = Preparo(branch="feature/PROJ-1", ignoradas=[], head="abc1234567", merge_base="m", modo="completa",
                      base_incremento=None, diff="", enviados=["src/B.java"], fora=[], removidos=[], mapa="")
    return Rodada(PENDENTE, Chamado("PROJ-1", "Cadastro", "Gravar o NCM."), preparo, None, etapas)


def montar_teste(pasta: Path, *saidas, falha_ao_devolver=None) -> TesteDaRodada:
    execucoes = ExecucoesDoTeste([ExecucaoDoTester(papel, saida, None, Metricas(custo_usd=0.5))
                                  for papel, saida in zip(("admin", "permissoes"), saidas, strict=False)])
    preparo = PreparoBanco(_analise(), falha_ao_devolver=falha_ao_devolver)
    return TesteDaRodada(preparo, execucoes, ("O NCM é obrigatório?",), pasta, Metricas(custo_usd=1.0))


@pytest.fixture
def destino():
    return Destino(FakeJira(), Banco(":memory:"))


def test_aprovado_publica_grava_e_nao_reprova(tmp_path, destino):
    teste = montar_teste(tmp_path, saida_teste(), saida_teste())
    veredito = PublicacaoDoTeste(config_qa(), destino).publicar(rodada_de_teste(), teste)
    assert veredito == veredito_do_teste(ResultadoTeste.TESTE_OK)
    assert veredito.etapa == Etapa.TESTE_USUARIO and not veredito.reprova and veredito.completo
    assert [anexo[1] for anexo in destino.jira.anexos] == ["relatorio-qa-PROJ-1.md"]  # (chave, nome, ...)
    assert destino.banco.teste_da_rodada(PENDENTE.chave, PENDENTE.data_transicao) == "teste_ok"
    assert destino.jira.transicionados == []
    custo = destino.banco.con.execute("SELECT custo_usd FROM testes_usuario").fetchone()[0]
    assert custo == pytest.approx(2.0)


def test_bloqueante_reprova_anexa_a_evidencia_e_espera_o_fim_da_rodada(tmp_path, destino):
    (tmp_path / "admin").mkdir()
    (tmp_path / "admin" / "erro.png").write_bytes(b"png")
    teste = montar_teste(tmp_path, saida_teste(achados=[BLOQUEANTE]), saida_teste())
    veredito = PublicacaoDoTeste(config_qa(), destino).publicar(rodada_de_teste(), teste)
    assert veredito.resultado == ResultadoTeste.TESTE_REPROVADO and veredito.reprova
    assert "admin__erro.png" in [anexo[1] for anexo in destino.jira.anexos]
    assert "decidida ao fim da rodada" in textos_dos_comentarios(destino.jira)[0]
    assert destino.jira.transicionados == []


def test_credencial_nao_reprova_nem_completa(tmp_path, destino):
    vazou = {**BLOQUEANTE, "obtido": "a senha é admin-segredo-1", "evidencias": []}
    teste = montar_teste(tmp_path, saida_teste(achados=[vazou]), saida_teste())
    veredito = PublicacaoDoTeste(config_qa(), destino).publicar(rodada_de_teste(), teste)
    assert veredito.resultado == ResultadoTeste.CREDENCIAL
    assert not veredito.reprova and not veredito.completo
    assert destino.banco.teste_da_rodada(PENDENTE.chave, PENDENTE.data_transicao) == "credencial"


def test_comentario_publico_sobe_e_nao_grava_o_teste(tmp_path, destino):
    destino.jira.publico = True
    teste = montar_teste(tmp_path, saida_teste(), saida_teste())
    with pytest.raises(ComentarioPublico):
        PublicacaoDoTeste(config_qa(), destino).publicar(rodada_de_teste(), teste)
    assert destino.banco.teste_da_rodada(PENDENTE.chave, PENDENTE.data_transicao) is None


def test_gravado_devolve_o_veredito_da_rodada_ja_publicada(tmp_path, destino):
    publicacao = PublicacaoDoTeste(config_qa(), destino)
    assert publicacao.gravado(PENDENTE) is None
    publicacao.publicar(rodada_de_teste(), montar_teste(tmp_path, saida_teste(achados=[BLOQUEANTE])))
    assert publicacao.gravado(PENDENTE) == veredito_do_teste(ResultadoTeste.TESTE_REPROVADO)


def test_aviso_do_banco_sai_com_a_infra(destino):
    PublicacaoDoTeste(config_qa(), destino).avisar_infra("PROJ-1", "ATENÇÃO: o banco do ERP NÃO voltou")
    (texto,) = textos_dos_comentarios(destino.jira)
    assert "infraestrutura" in texto and "NÃO voltou" in texto


def test_infra_sem_aviso_do_banco_nao_comenta(destino):
    PublicacaoDoTeste(config_qa(), destino).avisar_infra("PROJ-1", None)
    assert destino.jira.comentarios == []


@pytest.fixture
def base(tmp_path, monkeypatch):
    monkeypatch.setenv("REVISOR_DIR_BASE", str(tmp_path / "base"))
    pasta = tmp_path / "base" / "trabalho" / "qa" / "proj-1-20261214100000" / "teste"
    (pasta / "tests").mkdir(parents=True)
    (pasta / "tests" / "c01.spec.ts").write_text("test('c01')", encoding="utf-8")
    (pasta / "plano.md").write_text("# Plano", encoding="utf-8")
    return pasta


def test_arquivar_guarda_a_suite_por_chave_e_a_pasta_por_rodada(base):
    arquivar(base, PENDENTE)
    dados = Path(locais().dir_dados)
    assert (dados / "suite" / "PROJ-1" / "c01.spec.ts").read_text(encoding="utf-8") == "test('c01')"
    assert (dados / "qa" / "proj-1-20261214100000" / "plano.md").is_file()
    assert not base.exists()


def test_a_suite_da_rodada_nova_substitui_a_anterior(base):
    antiga = Path(locais().dir_dados) / "suite" / "PROJ-1"
    antiga.mkdir(parents=True)
    (antiga / "velho.spec.ts").write_text("x", encoding="utf-8")
    arquivar(base, PENDENTE)
    assert sorted(item.name for item in antiga.iterdir()) == ["c01.spec.ts"]


def test_arquivar_sem_a_pasta_so_loga(tmp_path, caplog, monkeypatch):
    monkeypatch.setenv("REVISOR_DIR_BASE", str(tmp_path / "base"))
    arquivar(tmp_path / "nao-existe" / "teste", PENDENTE)
    assert "não foi arquivada" in caplog.text


def test_rodada_sem_suite_ainda_guarda_o_plano_e_mantem_a_suite_anterior(base):
    antiga = Path(locais().dir_dados) / "suite" / "PROJ-1"
    antiga.mkdir(parents=True)
    (antiga / "velho.spec.ts").write_text("x", encoding="utf-8")
    shutil.rmtree(base / "tests")
    arquivar(base, PENDENTE)
    assert (Path(locais().dir_dados) / "qa" / "proj-1-20261214100000" / "plano.md").is_file()
    assert [item.name for item in antiga.iterdir()] == ["velho.spec.ts"]


def test_suite_trocada_por_um_link_nao_e_copiada_mas_a_rodada_e_guardada(base, tmp_path, caplog):
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "segredo.txt").write_text("segredo", encoding="utf-8")
    shutil.rmtree(base / "tests")
    (base / "tests").symlink_to(fora, target_is_directory=True)
    arquivar(base, PENDENTE)
    dados = Path(locais().dir_dados)
    assert not (dados / "suite" / "PROJ-1").exists()
    assert not (dados / "suite" / "PROJ-1" / "segredo.txt").exists()
    assert (dados / "qa" / "proj-1-20261214100000" / "plano.md").is_file()
    assert "era um link" in caplog.text


def test_arquivar_nao_segue_os_links_que_o_tester_deixou(base, tmp_path):
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "segredo.txt").write_text("segredo", encoding="utf-8")
    (base / "tests" / "atalho").symlink_to(fora, target_is_directory=True)
    arquivar(base, PENDENTE)
    arquivado = Path(locais().dir_dados) / "suite" / "PROJ-1" / "atalho"
    assert arquivado.is_symlink()
    assert not (arquivado.parent / "segredo.txt").exists()


def etapa(destino, bancada):
    return EtapaTesteUsuario(bancada, PublicacaoDoTeste(config_qa(), destino))


def test_roda_a_bancada_publica_e_arquiva(base, destino):
    bancada = BancadaFalsa(montar_teste(base, saida_teste(), saida_teste()))
    rodada = rodada_de_teste()
    veredito = etapa(destino, bancada)(rodada)
    assert bancada.rodadas == [rodada] and veredito.resultado == ResultadoTeste.TESTE_OK
    assert (Path(locais().dir_dados) / "suite" / "PROJ-1" / "c01.spec.ts").is_file()


def test_retomada_devolve_o_gravado_sem_testar_de_novo(tmp_path, destino):
    PublicacaoDoTeste(config_qa(), destino).publicar(rodada_de_teste(), montar_teste(tmp_path, saida_teste()))
    comentarios = len(destino.jira.comentarios)
    bancada = BancadaFalsa(erro=AssertionError("não devia testar"))
    veredito = etapa(destino, bancada)(rodada_de_teste())
    assert veredito.etapa == Etapa.TESTE_USUARIO and bancada.rodadas == []
    assert len(destino.jira.comentarios) == comentarios


def test_infra_avisa_o_banco_nao_devolvido_sobe_e_nao_grava(destino):
    infra = Infra("Could not transfer artifact")
    infra.aviso_banco = "ATENÇÃO: o banco do ERP NÃO voltou"
    with pytest.raises(Infra):
        etapa(destino, BancadaFalsa(erro=infra))(rodada_de_teste())
    assert "NÃO voltou" in textos_dos_comentarios(destino.jira)[0]
    assert destino.banco.teste_da_rodada(PENDENTE.chave, PENDENTE.data_transicao) is None


def test_limite_de_uso_sobe_sem_comentar_nem_gravar(destino):
    with pytest.raises(LimiteUso):
        etapa(destino, BancadaFalsa(erro=LimiteUso("limit reached")))(rodada_de_teste())
    assert destino.jira.comentarios == []
    assert destino.banco.teste_da_rodada(PENDENTE.chave, PENDENTE.data_transicao) is None


def test_a_etapa_nunca_transiciona_o_chamado():
    fonte = Path(etapa_teste_usuario.__file__).read_text(encoding="utf-8")
    assert "devolver(" not in fonte and "transicionar" not in fonte
