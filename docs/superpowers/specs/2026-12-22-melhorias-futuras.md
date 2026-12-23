# Melhorias futuras do revisor

Data: 2026-12-22 · Revisão: 2026-12-23 (F1 implementada, F3 em andamento). Status: F1 com os 7 passos prontos, falta o
teste em modo sombra com o Jira e o Claude reais; F2 é ideia registrada e ganha um plano próprio em
`docs/superpowers/plans/` se for feita; F3 tem spec própria, com a primeira fatia no ar.

As ideias são de 2026-12-21. Os nomes de módulos e tabelas foram conferidos no código depois da refatoração para
objetos.

| Ideia | Situação | Falta decidir |
|---|---|---|
| F1. PDF das alterações na ida para produção | implementada, falta o teste em modo sombra | nada |
| F2. `code-review-skill` | avaliada: não instalar como está | nada |
| F3. Painel de uso | no ar com o PostgreSQL; faltam o SQLite na máquina do revisor e a coleta do limite | se o custo dos PDFs entra no gasto do revisor |

## F1. PDF das alterações na ida para produção

**O quê:** quando o chamado passa de "Em Teste/Validação" para "Para Lançar em Produção", o serviço anexa ao chamado
um PDF que explica as alterações feitas.

**Como encaixa:**

- O gatilho é novo. Hoje o `vigia.py` só procura a transição para "Para Lançar em Teste" (`STATUS_TESTE`). Ele passa a
  procurar também a transição para produção, com a mesma janela de tempo e o mesmo changelog.
- A tabela `revisoes` identifica o trabalho feito por chamado e data da transição. O PDF precisa do próprio registro,
  para não ser gerado duas vezes nem se misturar com as revisões.
- O PDF não reprova e nunca devolve o chamado: só publica.

**Leitor:** o time interno, e o PDF pode ser enviado ao cliente. Por isso o texto é escrito para o cliente ler:

- explica o que mudou no uso do sistema: telas, campos, regras e o que o usuário faz de diferente;
- não traz caminho de arquivo, nome de classe, trecho de código, achado da revisão nem roteiro de QA;
- não cita dado nem chamado de outro cliente.

O detalhe técnico continua no anexo `.md` da revisão.

**Decisões (2026-12-23):**

- **Conteúdo:** uma página, com o que mudou, onde fica no sistema e o que o usuário passa a fazer de diferente. Sem
  passo a passo por tela, porque o Claude lê só o código e não vê a tela.
- **Gatilho:** a saída de "Em Teste" ou de "VALIDAÇÃO", que são dois status, para "Para Lançar em Produção". O chamado
  que pula esse status fica sem PDF; o time o move para lá quando quiser um.
- **Fonte do texto:** uma chamada nova ao Claude, com o diff da branch e o chamado. O que está em
  `revisoes.saida_json` foi escrito para o time.
- **Diff:** o mesmo da revisão, porque nessa hora a branch costuma ainda não estar mesclada. Se já estiver,
  `SelecaoDaBranch` recupera o diff pelo commit de merge. Só o merge fast-forward deixa o diff vazio: não há PDF, e
  sai um aviso no chamado.
- **Texto barrado pela conferência:** nada é anexado, sai um aviso no chamado e o resultado fica gravado.
- **Registro:** tabela nova `pdfs`, com chave e data da transição como chave primária. A migração 2 de
  `esquema.py` a cria quando o serviço sobe, e as tabelas atuais não mudam.
- **Liga e desliga:** só `REVISOR_PDF=true` liga.

**Andamento:**

| PR | Passo | Situação |
|---|---|---|
| A | 1. O envio de anexo aceita bytes (`ArquivoMultipart`, `ClienteJira`, `CanalJira`) | feito |
| A | 2. `AnexoPdf` monta o PDF com `fpdf2` | feito |
| B | 3. `Redator`, com o prompt e o schema do texto | feito |
| B | 4. `ConferenciaDoTexto`: credencial, caminho de arquivo e trecho do diff | feito |
| C | 5. Tabela `pdfs` e o objeto que grava e consulta | feito |
| C | 6. O vigia procura também a ida para produção | feito |
| C | 7. `EmissaoDoPdf` no ciclo, `REVISOR_PDF` e README | feito |

**Como ficaram os passos 1 e 2:**

- O tipo do conteúdo sai da extensão do arquivo: `.pdf` vai como `application/pdf`, e o `.md` continua igual, byte a
  byte.
- `TextoDoCliente` (`texto_do_cliente.py`) guarda título, mudanças, onde fica e uso. Sem item de uso, a seção "O que
  você passa a fazer de diferente" não aparece.
- A fonte DejaVu e a licença dela ficam em `revisor_ia/fontes/`, e não na instalação da imagem, para o PDF sair igual
  no PC, no CI e no serviço.
- O arquivo se chama `alteracoes-<CHAVE>.pdf`, sem o commit, porque o cliente pode recebê-lo. Em modo sombra, o nome
  começa com `teste-` e o texto leva a marca de teste.
- O PDF não força uma página: texto longo continua na seguinte. O limite de tamanho fica no schema do passo 3.
- O visual ganhou depois a marca da Safeware: `2026-12-23-visual-do-pdf-design.md`.

**Como ficaram os passos 3 a 7:**

- `schema_texto.json` limita o texto a 4 mudanças e 4 itens de uso, de até 240 caracteres. O maior texto aceito cabe em
  uma página, e um teste confere isso.
- `TextoDoCliente` tira os caracteres invisíveis ao ser criado: a conferência lê o mesmo texto que o PDF mostra.
- "Trecho do diff" é a linha de código inteira, o identificador que aparece no diff (`valorTotal`, `nota_item`) ou o
  nome composto de um arquivo alterado (`NotaFiscalService`). Rótulo de tela que está no diff passa.
- Quando a conferência barra o texto, o trecho achado vai para o log do serviço, e não para o aviso no chamado.
- Só a última ida para produção conta: se ela não partiu de "Em Teste" ou "VALIDAÇÃO", não há PDF.
- Os PDFs saem depois das revisões. Se uma revisão falha, eles ficam para o próximo ciclo; ela desiste na terceira vez.
- O tipo do projeto é conferido antes da busca: em service desk, nada é gerado nem gasto.
- O relatório `mes` ainda não soma o custo dos PDFs.

**Riscos a tratar:**

- O texto passa pela `ConferenciaDeCredenciais` antes de ser anexado. Como o PDF pode sair da empresa, o serviço
  confere também que ele não tem caminho de arquivo nem trecho do diff.
- O time revisa o PDF antes de enviar ao cliente: o serviço anexa, nunca envia.
- A branch e o chamado são dados hostis: entram no PDF como texto puro, sem link nem marcação interpretada.
- A biblioteca de PDF entra na imagem do orquestrador, não na do agente.
- Num projeto service desk, o anexo não tem a marca "interno" do comentário, e o cliente pode ver o PDF no portal
  antes da revisão do time. Nesse tipo de projeto o serviço não anexa.
- A chamada extra gasta cota: o custo fica em `pdfs`, e o limite de uso interrompe o ciclo como na revisão.

## F2. Viabilidade da `code-review-skill`

Repositório: https://github.com/awesome-skills/code-review-skill. Avaliada em 2026-12-21, licença MIT.

**Conclusão:** não instalar a skill como está. Vale adaptar trechos dos guias, com a atribuição que a MIT pede, e só
depois que a calibragem mostrar que fazem falta.

| Ponto | Skill | Revisor | Efeito |
|---|---|---|---|
| Ferramentas | `Bash` e `WebFetch` | só `Read`, `Grep` e `Glob` | pede o que o isolamento proíbe |
| Saída | texto livre com `[blocking]`, `[important]` e `[nit]` | JSON validado contra schema, com `grave`, `medio` e `baixo` | conflita com o schema e com o rebaixamento |
| Sinal | revisão ampla: qualidade, arquitetura, *nits*, elogios | só achados de alto sinal | traz de volta ruído tirado de propósito |
| Cobertura | guias por linguagem e framework | a stack do sistema revisado só coincide em parte | poucos guias se aplicam direto |
| Cota | guias de cerca de 300 a 580 linhas | cada leitura entra no contexto dos passos seguintes | cada guia lido aumenta o custo da revisão |

**O que dá para aproveitar:** os checklists de SQL injection
(`reference/cross-cutting/sql-injection-prevention.md`) e de consultas N+1, reescritos em português como regra em
`.claude/rules/` do repositório revisado. O agente já carrega essas regras, e elas também valem para os devs.

**Fica de fora:** o `scripts/pr-analyzer.py`. O agente não roda `Bash`, e o orquestrador já calcula o tamanho do diff.

**Como medir:** rodar a calibragem com e sem os trechos, e comparar os graves certos e o custo equivalente.

## F3. Painel de uso

A ideia virou o pacote `painel/`. As decisões, as contas e o andamento ficam na spec dele,
[`2026-12-22-dashboard-design.md`](2026-12-22-dashboard-design.md); o uso, na seção "Painel" do `README.md`. Aqui fica
só a comparação com a ideia original.

**Andamento:**

| Fatia | Situação |
|---|---|
| 0. Protótipo e teste da leitura do limite | feita |
| 1. Painel lendo o PostgreSQL ([plano](../plans/2026-12-23-dashboard-painel.md)) | feita, no ar |
| 2. SQLite na máquina do revisor, com serviço no `docker compose` | a fazer |
| 3. Gravar o limite semanal e o resumo do chamado ([plano](../plans/2026-12-22-dashboard-fatia-1-coleta.md)) | a fazer |

**Ideia original e o que o painel mostra:**

| Ideia | No painel |
|---|---|
| Custo e tokens por mês, ao lado da assinatura | trocado pelo gasto estimado em % do limite semanal |
| Chamados por resultado e por modo | cada revisão da semana na lista, com o resultado e o modo; sem total por modo |
| Achados por gravidade | feito, com a média por tarefa |
| Graves avaliados como certos ou errados | não mostra; continua no comando `relatorio` |
| Chamados devolvidos | aparecem no resultado de cada revisão |
| Limites de uso atingidos | não mostra; continua no relatório `mes` |

**O que estava em aberto:**

- **"Erro pego":** o painel conta todas as issues distintas da semana (chave, arquivo e problema), e não só os graves
  avaliados como certos.
- **Avaliação:** continua no comando `relatorio avaliar`. O painel só lê o banco.

**Riscos:**

| Risco | Situação |
|---|---|
| Página aberta para fora | tratado: escuta só em `127.0.0.1` e recusa outro `Host` |
| Texto hostil dos achados | tratado: entra na página como texto, nunca como HTML |
| Escrita no banco | tratado: conexão somente leitura, e o painel não importa `revisor_ia` |
| SQLite lido enquanto o serviço grava, com o volume somente leitura | a testar na fatia 2 |
| Pouca memória na máquina do serviço | a medir na fatia 2 |

**Pontos novos, da junção com a F1:**

- O painel lê só a tabela `revisoes`. O custo dos PDFs fica em `pdfs`, então não entra no gasto do revisor; com o total
  da conta medido, ele aparece em "Outros usos". **A decidir:** somar esse custo, no painel e no relatório `mes`.
- A spec e o plano da fatia 3 foram escritos quando `esquema.py` tinha a constante `ESQUEMA`. As tabelas novas dela
  entram agora como uma migração no fim de `MIGRACOES`.
