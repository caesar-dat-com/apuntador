"""Motores de transcripción: faster-whisper (CPU local) o servidor HTTP estilo whisper.cpp."""
import io
import json
import re
import urllib.request
import wave

import numpy as np

from apuntador.audio import SR
from apuntador.config import ConfigError, ruta_relativa


class MotorCPU:
    def __init__(self, t):
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise ConfigError("Falta faster-whisper. Ejecuta ./instalar.sh (o: pip install faster-whisper),\n"
                              "  o usa transcripcion.motor: whisper-http con un servidor whisper.cpp.")
        carpeta = ruta_relativa(t["carpeta_modelos"])
        carpeta.mkdir(parents=True, exist_ok=True)
        self.t = t
        _dev = t.get("dispositivo", "mps")
        _ct = {"mps": "float16", "cuda": "float16"}.get(_dev, "int8")
        try:
            self.wm = WhisperModel(t["modelo"], device=_dev, compute_type=_ct,
                                   cpu_threads=t["hilos_cpu"],
                                   download_root=str(carpeta))
            print(f"[transcripcion] {t["modelo"]} en {_dev} ({_ct})", flush=True)
        except Exception as e:
            print(f"[transcripcion] {_dev} no disponible ({type(e).__name__}); uso CPU", flush=True)
            self.wm = WhisperModel(t["modelo"], device="cpu", compute_type="int8",
                                   cpu_threads=t["hilos_cpu"], download_root=str(carpeta))

    def __call__(self, audio):
        segs, _ = self.wm.transcribe(
            audio, language=self.t["idioma"], beam_size=2, vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 600, "speech_pad_ms": 300},
            condition_on_previous_text=False, no_speech_threshold=0.5,
            initial_prompt=self.t["vocabulario"] or None)
        return " ".join(s.text.strip() for s in segs).strip()


class MotorHTTP:
    """Servidor compatible con whisper.cpp (`whisper-server`): POST multipart a /inference."""

    def __init__(self, t):
        self.t = t
        self.url = t["url"]

    def __call__(self, audio):
        wav = io.BytesIO()
        with wave.open(wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
        fr = "----apuntador"
        partes = [f'--{fr}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                  for k, v in (("response_format", "json"), ("temperature", "0.0"),
                               ("language", self.t["idioma"]), ("prompt", self.t["vocabulario"]))]
        partes.append(f'--{fr}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
                      f"Content-Type: audio/wav\r\n\r\n".encode() + wav.getvalue() + b"\r\n")
        cuerpo = b"".join(partes) + f"--{fr}--\r\n".encode()
        req = urllib.request.Request(self.url, cuerpo, {"Content-Type": f"multipart/form-data; boundary={fr}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            texto = json.loads(r.read()).get("text", "")
        texto = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", texto)  # [Música], (risas)…
        return " ".join(texto.split())


def crear_motor(t):
    if t["motor"] == "faster-whisper":
        return MotorCPU(t)
    if t["motor"] == "whisper-http":
        m = MotorHTTP(t)
        try:
            m(np.zeros(SR, np.float32))
        except Exception as e:  # noqa: BLE001
            raise ConfigError(f"No responde el servidor de transcripción en {t['url']} ({e}).\n"
                              "  Arráncalo o usa transcripcion.motor: faster-whisper.")
        return m
    raise ConfigError("transcripcion.motor debe ser faster-whisper o whisper-http.")
