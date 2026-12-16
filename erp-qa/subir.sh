#!/usr/bin/env bash
# Sobe o ERP da branch dentro do container revisor-erp-<rodada>.
# A fonte chega só para leitura em /fonte e é copiada para /erp: o build não escreve na worktree do host.
# DB_URL, DB_USER e DB_PASS chegam pelo ambiente (docker run -e NOME) e só viram -D aqui, no java.
# Nada aqui imprime o ambiente.
set -euo pipefail

: "${DB_URL:?DB_URL ausente}" "${DB_USER:?DB_USER ausente}" "${DB_PASS:?DB_PASS ausente}"
export AMBIENTE_DESENVOLVIMENTO=true RODAR_SCHEDULE=false

mkdir -p /erp
tar -C /fonte --exclude=.git -cf - . | tar -C /erp --no-same-owner -xf -
cd /erp

mvn -B -q compile dependency:build-classpath -Dmdep.outputFile=cp.txt -DskipTests -Dskip.angular.build=true \
    -s /run/erp-qa/settings.xml
(cd src/angular && npm ci && npm run build:prod)

exec java -Dfile.encoding=UTF-8 \
    -DAMBIENTE_DESENVOLVIMENTO=true -DRODAR_SCHEDULE=false \
    -DDB_URL="$DB_URL" -DDB_USER="$DB_USER" -DDB_PASS="$DB_PASS" \
    -DDB_DRIVER=com.mysql.cj.jdbc.Driver -DDB_DIALECT=org.hibernate.dialect.MySQL8Dialect \
    -cp "target/classes:$(cat cp.txt)" br.com.controlese.jetty.StartApp
