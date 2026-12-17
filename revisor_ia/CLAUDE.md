# revisor_ia

## Fluxo de uma rodada

Rodada = um chamado + a data em que ele entrou em teste. `__main__.py` monta os executores das etapas e chama
`Ciclo.executar` a cada 3 minutos.

1. `vigia.py`: JQL pelos chamados que entraram em teste desde o último ciclo bem-sucedido.
2. `ciclo.py`: trava de processo único, retomada, desistência após `TENTATIVAS_POR_CHAMADO` erros; `etapas_padrao`
   é o classificador que escolhe as etapas da rodada.
3. `preparador.py`: clone, branch `feature|bugfix|hotfix/<CHAVE>`, diff (inteiro ou incremental) e worktree.
4. Etapas, cada uma um `ExecutorDeEtapa` (`rodada.py`):
   - `revisao` → `etapa_revisao.py`: `revisor.py` acha, `verificador.py` tenta refutar, `publicador.py` publica.
   - `teste_usuario` → `etapa_teste_usuario.py`: `bancada.py` roda o teste, `PublicacaoDoTeste` publica
     (`publicador_teste.py`) e grava, `arquivar` guarda a suíte e as evidências.
5. `decisao.py`: junta os `Veredito`s e decide se o chamado volta.

## Invariantes

- Só `decisao.fechar` transiciona o chamado. Uma etapa publica o que achou, grava o próprio resultado e devolve um
  `Veredito`; o veredito de outra etapa é contexto, nunca pré-requisito.
- Etapa nova: implemente `ExecutorDeEtapa` (incluindo `gravado`, usado na retomada), acrescente-a em
  `constantes.Etapa` e monte-a em `__main__.py`.
- Todo `claude -p` passa por `agente.py`, com saída validada por um `schema_*.json` deste pacote. Mudou o schema,
  mude junto o prompt que o descreve e o código que lê a saída.
- Texto vindo do chamado ou da branch entra no prompt só depois de `util.neutralizar`.
- O que vai ao Jira passa por `publicador.py` (revisão) ou `publicador_teste.py` (teste de usuário), que conferem
  credenciais com `credenciais.py` antes de publicar e sobem `ComentarioPublico` se o comentário sair público.
- `banco_erp.py`: a única escrita é DELETE em `CF_VERSAO_ERP`.
- `banco_preparado` anota a devolução do banco antes de entregar o preparo e só a apaga depois de devolver: não
  mexa no banco do ERP fora dele.
- `preparador.limpar_config_da_branch` / `copiar_config_do_master` tratam o `CLAUDE.md` e o `.claude/` do
  repositório **revisado**, não os deste projeto.

## Onde fica cada coisa

| Precisa de | Arquivo |
|---|---|
| variável de ambiente, status do Jira, modelo padrão | `config.py` |
| enums (`Etapa`, `ResultadoRevisao`, `ResultadoTeste`, `ResultadoCalibragem`, `Decisao`, `Gravidade`, `Modo`) e limites fixos | `constantes.py` |
| dataclasses compartilhadas (`Chamado`, `Metricas`, `RevisaoAnterior`) | `modelos.py` |
| SQLite: revisões, rodadas, achados, janela do vigia | `banco.py` |
| blocos ADF dos comentários | `adf.py` |
| rodada, vereditos e contrato da etapa (`ExecutorDeEtapa`) | `rodada.py` |
| conferência de credenciais antes de publicar | `credenciais.py` |
| publicar o teste de usuário no chamado | `publicador_teste.py` |
| a revisão como etapa da rodada | `etapa_revisao.py` |
| ERP da branch, saída restrita e repasse do noVNC da rodada | `erp_qa.py`, `saida_qa.py`, `novnc_qa.py` |
| `docker run` e ambiente do tester | `tester_qa.py` |
| log do ERP que pode virar achado | `log_do_erp.py` |
| sessões do teste de usuário (idempotência, planejador, testers) | `sessoes_qa.py` |
| o teste de usuário de uma rodada, sem publicar | `bancada.py` |
| o teste de usuário como etapa da rodada | `etapa_teste_usuario.py` |
| devolução do banco do ERP depois de um crash | `devolucao_pendente.py` |
| CLIs fora do serviço | `calibrar.py`, `relatorio.py` |
