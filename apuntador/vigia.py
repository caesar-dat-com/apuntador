"""Vigía de diapositivas: mira la pantalla por OCR y dice qué lámina toca.

Lanza el binario `vigia_pantalla` (ScreenCaptureKit + Vision), que escupe una
línea JSON por lectura, y pasa esas líneas al detector de `diapos.py`.
Para no bailar entre láminas parecidas exige confirmación: una lectura floja
no cambia nada, y en modo manual solo manda una detección muy segura.

No guarda imágenes en disco: solo el texto vive, y solo en memoria.
"""
import json
import subprocess
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


class Vigia:
    def __init__(self, estado, cfg):
        self.estado = estado
        self.cfg = cfg
        self.proc = None
        self.parar = threading.Event()
        self.ultimo_n = 0
        self.repeticiones = 0
        self.lecturas = 0
        self.ms = 0

    # --- ciclo de vida ----------------------------------------------------
    def arrancar(self):
        threading.Thread(target=self._bucle, daemon=True).start()
        return self

    def cerrar(self):
        self.parar.set()
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    def _orden(self):
        binario = Path(self.cfg["binario"])
        if not binario.is_absolute():
            binario = RAIZ / binario
        return [str(binario),
                "--intervalo", str(self.cfg["intervalo_s"]),
                "--ancho", str(self.cfg["ancho"]),
                "--pantalla", str(self.cfg["pantalla"])]

    def _bucle(self):
        """Mantiene vivo al binario; si se cae, reintenta con pausas crecientes."""
        orden = self._orden()
        if not Path(orden[0]).exists():
            print(f"[vigía] no encuentro {orden[0]}; el panel de guion queda en manual")
            return
        for intento in range(1, 6):
            if self.parar.is_set():
                return
            try:
                self.proc = subprocess.Popen(orden, stdout=subprocess.PIPE,
                                             stderr=subprocess.PIPE, text=True, bufsize=1)
            except OSError as e:
                print(f"[vigía] no puedo lanzarlo: {e}")
                return
            threading.Thread(target=self._quejas, args=(self.proc,), daemon=True).start()
            for linea in self.proc.stdout:
                if self.parar.is_set():
                    break
                self._lectura(linea)
            if self.parar.is_set():
                return
            espera = min(30, 2 * intento)
            print(f"[vigía] se cerró el vigía de pantalla; reintento en {espera}s "
                  f"({intento}/5) — ¿falta el permiso de Grabación de pantalla?")
            time.sleep(espera)
        print("[vigía] me rindo con la pantalla; el panel de guion sigue en manual")

    def _quejas(self, proc):
        for linea in proc.stderr:
            linea = linea.strip()
            if linea:
                print(f"[vigía] {linea}")

    # --- una lectura del OCR ---------------------------------------------
    def _lectura(self, linea):
        linea = linea.strip()
        if not linea.startswith("{"):
            return
        try:
            dato = json.loads(linea)
        except json.JSONDecodeError:
            return
        guion = self.estado.guion
        if guion is None:
            return
        self.lecturas += 1
        self.ms = int(dato.get("ms_cap", 0)) + int(dato.get("ms_ocr", 0))
        n, confianza = guion.detectar(dato.get("lineas") or [])
        self.proponer(n, confianza)

    def proponer(self, n, confianza):
        """Aplica la histéresis y, si procede, fija la diapositiva."""
        cfg = self.cfg
        if not n or confianza < cfg["umbral"]:
            self.repeticiones = 0
            return False
        if n == self.ultimo_n:
            self.repeticiones += 1
        else:
            self.ultimo_n, self.repeticiones = n, 1
        actual = self.estado.diapo
        if n == actual["n"] and not actual["manual"]:
            return False
        seguro = confianza >= cfg["umbral_fuerte"]
        if self.repeticiones < cfg["confirmaciones"] and not seguro:
            return False
        if actual["manual"] and not seguro:
            return False  # mandas tú hasta que la pantalla hable claro
        return self.estado.fijar_diapo(n, confianza, manual=False)


def arrancar(estado, cfg):
    """Atajo: crea el vigía y lo pone en marcha."""
    return Vigia(estado, cfg).arrancar()
