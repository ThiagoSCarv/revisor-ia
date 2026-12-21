# Refatoração para objetos, SOLID e object calisthenics

Data: 2026-12-21. Branch de trabalho: `refatoracao/poo-solid`, a partir da `main` em `1f787fe`.

## Objetivo

Converter o `revisor_ia` (17 módulos, cerca de 2.100 linhas, 290 testes) para objetos com responsabilidade única, dependências
injetadas e regras de domínio com dono, seguindo SOLID e as 9 regras de object calisthenics.

**Não muda comportamento.** O que o serviço lê, decide, publica no Jira e grava no banco fica idêntico. Só a estrutura muda.

## Regras que valem para todo código novo ou alterado

TDD (vermelho, verde, refatorar; um ciclo, um comportamento) e as 9 regras:

1. Um nível de indentação por função ou método.
2. Sem `else`: retorno antecipado, guarda ou polimorfismo.
3. Primitivo com significado de domínio vira tipo próprio.
4. Coleção com comportamento vira classe de primeira classe.
5. Um ponto por linha (Lei de Demeter).
6. Nomes por extenso, sem abreviação.
7. Classe com até 50 linhas, função com até 15, módulo com uma responsabilidade.
8. No máximo duas variáveis de instância por classe com comportamento.
9. Sem getters e setters: pedir ao objeto a tarefa, não os dados.

As regras 8 e 9 não valem para registros de dados: `dataclass(frozen=True)` cujos métodos sejam só dunders ou conversões com nome `de_*` e `para_*`. Quando uma regra brigar com
a clareza, segue-se a regra e a troca é explicada no commit.

## Invariantes de toda fatia

- Os casos de teste atuais continuam cobertos. A contagem de `pytest --collect-only -q` nunca cai.
- `ruff check .` limpo, `mypy` sem erro nos arquivos tocados, `pytest -q` completo e CI verde.
- A fronteira de confiança não muda: o agente só lê a worktree e não recebe credenciais do Jira ou do repositório.
  Configuração ausente ou inválida continua desligando o serviço. Nenhuma saída de agente é publicada sem passar pela
  conferência de credenciais.
- Todas as fatias ficam na branch `refatoracao/poo-solid`, uma depois da outra. Cada fatia fecha com revisão de
  conformidade e de qualidade e com a suíte verde. Um único PR para a `main` é aberto ao fim da fatia 6.

## Fatias

| # | Fatia | Objetos novos | Some |
|---|---|---|---|
| 0 | Régua | `CLAUDE.md` com as regras e os comandos; `tests/test_calistenia.py` | — |
| 1 | Domínio | `ChaveChamado`, `Achado`, `Achados`, `Vereditos`, `DesfechoDaVerificacao`, `SaidaRevisao`; `Metricas` imutável | o `dict` cru da saída; `util.achados_de`, `util.rebaixado` |
| 2 | Agente | `AgenteDocker`, `RespostaClaude`, `Revisor`, `Verificador` | funções soltas de `revisor.py` e `verificador.py` |
| 3 | Preparo | `Preparador`, `EscolhaDeBranch`, `DiffDaBranch`, `Worktree` | funções soltas de `preparador.py` |
| 4 | Publicação | `ConferenciaDeCredenciais`, `ComentarioAdf`, `AnexoMarkdown`, `CanalJira`, `PublicacaoRevisao` | funções soltas de `publicador.py` |
| 5 | Banco | `HistoricoDeCiclos`, `Revisoes`, `Tentativas`, `Avaliacoes`, que compartilham a conexão | a classe `Banco` com mais de 100 linhas |
| 6 | Ciclo | `Ciclo`, `RevisaoDoChamado`, `Avisos`, `Bloqueio`; o `__main__` como única raiz de composição; `calibrar` e `relatorio` reusam os mesmos objetos | o `Ciclo` com 10 dependências |

Estimativa: fatia 0 em cerca de 45 minutos; fatias 1, 3 e 5 em meia sessão cada; fatias 2, 4 e 6 em uma sessão cada.

Cada fatia ganha um plano próprio em `docs/superpowers/plans/`, escrito no início dela, a partir do código como estiver na
`main` naquele momento.

### Fatia 0: régua

- `CLAUDE.md` na raiz com o propósito do serviço, os comandos de verificação, TDD, as 9 regras com a exceção, as
  convenções (português com acentos; commit `<área>: <comportamento novo>`) e a fronteira de confiança.
- `tests/test_calistenia.py` lê com `ast` os módulos listados em `MODULOS_MIGRADOS` e acusa:
  - função ou método com mais de 15 linhas;
  - classe com mais de 50 linhas;
  - qualquer `else` (inclusive em `for`, `while` e `try`);
  - mais de um nível de indentação de bloco dentro de uma função;
  - classe que não é `dataclass(frozen=True)` atribuindo mais de 2 atributos distintos em `self`.
  A lista começa vazia e cada fatia adiciona os módulos que migrou. As regras 3, 5, 6 e 9 ficam na revisão de cada fatia.

### Fatia 1: domínio

Módulo novo `revisor_ia/dominio.py`.

- **`ChaveChamado`**: valor com um campo. Valida contra `PADRAO_CHAVE` ao nascer, diz o `projeto()` e gera o
  `nome_do_agente(carimbo)`. Substitui `chave.split("-")[0]` e `chave.lower()`. Chave inválida continua levantando o
  mesmo erro de hoje em cada fronteira: `ConfiguracaoInvalida` no `config` e o erro atual no `jira`.
- **`Achado`**: `dataclass(frozen=True)` com os 6 campos do schema (`gravidade`, `arquivo`, `linha`, `problema`,
  `cenario`, `sugestao`), convertendo de e para `dict`. É registro puro: com 6 campos, a regra 8 não deixa ele ter
  comportamento, então a regra fica na coleção.
- **`Achados`**: coleção imutável com `de_gravidade(gravidade)`, `com_graves_rebaixados()`,
  `com_graves_sem_prova_rebaixados()`, `alvos_da_verificacao()` e `aplicar(vereditos, alvos)`.
- **`Vereditos`**: nasce das `verificacoes` do agente. Um veredito conflitante para o mesmo índice vira `plausivel`, um
  índice ausente vale `plausivel`, e `cobre(quantidade)` diz se todos os índices estão no intervalo.
- **`DesfechoDaVerificacao`**: registro com os achados resultantes, os descartados e os rebaixados. Substitui a tupla
  `(dict, int, int)` de `aplicar_vereditos`.
- **`SaidaRevisao`**: dois campos, `achados` e o restante do JSON. Faz `de_dict`, `para_dict`, `tem_grave()` e
  `com_achados(novos)`. Vale `SaidaRevisao.de_dict(x).para_dict() == x`, inclusive na ordem das chaves.
- **`Metricas`**: passa a ser `frozen`. `somar` (que muta) vira `somada(outra)` (que devolve uma nova).

A conversão entre `dict` e objeto acontece só na fronteira:
- **Entrada:** depois da validação do schema, em `revisor.interpretar`, e na leitura de `RevisaoAnterior.saida`.
- **Saída:** na gravação no banco, na conferência de credenciais e na montagem do comentário.

Até a fatia 4, o `publicador` recebe `saida.para_dict()` e segue igual por dentro. Não se criam getters para `resumo`,
`roteiro_qa` e os demais campos: renderizar esses campos é tarefa do `ComentarioAdf`.

Com tudo imutável, os `copy.deepcopy` de `revisor` e `verificador` deixam de ser necessários.

### Fatias 2 a 6

Os objetos e as responsabilidades estão na tabela acima. Os detalhes ficam no plano de cada fatia, mas sempre dentro das
regras desta spec e da política de erros abaixo.

## Política de erros

O tipo do erro diz o alcance, por polimorfismo: some o `if erro.indisponivel` e os `except` encadeados. Módulo
`revisor_ia/erros.py`.

| Família | Quem entra | O que acontece |
|---|---|---|
| `InterrompeCiclo` | `LimiteUso`, `ErroDocker`, `ComentarioPublico` e o novo `JiraIndisponivel`, subclasse de `ErroJira` que o `ClienteJira` levanta quando hoje `indisponivel` daria `True` | Propaga, o ciclo é registrado como falho e a janela não avança |
| `DesfechoSemRevisao` | `BranchNaoEncontrada`, `BranchAmbigua`, `TetoPassos`, `FalhaRevisao` e o novo `DiffVazio` | Cada erro sabe o `resultado`, a `mensagem()` e as `metricas`. O `RevisaoDoChamado` tem um único `except` que publica o aviso e grava o registro. |
| qualquer outro | `ErroGit`, `ErroJira` recusado, bug | Falha local: conta tentativa e, na terceira, avisa com `ERRO_REPETIDO` |

- `ComentarioPublico` grava o arquivo `BLOQUEADO` num só lugar, o `Bloqueio`.
- `LimiteUso` registra o limite no banco antes de propagar, dentro do `RevisaoDoChamado`.
- `ComentarioPublico(resultado=...)` continua carregando o resultado, para o registro sair.
- A primeira falha local do ciclo continua sendo relançada no fim, com o ciclo registrado como não ok.
- Como `JiraIndisponivel` é um `ErroJira`, todo `except ErroJira` existente continua valendo. Um teste cobre os dois
  caminhos: o recusado vira `FalhaComentario` e o indisponível propaga.
- Textos de mensagem e valores de `Resultado` não mudam. As constantes `MSG_*` só mudam de módulo.

Cada exceção nasce na fatia em que o dono dela é refatorado: `TetoPassos` e `FalhaRevisao` na 2, as de branch e
`DiffVazio` na 3, `ComentarioPublico` e `JiraIndisponivel` na 4. A hierarquia passa a ser usada pelo `Ciclo` na fatia 6.

## Estratégia de testes

Os dublês atuais continuam e passam a ser os dublês dos adaptadores: `FakeJira`, `RepoTeste` com git de verdade e
`ExecutarFalso`, `RevisarFalso` e `VerificarFalso` no lugar do Docker.

Em cada fatia:

1. **Caracterizar.** Antes de mover código, conferir se o comportamento movido tem teste. Se faltar, o teste é escrito
   contra o código atual e precisa passar logo de cara.
2. **Vermelho e verde.** Cada objeto novo nasce do próprio teste.
3. **Migrar.** Teste de uma função que virou detalhe privado é reescrito contra o objeto público, com o mesmo caso e o
   mesmo nome. O último commit da fatia lista os testes renomeados ou movidos.

Redes extras, criadas antes da fatia que pode quebrá-las:

- **Fatia 4:** testes de referência fixam o ADF do comentário e o Markdown do anexo para 4 saídas típicas (sem achado, com
  grave, com corte e sombra). O texto publicado não muda nem um byte.
- **Fatia 5:** uma volta completa de gravar e ler cada registro, conferindo o JSON gravado.
- **Fatia 6:** o `test_ciclo.py` é a rede externa e só muda no construtor do `Ciclo`.

## Fora do escopo

- Mudanças de comportamento e correções de defeito. Quem achar um defeito registra para um PR à parte.
- Mover arquivos para pastas `dominio/`, `aplicacao/` e `infraestrutura/`.
- `Protocol` para portas com uma implementação só. Cria-se apenas onde há um dublê de teste real que precise de tipo.
- Reintroduzir o teste de usuário revertido no PR #19.
