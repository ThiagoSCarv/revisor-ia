import json
import os
import sys
import time
from datetime import UTC, datetime

from . import preparador
from .agente import ErroDocker, FalhaAgente, LimiteUso, TetoPassos, remover_orfaos
from .banco import Banco, agora_iso
from .ciclo import trava
from .config import (
    CODIGO_CONFIGURACAO_INVALIDA,
    CODIGO_LOTE_COM_FALHA,
    FORMATO_CARIMBO,
    LIMITE_DIFF_CARACTERES,
    PREFIXO_AGENTE,
    ConfiguracaoInvalida,
    aplicar_arquivo_env,
    carregar,
    criar_pastas,
    locais,
)
from .constantes import Modo, ResultadoCalibragem
from .credenciais import credencial_vazada
from .jira import ClienteJira, ErroJira
from .modelos import Metricas, RegistroRevisao
from .prompt import montar_prompt
from .revisor import revisar
from .verificador import verificar

USO = "uso: python -m revisor_ia.calibrar PROJ-1 PROJ-2 ..."
CODIGO_LIMITE_USO = 3


def carimbo_utc() -> str:
    return datetime.now(UTC).strftime(FORMATO_CARIMBO)


def _gravar(dir_saida: str, arquivo: str, dados: dict) -> None:
    os.makedirs(dir_saida, exist_ok=True)
    destino = os.path.join(dir_saida, arquivo)
    temporario = f"{destino}.tmp"
    with open(temporario, "w", encoding="utf-8") as saida_arquivo:
        json.dump(dados, saida_arquivo, ensure_ascii=False, indent=2)
    os.replace(temporario, destino)


def _vazou(config, *valores) -> bool:
    return any(credencial_vazada(valor, config.credenciais()) for valor in valores if valor)


def _registrar(banco, chave, preparo, resultado, saida, metricas) -> None:
    campos = {**preparo.campos_do_registro(), "modo": Modo.CALIBRAGEM}
    banco.registrar_revisao(RegistroRevisao(chave=chave, data_transicao=f"calibragem-{agora_iso()}",
                                            resultado=resultado, saida=saida, metricas=metricas, **campos))


def calibrar_chamado(chave, git, jira, banco, config, revisar=revisar, verificar=verificar,
                     caminho_worktree=None, dir_saida=None,
                     carimbo=carimbo_utc) -> ResultadoCalibragem:
    lugar = locais()
    caminho_worktree = caminho_worktree or lugar.dir_worktree
    dir_saida = dir_saida or lugar.dir_calibragem
    _, _, head = preparador.head_da_branch(git, chave)
    preparo = preparador.preparar(git, chave, None, base_forcada=preparador.base_de_branch_mesclada(git, head),
                                  segredos=config.arquivos_segredo)
    arquivo = f"{chave}-{config.effort}-{carimbo()}.json"
    resultado, saida, metricas = ResultadoCalibragem.DIFF_VAZIO, None, Metricas()
    extra = {"saida_revisao": None, "verificacao": None, "descartados": 0, "rebaixados": 0,
             "custo_verificacao": 0.0}
    if not preparo.vazio:
        chamado = jira.chamado(chave)
        nome = f"{PREFIXO_AGENTE}calibragem-{chave.lower()}-{int(time.time())}"
        try:
            with preparador.worktree(git, preparo.head, caminho_worktree, config.arquivos_segredo):
                prompt = montar_prompt(chamado, preparo, None, LIMITE_DIFF_CARACTERES)
                revisado = revisar(config, prompt, nome)
                if not _vazou(config, revisado.saida):
                    _gravar(dir_saida, arquivo, {
                        "chave": chave, "branch": preparo.branch, "commit": preparo.head,
                        "resultado": ResultadoCalibragem.PARCIAL, "saida_revisao": revisado.saida,
                        "metricas": vars(revisado.metricas)})
                try:
                    verificado = verificar(config, chamado, preparo, revisado.saida, f"{nome}-verificacao")
                except (LimiteUso, ErroDocker):
                    _registrar(banco, chave, preparo, ResultadoCalibragem.FALHA, None, revisado.metricas)
                    raise
            metricas.somar(revisado.metricas)
            metricas.somar(verificado.metricas)
            resultado, saida = ResultadoCalibragem.CALIBRAGEM, verificado.saida
            extra = {"saida_revisao": revisado.saida, "verificacao": verificado.situacao,
                     "descartados": verificado.descartados, "rebaixados": verificado.rebaixados,
                     "custo_verificacao": verificado.metricas.custo_usd}
        except TetoPassos as erro:
            resultado, metricas = ResultadoCalibragem.TETO_PASSOS, erro.metricas
        except FalhaAgente as erro:
            resultado, metricas = ResultadoCalibragem.FALHA, erro.metricas
    if saida is not None and _vazou(config, saida, extra["saida_revisao"]):
        resultado, saida = ResultadoCalibragem.CREDENCIAL, None
        extra["saida_revisao"] = None
    _registrar(banco, chave, preparo, resultado, saida, metricas)
    _gravar(dir_saida, arquivo, {"chave": chave, "branch": preparo.branch, "commit": preparo.head,
                                 "resultado": resultado, "saida": saida, **extra, "metricas": vars(metricas)})
    return resultado


def calibrar_lote(chaves, git, jira, banco, config, calibrar=calibrar_chamado) -> int:
    falhou = False
    for chave in chaves:
        try:
            print(f"{chave}: {calibrar(chave, git, jira, banco, config)}")
        except preparador.BranchNaoEncontrada:
            print(f"{chave}: branch não encontrada")
        except preparador.BranchAmbigua as erro:
            print(f"{chave}: mais de uma branch ({erro})")
        except (ErroJira, preparador.ErroGit) as erro:
            print(f"{chave}: falhou ({type(erro).__name__})")
            falhou = True
        except LimiteUso as erro:
            print(f"{chave}: limite de uso atingido, calibragem parada ({erro})")
            return CODIGO_LIMITE_USO
        except ErroDocker as erro:
            print(f"{chave}: Docker falhou, calibragem parada ({erro})")
            return CODIGO_LOTE_COM_FALHA
    return CODIGO_LOTE_COM_FALHA if falhou else 0


def main(chaves=None) -> int:
    chaves = sys.argv[1:] if chaves is None else chaves
    if not chaves:
        print(USO, file=sys.stderr)
        return 2
    try:
        aplicar_arquivo_env(os.environ, None)
        config = carregar()
        config.exigir_credenciais()
        lugar = locais()
        criar_pastas()
    except ConfiguracaoInvalida as erro:
        print(f"configuração inválida: {erro}", file=sys.stderr)
        return CODIGO_CONFIGURACAO_INVALIDA
    ambiente = preparador.ambiente_git(config.bitbucket_token)
    git = preparador.Git(lugar.dir_clone, ambiente)
    banco = Banco(lugar.arquivo_banco)
    jira = ClienteJira(config.jira_url, config.jira_email, config.jira_token)
    with trava(lugar.arquivo_trava) as obtida:
        if not obtida:
            print("O revisor está no meio de um ciclo: tente de novo em alguns minutos.", file=sys.stderr)
            return 1
        preparador.garantir_clone(lugar.dir_clone, config.repo_url, ambiente)
        remover_orfaos()
        preparador.buscar(git)
        return calibrar_lote(chaves, git, jira, banco, config)


if __name__ == "__main__":
    sys.exit(main())
