#!/bin/sh
# A saída da rodada: o proxy da API do Claude e o encaminhamento do MySQL. Se um dos dois morrer, o container
# morre junto (o teste de usuário não segue com metade da saída).
set -eu
: "${BANCO_HOST:?}"
: "${BANCO_PORTA:?}"

tinyproxy -d -c /etc/saida-qa/tinyproxy.conf &
proxy=$!
socat TCP-LISTEN:3306,fork,reuseaddr "TCP:${BANCO_HOST}:${BANCO_PORTA}" &
banco=$!

trap 'kill "$proxy" "$banco" 2>/dev/null; exit 0' TERM INT
# Os dois rodam para sempre: qualquer um que termine é falha. Sem `wait -n`: o do BusyBox não volta quando o
# filho morre por sinal.
while kill -0 "$proxy" 2>/dev/null && kill -0 "$banco" 2>/dev/null; do
  sleep 1
done
kill "$proxy" "$banco" 2>/dev/null || true
exit 1
