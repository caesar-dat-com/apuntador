# Apuntador

Un **apuntador de teatro con IA** para sustentaciones, exposiciones y reuniones. Escucha el audio de tu
computador (y opcionalmente tu micrófono), lo transcribe en vivo, se lo pasa a la IA que tú elijas junto con
el material de tu proyecto, y te muestra en pantalla **qué responder** a la última pregunta que oyó.

Idea original de César.

> **Uso responsable.** Es una ayuda de estudio y de preparación: sirve para ensayar sustentaciones y no
> perder el hilo en reuniones. Usarlo en un examen o evaluación donde no esté permitido es fraude, y la
> responsabilidad es de quien lo use. Consulta las reglas de tu curso o empresa antes de usarlo en vivo.

## Cómo se ve

- **Panel web** en `http://127.0.0.1:8765`: arriba las respuestas (la más nueva grande, las anteriores atenuadas),
  abajo la transcripción en vivo y una caja para escribir una pregunta a mano, con los botones *Responder* y *Fijar*.
- **Overlay** (opcional, Linux): una ventana flotante, sin bordes y semitransparente, siempre encima, con la
  respuesta y la última frase transcrita. Se arrastra con el ratón y la rueda cambia el tamaño de letra.

La respuesta tiene siempre la forma: `P:` pregunta reformulada + 2-4 viñetas en primera persona, listas para decir.

## Instalación en 5 pasos (Linux)

```bash
git clone <URL-de-este-repo> apuntador && cd apuntador
./instalar.sh                      # 1. crea .venv, instala dependencias y revisa tu sistema
nano config.yaml                   # 2. elige proveedor de IA y modelo (ver abajo)
nano .env                          # 3. pega tu clave de API (no hace falta con ollama ni cli)
cp mi_proyecto/*.md material/      # 4. pon tu material en material/
./apuntador.sh                     # 5. arranca y abre http://127.0.0.1:8765
```

Para probarlo sin gastar nada: `./apuntador.sh --sin-audio` y, con `ollama` o un comando falso (ver
«Probar sin audio»), ves el flujo completo.

## Configuración mínima

En `config.yaml` solo necesitas tocar:

```yaml
ia:
  proveedor: openai      # openai | anthropic | google | ollama | cli
  modelo: gpt-4o-mini
transcripcion:
  modelo: small          # en un PC sin GPU: tiny, base o small
  vocabulario: "siglas, nombres y términos de tu proyecto"
```

Todas las opciones: [CONFIGURACION.md](CONFIGURACION.md).

## Elegir proveedor de IA

| Proveedor | Qué es | Clave (`.env`) | Ejemplo de modelo |
|---|---|---|---|
| `openai` | API de OpenAI o cualquier servidor compatible (`base_url`) | `OPENAI_API_KEY` | `gpt-4o-mini` |
| `anthropic` | API de Claude | `ANTHROPIC_API_KEY` | un modelo Claude actual |
| `google` | Gemini (Google AI Studio) | `GOOGLE_API_KEY` | `gemini-2.0-flash` |
| `ollama` | Modelo local y gratis, en `localhost:11434` | ninguna | `llama3.1:8b` (tras `ollama pull`) |
| `cli` | Cualquier programa que lea stdin y escriba stdout | depende | el que uses |

Consejos: se necesita respuesta **rápida**, así que usa modelos pequeños/rápidos. Con `ollama` en un PC sin
GPU, la respuesta puede tardar bastante: prueba modelos de 3B-8B. Los nombres de modelo cambian con el
tiempo; mira la lista de tu proveedor. Si el material es muy largo, revisa `contexto.max_caracteres` para no
pasarte del contexto del modelo (ver abajo).

## Cargar tu proyecto

Pon en `material/` tus apuntes, informes en `.md`, `.txt`, `.pdf`, `.csv` o `.docx`
(subcarpetas incluidas). Al arrancar, `construir_contexto.py` los concatena tras `prompt_base.md` y avisa
del tamaño. También puedes ejecutarlo a mano para ver el resultado:

```bash
.venv/bin/python construir_contexto.py ejemplos/proyecto_ficticio
```

- Los archivos cuyo nombre empieza por `00` (por defecto) son el **núcleo**: se recortan los últimos.
- Si el total supera `contexto.max_caracteres`, el presupuesto se reparte en partes iguales entre los demás
  archivos y cada uno conserva su inicio (el programa lista cuáles recortó).
- Los PDF necesitan `pypdf`, los Word `python-docx` (ya van en `requirements.txt`). Los PDF escaneados
  (imágenes) no tienen texto: hay que pasarlos por OCR antes.
- Edita `prompt_base.md` si quieres otro tono o formato de respuesta.

En `ejemplos/proyecto_ficticio/` hay un proyecto inventado de dos páginas para ver cómo se usa.

## Compartir pantalla en Zoom / Meet / Webex sin que se vea el apuntador

Regla de oro: **no compartas la pantalla completa; comparte una ventana** (la de tus diapositivas).

1. En Zoom/Meet/Webex elige *Compartir → Ventana* y selecciona solo la presentación.
2. Deja el panel web o el overlay en **otra ventana o en un segundo monitor**: lo que no está en la ventana
   compartida no se transmite.
3. Con un solo monitor, coloca el overlay sobre una zona que NO sea la ventana compartida; si compartes
   ventana, el overlay no aparece aunque esté encima (en X11). En Wayland algunas apps capturan todo el
   escritorio: usa X11 («Ubuntu/Pop on Xorg») o un segundo monitor.
4. Antes de la reunión real, ensaya con un amigo: comparte, y que te confirme qué ve.
5. Desactiva las notificaciones y revisa que el audio que capturas sea el de la reunión (ver problemas).

## Probar sin audio

`./apuntador.sh --sin-audio` levanta solo el panel y la IA. Inyecta una «transcripción» y mira la respuesta:

```bash
curl -s -XPOST -d '{"texto":"¿Por qué eligieron ese modelo?"}' 127.0.0.1:8765/transcripcion
curl -s 127.0.0.1:8765/estado
```

Para no usar ninguna IA real, pon en `config.yaml`: `ia: {proveedor: cli, cli: {comando: ["./mi_falso.sh"]}}`
con un script que lea stdin y escriba un texto fijo.

## Solución de problemas

- **No se oye el audio / no transcribe.** Mira los dispositivos: `pactl list short sources`. La salida del PC es
  el que termina en `.monitor`. Pon su nombre en `audio.dispositivo_salida` (o `auto`). Comprueba el nivel con
  `parec -d @DEFAULT_MONITOR@ | head -c 100000 | wc -c`. Si hablas tú, usa `audio.fuente: ambos` o `mic`.
  Si transcribe poco, baja `segmentador.umbral_silencio` (p. ej. 0.004).
- **El modelo va lento.** Usa un modelo de transcripción más pequeño (`transcripcion.modelo: base`), reduce
  el material, elige un modelo de IA «mini/flash/haiku», o transcribe con un servidor whisper.cpp en GPU
  (`transcripcion.motor: whisper-http`).
- **La ventana no flota.** El overlay necesita GTK3: `sudo apt install python3-gi gir1.2-gtk-3.0` y volver a
  ejecutar `./instalar.sh`. En Wayland «siempre encima» puede ser ignorado: usa una sesión X11 o el panel web
  en una ventana aparte configurada como «siempre visible» desde tu gestor de ventanas.
- **El panel no abre.** ¿Está corriendo `./apuntador.sh`? ¿Otro programa usa el puerto? Cambia `web.puerto`.
  Abre exactamente `http://127.0.0.1:<puerto>`.
- **«Falta la clave de API».** Rellena `.env` (ver `.env.example`) con la variable del proveedor elegido.
- **Error de la IA en el panel (⚠️).** Casi siempre clave inválida, modelo mal escrito o límite de uso.

## Plataformas

| Sistema | Estado |
|---|---|
| Linux (PulseAudio/PipeWire) | Soportado. Flujo probado sin audio real; la captura con `parec` y el overlay GTK no se han probado en esta entrega automática. |
| Windows | **No implementado.** Falta captura del audio del sistema (loopback WASAPI, p. ej. `soundcard` o `pyaudiowpatch`) en `abrir_captura()` de `apuntador/audio.py`, y un overlay que no dependa de GTK3 (el panel web sí funciona). |
| macOS | **No implementado.** Falta capturar el sistema con un dispositivo virtual (BlackHole/Loopback) leído con `sounddevice` o `ffmpeg -f avfoundation`, en `abrir_captura()`, y un overlay alternativo (el panel web sí funciona). |

El resto (IA, transcripción, panel) es Python estándar y debería funcionar en cualquier sistema.

## Estructura

```
apuntador/        nucleo.py audio.py transcripcion.py overlay.py web.py config.py index.html
proveedores/      base.py openai.py anthropic.py google.py ollama.py cli.py
construir_contexto.py   prompt_base.md   config.example.yaml   .env.example
instalar.sh   apuntador.sh   material/   ejemplos/
```

Para añadir un proveedor: crea `proveedores/mio.py` con una clase que herede de `Proveedor`
(`verificar()` y `responder()`) y regístrala en `proveedores/__init__.py`.

## Licencia

MIT (ver [LICENSE](LICENSE)).
