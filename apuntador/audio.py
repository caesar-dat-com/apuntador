"""Captura de audio y segmentación en frases.

Soporte actual: Linux con PulseAudio/PipeWire (comando `parec`).

PUNTO DE EXTENSIÓN MULTIPLATAFORMA: `abrir_captura()` es la única función que depende del sistema.
  - Windows: falta capturar el «loopback» de WASAPI (p. ej. con la librería `soundcard` o
    `pyaudiowpatch`) y devolver un objeto con .stdout.read(n) de PCM s16le mono a 16 kHz.
  - macOS: falta un dispositivo virtual (BlackHole/Loopback) y leerlo con `sounddevice` o
    `ffmpeg -f avfoundation`; mismo contrato de salida.
"""
import os
import queue
import subprocess
import sys
import time
from collections import deque

import numpy as np

from apuntador.config import ConfigError

SR = 16000  # Hz, mono, s16le


def _usuario_actual():
    return os.environ.get("USER", "")


def abrir_captura(dispositivo, como=""):
    """Devuelve un Popen cuyo stdout entrega PCM s16le mono 16 kHz."""
    if sys.platform == "darwin":
        from apuntador.audio_mac import abrir_captura_mac
        try:
            return abrir_captura_mac(dispositivo)
        except RuntimeError as e:
            raise ConfigError(str(e))
    if sys.platform.startswith("linux"):
        pre = []
        if como and _usuario_actual() != como:
            import pwd
            try:
                uid = pwd.getpwnam(como).pw_uid
            except KeyError:
                raise ConfigError(f"audio.usuario_audio: el usuario «{como}» no existe.")
            pre = ["sudo", "-n", "-u", como, "env", f"XDG_RUNTIME_DIR=/run/user/{uid}"]
        try:
            return subprocess.Popen(
                pre + ["parec", "-d", dispositivo, "--format=s16le", f"--rate={SR}", "--channels=1",
                       "--latency-msec=100"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except FileNotFoundError:
            raise ConfigError("No encuentro «parec». Instala PulseAudio/PipeWire-pulse:\n"
                              "  sudo apt install pulseaudio-utils")
    raise ConfigError(f"La captura de audio todavía no está implementada para «{sys.platform}». "
                      "Mira la cabecera de apuntador/audio.py y el README (sección Plataformas).")


def dispositivos(cfg):
    a = cfg["audio"]
    if sys.platform == "darwin":
        from apuntador import audio_mac
        salida = audio_mac.AUTO_SALIDA if a["dispositivo_salida"] == "auto" else a["dispositivo_salida"]
        mic = audio_mac.AUTO_MIC if a["dispositivo_mic"] == "auto" else a["dispositivo_mic"]
    else:
        salida = "@DEFAULT_MONITOR@" if a["dispositivo_salida"] == "auto" else a["dispositivo_salida"]
        mic = "@DEFAULT_SOURCE@" if a["dispositivo_mic"] == "auto" else a["dispositivo_mic"]
    try:
        return {"reunion": [salida], "mic": [mic], "ambos": [salida, mic]}[a["fuente"]]
    except KeyError:
        raise ConfigError("audio.fuente debe ser: reunion, mic o ambos.")


def captura(devs, salida: queue.Queue, como=""):
    """Lee bloques de 100 ms de cada fuente y los mezcla."""
    procs = [abrir_captura(d, como) for d in devs]
    blk = SR // 10 * 2
    while True:
        bloques = []
        for p in procs:
            b = p.stdout.read(blk)
            if not b:
                print(f"\n✗ La captura de audio terminó ({devs}). Revisa `pactl list short sources` y audio.* en config.yaml.")
                os._exit(3)
            bloques.append(np.frombuffer(b, np.int16).astype(np.float32) / 32768)
        salida.put(np.clip(sum(bloques), -1, 1))


def segmentador(entrada: queue.Queue, salida: queue.Queue, estado, p):
    """Corta el audio en frases por silencio (energía RMS). p = cfg['segmentador'].
    Guarda los últimos 40 s crudos y la hora de la última voz."""
    antes = deque(maxlen=max(1, int(p["previo_s"] * 10)))
    buf, callado, hablando = [], 0, False
    while True:
        b = entrada.get()
        estado.audio.append(b)
        rms = float(np.sqrt(np.mean(b ** 2)))
        if rms > p["umbral_silencio"]:
            estado.ultima_voz = time.time()
            if not hablando:
                buf = list(antes)
            hablando, callado = True, 0
        elif hablando:
            callado += 1
        if hablando:
            buf.append(b)
        else:
            antes.append(b)
        dur = len(buf) / 10
        if hablando and (callado >= p["silencio_s"] * 10 or dur >= p["max_frase_s"]):
            if dur >= p["min_frase_s"]:
                salida.put(np.concatenate(buf))
            buf, callado, hablando = [], 0, False
            antes.clear()
