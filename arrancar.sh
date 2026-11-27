#!/bin/bash
# Arranque completo del apuntador. Lo usa el LaunchAgent (automático al iniciar sesión)
# y también sirve a mano:  ~/Projects/apuntador/arrancar.sh
cd "$(dirname "$0")" || exit 1
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin

P=".venv/bin/python"

# nunca dos instancias
for pat in "apuntador.audio_watch" "apuntador.overlay_mac" "python -m apuntador$"; do
  pkill -f "$pat" 2>/dev/null
done
sleep 1

osascript -e "set volume input volume 75" >/dev/null 2>&1

# 1) capturador de audio del sistema (ScreenCaptureKit). No toca los dispositivos:
#    los AirPods siguen normales y el micrófono NO se graba.
if [ ! -x captura_sistema ] || [ captura_sistema.swift -nt captura_sistema ]; then
  swiftc -O -parse-as-library -o captura_sistema captura_sistema.swift 2>>/tmp/apuntador.log
fi

# 2) overlay invisible al compartir pantalla
$P -m apuntador.overlay_mac >> /tmp/overlay.log 2>&1 &

sleep 2
# 3) apuntador (escucha, transcribe y responde)
$P -u -m apuntador 2>&1 | tee -a /tmp/apuntador.log
