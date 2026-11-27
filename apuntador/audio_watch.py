"""Vigila los dispositivos de audio y mantiene SIEMPRE la salida múltiple
«Apuntador (salida)» = salida física actual (AirPods / altavoces) + BlackHole.

Si conectas o desconectas audífonos, lo rehace solo en unos segundos.
Uso:  .venv/bin/python -m apuntador.audio_watch
"""
import subprocess
import time

from apuntador import multisalida as ms


def fisicos():
    return [d for d in ms.dispositivos()
            if d["type"] == "output" and d["name"] not in (ms.NOMBRE, "BlackHole 2ch")]


def preferido(lista):
    # audífonos / salida externa antes que los altavoces internos
    orden = sorted(lista, key=lambda d: d.get("uid", "") == "BuiltInSpeakerDevice")
    return orden[0]["name"] if orden else None


def rehacer(nombre):
    uid, _ = ms.uid_de(nombre)
    if not uid:
        return False
    ms.destruir_viejo()
    ms.crear(uid)
    subprocess.run([ms.SW, "-s", ms.NOMBRE, "-t", "output"],
                   capture_output=True)
    print(f"[audio] salida múltiple sobre «{nombre}»", flush=True)
    return True


def main():
    firma = None
    while True:
        try:
            lista = fisicos()
            nueva_firma = tuple(sorted(d["name"] for d in lista))
            actual = ms.salida_actual()
            if nueva_firma != firma or actual != ms.NOMBRE:
                destino = preferido(lista)
                if destino and rehacer(destino):
                    firma = nueva_firma
        except Exception as e:
            print(f"[audio] aviso: {type(e).__name__}: {e}", flush=True)
        time.sleep(5)


if __name__ == "__main__":
    main()
