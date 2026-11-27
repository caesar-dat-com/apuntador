"""Crea (o recrea) un dispositivo de SALIDA MÚLTIPLE llamado «Apuntador»
= tu salida actual (altavoces o audífonos) + BlackHole 2ch,
y lo deja como salida del sistema.

Así sigues oyendo la llamada por los audífonos y el apuntador puede escuchar
ESE MISMO audio (no tu micrófono, así que tu voz no entra).

Uso:  .venv/bin/python -m apuntador.multisalida [--salida "AirPods de César"]
      .venv/bin/python -m apuntador.multisalida --restaurar
"""
import argparse
import ctypes
import json
import subprocess
import sys

import objc
from Foundation import NSDictionary, NSNumber, NSString

NOMBRE = "Apuntador (salida)"
UID_AGG = "ApuntadorMultiSalidaUID"
UID_BH = "BlackHole2ch_UID"

ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
ca.AudioHardwareCreateAggregateDevice.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
ca.AudioHardwareCreateAggregateDevice.restype = ctypes.c_int32
ca.AudioHardwareDestroyAggregateDevice.argtypes = [ctypes.c_uint32]
ca.AudioHardwareDestroyAggregateDevice.restype = ctypes.c_int32

SW = "/opt/homebrew/bin/SwitchAudioSource"


def dispositivos():
    out = subprocess.run([SW, "-a", "-f", "json"], capture_output=True, text=True).stdout
    devs = []
    for linea in out.splitlines():
        linea = linea.strip()
        if linea:
            try:
                devs.append(json.loads(linea))
            except json.JSONDecodeError:
                pass
    return devs


def salida_actual():
    return subprocess.run([SW, "-c", "-t", "output"], capture_output=True, text=True).stdout.strip()


def uid_de(nombre, tipo="output"):
    for d in dispositivos():
        if d.get("name") == nombre and d.get("type") == tipo:
            return d.get("uid"), int(d.get("id"))
    return None, None


def destruir_viejo():
    _, id_ = uid_de(NOMBRE)
    if id_:
        ca.AudioHardwareDestroyAggregateDevice(ctypes.c_uint32(id_))
        return True
    return False


def crear(uid_salida):
    sub = [NSDictionary.dictionaryWithObjectsAndKeys_(NSString.stringWithString_(uid_salida), "uid", None),
           NSDictionary.dictionaryWithObjectsAndKeys_(NSString.stringWithString_(UID_BH), "uid",
                                                      NSNumber.numberWithInt_(1), "drift", None)]
    desc = NSDictionary.dictionaryWithObjectsAndKeys_(
        NSString.stringWithString_(NOMBRE), "name",
        NSString.stringWithString_(UID_AGG), "uid",
        sub, "subdevices",
        NSString.stringWithString_(uid_salida), "master",
        NSNumber.numberWithInt_(1), "stacked",      # stacked = salida múltiple
        NSNumber.numberWithInt_(0), "private",
        None)
    dev = ctypes.c_uint32(0)
    err = ca.AudioHardwareCreateAggregateDevice(ctypes.c_void_p(objc.pyobjc_id(desc)), ctypes.byref(dev))
    if err != 0:
        raise SystemExit(f"CoreAudio devolvió error {err} al crear la salida múltiple")
    return dev.value


def main():
    ap = argparse.ArgumentParser("multisalida")
    ap.add_argument("--salida", help="nombre del dispositivo por el que quieres oír (audífonos)")
    ap.add_argument("--restaurar", action="store_true", help="borrar el dispositivo y volver a la salida normal")
    a = ap.parse_args()

    if a.restaurar:
        destruir_viejo()
        for d in dispositivos():
            if d["type"] == "output" and d["name"] not in (NOMBRE, "BlackHole 2ch"):
                subprocess.run([SW, "-s", d["name"], "-t", "output"])
                print("salida restaurada:", d["name"])
                return
        return

    destino = a.salida or salida_actual()
    if destino == NOMBRE:
        print("ya estaba activo; lo recreo con la salida física")
        destino = None
        fisicos = [d for d in dispositivos()
                   if d["type"] == "output" and d["name"] not in (NOMBRE, "BlackHole 2ch")]
        # preferir audífonos / salida externa antes que los altavoces internos
        fisicos.sort(key=lambda d: d.get("uid", "") == "BuiltInSpeakerDevice")
        if fisicos:
            destino = fisicos[0]["name"]
        if not destino:
            raise SystemExit("no encuentro una salida física")
    uid, _ = uid_de(destino)
    if not uid:
        raise SystemExit(f"no encuentro la salida «{destino}». Disponibles: "
                         f"{[d['name'] for d in dispositivos() if d['type'] == 'output']}")
    destruir_viejo()
    crear(uid)
    subprocess.run([SW, "-s", NOMBRE, "-t", "output"])
    # OJO: la ENTRADA del sistema NO se toca: Chrome/Meet siguen usando tu micrófono real.
    print(f"listo: oyes por «{destino}» y el apuntador escucha por BlackHole")


if __name__ == "__main__":
    main()
