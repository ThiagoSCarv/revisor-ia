from dataclasses import replace

from revisor_ia.config import Configuracao
from revisor_ia.dominio import SaidaRevisao

CONFIG_PADRAO = Configuracao(
    ativo=True, devolver=True, sombra=False,
    oauth_claude="oauth-segredo-123", jira_url="https://jira.teste", jira_email="servico@teste",
    jira_token="jira-segredo-456", bitbucket_token="bb-segredo-789", repo_url="https://bitbucket.teste/app.git",
    modelo="claude-opus-5-5", effort="high", max_turns=40, projeto="PROJ", software="SafeERP",
)


def config_teste(**campos):
    return replace(CONFIG_PADRAO, **campos)


def achado(gravidade="medio", arquivo="src/A.java", linha=10, problema="problema", cenario="cenário",
           sugestao="sugestão"):
    return {"gravidade": gravidade, "arquivo": arquivo, "linha": linha, "problema": problema,
            "cenario": cenario, "sugestao": sugestao}


def saida(achados=(), roteiro=None, regressao=None, atende=True, resumo="Resumo da revisão.", faltando=(),
          fora_do_escopo=()):
    return {
        "atende_chamado": atende,
        "faltando": list(faltando),
        "fora_do_escopo": list(fora_do_escopo),
        "resumo": resumo,
        "achados": list(achados),
        "roteiro_qa": roteiro if roteiro is not None else [
            {"tela": "Estoque > Produto", "passos": ["abrir um produto", "salvar"], "esperado": "salva sem erro"}],
        "regressao": regressao if regressao is not None else ["Listagem de produtos"],
    }


def saida_revisao(*args, **campos):
    return SaidaRevisao.de_dict(saida(*args, **campos))


from revisor_ia.adf import adf_para_texto
from revisor_ia.comentario import ComentarioAdf
from revisor_ia.config import LIMITE_COMENTARIO_JSON
from revisor_ia.erros import erro_do_jira
from revisor_ia.modelos import Chamado
from revisor_ia.publicador import PublicacaoRevisao


def publicar_revisao(jira, config, contexto, resposta):
    return PublicacaoRevisao(jira, config).publicar(contexto, SaidaRevisao.de_dict(resposta))


def montar_comentario(contexto, resposta, devolve, limite=LIMITE_COMENTARIO_JSON):
    return ComentarioAdf(replace(contexto, devolve=devolve), SaidaRevisao.de_dict(resposta)).documento(limite)


def historico(*datas, status="Para lançar em teste"):
    return [{"created": data, "items": [{"field": "status", "toString": status}]} for data in datas]


def textos_dos_comentarios(jira):
    return [adf_para_texto(adf) for _, adf in jira.comentarios]


class FakeJira:
    def __init__(self):
        self.busca = []
        self.historicos = {}
        self.comentarios = []
        self.excluidos = []
        self.transicionados = []
        self.falhas_comentario = set()
        self.status_falha_comentario = 400
        self.chamadas_comentar = 0
        self.publico = False
        self.tipo_service_desk = True
        self.internos = []
        self.lista_transicoes = [{"id": "31", "to": {"name": "Em desenvolvimento"}}]
        self.erro_transicao = False
        self.erro_busca = False
        self.ultima_jql = None
        self.anexos = []
        self.eventos = []
        self.falha_anexo = None
        self.resposta_do_anexo = [{"id": "900"}]
        self.midia = ""
        self.status_falha_midia = None
        self.midias_pedidas = []

    def buscar(self, jql, campos):
        if self.erro_busca:
            raise erro_do_jira(503, "Jira fora do ar")
        self.ultima_jql = jql
        return [{"key": chave} for chave in self.busca]

    def changelog(self, chave):
        return self.historicos.get(chave, [])

    def chamado(self, chave):
        return Chamado(chave, f"Resumo de {chave}", f"Descrição de {chave}")

    def service_desk(self, projeto):
        return self.tipo_service_desk

    def comentar(self, chave, adf, interno=True):
        indice = self.chamadas_comentar
        self.chamadas_comentar += 1
        self.internos.append(interno)
        if indice in self.falhas_comentario:
            raise erro_do_jira(self.status_falha_comentario, "comentário interno recusado")
        self.comentarios.append((chave, adf))
        self.eventos.append("comentario")
        return {"id": str(indice), "jsdPublic": self.publico}

    def excluir_comentario(self, chave, id_comentario):
        self.excluidos.append((chave, id_comentario))

    def anexar(self, chave, nome, conteudo):
        if self.falha_anexo is not None:
            raise erro_do_jira(self.falha_anexo, "anexo recusado")
        self.anexos.append((chave, nome, conteudo))
        self.eventos.append("anexo")
        return self.resposta_do_anexo

    def endereco_do_anexo(self, id_anexo):
        return f"https://jira.exemplo/rest/api/3/attachment/content/{id_anexo}"

    def midia_do_anexo(self, id_anexo):
        self.midias_pedidas.append(id_anexo)
        if self.status_falha_midia is not None:
            raise erro_do_jira(self.status_falha_midia, "sem mídia")
        return self.midia

    def transicoes(self, chave):
        return self.lista_transicoes

    def transicionar(self, chave, id_transicao):
        if self.erro_transicao:
            raise erro_do_jira(400, "transição recusada")
        self.transicionados.append((chave, id_transicao))


import os
import subprocess
from pathlib import Path

import pytest

from revisor_ia.git import Git
from revisor_ia.preparador import Preparador


@pytest.fixture(autouse=True)
def git_isolado(monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for nome in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(nome, "Teste")
    for nome in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(nome, "teste@teste")


def _git(cwd, *args, data=None):
    ambiente = dict(os.environ)
    if data:
        ambiente["GIT_AUTHOR_DATE"] = ambiente["GIT_COMMITTER_DATE"] = data
    subprocess.run(["git", *args], cwd=cwd, env=ambiente, check=True, capture_output=True, encoding="utf-8")


class RepoTeste:
    def __init__(self, raiz: Path):
        self.origem = raiz / "origem"
        self.clone = raiz / "clone"
        self.origem.mkdir()
        _git(self.origem, "init", "-b", "master")
        self.escrever("CLAUDE.md", "regras do master\n")
        self.escrever(".claude/settings.json", "{}\n")
        self.escrever("src/A.java", "class A {}\n")
        self.commit("inicial")
        _git(raiz, "clone", str(self.origem), str(self.clone))
        self.git = Git(str(self.clone))

    def escrever(self, caminho, texto):
        arquivo = self.origem / caminho
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(texto, encoding="utf-8")

    def escrever_bytes(self, caminho, dados):
        arquivo = self.origem / caminho
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_bytes(dados)

    def commit(self, mensagem, data=None):
        _git(self.origem, "add", "-A")
        _git(self.origem, "commit", "-m", mensagem, data=data)

    def corrigir_ultimo_commit(self):
        _git(self.origem, "add", "-A")
        _git(self.origem, "commit", "--amend", "-m", "corrigido")

    def branch(self, nome):
        _git(self.origem, "checkout", "-b", nome, "master")

    def ir(self, nome):
        _git(self.origem, "checkout", nome)

    def master(self):
        self.ir("master")

    def mesclar(self, nome):
        _git(self.origem, "merge", "--no-ff", "-m", f"merge {nome}", nome)

    def buscar(self):
        self.git("fetch", "--prune", "origin")

    def head(self, nome):
        return self.git("rev-parse", f"origin/{nome}").strip()


def com_branch(tmp_path, nome, arquivos, data=None):
    repo = RepoTeste(tmp_path)
    repo.branch(nome)
    for caminho, texto in arquivos.items():
        repo.escrever(caminho, texto)
    repo.commit(nome, data=data)
    repo.master()
    repo.buscar()
    return repo


def branch_revisada(tmp_path, chave="PROJ-20"):
    repo = RepoTeste(tmp_path)
    repo.branch(f"feature/{chave}")
    repo.escrever("src/B.java", "class B {}\n")
    repo.commit("b")
    repo.buscar()
    return repo, Preparador(repo.git).preparar(chave, None)


import json


def resultado_cli(**campos):
    base = {"type": "result", "subtype": "success", "is_error": False, "num_turns": 8, "duration_ms": 1000,
            "total_cost_usd": 0.5, "structured_output": saida(),
            "usage": {"input_tokens": 100, "output_tokens": 50, "cache_read_input_tokens": 1000,
                      "cache_creation_input_tokens": 200}}
    base.update(campos)
    return json.dumps(base)


class ExecutarFalso:
    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.chamadas = []

    def __call__(self, comando, prompt, ambiente):
        self.chamadas.append((comando, prompt, ambiente))
        resposta = self.respostas.pop(0)
        return resposta if isinstance(resposta, tuple) else (0, resposta, "")


class RevisarFalso:
    def __init__(self, efeito, caminho_worktree=None):
        self.efeito = efeito
        self.caminho_worktree = caminho_worktree
        self.prompts = []
        self.worktree_existia = []

    def __call__(self, config, prompt, nome):
        self.prompts.append(prompt)
        if self.caminho_worktree:
            self.worktree_existia.append(os.path.exists(os.path.join(self.caminho_worktree, "CLAUDE.md")))
        if isinstance(self.efeito, Exception):
            raise self.efeito
        return self.efeito


class RedigirFalso:
    def __init__(self, efeito=None, caminho_worktree=None):
        self.efeito = efeito
        self.caminho_worktree = caminho_worktree
        self.pedidos = []
        self.worktree_existia = []

    def redigir(self, prompt, nome):
        self.pedidos.append((prompt, nome))
        if self.caminho_worktree:
            self.worktree_existia.append(os.path.exists(os.path.join(self.caminho_worktree, "CLAUDE.md")))
        if isinstance(self.efeito, Exception):
            raise self.efeito
        return self.efeito


from revisor_ia.modelos import Metricas
from revisor_ia.verificador import ResultadoVerificacao


class VerificarFalso:
    def __init__(self, resultado=None):
        self.resultado = resultado
        self.saidas_recebidas = []

    def __call__(self, config, chamado, preparo, saida, nome):
        self.saidas_recebidas.append(saida)
        if isinstance(self.resultado, Exception):
            raise self.resultado
        return self.resultado or ResultadoVerificacao(saida, Metricas(custo_usd=0.25), "ok")


from revisor_ia.avaliacoes import Avaliacoes
from revisor_ia.composicao import Adaptadores, montar_ciclo
from revisor_ia.esquema import abrir
from revisor_ia.historico import HistoricoDeCiclos
from revisor_ia.limites import LimitesDeUso
from revisor_ia.resumo import ResumoDoMes
from revisor_ia.revisoes import Revisoes
from revisor_ia.tentativas import TentativasDoChamado


class Banco:
    """Os donos das tabelas num objeto só, para o teste preparar e conferir o banco."""

    def __init__(self, caminho):
        self.con = abrir(caminho)
        self.historico = HistoricoDeCiclos(self.con)
        self.revisoes = Revisoes(self.con)
        self.avaliacoes = Avaliacoes(self.con)
        self.ultimo_ciclo_ok = self.historico.ultimo_ok
        self.inicio_da_janela = self.historico.inicio_da_janela
        self.registrar_ciclo = self.historico.registrar
        self.ja_revisado = self.revisoes.ja_feita
        self.ultima_revisao_base = self.revisoes.ultima_base
        self.registrar_revisao = self.revisoes.registrar
        self.registrar_limite = LimitesDeUso(self.con).registrar
        self.contar_tentativa = TentativasDoChamado(self.con).contar
        self.tentativas = TentativasDoChamado(self.con).quantidade
        self.registrar_avaliacao = self.avaliacoes.registrar
        self.graves = self.avaliacoes.graves

    def resumo_mes(self, ano_mes):
        return ResumoDoMes(self.con, ano_mes).para_dict()


class AgentePorFuncao:
    """Põe os dublês, que são funções com a configuração na frente, no lugar do revisor e do verificador."""

    def __init__(self, config, funcao):
        self.config = config
        self.funcao = funcao

    def revisar(self, *argumentos):
        return self.funcao(self.config, *argumentos)

    verificar = revisar


def adaptadores_de_teste(config, banco, jira, git, revisar, verificar, redigir=None, **trocas):
    return Adaptadores(conexao=banco.con, jira=jira, git=git, revisor=AgentePorFuncao(config, revisar),
                       verificador=AgentePorFuncao(config, verificar), redator=redigir or RedigirFalso(), **trocas)


def ciclo_de_teste(config, *dubles, **trocas):
    return montar_ciclo(config, adaptadores_de_teste(config, *dubles, **trocas))
