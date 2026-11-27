#!/bin/bash
# Demuestra que el vigía captura de verdad: abre una diapositiva, saca un frame
# por ScreenCaptureKit y lee por OCR lo que salió en ese frame.
set -uo pipefail
PROY="$(cd "$(dirname "$0")" && pwd)"
DIAPO="$PROY/material/diapositivas/D07.png"
FRAME=/tmp/vigia_frame.jpg
LOG=/tmp/vigia_salida.log

rm -f "$FRAME" "$LOG"
echo "== abro la diapositiva de prueba =="
open -a Preview "$DIAPO"; sleep 3

echo "== lanzo el vigía desde su bundle (sesión gráfica) =="
open -a "$PROY/VigiaApuntador.app" --args --una-vez --ancho 1800 \
     --guardar-frame "$FRAME" --salida "$LOG"
sleep 6

echo "== log del vigía =="; cat "$LOG" 2>/dev/null

echo "== el frame existe? =="
if [ ! -f "$FRAME" ]; then
  echo "FALLO: no se escribió $FRAME (¿falta el permiso de Grabación de pantalla?)"
  osascript -e 'tell application "Preview" to quit' >/dev/null 2>&1
  exit 1
fi
ls -la "$FRAME"
BYTES=$(stat -f%z "$FRAME")
sips -g pixelWidth -g pixelHeight "$FRAME"

echo "== OCR de lo que se capturó =="
"$PROY/vigia_pantalla" --imagen "$FRAME" --preciso

echo "== veredicto =="
if [ "$BYTES" -gt 51200 ] && "$PROY/vigia_pantalla" --imagen "$FRAME" --preciso \
     | grep -qi "CONSTRUIR CURVAS"; then
  echo "OK: frame real (${BYTES} bytes) y se lee el texto de la diapo 07"
  RC=0
else
  echo "FALLO: frame de ${BYTES} bytes o sin el texto esperado"
  RC=1
fi

osascript -e 'tell application "Preview" to quit' >/dev/null 2>&1
exit $RC
