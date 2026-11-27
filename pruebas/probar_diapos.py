#!/usr/bin/env python3
"""Prueba real del detector: OCR de las 19 diapositivas y acierto del guion.

    .venv/bin/python pruebas/probar_diapos.py            # las 19 imágenes
    .venv/bin/python pruebas/probar_diapos.py --ruido    # + barra de menús y otra ventana

Mide también el tiempo del OCR, que es el límite de latencia del vigía.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from apuntador.diapos import Guion  # noqa: E402

RUIDO = ["Keynote", "Archivo Edición Insertar Diapositiva Formato Organizar Ver Ventana Ayuda",
         "Zoom", "Silenciar  Iniciar video  Participantes  Chat  Compartir pantalla  Finalizar",
         "Está compartiendo la pantalla", "Notas del presentador", "Apuntador ADA"]


def ocr(binario, imagen):
    t0 = time.time()
    r = subprocess.run([str(binario), "--imagen", str(imagen)],
                       capture_output=True, text=True, timeout=120)
    ms = int((time.time() - t0) * 1000)
    if r.returncode != 0:
        raise SystemExit(f"el vigía falló con {imagen.name}: {r.stderr.strip()}")
    return json.loads(r.stdout.strip().splitlines()[-1]), ms


def main():
    con_ruido = "--ruido" in sys.argv
    binario = RAIZ / "vigia_pantalla"
    carpeta = RAIZ / "material" / "diapositivas"
    guion = Guion()
    imagenes = sorted(carpeta.glob("D*.png"))
    if not imagenes:
        raise SystemExit(f"no hay imágenes en {carpeta}")
    print(f"{len(imagenes)} diapositivas · guion con {guion.total} · "
          f"{'con ruido de pantalla' if con_ruido else 'imagen limpia'}\n")
    aciertos, tiempos, confianzas, fallos = 0, [], [], []
    for img in imagenes:
        esperado = int(img.stem[1:])
        dato, ms_total = ocr(binario, img)
        lineas = dato["lineas"] + (RUIDO if con_ruido else [])
        t0 = time.time()
        n, conf = guion.detectar(lineas)
        ms_det = (time.time() - t0) * 1000
        bien = n == esperado
        aciertos += bien
        tiempos.append((dato["ms_ocr"], ms_det, ms_total))
        confianzas.append(conf)
        if not bien:
            fallos.append((esperado, n, conf))
        print(f"  D{esperado:02d}  ->  D{n:02d}  conf {conf:5.3f}  "
              f"{'✓' if bien else '✗'}   ocr {dato['ms_ocr']:3d} ms · "
              f"detección {ms_det:4.1f} ms · proceso {ms_total} ms   "
              f"{guion.diapos[n]['titulo'][:42] if n else ''}")
    ocr_ms = [t[0] for t in tiempos]
    det_ms = [t[1] for t in tiempos]
    print(f"\n  ACIERTOS {aciertos}/{len(imagenes)}"
          f"   confianza media {sum(confianzas)/len(confianzas):.3f}"
          f"   mínima {min(confianzas):.3f}")
    print(f"  OCR {min(ocr_ms)}–{max(ocr_ms)} ms (media {sum(ocr_ms)/len(ocr_ms):.0f})"
          f" · detección {min(det_ms):.1f}–{max(det_ms):.1f} ms"
          f" · total por lectura {sum(t[2] for t in tiempos)/len(tiempos):.0f} ms")
    for e, n, c in fallos:
        print(f"  ✗ esperaba D{e:02d} y dio D{n:02d} ({c})")
    return 0 if aciertos == len(imagenes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
