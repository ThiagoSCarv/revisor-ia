#!/bin/sh
# Sessão vazia para o MCP do Playwright (--storage-state): o tester a troca pela sessão logada.
set -eu
# O host (outro usuário) arquiva e apaga o que o tester grava em /rodada.
umask 0000
printf '{"cookies":[],"origins":[]}' >/tmp/sessao.json
exec /opt/tester/subir-tela.sh claude "$@"
