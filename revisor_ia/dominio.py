"""Tipos do domínio da revisão: chave do chamado, achados, vereditos da verificação e saída do agente."""
import json
from dataclasses import dataclass, replace
from typing import Iterator

from .config import PADRAO_CHAVE, PREFIXO_AGENTE
from .constantes import GRAVIDADES_VERIFICADAS, Gravidade, Veredito


class ChaveInvalida(ValueError):
    pass


@dataclass(frozen=True)
class ChaveChamado:
    texto: str

    def __post_init__(self) -> None:
        if not PADRAO_CHAVE.fullmatch(self.texto):
            raise ChaveInvalida(self.texto)

    def projeto(self) -> str:
        return self.texto.split("-")[0]

    def nome_do_agente(self, carimbo: int, papel: str = "") -> str:
        prefixo = f"{PREFIXO_AGENTE}{papel}-" if papel else PREFIXO_AGENTE
        return f"{prefixo}{self.texto.lower()}-{carimbo}"

    def __str__(self) -> str:
        return self.texto


@dataclass(frozen=True)
class Achado:
    gravidade: Gravidade
    arquivo: str
    linha: int
    problema: str
    cenario: str
    sugestao: str

    @classmethod
    def de_dict(cls, dados: dict) -> "Achado":
        return cls(Gravidade(dados["gravidade"]), dados["arquivo"], dados["linha"], dados["problema"],
                   dados["cenario"], dados["sugestao"])

    def para_dict(self) -> dict:
        return {"gravidade": self.gravidade.value, "arquivo": self.arquivo, "linha": self.linha,
                "problema": self.problema, "cenario": self.cenario, "sugestao": self.sugestao}


def _rebaixado(achado: Achado) -> Achado:
    return replace(achado, gravidade=Gravidade.MEDIO)


def _grave_sem_prova(achado: Achado) -> bool:
    provado = bool(achado.arquivo.strip() and achado.linha > 0 and achado.cenario.strip())
    return achado.gravidade == Gravidade.GRAVE and not provado


class Vereditos:
    """Vereditos do agente por índice de alvo. Fora dos alvos, o achado fica como está."""

    def __init__(self, por_indice: dict[int, Veredito]):
        self._por_indice = dict(por_indice)

    @classmethod
    def de_verificacoes(cls, verificacoes: list[dict]) -> "Vereditos":
        por_indice: dict[int, Veredito] = {}
        for verificacao in verificacoes:
            indice = verificacao["indice"]
            por_indice[indice] = _combinado(por_indice.get(indice), Veredito(verificacao["veredito"]))
        return cls(por_indice)

    def todos_no_intervalo(self, quantidade: int) -> bool:
        return all(indice in range(quantidade) for indice in self._por_indice)

    def do_alvo(self, numero: int) -> Veredito:
        return self._por_indice.get(numero, Veredito.PLAUSIVEL)


def _combinado(anterior: Veredito | None, novo: Veredito) -> Veredito:
    return novo if anterior in (None, novo) else Veredito.PLAUSIVEL


def _verificavel(achado: Achado) -> bool:
    return achado.gravidade in GRAVIDADES_VERIFICADAS


@dataclass(frozen=True)
class Achados:
    _itens: tuple[Achado, ...] = ()

    @classmethod
    def de_lista(cls, dados: list[dict]) -> "Achados":
        return cls(tuple(Achado.de_dict(item) for item in dados))

    def para_lista(self) -> list[dict]:
        return [achado.para_dict() for achado in self._itens]

    def para_verificacao(self) -> list[tuple[int, dict]]:
        return [(numero, self._itens[posicao].para_dict()) for numero, posicao in enumerate(self._alvos())]

    def __len__(self) -> int:
        return len(self._itens)

    def __iter__(self) -> Iterator[Achado]:
        return iter(self._itens)

    def de_gravidade(self, gravidade: Gravidade) -> "Achados":
        return Achados(tuple(achado for achado in self._itens if achado.gravidade == gravidade))

    def verificaveis(self) -> "Achados":
        return Achados(tuple(achado for achado in self._itens if _verificavel(achado)))

    def _alvos(self) -> tuple[int, ...]:
        return tuple(posicao for posicao, achado in enumerate(self._itens) if _verificavel(achado))

    def com_graves_rebaixados(self) -> "Achados":
        return Achados(tuple(_rebaixado(achado) if achado.gravidade == Gravidade.GRAVE else achado
                             for achado in self._itens))

    def com_graves_sem_prova_rebaixados(self) -> "Achados":
        return Achados(tuple(_rebaixado(achado) if _grave_sem_prova(achado) else achado
                             for achado in self._itens))

    def aplicar(self, vereditos: Vereditos) -> "DesfechoDaVerificacao":
        numero_de = {posicao: numero for numero, posicao in enumerate(self._alvos())}
        sentencas = [_veredito_da_posicao(vereditos, numero_de, posicao) for posicao in range(len(self._itens))]
        julgados = list(zip(self._itens, sentencas, strict=True))
        mantidos = [_julgado(achado, veredito) for achado, veredito in julgados if veredito != Veredito.REFUTADO]
        resultantes = Achados(tuple(achado for achado, _ in mantidos))
        rebaixados = sum(rebaixou for _, rebaixou in mantidos)
        return DesfechoDaVerificacao(resultantes, len(julgados) - len(mantidos), rebaixados)


def _veredito_da_posicao(vereditos: Vereditos, numero_de: dict[int, int], posicao: int) -> Veredito | None:
    return vereditos.do_alvo(numero_de[posicao]) if posicao in numero_de else None


def _julgado(achado: Achado, veredito: Veredito | None) -> tuple[Achado, bool]:
    rebaixa = veredito == Veredito.PLAUSIVEL and achado.gravidade == Gravidade.GRAVE
    return (_rebaixado(achado) if rebaixa else achado), rebaixa


@dataclass(frozen=True)
class DesfechoDaVerificacao:
    achados: Achados
    descartados: int
    rebaixados: int


@dataclass(frozen=True)
class SaidaRevisao:
    """Saída validada do agente. O resto do JSON fica como texto para ser imutável. A chave "achados" fica nele
    vazia, só para guardar a posição dela na ordem das chaves."""

    achados: Achados
    restante: str

    @classmethod
    def de_dict(cls, dados: dict) -> "SaidaRevisao":
        restante = json.dumps({**dados, "achados": []}, ensure_ascii=False)
        return cls(Achados.de_lista(dados["achados"]), restante)

    def para_dict(self) -> dict:
        dados: dict = json.loads(self.restante)
        dados["achados"] = self.achados.para_lista()
        return dados

    def quantidade_de_graves(self) -> int:
        return len(self.achados.de_gravidade(Gravidade.GRAVE))

    def tem_grave(self) -> bool:
        return self.quantidade_de_graves() > 0

    def achados_verificaveis(self) -> list[dict]:
        return self.achados.verificaveis().para_lista()

    def com_graves_rebaixados(self) -> "SaidaRevisao":
        return self.com_achados(self.achados.com_graves_rebaixados())

    def com_graves_sem_prova_rebaixados(self) -> "SaidaRevisao":
        return self.com_achados(self.achados.com_graves_sem_prova_rebaixados())

    def com_achados(self, novos: Achados) -> "SaidaRevisao":
        return replace(self, achados=novos)
