"""Raiz de composição: monta os objetos do serviço e da calibragem a partir da configuração."""
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from typing import Any

from .agente import AgenteDocker, remover_orfaos
from .analise import Agentes, AnaliseNaWorktree, AnaliseRegistrada
from .atendimento import Atendimento, FalhasLocais, Fila
from .avisos import Avisos
from .bloqueio import Bloqueio
from .ciclo import Ciclo, DiarioDeCiclos, Liberacao, agora_utc
from .config import ARQUIVO_BLOQUEIO, DIR_CLONE, DIR_WORKTREE, Configuracao
from .esquema import abrir
from .git import Git, ambiente_git, buscar
from .historico import HistoricoDeCiclos
from .jira import ClienteJira
from .limites import LimitesDeUso
from .parecer import Conclusao, Relator
from .passagem import Passagem
from .preparador import Preparador
from .publicador import PublicacaoRevisao
from .revisao_do_chamado import EtapasDaRevisao, Levantamento, RevisaoDoChamado
from .revisoes import Revisoes
from .revisor import Revisor
from .segredos import Segredos
from .tentativas import TentativasDoChamado
from .verificador import Verificador
from .vigia import pendentes
from .worktree import Worktree


@dataclass(frozen=True)
class Adaptadores:
    """O que fala com o mundo de fora do processo; é o que os testes trocam."""

    conexao: sqlite3.Connection
    jira: Any
    git: Git
    revisor: Revisor
    verificador: Verificador
    remover_orfaos: Callable[[], None] = remover_orfaos
    agora: Callable[[], datetime] = agora_utc
    caminho_worktree: str = DIR_WORKTREE
    arquivo_bloqueio: str = ARQUIVO_BLOQUEIO


def adaptadores_de(config: Configuracao, caminho_banco: str) -> Adaptadores:
    agente = AgenteDocker(config)
    return Adaptadores(conexao=abrir(caminho_banco),
                       jira=ClienteJira(config.jira_url, config.jira_email, config.jira_token),
                       git=Git(DIR_CLONE, ambiente_git(config.bitbucket_token)),
                       revisor=Revisor(agente), verificador=Verificador(agente))


def montar_ciclo(config: Configuracao, adaptadores: Adaptadores) -> Ciclo:
    bloqueio = Bloqueio(adaptadores.arquivo_bloqueio)
    diario = DiarioDeCiclos(HistoricoDeCiclos(adaptadores.conexao), adaptadores.agora)
    fila = Fila(_atendimento(config, adaptadores), bloqueio)

    def atender_pendentes() -> None:
        buscar(adaptadores.git)
        fila.atender(_passagens(config, adaptadores))

    return Ciclo(Liberacao(config.ativo, bloqueio),
                 (adaptadores.remover_orfaos, partial(diario.acompanhar, atender_pendentes)))


def _passagens(config: Configuracao, adaptadores: Adaptadores) -> list[Passagem]:
    revisoes = Revisoes(adaptadores.conexao)
    encontrados = pendentes(adaptadores.jira, HistoricoDeCiclos(adaptadores.conexao), revisoes, adaptadores.agora(),
                            config.projeto, config.so_chaves)
    return [Passagem(revisoes, pendente) for pendente in encontrados]


def _atendimento(config: Configuracao, adaptadores: Adaptadores) -> Atendimento:
    avisos = Avisos(adaptadores.jira, config.sombra)
    levantamento = Levantamento(adaptadores.jira, Preparador(adaptadores.git, Segredos(config.arquivos_segredo)))
    relator = Relator(config.sombra, _analise(config, adaptadores))
    conclusao = Conclusao(relator, PublicacaoRevisao(adaptadores.jira, config))
    return Atendimento(RevisaoDoChamado(EtapasDaRevisao(levantamento, conclusao), avisos),
                       FalhasLocais(TentativasDoChamado(adaptadores.conexao), avisos))


def _analise(config: Configuracao, adaptadores: Adaptadores) -> AnaliseRegistrada:
    worktree = Worktree(adaptadores.git, Segredos(config.arquivos_segredo))
    abrir_worktree = partial(worktree.aberta, caminho=adaptadores.caminho_worktree)
    agentes = Agentes(adaptadores.revisor, adaptadores.verificador)
    return AnaliseRegistrada(AnaliseNaWorktree(abrir_worktree, agentes), LimitesDeUso(adaptadores.conexao))
