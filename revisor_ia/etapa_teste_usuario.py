"""A etapa de teste de usuário da rodada: roda a bancada, publica, grava e arquiva a pasta.

Nunca transiciona: quem decide a devolução é `decisao.fechar`. O veredito vem do resultado publicado, como na
revisão: com a publicação descartada (`CREDENCIAL`), a etapa não reprova nem completa. `Infra` sobe sem publicar nem
gravar (o ciclo conta a tentativa), mas o aviso de banco não devolvido sai antes, porque o banco de dev é
compartilhado.
"""

import logging
from dataclasses import dataclass
from typing import Any

from . import publicador
from .bancada import TesteDaRodada
from .banco import Banco
from .config import Configuracao
from .constantes import Etapa, ResultadoTeste
from .decisao import aviso_de_devolucao
from .log_do_erp import credenciais_do_teste
from .modelos import Metricas, RegistroTeste
from .publicador_teste import evidencias_publicaveis, publicar_teste_usuario
from .relatorio_qa import montar_comentario_qa, montar_relatorio
from .rodada import Rodada, Veredito
from .sessoes_qa import saida_da_revisao
from .vigia import Pendente

log = logging.getLogger("revisor_ia")

COMPLETOS = (ResultadoTeste.TESTE_OK, ResultadoTeste.TESTE_REPROVADO)
MSG_INFRA = ("Teste de usuário não terminou: falha de infraestrutura ao subir o ERP da branch. Ele roda de novo no "
             "próximo ciclo.")


def veredito_do_teste(resultado: ResultadoTeste) -> Veredito:
    return Veredito(Etapa.TESTE_USUARIO, resultado, reprova=resultado == ResultadoTeste.TESTE_REPROVADO,
                    completo=resultado in COMPLETOS)


@dataclass(frozen=True)
class Destino:
    """Onde o teste vai parar: o chamado no Jira e o SQLite do serviço."""
    jira: Any
    banco: Banco


def custo_total(teste: TesteDaRodada) -> Metricas:
    """O planejador e a idempotência (`teste.metricas`) mais cada sessão de tester."""
    total = Metricas()
    total.somar(teste.metricas)
    for execucao in teste.execucoes:
        total.somar(execucao.metricas)
    return total


class PublicacaoDoTeste:
    def __init__(self, config: Configuracao, destino: Destino):
        self.config = config
        self.destino = destino

    def gravado(self, pendente: Pendente) -> Veredito | None:
        banco = self.destino.banco
        resultado = banco.teste_da_rodada(pendente.chave, pendente.data_transicao)
        if resultado is None:
            return None
        return veredito_do_teste(ResultadoTeste(resultado))

    def publicar(self, rodada: Rodada, teste: TesteDaRodada) -> Veredito:
        resultado = self._publicar(rodada, teste)
        self._gravar(rodada, teste, resultado)
        return veredito_do_teste(resultado)

    def avisar_infra(self, chave: str, aviso_banco: str | None) -> None:
        """Só com banco não devolvido: o resto da `Infra` é do log do serviço."""
        if aviso_banco is None:
            return
        try:
            publicador.comentar(self.destino.jira, chave,
                                publicador.comentario_aviso(self.config.sombra, MSG_INFRA, aviso_banco))
        except publicador.FalhaComentario as erro:
            log.warning("aviso de banco não devolvido de %s não saiu: %s", chave, erro)

    def _publicar(self, rodada: Rodada, teste: TesteDaRodada) -> ResultadoTeste:
        publicaveis, recusadas = evidencias_publicaveis(teste.execucoes.evidencias(teste.pasta),
                                                        credenciais_do_teste(self.config) or {},
                                                        self.config.credenciais_teste(), pasta=teste.pasta)
        contexto = self._contexto(rodada, teste)
        relatorio, comentario = self._documentos(rodada, teste, recusadas, contexto)
        return publicar_teste_usuario(self.destino.jira, self.config, contexto, relatorio, comentario, publicaveis,
                                      teste.execucoes.reprova(), completo=teste.execucoes.completo(),
                                      aviso_banco=teste.preparo_banco.falha_ao_devolver, pasta=teste.pasta)

    def _documentos(self, rodada: Rodada, teste: TesteDaRodada, recusadas: Any,
                    contexto: publicador.Contexto) -> tuple[str, dict]:
        relatorio = montar_relatorio(contexto.chave, teste.preparo_banco, saida_da_revisao(rodada),
                                     list(teste.execucoes), recusadas, contexto, perguntas=teste.perguntas)
        comentario = montar_comentario_qa(contexto.chave, self.config.sombra, list(teste.execucoes),
                                          aviso_devolucao=aviso_de_devolucao(self.config, rodada.decide_agora),
                                          preparo_banco=teste.preparo_banco)
        return relatorio, comentario

    def _contexto(self, rodada: Rodada, teste: TesteDaRodada) -> publicador.Contexto:
        preparo = rodada.preparo
        return publicador.Contexto(chave=rodada.pendente.chave, sombra=self.config.sombra, commit=preparo.head,
                                   branch=preparo.branch, metricas=teste.metricas)

    def _gravar(self, rodada: Rodada, teste: TesteDaRodada, resultado: ResultadoTeste) -> None:
        pendente = rodada.pendente
        registro = RegistroTeste(pendente.chave, pendente.data_transicao, rodada.preparo.head, resultado,
                                 custo_total(teste))
        self.destino.banco.registrar_teste_usuario(registro)
        log.info("%s: teste de usuário %s", pendente.chave, resultado)
