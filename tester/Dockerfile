# A versão da base é a mesma do @playwright/test do package.json (tests/test_artefatos.py confere).
FROM mcr.microsoft.com/playwright:v1.66.0-noble
ARG CLAUDE_CODE_VERSAO
RUN test -n "$CLAUDE_CODE_VERSAO" \
 && apt-get update \
 && apt-get install -y --no-install-recommends tini xvfb x11vnc novnc websockify \
 && rm -rf /var/lib/apt/lists/* \
 && npm install -g "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSAO}" \
 && npm cache clean --force \
 && useradd --uid 10001 --create-home --home-dir /home/tester tester \
 && mkdir -p /tmp/.X11-unix && chmod 1777 /tmp/.X11-unix
WORKDIR /opt/tester
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts && npm cache clean --force
COPY playwright.config.ts mcp-playwright.json settings-tester.json consultar.mjs subir-tela.sh entrypoint.sh ./
RUN chmod 0555 subir-tela.sh entrypoint.sh
ENV LANG=C.UTF-8 HOME=/home/tester DISPLAY=:99 NODE_PATH=/opt/tester/node_modules \
    PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 NPM_CONFIG_UPDATE_NOTIFIER=false DISABLE_AUTOUPDATER=1 \
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
EXPOSE 6080
USER 10001
# tini como PID 1: recolhe os zumbis do Chromium e repassa o SIGTERM do docker stop.
ENTRYPOINT ["/usr/bin/tini", "--", "/opt/tester/entrypoint.sh"]
