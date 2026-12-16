# Imagem do ERP da branch no teste de usuário: revisor-ia-erp-qa:fase1.
# Maven e JDK 17 vêm da imagem base; o Node 18 é copiado da imagem oficial, com versão fixa.
# Nenhuma credencial entra na imagem: o arquivo do Artifactory é montado só para leitura no docker run.
FROM node:18.20.8-bookworm-slim AS node

FROM maven:3.9.4-eclipse-temurin-17
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
 && node --version && npm --version
COPY subir.sh /opt/erp-qa/subir.sh
# Num checkout do Windows o script pode vir com CRLF; o bash não o roda assim.
RUN sed -i 's/\r$//' /opt/erp-qa/subir.sh && chmod 0755 /opt/erp-qa/subir.sh
ENV LANG=C.UTF-8
EXPOSE 8080
ENTRYPOINT ["/opt/erp-qa/subir.sh"]
