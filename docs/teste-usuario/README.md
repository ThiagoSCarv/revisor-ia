# Teste de usuário — estado em 16/12

Passagem para o Thiago. Branch `feature/teste-usuario`, a partir de `main` (`af17784`).

## O que é

Hoje o revisor faz a revisão de código quando a tarefa chega em **Para Lançar em Teste**. A ideia é, na mesma
rodada, **testar a tarefa como um usuário real** e publicar um relatório só no Jira, com prints, vídeo e
arquivo:linha. Ainda na mesma rodada, o revisor decide se devolve a tarefa. Motivo: hoje quem testa é o
suporte, e as features grandes ficam paradas na VALIDAÇÃO por medo de regressão (permissões, coisas que já
funcionavam).

Fluxo de uma rodada, uma tarefa por vez:

1. **Revisão de código.** É a de hoje, mas a devolução fica adiada até o fim (`adiar_devolucao`).
2. **Preparar o banco de dev.** Se a branch acrescenta blocos ao `AtualizarErp`, o revisor apaga de
   `CF_VERSAO_ERP` as linhas acima da versão da master. Assim os blocos da branch rodam quando o ERP sobe.
   Ele só exclui linhas, nunca insere versão antiga e nunca roda DDL. No fim da rodada, apaga de novo as linhas
   que a própria rodada criou, para o banco voltar ao estado em que estava.
3. **Subir o ERP da branch** num container publicado só em `127.0.0.1:8090`.
4. **Três agentes, em sequência,** que se comunicam por arquivos `.md` na pasta da rodada:
   - **Planejador** (só leitura): monta o plano a partir do diff e dos catálogos de verificação.
   - **Tester admin**: testa tudo como admin e, no fim, ajusta as permissões do perfil de teste.
   - **Tester permissões**: entra com a conta de teste e confere o que ela pode e o que não pode fazer.
5. **Fechamento:** relatório + anexos no Jira. A decisão de devolver é tomada só aqui.

O Cauã quer rodar pelo PyCharm, numa máquina Windows dedicada. Ele quer ver o navegador do teste aberto no
monitor e uma janela de terminal para cada sessão do Claude.

## Pronto (Parte A): 26 commits, 513 testes, ruff limpo

Nada disso está ligado no ciclo ainda. Com `REVISOR_TESTE_USUARIO=false` (padrão), o revisor funciona como em
`main`. Todos os testes usam fakes: nada tocou o Jira, o banco nem o ERP de verdade.

| Módulo | O que faz |
|---|---|
| `publicador.py` | devolução adiada (`GRAVE_ADIADO`); anexo binário com limite de 20 MB; evidência só de dentro da pasta da rodada; `publicar_teste_usuario`; varredura de vazamento ampliada (zip do trace, senha escapada em JSON/HTML) |
| `config.py` | 15 variáveis novas do teste (banco, contas de teste, Maven). Senha de teste com menos de 6 caracteres é recusada na partida, porque daria falso positivo de vazamento |
| `banco_erp.py` | `BancoErp` (PyMySQL ≥ 1.2, TLS obrigatório): ler a versão, listar e apagar acima de uma versão, com rollback se apagar um número de linhas diferente do listado |
| `migracao.py` | blocos novos da branch em relação à master, colisão de número com a master e checagem de idempotência (o `claude -p` usa o `schema_migracao.json`) |
| `preparar_banco.py` | `banco_preparado` (context manager): reset antes, devolução no `finally`. Se o banco já estava na versão de outra branch, volta só até a versão inicial. |
| `relatorio_qa.py` | relatório final, comentário, veredito, `deve_devolver`, `resultado_completo` (teste incompleto não vira "Aprovado") |
| `config.locais` + `.run/` | rodar pelo PyCharm (`REVISOR_DIR_BASE` absoluto, `revisor.env` em UTF-8, trava de processo único). Veja o README, seção "Rodar pelo PyCharm" |

Planos: `docs/superpowers/plans/2026-12-15-teste-usuario-parte-a.md` (feito) e `...-parte-b.md` (a fazer).

## Falta (Parte B): cerca de 2 a 3 dias

Está tudo em `docs/superpowers/plans/2026-12-15-teste-usuario-parte-b.md`:

| Task | O que entrega |
|---|---|
| B1 | visor: cada `claude -p` numa janela de console (`stream-json` legível) |
| B2 | prompts do planejador e dos testers, catálogos e kit do tester (Playwright visível, MCP sem `--headless`) |
| B3 | ERP da branch em container (`127.0.0.1:8090`), com erro de infra separado de erro da branch |
| B4 | rodar o planejador e os testers |
| B5 | rodada completa ligada ao `Ciclo`, recuperação depois de um Stop ou crash, tabela `testes_usuario` |
| B6 | `scripts/preparar-maquina.ps1`, checagem do ambiente ao iniciar, README |

Nada roda de verdade até a B6. O primeiro teste real é com `REVISOR_SOMBRA=true` e `REVISOR_DEVOLVER=false`.

## Perguntas em aberto (para o Cauã)

1. **Catálogos e contas de teste.** O repo é público, então os catálogos de verificação e o `personas.env`
   (logins de teste) estão fora dele. É preciso decidir onde ficam antes da B2.
2. **Usuário MySQL só de leitura** para os testers. Ainda não foi criado.
3. **Segundo usuário em outra administração,** para testar o isolamento entre administrações.
4. **`settings.xml` do Artifactory na máquina.** O ERP não compila sem ele (`REVISOR_MAVEN_SETTINGS`).

## Decisões tomadas na implementação (vale conferir)

Cada linha traz o que custa se a decisão estiver errada.

1. **A devolução do banco no fim é decidida pela versão vista no fim:** apaga se ela está entre as novas da
   branch, ou acima da master quando o banco começou na master ou abaixo dela. Se errada, apaga linhas que o
   próprio boot criou.
2. **Banco começou na versão de outra branch** (acima da master e não entre as novas): no fim, apaga só acima
   da versão inicial. Assim a versão da outra branch não se perde.
3. **Outra branch com o mesmo número de versão da branch testada:** a linha dela é apagada, igual ao reset.
4. **Colisão de número com a master** vira achado no relatório, porque é o erro de numeração mais comum.
5. **Variáveis do Windows** (`SYSTEMROOT` etc.) passam só para o `docker.exe`, que falha sem elas. Elas não
   entram no container.

## Pendências conhecidas

- **Endurecer na B5:** se a leitura da versão inicial falhar e a versão final estiver entre as novas, o fim
  ainda apaga acima da master. Está descrito no plano B, com o teste a escrever.
- **Recuperação depois de Stop/crash:** hoje `ja_revisado` marcaria a tarefa como feita. A B5 passa a contar a
  rodada só quando existe a linha em `testes_usuario`.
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
