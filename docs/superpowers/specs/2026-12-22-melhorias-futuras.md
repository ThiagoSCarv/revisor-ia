# Melhorias futuras do revisor

Data: 2026-12-22. Status: ideias registradas, nenhuma planejada. Cada uma ganha um plano próprio em
`docs/superpowers/plans/` quando for feita.

As ideias são de 2026-12-21. Os nomes de módulos e tabelas foram conferidos no código depois da refatoração para
objetos.

| Ideia | Situação | Falta decidir |
|---|---|---|
| F1. PDF das alterações na ida para produção | a planejar | status exatos no Jira e qual diff usar depois do merge |
| F2. `code-review-skill` | avaliada: não instalar como está | nada |
| F3. Painel de uso | a planejar | o que conta como "erro pego" e onde avaliar os achados |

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

**Fonte do texto:** o diff da branch e o laudo já gravado em `revisoes.saida_json`. Há dois caminhos:

- uma chamada nova ao Claude, que escreve para o cliente e gasta cota;
- montar o texto só com o que está gravado, sem custo, mas mais pobre e escrito para o time.

**Riscos a tratar:**

- O texto passa pela `ConferenciaDeCredenciais` antes de ser anexado. Como o PDF pode sair da empresa, o serviço
  confere também que ele não tem caminho de arquivo nem trecho do diff.
- O time revisa o PDF antes de enviar ao cliente: o serviço anexa, nunca envia.
- A branch e o chamado são dados hostis: entram no PDF como texto puro, sem link nem marcação interpretada.
- A biblioteca de PDF entra na imagem do orquestrador, não na do agente.
- Num projeto service desk, o anexo não tem a marca "interno" do comentário, e o cliente pode ver o PDF no portal
  antes da revisão do time.
- Fica desligado por padrão, como as outras opções que publicam.

**Em aberto:**

- os nomes exatos dos dois status no Jira;
- qual diff usar quando a branch já foi mesclada no `master` na hora da transição, porque `origin/master...<branch>`
  pode vir vazio.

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

**O quê:** uma página que sobe junto com o serviço e mostra:

- os gastos: custo equivalente e tokens por mês, ao lado do valor da assinatura, que é o que se paga de fato;
- os chamados revisados, por resultado e por modo (completa ou incremental);
- os achados por gravidade, e os graves avaliados como certos ou errados;
- os chamados devolvidos e os limites de uso atingidos.

**Como encaixa:** um segundo serviço no `docker-compose.yml`, o `painel`, com o volume `revisor-dados` montado somente
leitura. Ele não recebe credencial nem o socket do Docker.

Boa parte das consultas já existe e atende o comando `relatorio`: `ResumoDoMes` (`resumo.py`) traz resultados, custo,
tokens e limites do mês, e `Avaliacoes.graves` (`avaliacoes.py`) traz os graves com a avaliação. As devoluções já vêm
nos resultados, como `devolvido` e `devolucao_falhou`. Faltam a divisão por modo e a contagem de achados por gravidade.

**Riscos a tratar:**

- A porta escuta só na rede local, sem exposição à internet.
- Os achados citam código do sistema revisado: a página precisa de acesso restrito.
- O conteúdo dos achados vem de branch hostil: a página escapa tudo o que mostra.
- O painel não pode abrir o banco com `esquema.abrir`, que cria as tabelas e por isso precisa de escrita. Ele abre em
  modo somente leitura.
- O SQLite é lido enquanto o orquestrador grava. Leituras curtas são o primeiro caminho; o modo WAL precisa ser
  testado com o volume somente leitura.
- A máquina do serviço tem pouca memória livre, então o painel precisa ser leve.

**Em aberto:**

- se "erro pego" conta todos os achados ou só os graves avaliados como certos;
- se a avaliação continua no comando `relatorio avaliar` ou ganha um botão na página, o que daria ao painel permissão
  de gravar no banco.
