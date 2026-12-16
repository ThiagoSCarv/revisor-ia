#!/bin/sh
# Sessão vazia para o MCP do Playwright (--storage-state): o tester a troca pela sessão logada.
set -eu
printf '{"cookies":[],"origins":[]}' >/tmp/sessao.json
exec /opt/tester/subir-tela.sh claude "$@"
