# tests

Os testes rodam sem rede: Jira, Docker, Claude e o banco do ERP são fakes; o git é real, em repositórios
temporários.

## Peças do `conftest.py`

| Para | Use |
|---|---|
| configuração | `config_teste(**campos)`: parte de `CONFIG_PADRAO` (ligado, devolve, sem sombra) |
| Jira | `FakeJira`: grava comentários, anexos e transições; atributos `erro_*` / `falha_*` simulam falhas |
| repositório revisado | `RepoTeste(tmp_path)`: origem com `master`, clone e `Git`; já traz `CLAUDE.md` e `.claude/` de master |
| saída de agente | `saida(...)`, `achado(...)`, `resultado_cli(...)` (JSON final do `claude -p`) |
| execução do agente | `ExecutarFalso(*respostas)` no lugar do subprocess; `RevisarFalso` e `VerificarFalso` no lugar das etapas |
| leitura do que foi publicado | `textos_dos_comentarios(jira)` |
| settings.xml do Maven | `SETTINGS_MAVEN_TESTE` (já em `CONFIG_PADRAO`; senha `maven-segredo-1`) |
| bancada do teste de usuário | `BancadaFalsa(teste, erro)` no lugar de `Bancada` |

Duas fixtures `autouse` isolam todo teste: `git_isolado` (sem config global do git) e `locais_do_container`
(sem `REVISOR_DIR_BASE`, `.env` vazio). O banco do ERP é sqlite em memória (`test_banco_erp.py`).

## Como escrever

- Um `tests/test_<módulo>.py` por módulo de `revisor_ia/`.
- Teste o comportamento observável: o que foi comentado, anexado, transicionado ou gravado no `Banco`.
- Falha nova de Jira, Docker ou Claude: estenda o fake do `conftest.py` em vez de criar outro no arquivo de teste.
- Credencial nos testes vem de `CONFIG_PADRAO` (`*-segredo-*`), para que a conferência de vazamento tenha o que
  achar.
