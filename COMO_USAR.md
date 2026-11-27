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

---

## Mañana, en dos pasos (sustentación)

### 1. Arrancar
Doble clic en el icono **«Apuntador ADA»** del Escritorio. Se abre una ventana de
Terminal con el recuadro del título y debajo el registro. No la cierres: ahí vive
el apuntador. Tarda unos 30 s en estar listo (carga el material y el modelo de voz).

Está listo cuando el registro dice:

```
[guion] 19 diapositivas desde diapos.json
[web] http://0.0.0.0:8765
[vigía] vigía listo: pantalla 1470x956 -> 2400x1561, cada 1.5s, OCR rápido
[audio] escuchando ['@MAC_LOOPBACK@']. Ctrl+C para salir.
```

### 2. Las dos ventanas
Aparecen solas, flotando sobre todo, y **no salen al compartir pantalla ni en
capturas** (`NSWindowSharingNone`): el jurado no las ve.

- **IZQUIERDA** (arriba a la izquierda): lo que se oye en la llamada y, debajo, la
  respuesta de la IA cuando detecta una pregunta.
- **DERECHA** (pegada al borde derecho): el **guion de la diapositiva** que ve en
  pantalla. Cabecera `D07 · Construir curvas…`, debajo `7 de 19` y el guion
  completo, con scroll.

El pie de la ventana derecha avisa del estado:
- `7 de 19` a secas → detectada sola y con confianza alta.
- `≈ detección poco segura (52 %)` en ámbar → la está adivinando; revísala.
- `✋ fijada a mano · ← → mueve, «auto» vuelve` → mandas tú, el vigía no la toca.

## Control manual (si falla la detección)
Desde el iPhone con Tailscale: **http://100.74.167.88:8765**, columna derecha.

| Botón | Qué hace |
|---|---|
| **←** | una lámina atrás y pasa a modo manual |
| **→** | una lámina adelante y pasa a modo manual |
| **auto** | suelta el mando: vuelve a seguir la pantalla |

En modo manual el vigía solo recupera el control si ve una diapositiva con
confianza muy alta (≥ 0.8), así que no te va a quitar la lámina a media frase.

## Si no detecta la diapositiva
1. Mira el pie de la ventana derecha: si dice «poco segura», es que el OCR lee mal.
2. Pon la presentación **a pantalla completa** o al menos al 65 % del ancho: ahí el
   detector acierta 19/19. Muy pequeña dentro de una videollamada baja a ~9/9 pero
   con menos margen.
3. Si aun así baila, usa **← / →** desde el iPhone y olvídate: con la lámina fijada
   a mano el guion es siempre el correcto.
4. Si el registro repite `[vigía] se cerró el vigía de pantalla`, es el permiso de
   **Grabación de pantalla**: Ajustes → Privacidad y seguridad → Grabación de
   pantalla → activa **VigiaApuntador**. Y no recompiles `vigia_pantalla.swift`:
   al recompilarlo macOS revoca el permiso.

## Apagar solo la ventana del guion
Si la ventana derecha estorba:

- Para esta vez: arranca desde Terminal con
  `~/Projects/apuntador/ada.command --sin-guion`
- Para siempre: en `config.yaml`, sección `guion:`, pon `overlay: false`.

La ventana izquierda y el panel del iPhone siguen funcionando igual.

## Apagar todo
Ctrl-C en la ventana de Terminal, o ciérrala. Se lleva por delante las dos
ventanas flotantes, el vigía y la captura de audio.

## Diagnóstico
Todo el registro queda en **`/tmp/apuntador.log`** y el de las ventanas en
**`/tmp/overlay.log`**. Si algo va mal, eso es lo primero que hay que mirar.

## Audio de la reunión (ScreenCaptureKit) — 27/11/2026

`config.yaml` queda con **`audio.fuente: reunion`**: el apuntador oye lo que suena en el Mac
(la videollamada, el vídeo del compañero) **sin tocar tus AirPods ni tu micrófono**.

El permiso de «Grabación de pantalla» lo tiene el **bundle** `CapturaApuntador.app`
(id `com.cesar.apuntador.captura`), no el binario suelto `captura_sistema`. Por eso
`apuntador/audio_mac.py` lanza siempre `CapturaApuntador.app/Contents/MacOS/captura_sistema`.
**No recompiles** `captura_sistema.swift`: cambiaría el cdhash y perderías el permiso.

Si alguna vez no llegan líneas transcritas:
1. `cat /tmp/captura_sistema.err` — debe decir `capturando audio del sistema a 16000 Hz`.
   Si dice otra cosa (p. ej. error -3801), el apuntador se arrancó por SSH: arráncalo con
   doble clic en el icono «Apuntador ADA» del Escritorio.
2. `pgrep -lf captura_sistema` — la ruta debe ser la del `.app`, no la del binario suelto.

**Plan B (solo si SCK fallara):** pon `audio.fuente: mic` en `config.yaml` y ejecuta
`.venv/bin/python -m apuntador.multisalida` (crea la salida múltiple «Apuntador (salida)»
= AirPods + BlackHole 2ch). Para volver a dejarlo como estaba: en *Configuración de Audio MIDI*
vuelve a seleccionar **AirPods Max** como salida, y repón `audio.fuente: reunion`.
