import fcntl
import logging
import os
import time
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone

from . import preparador, vigia
from .canal import CanalJira
from .comentario import comentario_aviso
from .config import (ARQUIVO_BLOQUEIO, DIR_WORKTREE, LIMITE_DIFF_CARACTERES, TENTATIVAS_AGENTE,
                     TENTATIVAS_POR_CHAMADO)
from .contexto import Contexto
from .dominio import ChaveChamado
from .modelos import Metricas, RegistroRevisao
from .prompt import montar_prompt
from .publicador import PublicacaoRevisao
from .agente import remover_orfaos
from .erros import (BranchAmbigua, BranchNaoEncontrada, ComentarioPublico, ErroDocker, ErroJira, FalhaComentario,
                    FalhaRevisao, LimiteUso, TetoPassos)
from .git import buscar
from .revisor import revisar
from .segredos import Segredos
from .verificador import verificar
from .worktree import Worktree
from .constantes import Modo, Resultado

log = logging.getLogger("revisor_ia")

MSG_SEM_BRANCH = "Revisão não rodou: branch não encontrada (feature/, bugfix/ ou hotfix/{chave})."
MSG_DIFF_VAZIO = "Revisão não rodou: diff vazio."
MSG_SO_FORA_DA_REVISAO = " O diff só tinha arquivos que não entram na revisão: {arquivos}."
MSG_FALHA = ("Revisão falhou: o agente não devolveu um resultado válido em {tentativas} tentativas. O chamado segue "
             "sem revisão.")
MSG_ERRO_REPETIDO = (f"Revisão não rodou: o mesmo erro se repetiu em {TENTATIVAS_POR_CHAMADO} ciclos; veja o log do "
                     "serviço.")
ERROS_GLOBAIS = (LimiteUso, ComentarioPublico, ErroDocker)
MSG_TETO = "Revisão não concluiu: teto de passos atingido ({passos} passos, custo equivalente US$ {custo:.2f})."
MSG_BRANCH_AMBIGUA = ("Revisão não rodou: mais de uma branch aberta com a chave do chamado ({branches}). Deixe só "
                      "uma (apague ou mescle as outras) e mova o chamado de novo para teste.")


@contextmanager
def trava(caminho: str):
    with open(caminho, "a+", encoding="utf-8") as arquivo:
        try:
            fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(arquivo, fcntl.LOCK_UN)


def agora_utc() -> datetime:
    return datetime.now(timezone.utc)


class Ciclo:
    def __init__(self, config, banco, jira, git, revisar=revisar, verificar=verificar,
                 agora=agora_utc, caminho_worktree=DIR_WORKTREE, arquivo_bloqueio=ARQUIVO_BLOQUEIO,
                 remover_orfaos=remover_orfaos):
        self.config = config
        self.banco = banco
        self.jira = jira
        self.git = git
        self.revisar = revisar
        self.verificar = verificar
        self.agora = agora
        self.caminho_worktree = caminho_worktree
        self.arquivo_bloqueio = arquivo_bloqueio
        self.remover_orfaos = remover_orfaos

    def executar(self) -> None:
        if not self.config.ativo:
            return
        if os.path.exists(self.arquivo_bloqueio):
            log.error("serviço bloqueado por %s: corrija a causa e apague o arquivo", self.arquivo_bloqueio)
            return
        self.remover_orfaos()
        inicio = self.agora()
        try:
            buscar(self.git)
            primeira: Exception | None = None
            for pendente in vigia.pendentes(self.jira, self.banco, self.agora(), self.config.projeto,
                                           self.config.so_chaves):
                try:
                    self._processar_sem_publico(pendente)
                except ERROS_GLOBAIS:
                    raise
                except ErroJira as erro:
                    if erro.indisponivel:
                        raise
                    primeira = primeira or erro
                    self._falha_local(pendente, erro)
                except Exception as erro:
                    primeira = primeira or erro
                    self._falha_local(pendente, erro)
            if primeira:
                raise primeira
        except Exception:
            self.banco.registrar_ciclo(inicio, self.agora(), False)
            raise
        self.banco.registrar_ciclo(inicio, self.agora(), True)

    def _bloquear(self, pendente: vigia.Pendente, erro: Exception) -> None:
        with open(self.arquivo_bloqueio, "w", encoding="utf-8") as arquivo:
            arquivo.write(f"{pendente.chave}: {erro}\n")

    def _processar_sem_publico(self, pendente: vigia.Pendente) -> None:
        try:
            self.processar(pendente)
        except ComentarioPublico as erro:
            self._bloquear(pendente, erro)
            raise

    def _falha_local(self, pendente: vigia.Pendente, erro: Exception) -> None:
        log.exception("revisão de %s falhou", pendente.chave)
        tentativas = self.banco.contar_tentativa(pendente.chave, pendente.data_transicao, type(erro).__name__)
        if tentativas < TENTATIVAS_POR_CHAMADO:
            return
        self._registrar(pendente, Resultado.ERRO_REPETIDO, None, None, Metricas())
        try:
            canal = CanalJira(self.jira, ChaveChamado(pendente.chave))
            canal.comentar(comentario_aviso(self.config.sombra, MSG_ERRO_REPETIDO))
        except FalhaComentario:
            log.warning("aviso de erro repetido de %s não saiu", pendente.chave)
        except ComentarioPublico as publico:
            self._bloquear(pendente, publico)
            raise

    def processar(self, pendente: vigia.Pendente) -> None:
        chamado = self.jira.chamado(pendente.chave)
        anterior = self.banco.ultima_revisao_base(pendente.chave)
        try:
            preparo = preparador.preparar(self.git, pendente.chave, anterior,
                                         segredos=self.config.arquivos_segredo)
        except BranchNaoEncontrada:
            self._avisar(pendente, Resultado.SEM_BRANCH, MSG_SEM_BRANCH.format(chave=pendente.chave))
            return
        except BranchAmbigua as erro:
            self._avisar(pendente, Resultado.BRANCH_AMBIGUA,
                         MSG_BRANCH_AMBIGUA.format(branches=", ".join(erro.branches)))
            return
        if preparo.vazio and preparo.modo == Modo.COMPLETA:
            mensagem = MSG_DIFF_VAZIO
            if preparo.removidos:
                mensagem += MSG_SO_FORA_DA_REVISAO.format(arquivos=", ".join(preparo.removidos))
            self._avisar(pendente, Resultado.DIFF_VAZIO, mensagem, preparo)
            return
        contexto = self._contexto(pendente, preparo)
        if preparo.vazio:
            self._publicar(pendente, preparo, replace(contexto, sem_mudanca=True), anterior.saida)
            return
        nome = ChaveChamado(pendente.chave).nome_do_agente(int(time.time()))
        try:
            worktree = Worktree(self.git, Segredos(self.config.arquivos_segredo))
            with worktree.aberta(preparo.head, self.caminho_worktree):
                prompt = montar_prompt(chamado, preparo, anterior, LIMITE_DIFF_CARACTERES)
                resultado = self.revisar(self.config, prompt, nome)
                verificacao = self.verificar(self.config, chamado, preparo, resultado.saida, f"{nome}-verificacao")
        except LimiteUso as erro:
            self.banco.registrar_limite(pendente.chave, str(erro))
            raise
        except TetoPassos as erro:
            mensagem = MSG_TETO.format(passos=erro.metricas.passos, custo=erro.metricas.custo_usd)
            self._avisar(pendente, Resultado.TETO_PASSOS, mensagem, preparo, erro.metricas)
            return
        except FalhaRevisao as erro:
            log.warning("revisão de %s falhou: %s", pendente.chave, erro)
            self._avisar(pendente, Resultado.FALHA, MSG_FALHA.format(tentativas=TENTATIVAS_AGENTE), preparo,
                         erro.metricas)
            return
        verificado = replace(contexto, metricas=contexto.metricas + resultado.metricas + verificacao.metricas,
                             verificacao=verificacao.situacao, descartados=verificacao.descartados,
                             rebaixados=verificacao.rebaixados)
        self._publicar(pendente, preparo, verificado, verificacao.saida)

    def _contexto(self, pendente, preparo) -> Contexto:
        return Contexto(chave=pendente.chave, sombra=self.config.sombra, modo=preparo.modo,
                        base_incremento=preparo.base_incremento, commit=preparo.head, branch=preparo.branch,
                        ignoradas=preparo.ignoradas, arquivos_fora=len(preparo.fora))

    def _publicar(self, pendente, preparo, contexto, saida) -> None:
        try:
            resultado = PublicacaoRevisao(self.jira, self.config).publicar(contexto, saida)
        except ComentarioPublico as erro:
            if erro.resultado:
                self._registrar(pendente, erro.resultado, preparo, saida, contexto.metricas)
            raise
        guardada = None if resultado == Resultado.CREDENCIAL else saida
        self._registrar(pendente, resultado, preparo, guardada, contexto.metricas)

    def _avisar(self, pendente, resultado, mensagem, preparo=None, metricas=None) -> None:
        canal = CanalJira(self.jira, ChaveChamado(pendente.chave))
        canal.comentar(comentario_aviso(self.config.sombra, mensagem))
        self._registrar(pendente, resultado, preparo, None, metricas or Metricas())

    def _registrar(self, pendente, resultado, preparo, saida, metricas) -> None:
        campos = preparo.para_registro() if preparo else {}
        self.banco.registrar_revisao(RegistroRevisao(chave=pendente.chave, data_transicao=pendente.data_transicao,
                                                     resultado=resultado, saida=saida, metricas=metricas, **campos))
        log.info("%s: %s", pendente.chave, resultado)
