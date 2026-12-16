# Imagem da saída de rede da rodada do teste de usuário: revisor-ia-saida-qa:fase1.
# tinyproxy (só CONNECT api.anthropic.com:443) e socat (o MySQL do ERP na porta 3306), sem root e sem credencial.
FROM alpine:3.21
RUN apk add --no-cache tinyproxy socat
COPY tinyproxy.conf filtro /etc/saida-qa/
COPY iniciar.sh /opt/saida-qa/iniciar.sh
# Num checkout do Windows os arquivos podem vir com CRLF; nem o sh nem o tinyproxy os leem assim.
RUN sed -i 's/\r$//' /etc/saida-qa/tinyproxy.conf /etc/saida-qa/filtro /opt/saida-qa/iniciar.sh \
 && chmod 0644 /etc/saida-qa/tinyproxy.conf /etc/saida-qa/filtro && chmod 0755 /opt/saida-qa/iniciar.sh
USER 10001:10001
EXPOSE 8888 3306
ENTRYPOINT ["/opt/saida-qa/iniciar.sh"]
