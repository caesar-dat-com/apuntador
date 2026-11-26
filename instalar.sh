#!/usr/bin/env bash
# Crea el entorno virtual, instala dependencias y comprueba qué hay disponible.
cd "$(dirname "$0")" || exit 1
ok() { echo "  ✓ $1"; }
falta() { echo "  ✗ $1"; }

echo "== Comprobando el sistema =="
if ! command -v python3 >/dev/null; then
  falta "python3 no está instalado. Instálalo:  sudo apt install python3 python3-venv"; exit 1
fi
PYV=$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')
if python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)'; then ok "python3 $PYV"
else falta "se necesita Python 3.9 o superior (tienes $PYV)"; exit 1; fi
if ! python3 -c 'import venv, ensurepip' 2>/dev/null; then
  falta "falta el módulo venv. Instálalo:  sudo apt install python3-venv"; exit 1
fi
command -v ffmpeg >/dev/null && ok "ffmpeg" || falta "ffmpeg no encontrado (opcional; mejora la lectura de audio):  sudo apt install ffmpeg"
if command -v parec >/dev/null && command -v pactl >/dev/null; then ok "pactl/parec (captura de audio)"
else falta "faltan pactl/parec (necesarios para escuchar el audio):  sudo apt install pulseaudio-utils"; fi
if python3 -c 'import gi; gi.require_version("Gtk","3.0")' 2>/dev/null; then ok "GTK3 para Python (overlay disponible)"
else falta "sin GTK3 para Python: el overlay no funcionará (el panel web sí). Para activarlo:  sudo apt install python3-gi gir1.2-gtk-3.0"; fi
if command -v nvidia-smi >/dev/null; then ok "GPU NVIDIA detectada"
elif command -v vulkaninfo >/dev/null && vulkaninfo --summary >/dev/null 2>&1; then ok "GPU con Vulkan detectada (útil con whisper.cpp)"
else echo "  · sin GPU detectada: se transcribirá en CPU (usa un modelo pequeño: tiny/base/small)"; fi

echo "== Entorno virtual =="
# --system-site-packages para que el overlay vea python3-gi si está instalado
python3 -m venv --system-site-packages .venv || { falta "no se pudo crear .venv"; exit 1; }
.venv/bin/pip install --quiet --upgrade pip
if .venv/bin/pip install --quiet -r requirements.txt; then ok "dependencias instaladas"
else falta "falló pip install. Revisa tu conexión; para instalar solo lo básico:  .venv/bin/pip install numpy pyyaml"; exit 1; fi

[ -f config.yaml ] || { cp config.example.yaml config.yaml; ok "creado config.yaml (edítalo)"; }
[ -f .env ] || { cp .env.example .env; chmod 600 .env; ok "creado .env (pon tu clave de API)"; }
echo
echo "Listo. Siguiente paso: edita config.yaml y .env, pon tu material en material/ y ejecuta ./apuntador.sh"
