#!/bin/bash
# Empaqueta el vigía de pantalla en su PROPIO bundle, firmado ad-hoc.
# OJO: volver a ejecutar esto cambia el cdhash -> hay que RECONCEDER el permiso
#      de «Grabación de pantalla». No toca CapturaApuntador.app (audio).
set -euo pipefail

PROY="$(cd "$(dirname "$0")" && pwd)"
APP="$PROY/VigiaApuntador.app"
BIN="$PROY/vigia_pantalla"

[ -x "$BIN" ] || { echo "falta el binario $BIN (compílalo antes)"; exit 1; }

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS"

cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Vigia Apuntador</string>
  <key>CFBundleDisplayName</key><string>Vigia Apuntador</string>
  <key>CFBundleIdentifier</key><string>com.cesar.apuntador.vigia</string>
  <key>CFBundleExecutable</key><string>vigia_pantalla</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSUIElement</key><true/>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>NSScreenCaptureUsageDescription</key>
  <string>El Apuntador mira la diapositiva proyectada para saber por dónde vas.</string>
</dict>
PLIST
echo '</plist>' >> "$APP/Contents/Info.plist"

cp "$BIN" "$APP/Contents/MacOS/vigia_pantalla"
chmod +x "$APP/Contents/MacOS/vigia_pantalla"

codesign --force --deep --sign - "$APP"
codesign -dvvv "$APP" 2>&1 | grep -E 'Identifier|CDHash|Signature'
echo "OK: $APP"
