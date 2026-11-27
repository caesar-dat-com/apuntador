# Apuntador ADA — cómo usarlo

## Arrancar
En Finder: **`~/Projects/apuntador/ada.command`** → doble clic.
(La primera vez macOS pedirá permiso de **micrófono**: Permitir. Si Gatekeeper se queja:
clic derecho → Abrir.)

Eso levanta dos cosas:
1. **Overlay** arriba a la izquierda: fondo oscuro translúcido, no se puede clicar,
   y **no aparece al compartir pantalla ni en capturas** (`NSWindowSharingNone`).
2. **Apuntador**: escucha el micrófono, transcribe en el Mac (faster-whisper) y
   responde solo cuando detecta una pregunta.

Para parar: cierra la ventana de Terminal o Ctrl-C.

## Control sin tocar el Mac (desde el iPhone)
Con Tailscale activo en el teléfono, abre: **http://100.74.167.88:8765**
- Botón de respuesta: pide una respuesta ya.
- Pausa: deja de responder solo.
- Caja de texto: escribe tú la pregunta y responde sobre tu material.

El panel sí se ve si compartes pantalla → úsalo solo en el teléfono.

## Qué responde
Material cargado en `material/` (de "Proyecto Final" de Analítica de Datos):
bitácora, explicación del código, scripts, informes y la guía paso a paso.
Los archivos que empiezan por `00` son el núcleo: nunca se recortan.

Para actualizar el material: copia los `.md`/`.py` nuevos a `material/` y reinicia.

## El cerebro (IA)
`config.yaml` → `ia.proveedor: cli`, comando `ssh apuntador-pc {modelo}`.
Va por Tailscale al PC de casa y usa **Claude** (cuenta mark02).
- Modelo: `sonnet` (rápido) o `opus` (mejor) en `ia.modelo`.
- **Requiere el PC de casa encendido.**

Alternativas (editar `config.yaml`):
- `proveedor: openai`, `base_url: https://ollama.com/v1`, `modelo: glm-5.3`
  (clave en `.env`; hoy está topada la cuota semanal de ollama.com).
- Cualquier servidor compatible con OpenAI.

## Audio
Ahora escucha el **micrófono** (`audio.fuente: mic`): sirve para sustentación presencial
y también para una llamada si el Mac suena por altavoces.

Para capturar el audio interno de Meet/Zoom (mejor calidad, sin ruido):
```
brew install --cask blackhole-2ch
```
Luego en "Configuración de Audio MIDI" crea un *Dispositivo de salida múltiple*
(Altavoces + BlackHole 2ch), ponlo como salida del sistema y en `config.yaml`:
`audio.fuente: reunion`.

## Ajustes del overlay (`config.yaml` → `overlay:`)
`x`, `y`, `ancho`, `alto`, `opacidad_fondo` (0–0.9), `tamano_letra`.

## Comprobar que es invisible
```
.venv/bin/python -m apuntador.overlay_mac --prueba-color
```
Pinta el recuadro en rojo sólido: compártelo en Meet y confirma que al otro lado
no se ve nada. Ctrl-C para cerrarlo.
