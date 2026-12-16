"""Janela de uma sessão do Claude: roda o comando, mostra o `stream-json` legível e grava o fim num arquivo.

Uso: python -m revisor_ia.visor <titulo> <arquivo_prompt> <arquivo_saida> -- <comando...>

O arquivo de saída recebe {"codigo", "resultado", "erro"}. "resultado" é o evento `result` do fluxo, o mesmo objeto
que o `claude -p --output-format json` imprime e que `agente.interpretar` lê.
"""

import contextlib
import ctypes
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TAMANHO_RESUMO = 120
TAMANHO_ERRO = 2000
ESPERA_NO_FIM_S = 5
CODIGO_SEM_COMANDO = 127
SEPARADOR = "--"
POSICAO_DO_SEPARADOR = 3
USO = "uso: python -m revisor_ia.visor <titulo> <arquivo_prompt> <arquivo_saida> -- <comando...>"


def _resumo(valor) -> str:
    texto = valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False)
    return texto[:TAMANHO_RESUMO]


def _linha_do_bloco(bloco: dict) -> str | None:
    tipo = bloco.get("type")
    if tipo == "text":
        return str(bloco.get("text") or "") or None
    if tipo == "tool_use":
        return f"▶ {bloco.get('name')} {_resumo(bloco.get('input'))}"
    if tipo == "tool_result" and bloco.get("is_error"):
        return f"✖ {_resumo(bloco.get('content'))}"
    return None


def _linha_do_fim(evento: dict) -> str:
    return f"■ fim: {evento.get('subtype')}, {evento.get('num_turns')} passos, US$ {evento.get('total_cost_usd')}"


def linhas_legiveis(evento: dict) -> list[str]:
    if evento.get("type") == "result":
        return [_linha_do_fim(evento)]
    conteudo = (evento.get("message") or {}).get("content")
    if not isinstance(conteudo, list):
        return []
    linhas = (_linha_do_bloco(bloco) for bloco in conteudo if isinstance(bloco, dict))
    return [linha for linha in linhas if linha]


def _evento(linha: str) -> dict | None:
    try:
        evento = json.loads(linha)
    except json.JSONDecodeError:
        return None
    return evento if isinstance(evento, dict) else None


def _mostrar_texto(linha: str, mostrar) -> None:
    if linha.strip():
        mostrar(linha.rstrip("\r\n"))


def _mostrar(linha: str, mostrar) -> dict:
    """Evento JSON vira linhas legíveis; texto puro (um erro do `claude`, por exemplo) aparece como veio."""
    evento = _evento(linha)
    if evento is None:
        _mostrar_texto(linha, mostrar)
        return {}
    for texto in linhas_legiveis(evento):
        mostrar(texto)
    return evento


def acompanhar(linhas, mostrar=print) -> dict | None:
    """Mostra cada linha legível e devolve o último `result` (None se o fluxo acabou sem ele)."""
    resultado = None
    for linha in linhas:
        evento = _mostrar(linha, mostrar)
        resultado = evento if evento.get("type") == "result" else resultado
    return resultado


def _enviar(processo, prompt: str) -> None:
    """O comando pode morrer antes de ler o prompt (imagem ausente, por exemplo): o código dele conta, não o pipe."""
    with contextlib.suppress(OSError):
        processo.stdin.write(prompt)
        processo.stdin.close()


def _rodar(comando: list[str], prompt: str, mostrar, erros) -> tuple[int, dict | None]:
    processo = subprocess.Popen(comando, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=erros,
                                encoding="utf-8", errors="replace")
    _enviar(processo, prompt)
    resultado = acompanhar(processo.stdout, mostrar)
    return processo.wait(), resultado


def _rodar_guardando_erros(comando: list[str], prompt: str, mostrar) -> tuple[int, dict | None, str]:
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as erros:
        codigo, resultado = _rodar(comando, prompt, mostrar, erros)
        erros.seek(0)
        return codigo, resultado, erros.read()


def executar(comando: list[str], prompt: str, mostrar=print) -> dict:
    try:
        codigo, resultado, texto_erro = _rodar_guardando_erros(comando, prompt, mostrar)
    except OSError as erro:
        return {"codigo": CODIGO_SEM_COMANDO, "resultado": None, "erro": str(erro)}
    if texto_erro:
        mostrar(texto_erro)
    return {"codigo": codigo, "resultado": resultado, "erro": texto_erro[-TAMANHO_ERRO:]}


def mudar_titulo(titulo: str) -> None:
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetConsoleTitleW(titulo)
        return
    print(f"\033]0;{titulo}\007", end="", flush=True)


def _argumentos(argv: list[str]) -> tuple[str, Path, Path, list[str]]:
    if len(argv) <= POSICAO_DO_SEPARADOR + 1 or argv[POSICAO_DO_SEPARADOR] != SEPARADOR:
        raise SystemExit(USO)
    titulo, prompt, saida = argv[:POSICAO_DO_SEPARADOR]
    return titulo, Path(prompt), Path(saida), argv[POSICAO_DO_SEPARADOR + 1:]


def _ler_e_apagar(arquivo: Path) -> str:
    """O prompt tem texto hostil do chamado e o diff: não fica em disco depois de lido."""
    texto = arquivo.read_text(encoding="utf-8")
    arquivo.unlink(missing_ok=True)
    return texto


def main(argv: list[str] | None = None, esperar=time.sleep) -> int:
    titulo, arquivo_prompt, arquivo_saida, comando = _argumentos(sys.argv[1:] if argv is None else argv)
    mudar_titulo(titulo)
    fim = executar(comando, _ler_e_apagar(arquivo_prompt))
    arquivo_saida.write_text(json.dumps(fim, ensure_ascii=False), encoding="utf-8")
    esperar(ESPERA_NO_FIM_S)  # deixa a última linha na tela antes de a janela fechar
    return int(fim["codigo"])


if __name__ == "__main__":
    sys.exit(main())
