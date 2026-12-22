# Fatia 6 da refatoração POO: ciclo — plano de implementação

> **Para agentes:** sub-skill obrigatória: superpowers:executing-plans, tarefa por tarefa. Os passos usam caixas
> (`- [ ]`) para acompanhamento. Este plano fixa decisões, interfaces e casos de teste; o código fica nos commits.

**Objetivo:** dividir o `Ciclo` e a calibragem em objetos com até duas dependências, montar tudo numa raiz de composição
e apagar as pontes das fatias 2, 3 e 5, sem mudar o que o serviço lê, decide, publica ou grava.

**Arquitetura:** cada passagem de um chamado pelo status vira uma `Passagem`, que sabe se registrar. `RevisaoDoChamado`
conduz a passagem e tem o único `except` dos desfechos sem revisão. A família do erro (`InterrompeCiclo`,
`DesfechoSemRevisao` ou outro) decide o alcance. `composicao.py` monta os objetos para o serviço e para a calibragem.

**Tecnologias:** Python 3.12, `pytest`, `ruff`, `mypy`, verificador `tests/calistenia.py`.

Spec: `docs/superpowers/specs/2026-12-21-refatoracao-poo-solid-design.md`.

---

## Ponto de partida

Medido em `b332d71`: 641 testes, `ruff` limpo, `mypy` com 0 erros. Violações da régua: `ciclo.py` 8, `calibrar.py` 6,
`__main__.py` 4. `relatorio.py` e `prompt.py` têm 0, mas ainda não estão em `MODULOS_MIGRADOS`.

## Decisões que ajustam a spec

1. **A raiz de composição é `composicao.py`, e não o `__main__`.** O serviço e a calibragem são dois programas e montam os
   mesmos objetos. Se a raiz fosse o `__main__`, a calibragem importaria o programa do serviço.
2. **`Adaptadores` é um registro** com o que fala com o mundo: conexão, Jira, git, revisor, verificador, relógio, limpeza
   de órfãos e os dois caminhos. Os testes trocam só ele.
3. **As pontes viram ajudantes do `conftest.py`:** `Banco`, `revisar`, `verificar` e `preparar`. Os casos dos testes não
   mudam, como na fatia 4 com `publicar_revisao`.
4. **`comentario_aviso` continua função.** Ela monta o ADF, e o publicador também a usa num canal já aberto. `Avisos` é
   quem a publica no chamado, para o ciclo.
5. **`ErroJira.indisponivel` sai.** O dublê de `test_erro_5xx_do_jira_para_o_ciclo_inteiro` passa a levantar
   `erro_do_jira(503, ...)`, como o `ClienteJira` faz. Os testes de `test_jira.py` conferem `JiraIndisponivel`.
6. **`test_erro_do_git_num_chamado_nao_trava_o_seguinte` troca `Preparador.preparar`** no lugar da função `preparar`, que
   some. O caso é o mesmo.
7. **A calibragem continua escolhendo a branch duas vezes.** Escolher uma vez mudaria o `Preparador`, sem ganho de regra.
8. **`trava` vai para `trava.py`**, porque o serviço e a calibragem a usam. Fechar o arquivo solta a trava.
9. **O `Ciclo` continua conferindo `ativo`**, mesmo com o `__main__` já o conferindo: configuração inválida desliga.
10. **O teste de `mensagem()` compara o texto inteiro**, porque as constantes `MSG_*` mudam de módulo.

## Interfaces

| Módulo | Interface |
|---|---|
| `erros.py` | `DesfechoSemRevisao.resultado`, `DesfechoSemRevisao.mensagem()`, novo `DiffVazio(removidos)`; sai `ErroJira.indisponivel` |
| `trava.py` | `trava(caminho)` |
| `bloqueio.py` | `Bloqueio(arquivo)`: `existe()`, `se_sair_publico(chave)` |
| `avisos.py` | `Avisos(jira, sombra)`: `avisar(chave, mensagem)` |
| `passagem.py` | `Passagem(revisoes, pendente)`: `chave`, `anterior()`, `preparada(preparo)`, `concluir(resultado, saida, metricas)`, `desistir()`, `contar_falha(tentativas, erro)` |
| `analise.py` | registro `Mudanca(chamado, preparo, anterior)`; `Agentes(revisor, verificador)`; `AnaliseNaWorktree(abrir, agentes)`; `AnaliseRegistrada(analise, limites)` |
| `parecer.py` | registro `Parecer(contexto, saida)`; `Relator(sombra, analise)`; `Conclusao(relator, publicacao)` |
| `revisao_do_chamado.py` | `Levantamento(jira, preparador)`; `EtapasDaRevisao(levantamento, conclusao)`; `RevisaoDoChamado(etapas, avisos)`: `executar(passagem)` |
| `atendimento.py` | `RevisaoVigiada(revisao, bloqueio)`; `AvisosVigiados(avisos, bloqueio)`; `FalhasLocais(tentativas, avisos)`; `Atendimento(revisao, falhas)`; `Fila(atendimento)`: `atender(passagens)` |
| `ciclo.py` | `DiarioDeCiclos(historico, agora)`; `Liberacao(ativo, bloqueio)`; `Ciclo(liberacao, etapas)`: `executar()` |
| `vigia.py` | `pendentes(jira, historico, revisoes, agora, projeto, so_chaves)` |
| `laudo.py` | registros `Amostra` e `Laudo`; `GravacaoDosLaudos(revisoes, dir_saida)`; `LaudosConferidos(conferencia, gravacao)` |
| `calibragem.py` | `SelecaoDaBranch(git, preparador)`; `Ensaio(abrir, agentes)`; `Banca(jira, ensaio)`; `Calibragem(banca, laudos)`: `calibrar(amostra)` |
| `composicao.py` | registro `Adaptadores`; `adaptadores_de(config, caminho_banco)`, `montar_ciclo(config, adaptadores)`, `montar_calibragem(config, adaptadores, dir_saida, carimbo)` |
| `calibrar.py` | `calibrar_lote(chaves, calibrar)`, `main(chaves)` |
| `relatorio.py` | `main(argumentos, conexao, saida)` |

## Tarefas

Cada tarefa termina com `ruff check .`, `mypy` e `pytest -q` limpos e um commit.

### Tarefa 1: caracterização

- [ ] Escrever contra o código atual, que precisa passar logo de cara:
  - `tests/test_ciclo.py`: a linha inteira de `revisoes` em cada desfecho (sem branch, ambígua, diff vazio, teto, falha),
    com o texto exato do comentário; `ignoradas` e `arquivos_fora` chegando ao comentário; duas falhas locais no mesmo
    ciclo relançam a primeira; os órfãos saem antes do horário de início.
  - `tests/test_calibrar.py`: o JSON inteiro e a ordem das chaves em calibragem normal, diff vazio, teto e falha; o JSON
    parcial; as mensagens de limite, Docker e branch não encontrada no lote; credencial ausente devolve 2.
  - `tests/test_main.py`: serviço ativo monta o ciclo e o roda dentro da trava; serviço inativo não exige credenciais nem
    abre o banco; trava ocupada pula o ciclo.
- [ ] Commit.

### Tarefa 2: erros que sabem o próprio desfecho

- [ ] Vermelho em `tests/test_erros.py`: `resultado` e `mensagem()` de cada desfecho e `DiffVazio` com e sem removidos.
- [ ] Verde: mover as `MSG_*` para `erros.py`. Commit.

### Tarefa 3: peças do ciclo

- [ ] Vermelho: `test_trava.py`, `test_bloqueio.py`, `test_avisos.py`, `test_passagem.py`, `test_analise.py` e
  `test_atendimento.py`, um comportamento por teste. Rodar e ver `ModuleNotFoundError`.
- [ ] Verde: criar os módulos e pô-los em `MODULOS_MIGRADOS`. Commit.

### Tarefa 4: `Ciclo` montado pela raiz de composição

- [ ] Vermelho: `test_ciclo.py` constrói o ciclo por `montar_ciclo`.
- [ ] Verde: `composicao.py`, `ciclo.py` novo, `vigia.pendentes` com os donos das tabelas e o `__main__` curto. Sai
  `ErroJira.indisponivel`. Commit.

### Tarefa 5: calibragem

- [ ] Vermelho: `test_calibrar.py` usa `montar_calibragem` e `calibrar_lote(chaves, calibrar)`.
- [ ] Verde: `laudo.py`, `calibragem.py` e `calibrar.py` só com a linha de comando. Commit.

### Tarefa 6: pontes fora

- [ ] `relatorio.py` recebe a conexão. `Banco`, `revisar`, `verificar` e `preparar` saem de `revisor_ia/` e vão para o
  `conftest.py`. `relatorio.py` e `prompt.py` entram em `MODULOS_MIGRADOS`, que passa a cobrir todo o pacote; um teste
  garante que módulo novo não fique de fora. Commit.

### Tarefa 7: fechamento

- [ ] Comparar o ciclo e a calibragem de `b332d71` com os novos em sequências aleatórias de cenários: comentários, anexos,
  transições, linhas do banco, arquivo de bloqueio e erro levantado.
- [ ] Revisão de conformidade e de qualidade.
- [ ] Atualizar a spec (estado e seção da fatia 6). Commit.
- [ ] `git push github refatoracao/poo-solid`.
- [ ] Abrir o PR único para a `main`, com a confirmação do dev.
