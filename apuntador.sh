#!/usr/bin/env bash
# Lanzador. Uso: ./apuntador.sh [--overlay] [--sin-audio] [--manual] [--config ruta]
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "✗ No existe el entorno virtual (.venv). Ejecuta primero:  ./instalar.sh" >&2
  exit 1
fi
exec .venv/bin/python -m apuntador "$@"
