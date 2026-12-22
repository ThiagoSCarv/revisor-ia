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

As regras 8 e 9 não valem para registros de dados: `dataclass(frozen=True)` cujos métodos sejam só dunders ou
conversões com nome `de_*` e `para_*`. Quando uma regra brigar com a clareza, segue-se a regra e a troca é explicada no
commit.

## Invariantes de toda fatia

- Os casos de teste atuais continuam cobertos. A contagem de `pytest --collect-only -q` nunca cai.
- `ruff check .` limpo, `mypy` sem erro nos arquivos tocados e `pytest -q` completo. O CI só roda em PR para a `main`,
  então ele confere a refatoração inteira no PR final.
- Cada módulo migrado entra em `MODULOS_MIGRADOS` (`tests/test_calistenia.py`) na mesma fatia.
- A fronteira de confiança não muda: o agente só lê a worktree e não recebe credenciais do Jira ou do repositório.
  Configuração ausente ou inválida continua desligando o serviço. Nenhuma saída de agente é publicada sem passar pela
  conferência de credenciais.
- Todas as fatias ficam na branch `refatoracao/poo-solid`, uma depois da outra. Cada fatia fecha com revisão de
  conformidade e de qualidade, com a suíte verde e com `git push github refatoracao/poo-solid` como cópia de segurança.
  Um único PR para a `main` é aberto ao fim da fatia 6.

## Estado

Atualizado em 2026-12-22.

| # | Fatia | Situação | Último commit | Testes |
|---|---|---|---|---|
| 0 | Régua | feita e enviada ao GitHub | `41563cd` | 334 |
| 1 | Domínio | feita e enviada ao GitHub | `ad7bf9a` | 385 |
| 2 | Agente | feita e enviada ao GitHub | `f017952` | 420 |
| 3 | Preparo | feita e enviada ao GitHub | `0ea3ce2` | 463 |
| 4 | Publicação | feita e enviada ao GitHub | `bf6cd97` | 582 |
| 5 | Banco | feita e enviada ao GitHub | `3d07180` | 641 |
| 6 | Ciclo | feita e enviada ao GitHub | o que atualiza esta linha | 728 |

As 18 violações que restavam (`ciclo.py` 8, `calibrar.py` 6, `__main__.py` 4) foram a zero, e o `mypy` segue com 0 erros.
Todos os módulos de `revisor_ia/` estão em `MODULOS_MIGRADOS`. Falta o PR único para a `main`.

Na fatia 1, os 8 erros antigos do `mypy` em `banco.py`, `ciclo.py`, `prompt.py` e `publicador.py` foram corrigidos porque
esses arquivos foram tocados. `verificador.py` caiu de 4 para 2 violações ao perder `aplicar_vereditos`. Na fatia 2,
`revisor.py` (6) e `verificador.py` (2) chegaram a zero.

Uma fatia só termina quando os módulos que ela migrou chegam a zero nas duas colunas.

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
branch `refatoracao/poo-solid` naquele momento.

### Fatia 0: régua (feita)

Plano: `docs/superpowers/plans/2026-12-21-refatoracao-poo-fatia-0-regua.md`. Nenhum arquivo de `revisor_ia/` mudou.

- **`mypy.ini`:** `.venv/bin/mypy` roda sem argumentos e checa `revisor_ia`, com `warn_return_any` e
  `check_untyped_defs`. Com essas opções o código antigo acusa 20 erros, 10 deles `[no-any-return]`.
- **`CLAUDE.md`:** propósito do serviço, comandos de verificação, TDD, as 9 regras com a exceção, convenções e fronteira de
  confiança.
- **`tests/calistenia.py`:** verificador com `ast` que devolve uma lista de `Violacao(linha, regra)`. Ele acusa:
  - função ou método com mais de 15 linhas, da linha do `def` à última (os decoradores não contam);
  - classe com mais de 50 linhas;
  - `else` em `if`, `for`, `while` e `try`, inclusive `elif`. O ternário `a if c else b` é permitido;
  - mais de um nível de bloco (`if`, `for`, `while`, `with`, `try`, `match`) dentro de uma função, contando o corpo do
    `except`, do `finally` e de cada `case`. Uma função aninhada é conferida à parte;
  - mais de 2 atributos de instância. Conta todo `self.<nome>` gravado (`ast.Store`) nos métodos da própria classe,
    inclusive por desempacotamento, `for` e `with`. Numa `dataclass`, conta também os campos anotados no corpo, menos os
    `ClassVar`. Classe aninhada conta à parte.
- **Isenção da regra 8:** vale para `@dataclass(frozen=True)` ou `@dataclasses.dataclass(frozen=True)` cujos métodos
  sejam todos dunders ou tenham nome `de_*` ou `para_*`. Uma dataclass frozen com `executar()`, `@property` ou
  `@staticmethod` de outro nome é acusada.
- **Limitações:** a docstring registra que o verificador não reconhece alias de `dataclass`, que aceita só `frozen=True`
  literal e que conta atributos só pelo nome `self`. A revisão achou mais duas, sem efeito prático hoje: um `ClassVar`
  escrito como string (`X: "ClassVar[int]"`) conta como campo, e uma classe definida dentro de um método soma os
  atributos dela na classe externa.
- **`tests/test_calistenia.py`:** 43 testes do verificador, contando as parametrizações, e `test_modulo_migrado_segue_as_regras`
  para cada item de `MODULOS_MIGRADOS`. A lista começa com o próprio `tests/calistenia.py`, que segue as regras.
  Os testes matam os mutantes de cada ramo do verificador. As duas rodadas de revisão de qualidade exigiram isso.
- As regras 3, 5, 6 e 9 ficam na revisão de cada fatia.

### Fatia 1: domínio (feita)

Plano: `docs/superpowers/plans/2026-12-21-refatoracao-poo-fatia-1-dominio.md`. Em relação ao texto abaixo, a fatia
entregou com estas trocas:

- `Metricas` soma com `__add__`, porque um método `somada` tiraria dela a isenção da regra 8.
- A conversão para `SaidaRevisao` fica em `revisor.revisar`, porque `interpretar` também lê a resposta da verificação.
- `ChaveChamado.projeto()` fica para a fatia 4. Hoje `publicador.comentar` recebe chaves não validadas.
- `util.achados_de` virou `_achados_de`, privado, no publicador, até a fatia 4.
- `Vereditos.cobre` virou `todos_no_intervalo`. `Achados` calcula os próprios alvos, e o `aplicar(vereditos)` não
  recebe mais o parâmetro. `SaidaRevisao` ganhou `com_graves_rebaixados()`, `com_graves_sem_prova_rebaixados()`,
  `quantidade_de_graves()` e `achados_verificaveis()`, para os chamadores não precisarem puxar os achados.
- `Achado.para_dict()` grava as 6 chaves na ordem do schema. As chaves do nível de cima mantêm a ordem do agente. Com
  isso, `credencial_vazada` passa a juntar os textos de cada achado numa ordem fixa, e não mais na ordem do agente.
- A contagem de testes caiu uma vez, de 382 para 381 em `446bc83`, porque saiu o teste duplicado
  `test_util.py::test_achados_de_filtra_pela_gravidade`. O mesmo caso, com o mesmo nome, continua em `test_dominio.py`.
- Testes movidos ou renomeados: `test_achados_de_filtra_pela_gravidade` saiu de `test_util.py` e foi para
  `test_dominio.py`. O antigo `test_alvos_da_verificacao_sao_as_posicoes_dos_graves_e_medios` virou
  `test_para_verificacao_leva_so_graves_e_medios`.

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

### Fatia 2: agente (feita)

Plano: `docs/superpowers/plans/2026-12-21-refatoracao-poo-fatia-2-agente.md`. Módulos novos `erros.py`, `resposta.py`
e `agente.py`. `revisor.py` e `verificador.py` ficam só com `Revisor` e `Verificador`. Em relação à tabela acima, a
fatia entregou com estas trocas:

- `revisar` e `verificar` ficam como pontes de duas linhas até a fatia 6, porque o `Ciclo` e a calibragem recebem
  funções e os dublês `RevisarFalso` e `VerificarFalso` seguem essa assinatura.
- Entraram três objetos além dos quatro da tabela: `ContainerDocker` (o `subprocess` do `docker`), `Tentativas` (a soma
  das falhas e o motivo da última) e `SchemaDaResposta` (o schema compacto no comando e a validação). Sem eles, o
  `AgenteDocker` passaria de 50 linhas e de 2 atributos.
- `remover_orfaos` virou método de `ContainerDocker`, e `agente.py` publica o método ligado com o mesmo nome.
- `LimiteUso` e `ErroDocker` também foram para `erros.py`, em `InterrompeCiclo`. `TetoPassos` e `FalhaRevisao` estão em
  `DesfechoSemRevisao`, que leva as `metricas`. O `resultado` e a `mensagem()` dos desfechos ficam para a fatia 6.
- Funções privadas de módulo (`_comando`, `_metricas_de`, `_julgada` e outras) continuam: "funções soltas" quer dizer a
  interface pública.
- `ResultadoRevisao` e `ResultadoVerificacao` ficaram `frozen`.
- A revisão final achou uma diferença: o texto do erro passou a ser montado só quando preciso, e uma resposta de sucesso
  com `errors` que não é lista deixava de levantar `TypeError`. Corrigido em `bf9a472`, com teste.
- Testes movidos de `tests/test_revisor.py` para `tests/test_agente.py`, com o mesmo nome:
  `test_comando_docker_isola_o_agente`, `test_ambiente_do_docker_leva_so_o_token_oauth`,
  `test_timeout_remove_o_container_com_rm_f_e_conta_como_falha`, `test_timeout_com_docker_ausente_nao_propaga`,
  `test_remover_orfaos_lista_e_remove_cada_container` e `test_remover_orfaos_engole_erro_e_timeout`. Nenhum foi
  renomeado.

Pontos da revisão deixados para as próximas fatias:

- **Regra 3:** o par `(estruturada, metricas)` e a tupla `(codigo, saida_padrao, saida_erro)` do `docker` são candidatos
  a registro próprio. A tupla é o contrato do `ExecutarFalso`, então a troca cabe na fatia 6.
- `ContainerDocker.executar` acha o nome do container procurando `--name` no comando, como o código antigo fazia.
- Nenhum teste confere que `AgenteDocker(config)` sem `executar` usa o `ContainerDocker`.
- `Callable[..., Any]` em `ContainerDocker` e `dict` sem parâmetro em `rodar` e `interpretada` podem ganhar tipos mais
  estreitos.

### Fatia 3: preparo (feita)

Plano: `docs/superpowers/plans/2026-12-21-refatoracao-poo-fatia-3-preparo.md`. Módulos novos `git.py`, `segredos.py`,
`branch.py`, `diff.py` e `worktree.py`. `preparador.py` fica com `Preparo` e `Preparador`. Em relação à tabela acima, a
fatia entregou com estas trocas:

- `preparar` fica como ponte de uma linha até a fatia 6, porque o `test_ciclo.py` a troca com `monkeypatch`.
- Entraram seis objetos além dos quatro da tabela: `Segredos`, `FiltroDaRevisao`, `ArquivosDoDiff` e os registros
  `Corte`, `BranchEscolhida` e `Candidata`. Sem eles, as classes da tabela passariam de 2 atributos ou de 50 linhas.
- `DiffVazio` fica para a fatia 6: hoje ninguém a levantaria, e quem decide o aviso é o `RevisaoDoChamado`.
- `BranchNaoEncontrada` e `BranchAmbigua` foram para `erros.py`, em `DesfechoSemRevisao`, com `Metricas()` zeradas e a
  mesma mensagem.
- `Preparo` ficou `frozen`, com `vazio` calculado no `__post_init__`. `campos_do_registro()` virou `para_registro()`.
- `ArquivoDiff` virou registro puro, e o que fica fora da revisão é decidido por `FiltroDaRevisao.deixa_de_fora`.
- `ambiente_git`, `garantir_clone` e `buscar` continuam funções, agora em `git.py`.
- `base_de_branch_mesclada` virou `Preparador.base_mesclada(head)`. A calibragem continua escolhendo a branch duas
  vezes, como antes.
- A revisão final não achou diferença de comportamento. Entraram cinco ajustes: `Git` com atributos privados e os
  verbos `linha` e `eh_ancestral`, `Preparo.modo` tipado como `Modo`, o corte decidindo o que fica fora arquivo por
  arquivo, como o código antigo, e `ArquivosDoDiff.fora_da_revisao`.
- Testes movidos de `tests/test_preparador.py`, com o mesmo nome: 6 para `tests/test_git.py`, 3 para
  `tests/test_segredos.py`, 2 para `tests/test_diff.py` e 10 funções para `tests/test_worktree.py`. Nenhum foi
  renomeado.

Pontos da revisão deixados para as próximas fatias:

- **Regra 3:** `EscolhaDeBranch` e `Preparador` recebem a chave como texto e a revalidam, em vez de receber
  `ChaveChamado`. Trocar muda o desfecho de chave inválida, então fica para a fatia 6. Os `str` de head e commit e o
  intervalo `"a..b"` podem virar tipo quando o banco (fatia 5) também os usar. `config.arquivos_segredo` pode chegar como
  `Segredos` pela raiz de composição.
- O `Preparo`, a `BranchEscolhida` e o `Corte` são imutáveis só na superfície: os campos de lista continuam `list`.
- `Segredos.padroes` e `ArquivosDoDiff.itens` são públicos e lidos em teste.
- Na fatia 6, a calibragem pode escolher a branch uma vez só, e `base_mesclada` pode sair do `Preparador`.
- Os casos de escolha de branch são testados através do `Preparador`. Podem ir para `tests/test_branch.py`, e
  `tests/test_worktree.py` pode tirar o `head` de `RepoTeste` em vez do `Preparador`.

### Fatia 4: publicação (feita)

Plano: `docs/superpowers/plans/2026-12-22-refatoracao-poo-fatia-4-publicacao.md`. Módulos novos `adf.py`, `conexao.py`,
`credenciais.py`, `contexto.py`, `anexo.py`, `corpo.py`, `comentario.py` e `canal.py`. `publicador.py` fica com a
`PublicacaoRevisao`. Em relação à tabela acima, a fatia entregou com estas trocas:

- `erro_do_jira(status, corpo)` escolhe entre `ErroJira` e `JiraIndisponivel`. `ErroJira.indisponivel` fica até a fatia
  6, porque o `Ciclo` ainda o usa.
- A calibragem continua imprimindo `falhou (ErroJira)`, também para a subclasse nova.
- `FalhaComentario` e `TransicaoInexistente` também foram para `erros.py`, fora das duas famílias: são falha local.
- `jira.py` entrou na fatia, porque nenhuma outra cuidava dele. O HTTP saiu para `ConexaoJira`.
- `ComentarioAdf` corta até caber e `CorpoDoComentario` monta as seções a partir de um `Recorte`.
- `Contexto` ficou `frozen` e ganhou o campo `devolve`. O `Ciclo` usa `replace`.
- `CanalJira` recebe `ChaveChamado`, que ganhou `projeto()`. Chave fora do padrão passaria a levantar `ChaveInvalida`,
  mas não chega ali: o projeto é validado na configuração.
- `comentario_aviso` continua função até a fatia 6.
- Os casos de `tests/test_publicador.py` não mudaram: `publicar_revisao` e `montar_comentario` viraram ajudantes do
  `conftest.py`.
- A revisão final não achou diferença de comportamento que a produção alcance. Entraram 16 testes para lacunas que ela
  apontou: comentário público com mais de um chamado no ciclo, aviso de erro repetido que sai público, nome do token e
  prefixo de sombra no aviso de credencial, e base64 com texto depois do token.
- Testes movidos de `tests/test_jira.py` para `tests/test_adf.py`, com o mesmo nome: `test_adf_para_texto_vazio`,
  `test_adf_para_texto_trata_mencao_e_cartao` e
  `test_adf_para_texto_quebra_linha_em_bloco_e_ignora_no_desconhecido`. Nenhum foi renomeado.

Pontos deixados para as próximas fatias:

- **Fatia 6:** remover `ErroJira.indisponivel` quando o `Ciclo` usar `InterrompeCiclo`; pôr o objeto `Avisos` no lugar de
  `comentario_aviso`; montar a `PublicacaoRevisao` uma vez só, na raiz de composição.
- **Regra 3:** `Contexto.chave` continua `str`, e a `ChaveChamado` é recriada no publicador e no `Ciclo`. `Recorte.campos`
  é um `dict` cru.
- **Testes que faltam:** a segunda página da busca repetir `jql` e `fields`; o `startAt` do changelog depois de uma página
  incompleta; `ignoradas` e `arquivos_fora` chegando ao `Contexto` pelo `Ciclo`; o texto de `ErroJira` nas falhas de rede.

Defeitos antigos achados na revisão, iguais antes e depois da fatia, para um PR à parte:

- Se o Jira gravar o comentário como público e responder sem `id`, ou com `id` numérico, sai `KeyError` ou `TypeError` em
  vez de `ComentarioPublico`: o comentário fica público e o serviço não bloqueia.
- Um caractere substituto isolado (`\ud800`) na saída do agente levanta `UnicodeEncodeError` no envio e vira falha local.

### Fatia 5: banco (feita)

Plano: `docs/superpowers/plans/2026-12-22-refatoracao-poo-fatia-5-banco.md`. Módulos novos `esquema.py`, `historico.py`,
`revisoes.py`, `tentativas.py`, `limites.py`, `avaliacoes.py` e `resumo.py`. Em relação à tabela acima, a fatia entregou
com estas trocas:

- `Banco` fica como ponte de uma linha por método até a fatia 6, porque o `Ciclo`, a calibragem, o relatório e o vigia
  recebem um objeto só.
- A classe das falhas por chamado se chama `TentativasDoChamado`, porque `agente.py` já tem `Tentativas`.
- Entraram `LimitesDeUso` e `ResumoDoMes`, para `Revisoes` não juntar três tabelas.
- `agora_iso` foi para `util.py`.
- `config.py` e `vigia.py`, que não tinham fatia, entraram nesta. `Ambiente` lê as variáveis, `Configuracao` virou
  registro puro com `para_credenciais()`, e `exigir_credenciais(config)` virou função.
- O parâmetro de `carregar` se chama `variaveis`, e não `ambiente` como no plano. Ninguém o passa por nome.
- `carregar` desempacota quatro grupos de campos para caber em 15 linhas. O `mypy` não confere o tipo de cada campo ali;
  quem confere os valores são os testes.
- `Banco`, `carregar` e `pendentes` de `c3293d2` foram comparados com os novos em 12.000 passos aleatórios, sem diferença.
- A revisão final não achou diferença de comportamento que a produção alcance. Entraram 11 testes para as lacunas que ela
  apontou: transação fechada a cada gravação, janela que avança com o segundo ciclo ok, serviço ativo sem devolução,
  JQL depois da chave do projeto, chamado sem a transição e o mesmo problema em dois arquivos.
- Nenhum teste foi movido ou renomeado.

Pontos deixados para a fatia 6:

- **Raiz de composição:** passar os objetos novos direto a quem os usa e apagar `Banco`. `graves()` e `ResumoDoMes`
  devolvem `dict` até o relatório ser refatorado.
- **Regra 3:** `chave`, `data_transicao` e os commits continuam `str` no banco e no vigia.
- **Testes que faltam nos chamadores:** a calibragem exigir as credenciais e o serviço inativo não as exigir.
- **Outros testes que faltam:** outra data ou outro chamado posterior em `ja_feita` e `quantidade`; `limites` e
  `avaliacoes` ao reabrir o arquivo; os efforts `low`, `medium` e `max`; mudança de outro campo com o nome do status; o
  changelog lido um chamado por vez.

### Fatia 6: ciclo (feita)

Plano: `docs/superpowers/plans/2026-12-22-refatoracao-poo-fatia-6-ciclo.md`. Módulos novos `trava.py`, `bloqueio.py`,
`avisos.py`, `passagem.py`, `analise.py`, `parecer.py`, `revisao_do_chamado.py`, `atendimento.py`, `laudo.py`,
`calibragem.py` e `composicao.py`. Saiu `banco.py`. Em relação à tabela acima, a fatia entregou com estas trocas:

- A raiz de composição é `composicao.py`, e não o `__main__`: o serviço e a calibragem são dois programas e montam os
  mesmos objetos. `Adaptadores` reúne o que fala com o mundo de fora, e é o que os testes trocam.
- `comentario_aviso` continua função: ela monta o ADF, e o publicador também a usa. `Avisos` a publica no chamado.
- O limite de uso é registrado por `AnaliseRegistrada`, dentro da revisão do chamado, e não pelo `RevisaoDoChamado`.
- `Banco` virou ajudante do `conftest.py`. As pontes `revisar`, `verificar` e `preparar` saíram.
- `test_ciclo.py` mudou no construtor e em mais dois pontos: o `ErroJira(503)` montado à mão virou `erro_do_jira(503)`, e
  o erro do git é simulado em `Preparador.preparar`.
- Teste renomeado: `test_ponte_preparar_usa_os_segredos` virou `test_preparador_tira_os_segredos_do_diff`.
- O código de `b332d71` e o novo foram comparados em 1.440 cenários aleatórios, sem diferença.
- A revisão final achou uma diferença que a comparação não cobria: a falha ao gravar o `BLOQUEADO` parava o ciclo, em vez
  de contar como falha do chamado. Corrigida, com teste.
- Ela também apontou lacunas de teste, algumas antigas. Entraram testes para: sombra que não devolve, segredos fora do
  prompt e da worktree, credencial que só aparece na verificação e montagem de produção. 15 mutações foram conferidas.

Pontos deixados para depois da refatoração:

- **Regra 3:** `chave`, `data_transicao` e commits continuam `str`; `graves()` e `ResumoDoMes` devolvem `dict`; a saída do
  `docker` continua tupla.
- A calibragem escolhe a branch duas vezes, e `Passagem.chave` é um getter.
- **Testes que faltam:** hora de fim do ciclo que falhou, `effort` no nome do JSON, textos de log do `__main__` e leitura
  de `sys.argv`.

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

Cada exceção nasce na fatia em que o dono dela é refatorado: `TetoPassos` e `FalhaRevisao` na 2, as de branch na 3,
`DiffVazio` na 6, `ComentarioPublico` e `JiraIndisponivel` na 4. A hierarquia passa a ser usada pelo `Ciclo` na fatia 6.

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
