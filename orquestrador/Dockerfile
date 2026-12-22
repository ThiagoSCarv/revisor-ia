FROM python:3.12-slim-bookworm
COPY --from=docker:27-cli /usr/local/bin/docker /usr/local/bin/docker
RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && git config --system --add safe.directory /repo\
 && git config --system --add safe.directory /trabalho/wt \
 && git config --system --add safe.directory /espelho \
 && git config --system safe.bareRepository explicit
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY revisor_ia ./revisor_ia
ENV PYTHONUNBUFFERED=1 PYTHONUTF8=1 LANG=C.UTF-8
CMD ["python", "-m", "revisor_ia"]
