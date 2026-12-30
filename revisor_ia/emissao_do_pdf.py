"""Emissão do PDF do cliente, do diff da branch ao anexo no chamado; ela nunca reprova nem devolve o chamado."""
import logging

from .analise import AbrirWorktree, Mudanca, nome_do_agente
from .avisos import Avisos
from .calibragem import SelecaoDaBranch
from .canal import CanalJira
from .conferencia_do_texto import ConferenciaDoTexto
from .constantes import Resultado
from .dominio import ChaveChamado
from .erros import DesfechoSemRevisao, DiffVazio, ErroJira, FalhaComentario, LimiteUso
from .limites import LimitesDeUso
from .montagem_do_pdf import MontagemDoPdf
from .passagem_do_pdf import PassagemDoPdf
from .prompt import montar_prompt_do_texto
from .redator import Redacao, Redator
from .texto_do_cliente import TextoDoCliente

log = logging.getLogger("revisor_ia")

PAPEL = "pdf"
MSG_NAO_GERADO = "PDF das alterações não gerado: {motivo}"
MOTIVOS = {
    Resultado.SEM_BRANCH: "branch não encontrada (feature/, bugfix/ ou hotfix/{detalhe}).",
    Resultado.BRANCH_AMBIGUA: "mais de uma branch aberta com a chave do chamado ({detalhe}).",
    Resultado.DIFF_VAZIO: "a branch está sem diferença a descrever em relação ao master.",
    Resultado.TETO_PASSOS: "o agente atingiu o teto de passos.",
    Resultado.FALHA: "o agente não devolveu um texto válido.",
    Resultado.CREDENCIAL: ("o texto continha o {detalhe}. Responsável pelo revisor: revogue esse token e gere "
                           "outro."),
    Resultado.TEXTO_BARRADO: "o texto trazia nome de arquivo ou trecho de código; veja o log do serviço.",
}


def _aviso(desfecho: DesfechoSemRevisao) -> str:
    return MSG_NAO_GERADO.format(motivo=MOTIVOS[desfecho.resultado].format(detalhe=desfecho))


class LevantamentoDoPdf:
    """Junta o que se descreve: o texto do chamado e o diff da branch inteira, mesmo já mesclada."""

    def __init__(self, jira, selecao: SelecaoDaBranch):
        self._jira = jira
        self._selecao = selecao

    def levantar(self, passagem: PassagemDoPdf) -> Mudanca:
        chamado = self._jira.chamado(passagem.chave)
        preparo = self._selecao.preparar(passagem.chave)
        passagem.preparada(preparo)
        if preparo.vazio:
            raise DiffVazio(preparo.removidos)
        return Mudanca(chamado, preparo, None)


class RedacaoNaWorktree:
    def __init__(self, abrir_worktree: AbrirWorktree, redator: Redator):
        self._abrir_worktree = abrir_worktree
        self._redator = redator

    def redigir(self, mudanca: Mudanca) -> Redacao:
        prompt = montar_prompt_do_texto(mudanca.chamado, mudanca.preparo)
        with self._abrir_worktree(mudanca.preparo.head):
            return self._redator.redigir(prompt, nome_do_agente(mudanca, PAPEL))


class RedacaoRegistrada:
    """Deixa no banco o rastro do limite de uso que parou a redação."""

    def __init__(self, redacao: RedacaoNaWorktree, limites: LimitesDeUso):
        self._redacao = redacao
        self._limites = limites

    def redigir(self, mudanca: Mudanca) -> Redacao:
        try:
            return self._redacao.redigir(mudanca)
        except LimiteUso as erro:
            self._limites.registrar(mudanca.chamado.chave, str(erro))
            raise


class RedacaoConferida:
    """Só devolve o texto que passou pela conferência."""

    def __init__(self, redacao: RedacaoRegistrada, conferencia: ConferenciaDoTexto):
        self._redacao = redacao
        self._conferencia = conferencia

    def redigir(self, mudanca: Mudanca) -> Redacao:
        redacao = self._redacao.redigir(mudanca)
        self._conferencia.conferir(redacao, mudanca.preparo)
        return redacao


class EntregaDoPdf:
    """Tudo é montado antes de anexar, e a falha do comentário não derruba a entrega: a nova tentativa repetiria o PDF.

    O comentário que sai público é a exceção: ele sobe e bloqueia o serviço.
    """

    def __init__(self, jira, montagem: MontagemDoPdf):
        self._jira = jira
        self._montagem = montagem

    def entregar(self, passagem: PassagemDoPdf, texto: TextoDoCliente) -> None:
        material = self._montagem.montar(passagem, texto)
        canal = CanalJira(self._jira, ChaveChamado(passagem.chave))
        anexo = material.anexar_em(canal)
        try:
            material.comentar_em(canal, anexo)
        except (FalhaComentario, ErroJira) as erro:
            log.warning("PDF de %s anexado, mas o comentário falhou: %s", passagem.chave, erro)


class ProducaoDoTexto:
    def __init__(self, levantamento: LevantamentoDoPdf, redacao: RedacaoConferida):
        self._levantamento = levantamento
        self._redacao = redacao

    def produzir(self, passagem: PassagemDoPdf) -> Redacao:
        return self._redacao.redigir(self._levantamento.levantar(passagem))


class EtapasDoPdf:
    def __init__(self, producao: ProducaoDoTexto, entrega: EntregaDoPdf):
        self._producao = producao
        self._entrega = entrega

    def executar(self, passagem: PassagemDoPdf) -> None:
        redacao = self._producao.produzir(passagem)
        self._entrega.entregar(passagem, redacao.texto)
        passagem.concluir(Resultado.OK, redacao.texto, redacao.metricas)


class EmissaoDoPdf:
    """Conduz a passagem; quando ela termina sem PDF, avisa no chamado e grava o desfecho."""

    def __init__(self, etapas: EtapasDoPdf, avisos: Avisos):
        self._etapas = etapas
        self._avisos = avisos

    def executar(self, passagem: PassagemDoPdf) -> None:
        try:
            self._etapas.executar(passagem)
        except DesfechoSemRevisao as desfecho:
            log.warning("PDF de %s não gerado (%s): %s", passagem.chave, desfecho.resultado, desfecho)
            self._avisos.avisar(passagem.chave, _aviso(desfecho))
            passagem.concluir(desfecho.resultado, metricas=desfecho.metricas)
