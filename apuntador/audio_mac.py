"""Captura de audio en macOS vía ffmpeg + AVFoundation.

Contrato: devuelve un Popen cuyo stdout entrega PCM s16le mono 16 kHz,
igual que `parec` en Linux.

  - mic      -> dispositivo de entrada por defecto (índice 0 salvo config)
  - reunion  -> dispositivo virtual de loopback (BlackHole 2ch / Loopback /
                Multi-Output). Requiere tenerlo instalado y que la salida del
                sistema pase por él.
"""
import os
import re
import subprocess

SR = 16000
AUTO_MIC = "@MAC_MIC@"
AUTO_SALIDA = "@MAC_LOOPBACK@"
# Nombres de dispositivos virtuales que sirven para capturar «lo que suena»
CANDIDATOS_LOOPBACK = ("blackhole", "loopback", "soundflower", "aggregate", "multi")


def listar_audio():
    """[(indice, nombre)] de los dispositivos de ENTRADA de AVFoundation."""
    p = subprocess.run(["ffmpeg", "-hide_banner", "-f", "avfoundation",
                        "-list_devices", "true", "-i", ""],
                       capture_output=True, text=True)
    salida = (p.stderr or "") + (p.stdout or "")
    devs, en_audio = [], False
    for linea in salida.splitlines():
        if "AVFoundation audio devices" in linea:
            en_audio = True
            continue
        if "AVFoundation video devices" in linea:
            en_audio = False
            continue
        m = re.search(r"\[(\d+)\]\s+(.+?)\s*$", linea)
        if en_audio and m:
            devs.append((int(m.group(1)), m.group(2)))
    return devs


def _resolver(dispositivo):
    devs = listar_audio()
    if not devs:
        raise RuntimeError("ffmpeg no reporta dispositivos de audio (¿permiso de micrófono?). "
                           "Ejecuta el apuntador desde la app Terminal y acepta el permiso.")
    if dispositivo == AUTO_MIC:
        return devs[0][0]
    if dispositivo == AUTO_SALIDA:
        for idx, nombre in devs:
            if any(c in nombre.lower() for c in CANDIDATOS_LOOPBACK):
                return idx
        raise RuntimeError(
            "No encuentro un dispositivo de loopback para capturar el audio del Mac.\n"
            "  brew install --cask blackhole-2ch\n"
            "  y en Configuración de Audio MIDI crea un «Dispositivo de salida múltiple»\n"
            "  (altavoces + BlackHole 2ch) y ponlo como salida del sistema.\n"
            f"  Dispositivos vistos: {[n for _, n in devs]}")
    if str(dispositivo).isdigit():
        return int(dispositivo)
    for idx, nombre in devs:
        if str(dispositivo).lower() in nombre.lower():
            return idx
    raise RuntimeError(f"Dispositivo de audio «{dispositivo}» no encontrado. "
                       f"Disponibles: {[(i, n) for i, n in devs]}")


_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# El permiso de Grabacion de pantalla (TCC) lo tiene el BUNDLE, no el binario suelto:
# si existe, usamos el que vive dentro de CapturaApuntador.app.
_EN_BUNDLE = os.path.join(_RAIZ, "CapturaApuntador.app", "Contents", "MacOS", "captura_sistema")
_SUELTO = os.path.join(_RAIZ, "captura_sistema")
BIN_SCK = _EN_BUNDLE if os.path.exists(_EN_BUNDLE) else _SUELTO
# Los errores del capturador van a un registro en vez de perderse.
LOG_SCK = "/tmp/captura_sistema.err"


def abrir_captura_sistema():
    """Audio del sistema vía ScreenCaptureKit: lo que suena en la llamada.

    No toca los dispositivos (los AirPods siguen normales) y NO captura el micrófono,
    así que tu propia voz no entra. Pide permiso de «Grabación de pantalla» la 1ª vez.
    """
    import time as _t
    if os.path.exists(BIN_SCK):
        pr = subprocess.Popen([BIN_SCK], stdout=subprocess.PIPE, stderr=open(LOG_SCK, "ab", buffering=0))
        _t.sleep(1.5)
        if pr.poll() is None:
            return pr
        print("  (sin permiso de Grabacion de pantalla: uso el microfono)", flush=True)
        return abrir_captura_mac("auto")
    if not os.path.exists(BIN_SCK):
        raise RuntimeError(f"falta el capturador {BIN_SCK}; compílalo con:\n"
                           f"  swiftc -O -parse-as-library -o captura_sistema captura_sistema.swift")
    return subprocess.Popen([BIN_SCK], stdout=subprocess.PIPE, stderr=open(LOG_SCK, "ab", buffering=0))


def abrir_captura_mac(dispositivo):
    if dispositivo == AUTO_SALIDA:
        return abrir_captura_sistema()
    idx = _resolver(dispositivo)
    return subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
         "-f", "avfoundation", "-i", f":{idx}",
         "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
        stdout=subprocess.PIPE, stderr=open(LOG_SCK, "ab", buffering=0))
