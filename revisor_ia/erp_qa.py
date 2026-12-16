"""O ERP da branch no ar para o teste de usuário: a rede da rodada, a worktree do ERP, o container e a espera do
pronto.

O container roda a imagem `revisor-ia-erp-qa` (`erp-qa/`): copia a fonte, montada só para leitura, compila e sobe
o Jetty. A senha de escrita do banco chega por `-e NOME`, com o valor no ambiente do `docker` e nunca na linha de
comando. O que `erp_no_ar` cria some no fim, mesmo com erro; o que sobrar de um crash, `agente.remover_orfaos`
apaga no começo do ciclo seguinte.
"""

from .constantes import LIMITE_MENSAGEM_ERRO

SINAIS_DE_INFRA = ("Could not resolve dependencies", "Could not transfer artifact", "Connection refused",
                   "UnknownHostException", "No space left on device")


class FalhaDoErp(Exception):
    """O ERP da branch não ficou pronto. `log` é o fim do log do container; a mensagem é só o finalzinho dele."""

    def __init__(self, log: str):
        super().__init__(log.strip()[-LIMITE_MENSAGEM_ERRO:])
        self.log = log


class Infra(FalhaDoErp):
    """Artifactory, rede, disco ou Docker: a etapa sobe sem publicar, e o ciclo conta a tentativa."""


class ErpNaoSubiu(FalhaDoErp):
    """A branch não compila ou o ERP não respondeu no teto: vira achado bloqueante (`TESTE_REPROVADO`)."""


def classificar_falha(log: str) -> type[FalhaDoErp]:
    """`Infra` quando o log tem sinal de rede, dependência ou disco; senão, a culpa é da branch."""
    if any(sinal in log for sinal in SINAIS_DE_INFRA):
        return Infra
    return ErpNaoSubiu
