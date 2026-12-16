"""Etapa de revisão de código de uma rodada: revisa o diff num worktree, verifica os achados, publica e grava.

Roda sozinha: recebe a `Rodada` e devolve um `Veredito`, sem transicionar o chamado (isso é de `decisao.fechar`).
"""

import logging
import time

from . import preparador, publicador
from .agente import FalhaAgente, LimiteUso, TetoPassos
from .config import LIMITE_DIFF_CARACTERES, PREFIXO_AGENTE, TENTATIVAS_AGENTE, locais
from .constantes import Etapa, ResultadoRevisao
from .decisao import aviso_de_devolucao
from .modelos import Metricas, RegistroRevisao
from .prompt import montar_prompt
from .revisor import revisar
from .rodada import Rodada, Veredito
from .verificador import verificar

log = logging.getLogger("revisor_ia")

MSG_FALHA = ("Revisão falhou: o agente não devolveu um resultado válido em {tentativas} tentativas. O chamado segue "
             "sem revisão.")
MSG_TETO = "Revisão não concluiu: teto de passos atingido ({passos} passos, custo equivalente US$ {custo:.2f})."
COMPLETOS = (ResultadoRevisao.OK, ResultadoRevisao.GRAVE)


def veredito_de(resultado: ResultadoRevisao, saida: dict | None) -> Veredito:
    return Veredito(Etapa.REVISAO, resultado, reprova=resultado == ResultadoRevisao.GRAVE,
                    completo=resultado in COMPLETOS, saida=saida)


class EtapaRevisao:
    def __init__(self, config, banco, jira, git, revisar=revisar, verificar=verificar, caminho_worktree=None):
        self.config = config
        self.banco = banco
        self.jira = jira
        self.git = git
        self.revisar = revisar
        self.verificar = verificar
        self.caminho_worktree = caminho_worktree or locais().dir_worktree

    def gravado(self, pendente) -> Veredito | None:
        """O veredito da revisão já gravada nesta rodada (retomada depois de erro numa etapa seguinte)."""
        gravada = self.banco.revisao_da_rodada(pendente.chave, pendente.data_transicao)
        if gravada is None:
            return None
        resultado, saida = gravada
        return veredito_de(ResultadoRevisao(resultado), saida)

    def __call__(self, rodada: Rodada) -> Veredito:
        pendente, preparo, anterior = rodada.pendente, rodada.preparo, rodada.anterior
        gravado = self.gravado(pendente)
        if gravado:  # rodada retomada: a revisão já foi publicada
            return gravado
        contexto = publicador.Contexto(chave=pendente.chave, sombra=self.config.sombra, modo=preparo.modo,
                                       base_incremento=preparo.base_incremento, commit=preparo.head,
                                       branch=preparo.branch, ignoradas=preparo.ignoradas,
                                       arquivos_fora=len(preparo.fora), sem_mudanca=preparo.vazio)
        if preparo.vazio:
            if anterior is None:  # diff vazio sem revisão anterior: o ciclo encerra a rodada antes (DIFF_VAZIO)
                raise ValueError("diff vazio sem revisão anterior: a rodada deveria ter terminado no ciclo")
            return self._publicar(rodada, contexto, anterior.saida)
        nome = f"{PREFIXO_AGENTE}{pendente.chave.lower()}-{int(time.time())}"
        try:
            with preparador.worktree(self.git, preparo.head, self.caminho_worktree, self.config.arquivos_segredo):
                prompt = montar_prompt(rodada.chamado, preparo, anterior, LIMITE_DIFF_CARACTERES)
                resultado = self.revisar(self.config, prompt, nome)
                verificacao = self.verificar(self.config, rodada.chamado, preparo, resultado.saida,
                                             f"{nome}-verificacao")
        except LimiteUso as erro:
            self.banco.registrar_limite(pendente.chave, str(erro))
            raise
        except TetoPassos as erro:
            mensagem = MSG_TETO.format(passos=erro.metricas.passos, custo=erro.metricas.custo_usd)
            return self._avisar(rodada, ResultadoRevisao.TETO_PASSOS, mensagem, erro.metricas)
        except FalhaAgente as erro:
            log.warning("revisão de %s falhou: %s", pendente.chave, erro)
            return self._avisar(rodada, ResultadoRevisao.FALHA, MSG_FALHA.format(tentativas=TENTATIVAS_AGENTE),
                                erro.metricas)
        contexto.aplicar_verificacao(resultado.metricas, verificacao)
        return self._publicar(rodada, contexto, verificacao.saida)

    def _publicar(self, rodada: Rodada, contexto, saida) -> Veredito:
        aviso = aviso_de_devolucao(self.config, rodada.decide_agora)
        resultado = publicador.publicar_revisao(self.jira, self.config, contexto, saida, aviso)
        guardada = None if resultado == ResultadoRevisao.CREDENCIAL else saida
        self._registrar(rodada, resultado, guardada, contexto.metricas)
        return veredito_de(resultado, guardada)

    def _avisar(self, rodada: Rodada, resultado: ResultadoRevisao, mensagem, metricas) -> Veredito:
        publicador.comentar(self.jira, rodada.pendente.chave,
                            publicador.comentario_aviso(self.config.sombra, mensagem))
        self._registrar(rodada, resultado, None, metricas)
        return veredito_de(resultado, None)

    def _registrar(self, rodada: Rodada, resultado, saida, metricas: Metricas) -> None:
        pendente = rodada.pendente
        self.banco.registrar_revisao(RegistroRevisao(chave=pendente.chave, data_transicao=pendente.data_transicao,
                                                     resultado=resultado, saida=saida, metricas=metricas,
                                                     **rodada.preparo.campos_do_registro()))
        log.info("%s: revisão %s", pendente.chave, resultado)
