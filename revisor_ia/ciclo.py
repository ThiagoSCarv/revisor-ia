import logging
import os
from collections.abc import Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from importlib import import_module
from types import ModuleType

from . import decisao, erp_qa, preparador, publicador, vigia
from .agente import ErroDocker, LimiteUso, remover_orfaos
from .config import TENTATIVAS_POR_CHAMADO, locais
from .constantes import Decisao, Etapa, Modo
from .jira import ErroJira
from .rodada import ExecutorDeEtapa, Rodada, Vereditos

log = logging.getLogger("revisor_ia")

MSG_SEM_BRANCH = "Revisão não rodou: branch não encontrada (feature/, bugfix/ ou hotfix/{chave})."
MSG_DIFF_VAZIO = "Revisão não rodou: diff vazio."
MSG_SO_FORA_DA_REVISAO = " O diff só tinha arquivos que não entram na revisão: {arquivos}."
MSG_ERRO_REPETIDO = (f"Revisão não rodou: o mesmo erro se repetiu em {TENTATIVAS_POR_CHAMADO} ciclos; veja o log do "
                     "serviço.")
MSG_RODADA_NAO_TERMINOU = (f"A rodada não terminou: o mesmo erro ({{erro}}) se repetiu em {TENTATIVAS_POR_CHAMADO} "
                           "ciclos; veja o log do serviço. A decisão fica com as etapas que terminaram.")
ERROS_GLOBAIS = (LimiteUso, publicador.ComentarioPublico, ErroDocker)
MSG_BRANCH_AMBIGUA = ("Revisão não rodou: mais de uma branch aberta com a chave do chamado ({branches}). Deixe só "
                      "uma (apague ou mescle as outras) e mova o chamado de novo para teste.")


def _importar_opcional(nome: str) -> ModuleType | None:
    try:
        return import_module(nome)
    except ImportError:
        return None


fcntl = _importar_opcional("fcntl")  # Unix
msvcrt = None if fcntl is not None else _importar_opcional("msvcrt")  # Windows


def _modulo_da_plataforma(modulo: ModuleType | None, nome: str) -> ModuleType:
    """Só a plataforma certa escolhe a função de trava (TRAVAR); o módulo ausente aqui é erro de uso."""
    if modulo is None:
        raise RuntimeError(f"{nome} indisponível nesta plataforma")
    return modulo


def travar_fcntl(arquivo) -> bool:
    modulo = _modulo_da_plataforma(fcntl, "fcntl")
    try:
        modulo.flock(arquivo, modulo.LOCK_EX | modulo.LOCK_NB)
    except BlockingIOError:
        return False
    return True


def destravar_fcntl(arquivo) -> None:
    modulo = _modulo_da_plataforma(fcntl, "fcntl")
    modulo.flock(arquivo, modulo.LOCK_UN)


def travar_msvcrt(arquivo) -> bool:
    modulo = _modulo_da_plataforma(msvcrt, "msvcrt")
    arquivo.seek(0)
    try:
        modulo.locking(arquivo.fileno(), modulo.LK_NBLCK, 1)
    except PermissionError:
        return False
    return True


def destravar_msvcrt(arquivo) -> None:
    modulo = _modulo_da_plataforma(msvcrt, "msvcrt")
    arquivo.seek(0)
    modulo.locking(arquivo.fileno(), modulo.LK_UNLCK, 1)


TRAVAR, DESTRAVAR = (travar_fcntl, destravar_fcntl) if fcntl is not None else (travar_msvcrt, destravar_msvcrt)


@contextmanager
def trava(caminho: str, travar=None, destravar=None):
    travar, destravar = travar or TRAVAR, destravar or DESTRAVAR
    with open(caminho, "a+", encoding="utf-8") as arquivo:
        if not travar(arquivo):
            yield False
            return
        try:
            yield True
        finally:
            destravar(arquivo)


def agora_utc() -> datetime:
    return datetime.now(UTC)


def etapas_padrao(config, chamado, preparo) -> tuple[Etapa, ...]:
    """Quais etapas rodam na rodada. Ponto de troca do classificador (fase 4): hoje, a revisão e, com o teste de
    usuário ligado, ele depois dela."""
    if config.teste_usuario:
        return (Etapa.REVISAO, Etapa.TESTE_USUARIO)
    return (Etapa.REVISAO,)


class Ciclo:
    def __init__(self, config, banco, jira, git, executores: Mapping[Etapa, ExecutorDeEtapa], agora=agora_utc,
                 arquivo_bloqueio=None, remover_orfaos=remover_orfaos, classificar=etapas_padrao,
                 devolver_pendentes=lambda: None):
        """`executores` liga cada `Etapa` ao executor dela (contrato em `rodada.ExecutorDeEtapa`), montados por quem
        cria o ciclo. `classificar(config, chamado, preparo)` escolhe quais etapas rodam na rodada.
        `devolver_pendentes()` devolve o banco do ERP que uma rodada interrompida deixou; roda depois de os
        containers órfãos saírem, para nenhum deles reaplicar a migração."""
        self.config = config
        self.banco = banco
        self.jira = jira
        self.git = git
        self.executores = dict(executores)
        self.agora = agora
        self.arquivo_bloqueio = arquivo_bloqueio or locais().arquivo_bloqueio
        self.remover_orfaos = remover_orfaos
        self.classificar = classificar
        self.devolver_pendentes = devolver_pendentes

    def executar(self) -> None:
        if not self.config.ativo:
            return
        if os.path.exists(self.arquivo_bloqueio):
            log.error("serviço bloqueado por %s: corrija a causa e apague o arquivo", self.arquivo_bloqueio)
            return
        self.remover_orfaos()
        erp_qa.limpar_sobras(self.git)
        self.devolver_pendentes()
        inicio = self.agora()
        try:
            preparador.buscar(self.git)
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
        except publicador.ComentarioPublico as erro:
            self._bloquear(pendente, erro)
            raise

    def _falha_local(self, pendente: vigia.Pendente, erro: Exception) -> None:
        log.exception("rodada de %s falhou", pendente.chave)
        tentativas = self.banco.contar_tentativa(pendente.chave, pendente.data_transicao, type(erro).__name__)
        if tentativas < TENTATIVAS_POR_CHAMADO:
            return
        try:
            self._desistir(pendente, type(erro).__name__)
        except publicador.ComentarioPublico as publico:
            self._bloquear(pendente, publico)
            raise

    def _desistir(self, pendente: vigia.Pendente, nome_do_erro: str) -> None:
        """Última tentativa: decide com as etapas que terminaram, grava e só então avisa (um aviso que não sai não
        reabre a rodada)."""
        gravados = self._gravados(pendente)
        mensagem = MSG_RODADA_NAO_TERMINOU.format(erro=nome_do_erro) if gravados else MSG_ERRO_REPETIDO
        resultado, destaque = self._decidir_com_gravados(pendente, gravados, Decisao.ERRO_REPETIDO)
        self._encerrar(pendente, gravados.etapas(), resultado)
        try:
            publicador.comentar(self.jira, pendente.chave,
                                publicador.comentario_aviso(self.config.sombra, mensagem, destaque))
        except publicador.FalhaComentario:
            log.warning("aviso de erro repetido de %s não saiu", pendente.chave)

    def _decidir_com_gravados(self, pendente: vigia.Pendente, gravados: Vereditos,
                              sem_reprovacao: Decisao) -> tuple[Decisao, str | None]:
        """(resultado, destaque do aviso) de uma rodada que termina sem rodar as etapas que faltam. Sem reprovação
        gravada, nada é decidido e o resultado é `sem_reprovacao`. Com uma etapa gravada só, `fechar` não comenta:
        o destaque do aviso diz o que acontece com o chamado. Comentário público sem resultado deixa a rodada
        aberta (o serviço fica bloqueado)."""
        if not gravados.reprovados():
            return sem_reprovacao, None
        try:
            resultado = decisao.fechar(self.jira, self.config, pendente.chave, gravados)
        except publicador.ComentarioPublico as publico:
            if publico.resultado:  # devolução que falhou com aviso público: a decisão existe
                self._encerrar(pendente, gravados.etapas(), publico.resultado)
            raise
        if len(gravados) > 1 or resultado == Decisao.DEVOLUCAO_FALHOU:
            return resultado, None
        return resultado, decisao.aviso_de_devolucao(self.config, True)

    def _gravados(self, pendente: vigia.Pendente) -> Vereditos:
        """Vereditos das etapas que já terminaram nesta rodada."""
        gravados = (executor.gravado(pendente) for executor in self.executores.values())
        return Vereditos([veredito for veredito in gravados if veredito])

    def processar(self, pendente: vigia.Pendente) -> None:
        chamado = self.jira.chamado(pendente.chave)
        anterior = self.banco.ultima_revisao_base(pendente.chave)
        try:
            preparo = preparador.preparar(self.git, pendente.chave, anterior,
                                         segredos=self.config.arquivos_segredo)
        except preparador.BranchNaoEncontrada:
            self._avisar(pendente, Decisao.SEM_BRANCH, MSG_SEM_BRANCH.format(chave=pendente.chave))
            return
        except preparador.BranchAmbigua as erro:
            self._avisar(pendente, Decisao.BRANCH_AMBIGUA,
                         MSG_BRANCH_AMBIGUA.format(branches=", ".join(erro.branches)))
            return
        if preparo.vazio and preparo.modo == Modo.COMPLETA:
            mensagem = MSG_DIFF_VAZIO
            if preparo.removidos:
                mensagem += MSG_SO_FORA_DA_REVISAO.format(arquivos=", ".join(preparo.removidos))
            self._avisar(pendente, Decisao.DIFF_VAZIO, mensagem)
            return
        etapas = tuple(self.classificar(self.config, chamado, preparo))
        faltando = [etapa for etapa in etapas if etapa not in self.executores]
        if faltando:
            raise ValueError(f"etapa sem executor no ciclo: {', '.join(faltando)}")
        rodada = Rodada(pendente, chamado, preparo, anterior, etapas)
        for etapa in etapas:
            rodada.vereditos.adicionar(self.executores[etapa](rodada))
        try:
            resultado = decisao.fechar(self.jira, self.config, pendente.chave, rodada.vereditos)
        except publicador.ComentarioPublico as erro:
            if erro.resultado:
                self._encerrar(pendente, etapas, erro.resultado)
            raise
        self._encerrar(pendente, etapas, resultado)

    def _avisar(self, pendente, resultado: Decisao, mensagem) -> None:
        """A rodada termina antes de rodar etapa nova (sem branch, diff vazio...). Numa retomada, o que as etapas já
        gravaram ainda decide: um grave gravado devolve o chamado."""
        gravados = self._gravados(pendente)
        resultado, destaque = self._decidir_com_gravados(pendente, gravados, resultado)
        publicador.comentar(self.jira, pendente.chave,
                            publicador.comentario_aviso(self.config.sombra, mensagem, destaque))
        self._encerrar(pendente, gravados.etapas(), resultado)

    def _encerrar(self, pendente, etapas: tuple[Etapa, ...], resultado: Decisao) -> None:
        self.banco.registrar_rodada(pendente.chave, pendente.data_transicao, etapas, resultado)
        log.info("%s: %s", pendente.chave, resultado)
