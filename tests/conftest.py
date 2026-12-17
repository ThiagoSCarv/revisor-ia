import contextlib
from dataclasses import replace
from pathlib import Path

from revisor_ia.config import Configuracao

SETTINGS_MAVEN_TESTE = str(Path(__file__).parent / "settings-maven-teste.xml")
CONFIG_PADRAO = Configuracao(
    ativo=True, devolver=True, sombra=False,
    oauth_claude="oauth-segredo-123", jira_url="https://jira.teste", jira_email="servico@teste",
    jira_token="jira-segredo-456", bitbucket_token="bb-segredo-789", repo_url="https://bitbucket.teste/app.git",
    modelo="claude-opus-5-5", effort="high", max_turns=40, projeto="PROJ", maven_settings=SETTINGS_MAVEN_TESTE,
)


def config_teste(**campos):
    return replace(CONFIG_PADRAO, **campos)


def config_qa(**campos):
    """`config_teste` com o teste de usuário ligado e as contas de teste preenchidas."""
    base = dict(teste_usuario=True, dir_catalogos="/srv/catalogos", banco_host="192.0.2.10", banco_schema="erp",
                banco_usuario="orq", banco_senha="escrita-segredo-1", banco_leitura_usuario="leitor",
                banco_leitura_senha="leitura-segredo-1", qa_admin_login="admin.qa",
                qa_admin_senha="admin-segredo-1", qa_persona_login="persona.qa",
                qa_persona_senha="persona-segredo-1")
    base.update(campos)
    return config_teste(**base)


PLANO_QA = {"classificacao": "pontual", "blocos": ["cadastro.md: NCM"],
            "plano_md": "# Plano\n\n## C01 (admin)\nSalvar o produto com NCM.\n\n## Permissões\n",
            "permissoes": [], "perguntas": ["O NCM é obrigatório?"]}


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


from revisor_ia.erp_qa import UrlsDoErp
from revisor_ia.jira import ErroJira, adf_para_texto
from revisor_ia.modelos import Chamado, Metricas
from revisor_ia.publicador import Contexto


def historico(*datas, status="Para lançar em teste"):
    return [{"created": data, "items": [{"field": "status", "toString": status}]} for data in datas]


def textos_dos_comentarios(jira):
    return [adf_para_texto(adf) for _, adf in jira.comentarios]


def contexto(**campos):
    """`Contexto` de publicação de PROJ-1, com métricas fixas; `campos` sobrescreve."""
    base = dict(chave="PROJ-1", sombra=False, branch="feature/PROJ-1",
                metricas=Metricas(custo_usd=1.234, tokens_entrada=10, tokens_saida=20, cache_leitura=30, passos=8))
    base.update(campos)
    return Contexto(**base)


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

    def buscar(self, jql, campos):
        if self.erro_busca:
            raise ErroJira(503, "Jira fora do ar")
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
            raise ErroJira(self.status_falha_comentario, "comentário interno recusado")
        self.comentarios.append((chave, adf))
        self.eventos.append("comentario")
        return {"id": str(indice), "jsdPublic": self.publico}

    def excluir_comentario(self, chave, id_comentario):
        self.excluidos.append((chave, id_comentario))

    def anexar(self, chave, nome, conteudo):
        if self.falha_anexo is not None:
            raise ErroJira(self.falha_anexo, "anexo recusado")
        self.anexos.append((chave, nome, conteudo))
        self.eventos.append("anexo")
        return [{"id": "900", "filename": nome}]

    def anexar_arquivo(self, chave, nome, dados, tipo):
        if self.falha_anexo is not None:
            raise ErroJira(self.falha_anexo, "anexo recusado")
        self.anexos.append((chave, nome, tipo, len(dados)))
        self.eventos.append("anexo")
        return [{"id": "900", "filename": nome}]

    def transicoes(self, chave):
        return self.lista_transicoes

    def transicionar(self, chave, id_transicao):
        if self.erro_transicao:
            raise ErroJira(400, "transição recusada")
        self.transicionados.append((chave, id_transicao))


import os
import subprocess

import pytest

from revisor_ia.preparador import Git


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


class DockerFalso:
    """No lugar do `subprocess.run` do Docker: grava cada chamada e responde pelo começo da linha.

    `respostas` liga o começo da linha sem o "docker" (ex.: ("ps", "-aq", "--filter", "name=revisor-erp-"),
    ("network", "create"), ("logs",)) a um `(código, stdout, stderr)` ou a uma exceção, que é levantada. O que não
    estiver lá responde `(0, "", "")`.
    """

    def __init__(self, respostas=None):
        self.respostas = dict(respostas or {})
        self.chamadas = []

    def __call__(self, linha, **opcoes):
        self.chamadas.append((linha, opcoes))
        resposta = self._resposta(tuple(linha[1:]))
        if isinstance(resposta, BaseException):
            raise resposta
        codigo, saida_padrao, saida_erro = resposta
        return subprocess.CompletedProcess(linha, codigo, saida_padrao, saida_erro)

    def _resposta(self, resto):
        casadas = [resposta for prefixo, resposta in self.respostas.items() if resto[:len(prefixo)] == prefixo]
        return casadas[0] if casadas else (0, "", "")

    def linhas(self):
        return [linha for linha, _ in self.chamadas]

    def resumo(self):
        """Os dois primeiros termos depois do "docker" de cada chamada, ex.: "network create", "rm -f"."""
        return [" ".join(linha[1:3]) for linha in self.linhas()]


class SubirErpFalso:
    """No lugar de `erp_qa.erp_no_ar`: grava as chamadas, diz se o ERP está no ar e, se pedido, roda `ao_subir`
    (ex.: o ERP gravando uma versão no banco) e depois levanta `erro`."""

    def __init__(self, erro=None, ao_subir=None):
        self.erro = erro
        self.ao_subir = ao_subir or (lambda: None)
        self.chamadas = []
        self.no_ar = False

    @contextlib.contextmanager
    def __call__(self, config, git, head, rodada):
        self.chamadas.append((head, rodada))
        self.ao_subir()
        if self.erro:
            raise self.erro
        self.no_ar = True
        try:
            yield UrlsDoErp(interna="http://erp:8080", externa="http://127.0.0.1:8090")
        finally:
            self.no_ar = False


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


@pytest.fixture(autouse=True)
def locais_do_container(monkeypatch, tmp_path_factory):
    vazio = tmp_path_factory.mktemp("env") / "vazio.env"
    vazio.write_text("", encoding="utf-8")
    monkeypatch.delenv("REVISOR_DIR_BASE", raising=False)
    monkeypatch.setenv("REVISOR_ENV_ARQUIVO", str(vazio))


class BancadaFalsa:
    """No lugar de `bancada.Bancada`: devolve o `TesteDaRodada` dado, ou levanta `erro`; grava as rodadas."""

    def __init__(self, teste=None, erro=None):
        self.teste = teste
        self.erro = erro
        self.rodadas = []

    def testar(self, rodada):
        self.rodadas.append(rodada)
        if self.erro:
            raise self.erro
        return self.teste
