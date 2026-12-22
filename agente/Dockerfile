FROM node:25-bookworm-slim
ARG CLAUDE_CODE_VERSAO
RUN test -n "$CLAUDE_CODE_VERSAO" \
 && npm install -g "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSAO}" \
 && npm cache clean --force \
 && useradd --uid 10001 --create-home --home-dir /home/agente agente
COPY settings-agente.json /opt/revisor/settings-agente.json
ENV LANG=C.UTF-8 HOME=/home/agente DISABLE_AUTOUPDATER=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
USER 10001
