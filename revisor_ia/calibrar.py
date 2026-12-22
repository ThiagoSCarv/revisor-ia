import json
import os
import sys
import time
from datetime import datetime, timezone

from .banco import Banco
from .branch import EscolhaDeBranch
from .ciclo import trava
from .config import (ARQUIVO_BANCO, ARQUIVO_TRAVA, CODIGO_CONFIGURACAO_INVALIDA, CODIGO_LOTE_COM_FALHA,
                     DIR_CALIBRAGEM, DIR_CLONE, DIR_WORKTREE, FORMATO_CARIMBO, LIMITE_DIFF_CARACTERES,
                     ConfiguracaoInvalida, carregar, exigir_credenciais)
from .credenciais import ConferenciaDeCredenciais
from .dominio import ChaveChamado
from .jira import ClienteJira
from .modelos import Metricas, RegistroRevisao
from .prompt import montar_prompt
from .agente import remover_orfaos
from .erros import BranchAmbigua, BranchNaoEncontrada, ErroDocker, ErroJira, FalhaRevisao, LimiteUso, TetoPassos
from .git import ErroGit, Git, ambiente_git, buscar, garantir_clone
from .preparador import Preparador
from .revisor import revisar
from .segredos import Segredos
from .util import agora_iso
from .verificador import verificar
from .worktree import Worktree
from .constantes import Modo, Resultado

USO = "uso: python -m revisor_ia.calibrar PROJ-1 PROJ-2 ..."
CODIGO_LIMITE_USO = 3


def carimbo_utc() -> str:
    return datetime.now(timezone.utc).strftime(FORMATO_CARIMBO)


def _gravar(dir_saida: str, arquivo: str, dados: dict) -> None:
    os.makedirs(dir_saida, exist_ok=True)
    destino = os.path.join(dir_saida, arquivo)
    temporario = f"{destino}.tmp"
    with open(temporario, "w", encoding="utf-8") as saida_arquivo:
        json.dump(dados, saida_arquivo, ensure_ascii=False, indent=2)
    os.replace(temporario, destino)


def _vazou(config, *valores) -> bool:
    conferencia = ConferenciaDeCredenciais(config.para_credenciais())
    return any(conferencia.vazada_em(valor) for valor in valores if valor)


def _registrar(banco, chave, preparo, resultado, saida, metricas) -> None:
    campos = {**preparo.para_registro(), "modo": Modo.CALIBRAGEM}
    banco.registrar_revisao(RegistroRevisao(chave=chave, data_transicao=f"calibragem-{agora_iso()}",
                                            resultado=resultado, saida=saida, metricas=metricas, **campos))


def calibrar_chamado(chave, git, jira, banco, config, revisar=revisar, verificar=verificar,
                     caminho_worktree=DIR_WORKTREE, dir_saida=DIR_CALIBRAGEM,
                     carimbo=carimbo_utc) -> str:
    segredos = Segredos(config.arquivos_segredo)
    preparador = Preparador(git, segredos)
    head = EscolhaDeBranch(git).escolher(chave).head
    preparo = preparador.preparar(chave, None, base_forcada=preparador.base_mesclada(head))
    arquivo = f"{chave}-{config.effort}-{carimbo()}.json"
    resultado, saida, metricas = Resultado.DIFF_VAZIO, None, Metricas()
    extra = {"saida_revisao": None, "verificacao": None, "descartados": 0, "rebaixados": 0,
             "custo_verificacao": 0.0}
    if not preparo.vazio:
        chamado = jira.chamado(chave)
        nome = ChaveChamado(chave).nome_do_agente(int(time.time()), "calibragem")
        try:
            with Worktree(git, segredos).aberta(preparo.head, caminho_worktree):
                prompt = montar_prompt(chamado, preparo, None, LIMITE_DIFF_CARACTERES)
                revisado = revisar(config, prompt, nome)
                saida_revisao = revisado.saida.para_dict()
                if not _vazou(config, saida_revisao):
                    _gravar(dir_saida, arquivo, {
                        "chave": chave, "branch": preparo.branch, "commit": preparo.head,
                        "resultado": Resultado.PARCIAL, "saida_revisao": saida_revisao,
                        "metricas": vars(revisado.metricas)})
                try:
                    verificado = verificar(config, chamado, preparo, revisado.saida, f"{nome}-verificacao")
                except (LimiteUso, ErroDocker):
                    _registrar(banco, chave, preparo, Resultado.FALHA, None, revisado.metricas)
                    raise
            metricas = metricas + revisado.metricas + verificado.metricas
            resultado, saida = Resultado.CALIBRAGEM, verificado.saida
            extra = {"saida_revisao": saida_revisao, "verificacao": verificado.situacao,
                     "descartados": verificado.descartados, "rebaixados": verificado.rebaixados,
                     "custo_verificacao": verificado.metricas.custo_usd}
        except TetoPassos as erro:
            resultado, metricas = Resultado.TETO_PASSOS, erro.metricas
        except FalhaRevisao as erro:
            resultado, metricas = Resultado.FALHA, erro.metricas
    saida_gravada = None if saida is None else saida.para_dict()
    if _vazou(config, saida_gravada, extra["saida_revisao"]):
        resultado, saida, saida_gravada = Resultado.CREDENCIAL, None, None
        extra["saida_revisao"] = None
    _registrar(banco, chave, preparo, resultado, saida, metricas)
    _gravar(dir_saida, arquivo, {"chave": chave, "branch": preparo.branch, "commit": preparo.head,
                                 "resultado": resultado, "saida": saida_gravada, **extra,
                                 "metricas": vars(metricas)})
    return resultado


def _nome_da_falha(erro: ErroJira | ErroGit) -> str:
    return ErroJira.__name__ if isinstance(erro, ErroJira) else type(erro).__name__


def calibrar_lote(chaves, git, jira, banco, config, calibrar=calibrar_chamado) -> int:
    falhou = False
    for chave in chaves:
        try:
            print(f"{chave}: {calibrar(chave, git, jira, banco, config)}")
        except BranchNaoEncontrada:
            print(f"{chave}: branch não encontrada")
        except BranchAmbigua as erro:
            print(f"{chave}: mais de uma branch ({erro})")
        except (ErroJira, ErroGit) as erro:
            print(f"{chave}: falhou ({_nome_da_falha(erro)})")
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
        config = carregar()
        exigir_credenciais(config)
    except ConfiguracaoInvalida as erro:
        print(f"configuração inválida: {erro}", file=sys.stderr)
        return CODIGO_CONFIGURACAO_INVALIDA
    ambiente = ambiente_git(config.bitbucket_token)
    git = Git(DIR_CLONE, ambiente)
    banco = Banco(ARQUIVO_BANCO)
    jira = ClienteJira(config.jira_url, config.jira_email, config.jira_token)
    with trava(ARQUIVO_TRAVA) as obtida:
        if not obtida:
            print("O revisor está no meio de um ciclo: tente de novo em alguns minutos.", file=sys.stderr)
            return 1
        garantir_clone(DIR_CLONE, config.repo_url, ambiente)
        remover_orfaos()
        buscar(git)
        return calibrar_lote(chaves, git, jira, banco, config)


if __name__ == "__main__":
    sys.exit(main())
