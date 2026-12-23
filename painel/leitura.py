"""Total do limite semanal já gasto pela conta. Só o Claude Code sabe: vem num evento de uma chamada mínima a ele."""
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass
from typing import Any, Callable, Mapping

INTERVALO_S = 600
LIMITE_S = 60
COMANDO = ("claude", "-p", "ok", "--model", "haiku", "--system-prompt", "Responda ok.", "--tools", "",
           "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence",
           "--output-format", "stream-json", "--verbose")
FORA_DO_AMBIENTE = ("REVISOR_", "ANTHROPIC_API_KEY")


class SemLeitura(Exception):
    """A mensagem vai para o log: leva o motivo, nunca a saída do Claude."""


@dataclass(frozen=True)
class LeituraDoLimite:
    total: float
    zera_em: dt.datetime
    lida_em: dt.datetime

    @classmethod
    def de_evento(cls, evento: dict, lida_em: dt.datetime) -> "LeituraDoLimite":
        semanal = evento["rate_limit_info"]["unifiedWindows"]["seven_day"]
        utilizacao, zera = _numero(semanal["utilization"]), _numero(semanal["resetsAt"])
        return cls(round(utilizacao * 100, 2), dt.datetime.fromtimestamp(zera, dt.timezone.utc), lida_em)


def _numero(valor: Any) -> float:
    if isinstance(valor, bool) or not isinstance(valor, int | float) or not valor >= 0:
        raise ValueError("número inválido")
    return valor


def leitura_da_saida(saida: str, lida_em: dt.datetime) -> LeituraDoLimite:
    try:
        eventos = [json.loads(linha) for linha in saida.splitlines()]
        do_limite = [evento for evento in eventos if evento["type"] == "rate_limit_event"]
        return LeituraDoLimite.de_evento(do_limite[-1], lida_em)
    except (ValueError, TypeError, LookupError, OverflowError, OSError) as erro:
        raise SemLeitura(f"saída sem o limite semanal ({type(erro).__name__})") from None


def ambiente_do_claude(ambiente: Mapping[str, str]) -> dict[str, str]:
    return {nome: valor for nome, valor in ambiente.items() if not nome.upper().startswith(FORA_DO_AMBIENTE)}


def consultar_claude() -> LeituraDoLimite:
    try:
        processo = subprocess.run(COMANDO, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8",
                                  errors="replace", timeout=LIMITE_S, cwd=tempfile.gettempdir(),
                                  env=ambiente_do_claude(os.environ))
    except (OSError, subprocess.SubprocessError) as erro:
        raise SemLeitura(type(erro).__name__) from None
    return leitura_da_saida(processo.stdout, dt.datetime.now(dt.timezone.utc))


class Validade:
    """Diz quando já dá para consultar de novo. Falha também espera, para não gastar o limite insistindo."""

    def __init__(self, relogio: Callable[[], float]):
        self._relogio = relogio
        self._vence_em = float("-inf")

    def renovar_se_venceu(self) -> bool:
        agora = self._relogio()
        if agora < self._vence_em:
            return False
        self._vence_em = agora + INTERVALO_S
        return True


class LimiteDaConta:
    def __init__(self, consultar: Callable[[], LeituraDoLimite], relogio: Callable[[], float]):
        self._ultima: LeituraDoLimite | None = None
        self._renovar = _uma_por_vez(consultar, Validade(relogio))

    def atual(self) -> LeituraDoLimite | None:
        self._ultima = self._renovar() or self._ultima
        return self._ultima


def _uma_por_vez(consultar: Callable[[], LeituraDoLimite], validade: Validade) -> Callable[[], LeituraDoLimite | None]:
    trava = threading.Lock()

    def renovar() -> LeituraDoLimite | None:
        with trava:
            return _consultada(consultar) if validade.renovar_se_venceu() else None

    return renovar


def _consultada(consultar: Callable[[], LeituraDoLimite]) -> LeituraDoLimite | None:
    try:
        return consultar()
    except SemLeitura as erro:
        print(f"limite semanal sem leitura: {erro}", file=sys.stderr, flush=True)
        return None
