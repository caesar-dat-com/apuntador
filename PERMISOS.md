# Permisos (TCC) del Apuntador ADA

Dos binarios distintos piden el MISMO permiso de macOS
(**Grabación de pantalla**, `kTCCServiceScreenCapture`), y cada uno vive en su
propio bundle. macOS ata el permiso al **bundle id + cdhash del binario**: si
recompilas el binario o reconstruyes el bundle, el permiso deja de valer y hay
que volver a concederlo.

| Bundle | Id | Binario | Para qué | Estado |
|---|---|---|---|---|
| `CapturaApuntador.app` | `com.cesar.apuntador.captura` | `captura_sistema` | Audio del sistema (ScreenCaptureKit) | ✅ CONCEDIDO |
| `VigiaApuntador.app` | `com.cesar.apuntador.vigia` | `vigia_pantalla` | Ver la diapositiva proyectada (captura + OCR) | ✅ CONCEDIDO (26-nov-2026) |

## 🔴 Lo que NO hay que tocar

**`CapturaApuntador.app` es intocable.** Su permiso está atado al cdhash exacto
de `captura_sistema` (`c52c4322b3b7bb1ed383d94e21aaef06bcff0582`). No lo
recompiles, no lo vuelvas a firmar, no reemplaces su binario: si lo haces, el
audio deja de capturarse y hay que reconceder el permiso a mano. Para tocar el
vigía existe un bundle aparte precisamente para no arriesgar este.

## Cómo conceder el permiso al vigía

1. Compila (solo si cambiaste el `.swift`) y empaqueta — **en este orden**, y
   nunca después de conceder:

       cd ~/Projects/apuntador
       swiftc -O -parse-as-library -o vigia_pantalla vigia_pantalla.swift
       ./empaquetar_vigia.sh          # firma ad-hoc y fija el cdhash

2. Lanza la app desde la **sesión gráfica** (por SSH el diálogo no sale si el
   proceso no cuelga de la sesión de ventanas; `open` sí lo consigue):

       open -a ~/Projects/apuntador/VigiaApuntador.app --args --una-vez \
            --guardar-frame /tmp/vigia_frame.jpg --salida /tmp/vigia_salida.log

   La primera vez macOS crea la entrada en TCC y la deja **denegada**; el log
   dirá `Code=-3801 ... user declined TCCs`. Es lo normal.

3. Marca la casilla a mano (la pantalla debe estar **desbloqueada**):

       open "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"

   Ajustes del Sistema → Privacidad y seguridad → **Grabación de pantalla** →
   activa **Vigia Apuntador**. macOS pedirá Touch ID o la contraseña de César.

4. Comprueba y demuestra:

       ./probar_vigia.sh

## Cómo saber si está concedido (sin GUI)

    sudo sqlite3 /Library/Application\ Support/com.apple.TCC/TCC.db \
      'select service,client,auth_value from access where client like "%apuntador%";'

`auth_value`: **2 = concedido**, 0 = denegado. Deben salir las dos filas,
`com.cesar.apuntador.captura` y `com.cesar.apuntador.vigia`, ambas en 2.

## Si se rompe

- **Se rompe solo al recompilar o re-empaquetar.** Síntoma: el vigía vuelve a
  dar `-3801`. Arreglo: repetir los pasos 2–4 (la entrada vieja de la lista se
  puede quitar con el `−` y volver a añadir).
- `screencapture` o el vigía lanzados **por SSH** fallarán siempre
  (`could not create image from display`): una sesión SSH no hereda el permiso.
  Hay que lanzar por `open`, que entrega el proceso a la sesión gráfica.
- SIP está activo: **no** se puede editar TCC.db a mano. La casilla es el único
  camino.
