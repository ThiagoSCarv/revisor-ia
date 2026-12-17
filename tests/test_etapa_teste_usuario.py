from pathlib import Path

import pytest
from conftest import FakeJira, config_qa, textos_dos_comentarios
from test_preparar_banco import _analise
from test_relatorio_qa import saida_teste

from revisor_ia.bancada import TesteDaRodada
from revisor_ia.banco import Banco
from revisor_ia.constantes import Etapa, GravidadeTeste, ResultadoTeste
from revisor_ia.etapa_teste_usuario import Destino, PublicacaoDoTeste, veredito_do_teste
from revisor_ia.modelos import Chamado, Metricas
from revisor_ia.preparador import Preparo
from revisor_ia.preparar_banco import PreparoBanco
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
