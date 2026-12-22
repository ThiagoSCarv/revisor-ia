"""A resposta do `claude -p --output-format json` e o schema que a saída estruturada precisa seguir."""
import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator

from .constantes import STATUS_HTTP_AUTENTICACAO, STATUS_HTTP_LIMITE
from .erros import ErroDocker, FalhaRevisao, LimiteUso, TetoPassos
from .modelos import Metricas
from .util import truncar

PADRAO_LIMITE = re.compile(r"usage limit|limit reached|rate limit|limite de uso|hit your .*limit|· resets",
                           re.IGNORECASE)
PADRAO_AUTENTICACAO = re.compile(r"invalid api key|oauth token|please run /login|authentication", re.IGNORECASE)
MOTIVO_AUTENTICACAO = "autenticação do Claude recusada"


class SchemaDaResposta:
    """Um schema de `revisor_ia/`: vai compacto no comando do agente e confere a saída estruturada."""

    def __init__(self, nome_do_arquivo: str):
        schema = json.loads(Path(__file__).with_name(nome_do_arquivo).read_text(encoding="utf-8"))
        self._compacto = json.dumps(schema, separators=(",", ":"))
        self._validador = Draft202012Validator(schema)

    def opcoes_do_claude(self) -> list[str]:
        return ["--json-schema", self._compacto]

    def validada(self, estruturada: dict, metricas: Metricas) -> dict:
        erros = [erro.message for erro in self._validador.iter_errors(estruturada)]
        if erros:
            raise FalhaRevisao(truncar("JSON fora do schema: " + "; ".join(erros)), metricas)
        return estruturada


class RespostaClaude:
    """O resultado final de uma execução do agente."""

    def __init__(self, resultado: dict):
        self._resultado = resultado

    @classmethod
    def de_texto(cls, saida_padrao: str) -> "RespostaClaude":
        try:
            resultado = json.loads(saida_padrao)
        except json.JSONDecodeError:
            raise FalhaRevisao("a saída do claude -p não é JSON", Metricas()) from None
        if isinstance(resultado, list):
            resultado = next((mensagem for mensagem in reversed(resultado) if _e_resultado(mensagem)), {})
        if not isinstance(resultado, dict):
            raise FalhaRevisao("a saída do claude -p não é um objeto", Metricas())
        return cls(resultado)

    def interpretada(self, schema: SchemaDaResposta) -> tuple[dict, Metricas]:
        metricas = _metricas_de(self._resultado)
        if self._resultado.get("subtype") == "error_max_turns":
            raise TetoPassos(metricas)
        texto = self._texto()
        self._recusar_erro_da_conta(texto)
        estruturada = self._resultado.get("structured_output")
        if self._resultado.get("subtype") != "success" or self._resultado.get("is_error") or estruturada is None:
            raise FalhaRevisao(truncar(texto) or truncar(str(self._resultado.get("subtype"))), metricas)
        return schema.validada(estruturada, metricas), metricas

    def _recusar_erro_da_conta(self, texto: str) -> None:
        if not self._resultado.get("is_error"):
            return
        status = self._resultado.get("api_error_status")
        if status == STATUS_HTTP_LIMITE or PADRAO_LIMITE.search(texto):
            raise LimiteUso(truncar(texto))
        if status in STATUS_HTTP_AUTENTICACAO or PADRAO_AUTENTICACAO.search(texto):
            raise ErroDocker(MOTIVO_AUTENTICACAO)

    def _texto(self) -> str:
        erros = (str(erro) for erro in self._resultado.get("errors") or [])
        return " ".join([str(self._resultado.get("result") or ""), *erros])


def _e_resultado(mensagem: object) -> bool:
    return isinstance(mensagem, dict) and mensagem.get("type") == "result"


def _metricas_de(resultado: dict) -> Metricas:
    uso = resultado.get("usage") or {}
    return Metricas(
        custo_usd=float(resultado.get("total_cost_usd") or 0),
        tokens_entrada=int(uso.get("input_tokens") or 0),
        tokens_saida=int(uso.get("output_tokens") or 0),
        cache_leitura=int(uso.get("cache_read_input_tokens") or 0),
        cache_gravacao=int(uso.get("cache_creation_input_tokens") or 0),
        passos=int(resultado.get("num_turns") or 0),
        duracao_ms=int(resultado.get("duration_ms") or 0),
    )
