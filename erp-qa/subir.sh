#!/usr/bin/env bash
# Sobe o ERP da branch dentro do container revisor-erp-<rodada>.
# A fonte chega só para leitura em /fonte e é copiada para /erp: o build não escreve na worktree do host.
# DB_URL, DB_USER e DB_PASS chegam pelo ambiente (docker run -e NOME) e viram -D num argfile só do root
# (umask 077), lido pelo java com @arquivo: a senha nunca aparece na linha de comando, que o ps do host vê.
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

# Entre aspas no argfile, o java lê \ como escape: barra e aspas do valor vão escapadas. As trocas usam padrão e
# substituto entre aspas, literais em qualquer bash 5.
entre_aspas() {
    local barra='\' barra_escapada='\\' aspas='"' aspas_escapadas='\"'
    local valor=${1//"$barra"/"$barra_escapada"}
    printf '"%s"' "${valor//"$aspas"/"$aspas_escapadas"}"
}

umask 077
ARGFILE=$(mktemp /tmp/erp-qa-java-XXXXXX)
printf -- '-DDB_URL=%s\n-DDB_USER=%s\n-DDB_PASS=%s\n' \
    "$(entre_aspas "$DB_URL")" "$(entre_aspas "$DB_USER")" "$(entre_aspas "$DB_PASS")" > "$ARGFILE"

exec java @"$ARGFILE" -Dfile.encoding=UTF-8 \
    -DAMBIENTE_DESENVOLVIMENTO=true -DRODAR_SCHEDULE=false \
    -DDB_DRIVER=com.mysql.cj.jdbc.Driver -DDB_DIALECT=org.hibernate.dialect.MySQL8Dialect \
    -cp "target/classes:$(cat cp.txt)" br.com.controlese.jetty.StartApp
