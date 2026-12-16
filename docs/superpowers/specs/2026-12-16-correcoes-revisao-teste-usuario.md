# Correções da revisão de código da Parte A do teste de usuário

Data: 16/12/2026. Branch: `feature/teste-usuario`.

A revisão de código da Parte A (`github/main...feature/teste-usuario`) achou 5 problemas importantes. Esta spec
os divide em **dois planos independentes**, um para cada área:

| Plano | Área | Achados | Arquivos principais | Estado |
|---|---|---|---|---|
| **Plano 1** | Banco de dev | 1, 2 (+ endurecimento herdado do plano B) | `preparar_banco.py`, `banco_erp.py` | **feito em 16/12** (`66c415e..fb6e5b0`) |
| **Plano 2** | Fluxo e memória | 3, 4, 5 | `migracao.py`, `publicador.py`, plano B (B5) | **feito em 16/12** (`4e4ea5e..71c5f36`) |

Os dois planos não dependem um do outro e podem ser feitos em qualquer ordem. O Plano 1 vem primeiro porque
mexe no banco de dev compartilhado, onde um erro apaga dado de outra pessoa.

Regras que valem para os dois:
- Teste que falha antes da correção (TDD), com fakes. Nada toca o Jira, o banco ou o ERP de verdade.
- `python -m pytest -q` e `ruff check .` limpos no fim de cada plano.
- Com `REVISOR_TESTE_USUARIO=false`, o comportamento continua igual ao de `main`.

---

## Plano 1: banco de dev

> **Feito em 16/12.** Plano: `docs/superpowers/plans/2026-12-16-correcoes-banco-de-dev.md`. Os 7 commits estão
> na tabela "O que foi feito" no fim desta seção. São 528 testes (eram 513) e o ruff está limpo. Cada task passou
> por revisão de código, e houve uma revisão final do conjunto. O texto abaixo é a especificação original. As
> diferenças entre ela e o que foi entregue estão em "Diferenças em relação à spec".

### 1.1 Falha no reset não pode derrubar a rodada

**Onde:** `revisor_ia/preparar_banco.py:169` (`_resetar`).

**Hoje:** `_resetar` só captura `SemLinhaDaMaster`. Qualquer outro erro do `excluir_acima_de(master)`
(`pymysql.OperationalError`, timeout, `ExclusaoDivergente`) sai de `banco_preparado` antes do `yield`. Com isso,
`_ler_versao_inicial` não roda e o `finally` que devolve o banco nunca é alcançado. A rodada termina sem
relatório, sem comentário e sem registro do motivo.

**Comportamento pedido:**
- Um erro `Exception` no reset vira um achado em `preparo.achados`, com o nome do erro. Exemplo de texto:
  "O reset do banco do ERP para a versão da master ({master}) falhou ({NomeDoErro}), por isso o banco não foi
  resetado antes de subir a branch."
- Depois do achado, o fluxo segue igual ao caminho sem reset: `preparo.resetou` fica `False`,
  `_ler_versao_inicial` roda e o `finally` com `_devolver` continua valendo.
- `BaseException` que não é `Exception` (Ctrl-C) continua subindo, sem virar achado.
- O `excluir_acima_de` já faz rollback quando falha (`ExclusaoDivergente`) ou quando a conexão cai antes do
  commit. Por isso, depois de um reset que falhou, o banco ainda está como estava.

**Testes:**
- O reset sobe `OperationalError`: o resultado tem o achado, `resetou=False`, `_ler_versao_inicial` foi chamado
  e o corpo do `with` roda.
- O reset sobe `ExclusaoDivergente`: mesmo resultado.
- O reset sobe `KeyboardInterrupt`: o erro sai de `banco_preparado` e nenhum achado é gravado.

### 1.2 A devolução no fim só apaga versões desta branch

**Onde:** `revisor_ia/preparar_banco.py:92` (`_alvo_da_devolucao`), `:104` (`_da_rodada`) e
`revisor_ia/banco_erp.py:61` (`excluir_acima_de`).

**Hoje:** depois do reset, `versao_inicial` é a da master. `_da_rodada` trata qualquer versão acima da master no
fim como desta branch, mesmo fora de `analise.novas`. O banco de dev é compartilhado. Se o ERP de outra pessoa
migrar o banco enquanto o teste roda, o fim apaga as linhas dessa pessoa.

Exemplo: o reset volta o banco para 206.9. Durante a hora do teste, outro ERP migra o banco para 207.3. No fim,
`atual=207.3`, `_da_rodada` devolve `True` e as linhas 207.x da outra pessoa são apagadas.

**Regra nova:** o boot do ERP da branch só cria linhas com versões de `analise.novas`. Logo, toda linha acima do
alvo com versão fora de `novas` é de outra pessoa. **A devolução no fim só apaga se todas as linhas acima do
alvo forem de versões em `analise.novas`.** Se aparecer uma linha de fora, não apaga nada e avisa.

A regra vale para os dois alvos: a master e a versão inicial de outra branch (`_de_outra_branch`).

**Comportamento pedido:**
- `BancoErp.excluir_acima_de(versao, permitidas: set[str] | None = None)`: com `permitidas`, as linhas são
  listadas e conferidas **na mesma transação** do DELETE. Se alguma tiver versão fora de `permitidas`, ele faz
  rollback e sobe uma exceção nova, `VersaoAlheia`, com as versões de fora. Com `permitidas=None`, o
  comportamento é o de hoje, usado pelo reset do início.
- `_devolver` chama `excluir_acima_de(alvo, permitidas=set(analise.novas))`.
- Com `VersaoAlheia`, `falha_ao_devolver` recebe uma mensagem nova, `MSG_VERSAO_ALHEIA`, que diz:
  - que o banco não foi devolvido;
  - quais versões de outra pessoa apareceram durante o teste;
  - como limpar à mão só as linhas desta branch.
- `_da_rodada` pode ficar mais simples: a decisão "é desta branch" passa a ser a conferência de `permitidas`.
- A "Decisão 1" de `docs/teste-usuario/README.md` muda: no README, trocar a regra antiga pela regra nova.

**Testes:**
- Reset feito, fim com linhas 207.0 e 207.1, as duas em `novas`: as duas são apagadas.
- Reset feito, fim com 207.0 (de `novas`) e 207.3 (de fora): nada é apagado, `falha_ao_devolver` cita 207.3
  e o fake confirma o rollback.
- Banco começou em outra branch: vale a mesma regra acima da versão inicial.
- `excluir_acima_de` com `permitidas`: a conferência e o DELETE usam o mesmo cursor ou transação.

### 1.3 Leitura inicial falhou: não apagar no fim

O plano B (Task 5, "Endurecer") descreve este item. Ele passa para este plano porque mexe na mesma função
(`_alvo_da_devolucao`). **Tire o item do plano B.**

**Hoje:** se `versao_inicial` é `None` porque a leitura falhou e o fim está numa versão de `novas`, o fim apaga
tudo acima da master.

**Comportamento pedido:** com `versao_inicial is None` e sem reset, o fim não apaga. Ele grava em
`falha_ao_devolver` que não dá para saber em que versão o banco começou.

**Teste:** a leitura inicial falha e o fim está numa versão de `novas`: nada é apagado e `falha_ao_devolver`
fica preenchido.

### Pronto quando

- Nenhum erro do reset sai de `banco_preparado`, exceto Ctrl-C.
- Nenhum caminho do fim apaga uma linha com versão fora de `analise.novas`.
- O README do teste de usuário traz a regra nova, e o plano B não traz mais o item 1.3.

Os três critérios foram atendidos.

### O que foi feito

| Commit | Item | Entrega |
|---|---|---|
| `66c415e` | 1.1 | `_resetar` captura `Exception`, grava o achado `MSG_RESET_FALHOU` e segue sem reset |
| `28ffdef` | 1.2 | `BancoErp.excluir_acima_de(versao, permitidas=None)` e a exceção `VersaoAlheia` |
| `bb6f6fb` | 1.2 | com `permitidas`, o DELETE fica no intervalo de ids listado (veja "Diferenças em relação à spec") |
| `6dffde1` | 1.2 | `_devolver` passa `permitidas=set(analise.novas)`; `_da_rodada` saiu; `MSG_VERSAO_ALHEIA` |
| `5b4c23c` | 1.3 | `_sem_versao_inicial`: com a versão inicial desconhecida, o fim nunca apaga; `MSG_INICIO_DESCONHECIDO` |
| `25ca96b` | docs | README (Decisão 1 e pendências) e plano B sem o item "Endurecer" |
| `fb6e5b0` | 1.2 | o texto de `MSG_VERSAO_ALHEIA` deixa de supor que a versão alheia apareceu na rodada; teste do caso |

### Diferenças em relação à spec

1. **O DELETE com `permitidas` fica no intervalo listado** (`ID_VERSAO_ERP > master AND <= último id listado`).
   - **Motivo:** a revisão da Task 2 achou uma brecha. A conferência compara a contagem de linhas, não as linhas
     em si. Se outra sessão apaga uma linha já listada e grava outra entre a listagem e o DELETE, a contagem
     continua batendo e a linha nova, que não foi conferida, seria apagada.
   - **Comportamento novo:**
     - Uma linha gravada depois da listagem fica no banco.
     - Se uma linha listada some, a contagem diverge: sobe `ExclusaoDivergente` e nada é apagado.
     - Sem `permitidas` (o reset inicial), o DELETE continua sem limite.
2. **`MSG_VERSAO_ALHEIA` tem texto neutro.** Ele diz "acima da última linha com VERSAO = '{alvo}' há versões que
   não são desta branch, de outro ERP ligado no mesmo banco ou de uma rodada anterior". Motivo: a versão de fora
   pode já estar no banco antes de a rodada começar. Exemplo: uma rodada anterior desta branch rodou por cima da
   versão de outra branch.
3. **Ajustes de texto em `_resetar`,** pedidos pela revisão da Task 1:
   - `MSG_RESET_FALHOU` reaproveita a constante `SEM_RESET`.
   - A docstring deixa de prometer que o banco está intacto depois de um reset que falhou. Um commit que cai no
     meio pode ter apagado linhas, e por isso a versão é lida de novo.
4. **Testes além dos pedidos na spec:**
   - uma linha gravada depois da listagem fica no banco;
   - uma linha trocada entre a listagem e o DELETE faz tudo ser desfeito;
   - leitura inicial falhando com o fim na master não gera aviso;
   - banco começando numa versão desta branch gravada por cima de outra branch: a outra não é apagada.

### Riscos menores que ficaram (revisão final, sem correção)

1. **Linhas da branch podem ficar no banco sem aviso.**
   - **Quando:** outro ERP grava, por cima das linhas da branch, uma linha com versão igual ou menor que a da
     master, ou igual à versão inicial de outra branch.
   - **O que acontece:** `_alvo_da_devolucao` olha só a última linha, devolve `None`, e as linhas da branch ficam
     no banco sem `falha_ao_devolver`.
   - **Por que não foi corrigido:** nenhuma linha é apagada sem conferência, e o código anterior se comportava
     igual.
   - **Correção possível:** quando o alvo for `None`, listar as linhas acima do alvo e avisar se alguma estiver em
     `novas`.
2. **Ctrl-C durante o reset ou a leitura inicial** sai de `banco_preparado` antes do `try/finally`, e a limpeza
   do fim não roda. Isso é seguro: o reset ou é desfeito ou é gravado inteiro, e o ERP da branch ainda não subiu.

---

## Plano 2: fluxo e memória

> **Feito em 16/12.** Sem plano à parte: as tasks saíram direto desta spec. São 536 testes (eram 528) e o ruff
> está limpo. Cada task passou por revisão de spec e de qualidade, e houve uma revisão final do conjunto. O que
> foi entregue e as diferenças em relação à spec estão em "O que foi feito (Plano 2)", no fim desta seção.

### 2.1 Numeração do AtualizarErp: depois de 206.9 vem 207.0

**Decisão (16/12):** a versão seguinte a 206.9 é **207.0**. O `proxima()` de `revisor_ia/migracao.py:73` já
está certo: o código não muda, e uma branch que escreve 206.10 recebe um problema de sequência de propósito.

**Onde está o erro:** a docstring de `acima_de` (`revisor_ia/migracao.py:62`) cita "206.10 > 206.9" como se
fosse uma versão válida.

**Comportamento pedido:**
- Corrigir a docstring de `acima_de`: a ordem é numérica, por (maior, menor). O menor vai de 0 a 9, e depois de
  X.9 vem X+1.0.
- Teste que fixa a regra: master em 206.9 e branch com `atualizarVersao("206.10")` geram um problema que cita
  207.0 como esperada.
- Com esse problema, o reset é pulado, como já acontece. O achado aparece no relatório.

### 2.2 Tarefa com achado grave não pode ficar presa em teste

**Onde:** `revisor_ia/publicador.py:425` (`GRAVE_ADIADO`) e o plano B, Task 5 (`processar` e recuperação).

**Hoje:** `publicar_revisao(adiar_devolucao=True)` devolve `GRAVE_ADIADO` sem devolver a tarefa. O comentário
publicado diz que a decisão sai depois do teste. A devolução fica a cargo de `publicar_teste_usuario`, via
`deve_devolver`, que já considera o grave da revisão. Se a rodada não chegar a `publicar_teste_usuario` (erro no
Docker, banco fora do ar, crash, Stop do PyCharm e as tentativas acabam), ninguém devolve a tarefa.

Ainda não acontece porque nada passa `adiar_devolucao=True` hoje. **Este item precisa estar pronto antes de a
B5 ligar o adiamento.**

**Comportamento pedido (entra na B5):**
- Toda rodada com revisão `GRAVE_ADIADO` termina de um destes dois jeitos:
  - `publicar_teste_usuario` roda e decide a devolução (caminho normal);
  - um fallback chama `_devolver_ou_avisar(jira, ctx, Resultado.DEVOLVIDO)` e posta um comentário curto
    explicando que o teste não terminou e que a tarefa voltou pela revisão de código.
- O fallback dispara quando a rodada desiste da tarefa: `INFRA` na última tentativa (`TENTATIVAS_POR_CHAMADO`)
  ou erro inesperado na última tentativa.
- Em erro com nova tentativa prevista, o fallback não dispara. A tarefa continua pendente e a revisão gravada é
  reaproveitada, como o plano B já descreve.
- `LimiteUso` não conta como desistência: a tarefa fica pendente.
- O fallback respeita `config.devolver` e `ctx.sombra`, como `publicar_revisao`.

**Testes (no `test_ciclo.py` da B5):**
- Revisão grave com adiamento, tester sobe `Infra` em todas as tentativas: na última, a tarefa é devolvida e o
  comentário de fallback é postado.
- A mesma situação, mas não é a última tentativa: nada é devolvido.
- Com `REVISOR_SOMBRA=true` ou `REVISOR_DEVOLVER=false`: o fallback não devolve.

### 2.3 Varredura de vazamento sem estourar a memória

**Onde:** `revisor_ia/publicador.py:448` (`_texto_do_zip`), `:294` (`credencial_vazada`) e `:514`
(`publicar_teste_usuario`).

**Hoje:**
- `_texto_do_zip` decodifica **todos** os membros do zip, inclusive os prints, numa string só, até 200 MB
  declarados.
- `publicar_teste_usuario` junta o texto de todas as evidências numa só estrutura.
- `credencial_vazada` faz uma segunda cópia sem espaços e procura cerca de 15 variantes de cada credencial nas
  duas cópias.

Dois `trace.zip` de 15 MB que descompactam para 180 MB cada passam de 1 GB e podem derrubar o orquestrador no
meio da publicação, com evidência anexada pela metade e sem comentário.

**Comportamento pedido:**
- A conferência roda **por membro do zip e por evidência**, nunca sobre o texto de todas juntas. Cada pedaço é
  conferido e descartado antes do próximo.
- Membros de imagem e vídeo dentro do zip (`.png`, `.jpg`, `.jpeg`, `.webp`, `.webm`) são pulados: não têm texto
  a conferir.
- Os limites atuais continuam: 20 MB por anexo e 200 MB declarados por zip. Passou do limite, a evidência é
  recusada (falha fechada).
- O resultado continua o mesmo: uma credencial em qualquer evidência descarta a publicação inteira
  (`Resultado.CREDENCIAL`) em `publicar_teste_usuario` e recusa a evidência em `evidencias_publicaveis`.
- O relatório e o comentário continuam sendo conferidos como hoje.
- Uma credencial dividida entre dois membros do zip não é procurada: cada membro é um arquivo separado do trace.

**Testes:**
- Um zip com um print grande e um `.trace` com a senha: a senha é achada, e o print não é decodificado (o fake
  conta as leituras).
- Duas evidências, uma delas com a senha: o resultado é `CREDENCIAL`, como hoje.
- Os testes atuais de vazamento (JSON, HTML, base64, hex) continuam passando sem mudança.

### Pronto quando

- A docstring de `acima_de` fala em 207.0, e existe um teste que fixa a regra.
- O plano B (Task 5) tem o fallback do 2.2 nos passos e nos testes.
- Nenhuma função junta o texto de todas as evidências numa só string.

Os três critérios foram atendidos.

### O que foi feito (Plano 2)

| Commit | Item | Entrega |
|---|---|---|
| `4e4ea5e` | 2.2 | plano B, Task 5: fallback do `GRAVE_ADIADO` (passos, Step 1b, Review Focus 6) |
| `5acb4fd` | 2.1 | docstring de `acima_de` e teste: 206.9 → 207.0, e 206.10 vira problema de sequência |
| `7227be0` | 2.3 | vazamento conferido por evidência e por membro do zip; mídia dentro do zip não é lida |
| `4a22190` | 2.3 | teste do zip bomb; riscos aceitos registrados na docstring de `_credencial_no_zip` |
| `71c5f36` | 2.1, 2.2 | docstring cita 207.0; plano B corrigido pela revisão final (veja abaixo) |

### Diferenças em relação à spec (Plano 2)

1. **2.2, `_falha_local` muda também sem grave.** A revisão final achou um problema: com o teste ligado, a última
   tentativa gravaria `ERRO_REPETIDO` em `revisoes` por cima da revisão já gravada. A tabela tem `UNIQUE`, então
   o `INSERT` estoura `IntegrityError` e derruba o ciclo.
   - Com a correção, a última tentativa grava em `testes_usuario`.
   - Ela só grava em `revisoes` se a revisão nem chegou a ser gravada.
   - A ordem fica fixa: devolver, gravar, comentar.
   - `devolver_sem_teste` só devolve. O texto do comentário depende do resultado da devolução.
2. **2.3, um zip com credencial num membro anterior a um membro corrompido dá `CREDENCIAL`**, porque a leitura sai
   no primeiro achado. Antes esse zip era tratado como ilegível e a publicação seguia sem ele. Nos dois casos o
   zip não vai ao Jira.

### Riscos menores que ficaram (Plano 2, sem correção)

1. **Membro de texto com nome de mídia** (`x.png` com texto dentro) não é conferido.
   - **Por que não foi corrigido:** os zips vêm do Playwright do próprio sistema, que dá extensão aos recursos
     pelo content-type.
   - **Correção possível:** conferir a assinatura dos primeiros bytes.
2. **Pico de memória de um membro grande:** um `.trace` de até 200 MB declarados vira bytes, texto e uma cópia
   sem espaços, perto de 600 MB juntos.
   - **Correção possível:** um limite por membro de texto menor que o do zip.
3. **Credencial na fronteira entre duas evidências ou dois membros** não é mais achada. A spec aceita isso.
