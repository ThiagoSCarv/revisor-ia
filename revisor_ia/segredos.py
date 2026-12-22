"""Os padrões de arquivo de segredo, que ficam fora do diff e da worktree do agente."""
import fnmatch
from dataclasses import dataclass


@dataclass(frozen=True)
class Segredos:
    padroes: tuple[str, ...] = ()

    def cobre(self, caminho: str) -> bool:
        return any(fnmatch.fnmatchcase(caminho, padrao) for padrao in self.padroes)


SEM_SEGREDOS = Segredos()
