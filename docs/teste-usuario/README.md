# Teste de usuário — estado em 17/12

Passagem para o Thiago. Branch `feature/teste-usuario-b6`, a partir de `main` (`824d16b`).

## O que é

Hoje o revisor faz a revisão de código quando a tarefa chega em **Para Lançar em Teste**. A ideia é, na mesma
rodada, **testar a tarefa como um usuário real** e publicar um relatório só no Jira, com prints, vídeo e
arquivo:linha. Ainda na mesma rodada, o revisor decide se devolve a tarefa. Motivo: hoje quem testa é o
suporte, e as features grandes ficam paradas na VALIDAÇÃO por medo de regressão (permissões, coisas que já
funcionavam).

Revisão de código e teste de usuário são **etapas independentes** de uma rodada. Cada uma publica o que achou
e devolve um `Veredito`, sem transicionar. Quem devolve a tarefa é só `decisao.fechar`, uma vez por rodada.
Quais etapas rodam é escolha de `classificar` no `Ciclo` (hoje `ciclo.etapas_padrao`). É aí que entra o
classificador da fase 4: só o diff, ou o diff mais o teste de usuário.

Fluxo de uma rodada com as duas etapas, uma tarefa por vez:

1. **Revisão de código.** É a de hoje. Se acha grave, o comentário diz que a devolução é decidida no fim da
   rodada.
2. **Preparar o banco de dev.** Se a branch acrescenta blocos ao `AtualizarErp`, o revisor apaga de
   `CF_VERSAO_ERP` as linhas acima da versão da master. Assim os blocos da branch rodam quando o ERP sobe.
   Ele só exclui linhas, nunca insere versão antiga e nunca roda DDL. No fim da rodada, apaga de novo as linhas
   que a própria rodada criou, para o banco voltar ao estado em que estava.
3. **Subir o ERP da branch** num container publicado só em `127.0.0.1:8090`.
4. **Três agentes, em sequência,** que se comunicam por arquivos `.md` na pasta da rodada:
   - **Planejador** (só leitura): monta o plano a partir do diff e dos catálogos de verificação.
   - **Tester admin**: testa tudo como admin e, no fim, ajusta as permissões do perfil de teste.
   - **Tester permissões**: entra com a conta de teste e confere o que ela pode e o que não pode fazer.
5. **Fechamento do teste:** relatório + anexos no Jira.
6. **Decisão da rodada** (`decisao.fechar`): se alguma etapa reprovou, um comentário diz quem reprovou e a
   tarefa é devolvida.

Para o desenho das etapas, veja a seção "Etapas independentes" no fim deste arquivo.

O Cauã quer rodar pelo PyCharm, numa máquina Windows dedicada. Ele quer ver o navegador do teste aberto no
monitor e uma janela de terminal para cada sessão do Claude.

## Pronto (Parte A): 26 commits, 513 testes, ruff limpo

Com `REVISOR_TESTE_USUARIO=true`, a etapa roda depois da revisão em toda rodada (B5). Com `false` (padrão), o
revisor funciona como em `main`. Todos os testes usam fakes: nada tocou o Jira, o banco nem o ERP de verdade.

| Módulo | O que faz |
|---|---|
| `publicador_teste.py` | publica sem transicionar; anexo binário com limite de 20 MB; evidência só de dentro da pasta da rodada; `publicar_teste_usuario` |
| `credenciais.py` | varredura de vazamento ampliada (zip do trace, senha escapada em JSON/HTML) |
| `config.py` | 15 variáveis novas do teste (banco, contas de teste, Maven). Senha de teste com menos de 6 caracteres é recusada na partida, porque daria falso positivo de vazamento |
| `banco_erp.py` | `BancoErp` (PyMySQL ≥ 1.2, TLS obrigatório): ler a versão, listar e apagar acima de uma versão, com rollback se apagar um número de linhas diferente do listado |
| `migracao.py` | blocos novos da branch em relação à master, colisão de número com a master e checagem de idempotência (o `claude -p` usa o `schema_migracao.json`) |
| `preparar_banco.py` | `banco_preparado` (context manager): reset antes, devolução no `finally`. Se o banco já estava na versão de outra branch, volta só até a versão inicial. |
| `relatorio_qa.py` | relatório final, comentário, veredito do teste, `reprova`, `resultado_completo` (teste incompleto não vira "Aprovado") |
| `config.locais` + `.run/` | rodar pelo PyCharm (`REVISOR_DIR_BASE` absoluto, `revisor.env` em UTF-8, trava de processo único). Veja o README, seção "Rodar pelo PyCharm" |

Planos: `docs/superpowers/plans/2026-12-15-teste-usuario-parte-a.md` (feito) e
`docs/superpowers/plans/2026-12-16-teste-usuario-b4-bancada.md` (B4, feita) e
`docs/superpowers/plans/2026-12-17-teste-usuario-b5-etapa.md` (B5, feita). Spec da Parte B, com o estado de cada
entrega: `docs/superpowers/specs/2026-12-16-teste-usuario-parte-b.md`.

## Parte B: B1–B6 feitas

O plano original é `docs/superpowers/plans/2026-12-15-teste-usuario-parte-b.md`; a spec acima manda quando divergem:

| Task | O que entrega |
|---|---|
| B1 | visor: cada `claude -p` numa janela de console (`stream-json` legível) |
| B2 | prompts do planejador e dos testers, catálogos e kit do tester (Playwright visível, MCP sem `--headless`) |
| B3 | ERP da branch em container (`127.0.0.1:8090`), com erro de infra separado de erro da branch |
| B4 | rodar o planejador e os testers (`bancada.py`, sem publicar): feita |
| B5 | rodada completa ligada ao `Ciclo`, recuperação depois de um Stop ou crash, tabela `testes_usuario`: feita |
| B6 | `scripts/preparar-maquina.ps1`, checagem do ambiente ao iniciar, README: feita |

O primeiro teste real segue o README, seção "Rodar pelo PyCharm", com `REVISOR_SOMBRA=true` e `REVISOR_DEVOLVER=false`.

## Perguntas em aberto (para o Cauã)

1. **Catálogos e contas de teste.** O repo é público, então os catálogos de verificação e o `personas.env`
   (logins de teste) estão fora dele. É preciso decidir onde ficam antes da B2.
2. **Usuário MySQL só de leitura** para os testers. Ainda não foi criado.
3. **Segundo usuário em outra administração,** para testar o isolamento entre administrações.
4. **`settings.xml` do Artifactory na máquina.** O ERP não compila sem ele (`REVISOR_MAVEN_SETTINGS`).

## Decisões tomadas na implementação (vale conferir)

Cada linha traz o que custa se a decisão estiver errada.

1. **A devolução do banco no fim só apaga linhas de versões da branch** (`analise.novas`). Se aparecer acima do
   alvo uma linha de outra versão (outro ERP ligado no mesmo banco), nada é apagado e o comentário avisa para
   corrigir à mão. Se a versão do início não pôde ser lida, nada é apagado. Se errada, o banco fica com linhas da
   branch e precisa de limpeza manual.
2. **Banco começou na versão de outra branch** (acima da master e não entre as novas): no fim, apaga só acima
   da versão inicial. Assim a versão da outra branch não se perde.
3. **Outra branch com o mesmo número de versão da branch testada:** a linha dela é apagada, igual ao reset.
4. **Colisão de número com a master** vira achado no relatório, porque é o erro de numeração mais comum.
5. **Variáveis do Windows** (`SYSTEMROOT` etc.) passam só para o `docker.exe`, que falha sem elas. Elas não
   entram no container.

## Pendências conhecidas

- **Recuperação depois de Stop/crash:** pronta. A etapa de teste reaproveita o teste gravado (`gravado`) e o ciclo
  devolve o banco que uma rodada interrompida deixou (`devolucao_pendente.py`).
- **Melhorias menores adiadas:**
  - `anexar_evidencias` lê o arquivo inteiro na memória (até 20 MB);
  - teste de `ExclusaoDivergente` com menos linhas;
  - a regex de `migracao` também pega `equals` em comentário;
  - duplicações pequenas entre `relatorio_qa` e `publicador`.

## Como rodar os testes nesta máquina (sem Python instalado)

```bash
MSYS_NO_PATHCONV=1 docker run --rm -v "C:/workspace/revisor-ia:/app" -w /app python:3.12 \
  sh -c "pip install -q --root-user-action=ignore -r requirements-dev.txt && python -m pytest -q && ruff check ."
```

Use a imagem `python:3.12` completa: a `slim` não tem git, e 79 testes de base falham sem ele.

## Etapas independentes

| Peça | Onde | O que é |
|---|---|---|
| `Rodada` | `rodada.py` | o que toda etapa recebe: pendente, chamado, preparo da branch, revisão anterior, etapas escolhidas e vereditos das que já rodaram |
| `Veredito` | `rodada.py` | o que toda etapa devolve: `etapa`, `resultado` (o gravado por ela), `reprova`, `completo`, `saida` |
| `fechar` | `decisao.py` | junta os vereditos e devolve a tarefa se alguma etapa reprovou; único lugar que transiciona |
| `aviso_de_devolucao` | `decisao.py` | o texto de devolução que o comentário de uma etapa reprovada mostra |
| `EtapaRevisao` | `etapa_revisao.py` | a revisão como etapa; `gravado(pendente)` reaproveita a revisão de uma rodada retomada |
| `classificar` | `Ciclo(..., classificar=)` | `(config, chamado, preparo) -> etapas`; hoje `etapas_padrao` (revisão e, com a variável ligada, o teste) |
| `agente.py` | | execução do `claude -p` comum a todas as etapas |
| `rodadas` | SQLite | uma linha por rodada fechada, com as etapas e a decisão; é ela que tira a tarefa da fila |

Uma etapa nova (como o teste de usuário, na B5) é um `ExecutorDeEtapa` (`rodada.py`): `(Rodada) -> Veredito` mais o
`gravado(pendente)` obrigatório. Monta-se em `__main__.py` e entra no dicionário de executores passado ao `Ciclo`.
Ela publica o próprio comentário, grava o próprio resultado e nunca chama `decisao.devolver`.
