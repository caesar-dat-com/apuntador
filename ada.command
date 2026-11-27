#!/bin/bash
# Apuntador ADA — doble clic aquí para la sustentación.
#   · Ventana IZQUIERDA : lo que se oye + la respuesta de la IA
#   · Ventana DERECHA   : el guion de la diapositiva que detecta en pantalla
#   · Ninguna de las dos aparece al compartir pantalla ni en capturas
#   · Control desde el iPhone: http://100.74.167.88:8765  (Tailscale)
#   · Sin la ventana del guion:  ada.command --sin-guion
cd "$(dirname "$0")" || exit 1

pkill -f "apuntador.overlay_mac" 2>/dev/null
pkill -f "python -m apuntador" 2>/dev/null
sleep 1

osascript -e "set volume input volume 75" >/dev/null 2>&1

# --sin-guion es para la ventana del guion, no para el apuntador: lo separo aquí
OV_ARGS=()
AP_ARGS=()
for arg in "$@"; do
  if [ "$arg" = "--sin-guion" ]; then OV_ARGS+=("$arg"); else AP_ARGS+=("$arg"); fi
done

# 0) audio
#    Con `audio.fuente: reunion` el apuntador oye el sonido del Mac por
#    ScreenCaptureKit: no hace falta tocar la salida y tus audífonos siguen
#    igual. Solo cuando escucha por micrófono monta la salida múltiple.
if grep -qE '^[[:space:]]*fuente:[[:space:]]*reunion' config.yaml; then
  echo "  · audio: oigo el sonido del Mac; no toco tus audífonos ni tu micrófono"
else
  .venv/bin/python -m apuntador.multisalida || echo "  (aviso: sigo con el micrófono)"
fi

# 1) las dos ventanas flotantes (se quedan en segundo plano)
.venv/bin/python -u -m apuntador.overlay_mac "${OV_ARGS[@]}" >/tmp/overlay.log 2>&1 &
OV=$!
trap 'kill $OV 2>/dev/null' EXIT

echo "┌──────────────────────────────────────────────┐"
echo "│  APUNTADOR ADA                               │"
echo "│  Izquierda: lo que se oye + respuesta IA     │"
echo "│  Derecha:   guion de la diapositiva          │"
echo "│  (invisibles al compartir pantalla)          │"
echo "│  Control desde el iPhone:                    │"
echo "│    http://100.74.167.88:8765                 │"
echo "│  Parar: cierra esta ventana o Ctrl-C         │"
echo "└──────────────────────────────────────────────┘"
echo

# 2) apuntador: escucha, transcribe y responde solo
#    Copia del registro en /tmp/apuntador.log para poder diagnosticar luego.
.venv/bin/python -u -m apuntador "${AP_ARGS[@]}" 2>&1 | tee /tmp/apuntador.log
