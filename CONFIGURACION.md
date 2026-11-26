# Configuración (`config.yaml`)

Copia `config.example.yaml` a `config.yaml` (lo hace `./instalar.sh`). Las rutas relativas se cuentan desde
la carpeta del repositorio. Lo que omitas toma el valor por defecto de abajo. Una opción desconocida da un
error claro al arrancar. Las **claves de API nunca van aquí**: van en `.env` o en variables de entorno.

## ia
| Opción | Defecto | Qué hace |
|---|---|---|
| `proveedor` | `openai` | `openai`, `anthropic`, `google`, `ollama` o `cli`. |
| `modelo` | `gpt-4o-mini` | Nombre del modelo en ese proveedor (con `cli` se sustituye en `{modelo}`). |
| `max_tokens` | `600` | Largo máximo de la respuesta. |
| `temperatura` | `0.3` | Creatividad: más baja = más estable. |
| `timeout_s` | `60` | Segundos máximos de espera. |
| `openai.base_url` | `https://api.openai.com/v1` | Cámbialo para servidores compatibles (LM Studio, vLLM, OpenRouter...). Si es `localhost`, no exige clave. |
| `openai.clave_env` | `OPENAI_API_KEY` | Nombre de la variable de entorno con la clave. |
| `anthropic.clave_env` | `ANTHROPIC_API_KEY` | Ídem para Claude. |
| `google.clave_env` | `GOOGLE_API_KEY` | Ídem para Gemini. |
| `ollama.url` | `http://localhost:11434` | Servidor Ollama. Hay que hacer antes `ollama pull <modelo>`. |
| `cli.comando` | `["cat"]` | Lista: comando y argumentos. Recibe por stdin el prompt de sistema y la pregunta y responde por stdout. |

## transcripcion
| Opción | Defecto | Qué hace |
|---|---|---|
| `motor` | `faster-whisper` | `faster-whisper` (local, CPU) o `whisper-http` (servidor tipo whisper.cpp). |
| `modelo` | `small` | Tamaño del modelo de faster-whisper: `tiny`, `base`, `small`, `medium`, `large-v3-turbo`... Se descarga la primera vez. |
| `idioma` | `es` | Código de idioma del audio. |
| `hilos_cpu` | `4` | Hilos de CPU para faster-whisper. |
| `url` | `http://127.0.0.1:8766/inference` | Solo `whisper-http`. |
| `vocabulario` | vacío | Texto con siglas y términos propios; ayuda al reconocimiento. |
| `carpeta_modelos` | `modelos` | Dónde se guardan los modelos descargados (ignorada por git). |

## contexto
| Opción | Defecto | Qué hace |
|---|---|---|
| `carpeta` | `material` | Carpeta con tus archivos `.md .txt .pdf .csv .docx`. |
| `prompt_base` | `prompt_base.md` | Instrucciones de «eres el apuntador». Edítalo libremente. |
| `max_caracteres` | `400000` | Tope del prompt completo (≈ caracteres/4 tokens). Si se pasa, se recorta: núcleo primero intacto; el resto, reparto equitativo conservando el inicio de cada archivo. |
| `archivos_nucleo_prefijo` | `"00"` | Los archivos cuyo nombre empieza así se recortan los últimos. Vacío = ninguno. |

## audio
| Opción | Defecto | Qué hace |
|---|---|---|
| `fuente` | `reunion` | `reunion` (lo que suena en el PC), `mic` o `ambos`. |
| `dispositivo_salida` | `auto` | `auto` = monitor de la salida por defecto. Si no, un nombre de `pactl list short sources`. |
| `dispositivo_mic` | `auto` | `auto` = micrófono por defecto. |
| `usuario_audio` | vacío | Avanzado: captura el audio de otro usuario del sistema (usa `sudo -n`). |

## segmentador
| Opción | Defecto | Qué hace |
|---|---|---|
| `umbral_silencio` | `0.008` | Volumen RMS (0-1) bajo el cual se considera silencio. Bájalo si no detecta voz baja; súbelo con mucho ruido. |
| `silencio_s` | `1.1` | Segundos de silencio que cierran una frase. |
| `max_frase_s` | `18` | Corta una frase si dura más de esto. |
| `previo_s` | `0.5` | Audio previo conservado para no perder la primera palabra. |
| `min_frase_s` | `1.0` | Frases más cortas se descartan. |

## comportamiento
| Opción | Defecto | Qué hace |
|---|---|---|
| `automatico` | `true` | Responde solo al detectar una pregunta (por signos de interrogación y palabras como «qué», «cómo», «por qué»...). `false` = solo con el botón. |
| `espera_s` | `1.2` | Silencio de quien habla antes de responder. |
| `ventana_transcripcion_s` | `90` | Segundos de transcripción reciente enviados a la IA. |
| `mensaje_calentamiento` | `true` | Envía «CALENTAR» al inicio para cargar el contexto (acelera la 1.ª respuesta con proveedores con caché). Cuenta como una llamada. |

## web
| Opción | Defecto | Qué hace |
|---|---|---|
| `host` | `127.0.0.1` | Solo tu PC. `0.0.0.0` lo abre a la red local: el panel no tiene contraseña. |
| `puerto` | `8765` | Puerto del panel. Endpoints: `/`, `/eventos`, `/estado`, `POST /preguntar`, `/pausa`, `/transcripcion`. |

## overlay
| Opción | Defecto | Qué hace |
|---|---|---|
| `activo` | `false` | `true` = se abre con el programa. También: `./apuntador.sh --overlay`. |
| `x`, `y` | `40`, `80` | Posición en píxeles. |
| `ancho`, `alto` | `560`, `380` | Tamaño inicial. |
| `opacidad_fondo` | `0.25` | 0 (transparente) a 0.9. Ctrl+rueda la cambia en vivo. |
| `tamano_letra` | `15` | Puntos. La rueda lo cambia en vivo. |
| `atajos.cerrar` | `Escape` | Nombre de tecla GDK. |
| `atajos.responder` | `space` | Pide respuesta ya (también doble clic). |
| `atajos.fijar` | `p` | Pausa/reanuda respuestas automáticas (también clic derecho). |

Ratón en el overlay: arrastrar = mover; clic central = redimensionar.

## Línea de comandos
`./apuntador.sh [--config ruta] [--sin-audio] [--manual] [--overlay]`.
