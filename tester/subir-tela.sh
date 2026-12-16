#!/bin/sh
# Sobe a tela virtual :99, o VNC só de olhar (-viewonly: o servidor recusa clique e teclado) ouvindo só no
# localhost do container, e o noVNC na 6080; depois roda o comando recebido. A saída dos três vai para /tmp,
# porque o stdout do container é o JSON do claude.
set -eu
Xvfb :99 -screen 0 1920x1080x24 -nolisten tcp >/tmp/xvfb.log 2>&1 &
tentativas=0
while [ ! -e /tmp/.X11-unix/X99 ] && [ "$tentativas" -lt 50 ]; do
  tentativas=$((tentativas + 1))
  sleep 0.1
done
[ -e /tmp/.X11-unix/X99 ] || { echo "subir-tela.sh: a tela virtual :99 não subiu em 5 s; veja /tmp/xvfb.log" >&2; exit 1; }
x11vnc -display :99 -localhost -viewonly -nopw -forever -shared -rfbport 5900 >/tmp/x11vnc.log 2>&1 &
websockify --web /usr/share/novnc 6080 localhost:5900 >/tmp/websockify.log 2>&1 &
exec "$@"
