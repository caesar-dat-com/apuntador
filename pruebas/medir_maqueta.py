"""Mide aciertos y latencia del vigía sobre una grabación JSONL de lecturas.

Uso:  python3 pruebas/medir_maqueta.py /tmp/vigia_65.jsonl /tmp/cambios_65.tsv

El JSONL es lo que escupe `vigia_pantalla` (una lectura por línea, con `t`).
El TSV son los cambios de diapositiva de la maqueta: «t0<TAB>n».

Informa, por cada lámina:
  · si el detector acierta una vez asentada la imagen,
  · la confianza media,
  · si el OCR leyó el número del pie,
  · la latencia t0 -> el panel cambia (ya con la histéresis aplicada).
"""
import json
import statistics
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from apuntador.diapos import Guion, _numero_de_pagina  # noqa: E402
from apuntador.vigia import Vigia  # noqa: E402

ASENTADO_S = 2.2  # margen tras el cambio para no contar la imagen a medias


class EstadoFalso:
    """Lo mínimo que el vigía necesita del estado real."""

    def __init__(self, guion):
        self.guion = guion
        self.diapo = {"n": 0, "manual": False}
        self.cambios = []  # (t, n)
        self.t = 0.0

    def fijar_diapo(self, n, confianza=1.0, manual=False):
        if self.diapo["n"] == n and self.diapo["manual"] == manual:
            return False
        self.diapo = {"n": n, "manual": manual}
        self.cambios.append((self.t, n))
        return True


def leer_jsonl(ruta):
    lecturas = []
    for linea in Path(ruta).read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea.startswith("{"):
            continue
        try:
            lecturas.append(json.loads(linea))
        except json.JSONDecodeError:
            pass
    return lecturas


def main():
    jsonl, tsv = sys.argv[1], sys.argv[2]
    cfg = {"umbral": 0.45, "umbral_fuerte": 0.8, "confirmaciones": 2}
    guion = Guion()
    lecturas = leer_jsonl(jsonl)

    cambios = []
    for linea in Path(tsv).read_text(encoding="utf-8").splitlines():
        if linea.strip():
            t0, n = linea.split("\t")
            cambios.append((float(t0), int(n)))

    # 1) detección cruda, lectura a lectura
    for lec in lecturas:
        lec["det"], lec["conf"] = guion.detectar(lec.get("lineas") or [])
        lec["pie"] = _numero_de_pagina(lec.get("lineas") or [], guion.total)

    # 2) histéresis igual que en producción
    estado = EstadoFalso(guion)
    vigia = Vigia(estado, cfg)
    for lec in lecturas:
        estado.t = lec["t"]
        vigia.proponer(lec["det"], lec["conf"])

    print(f"lecturas={len(lecturas)}  cambios={len(cambios)}  "
          f"ms medio cap+ocr="
          f"{statistics.mean(l.get('ms_cap', 0) + l.get('ms_ocr', 0) for l in lecturas):.0f}")
    print(f"{'lám':>4} {'acierta':>8} {'conf':>6} {'pie':>5} {'latencia':>9}  detectadas")
    aciertos = pies = 0
    latencias = []
    for i, (t0, n) in enumerate(cambios):
        tfin = cambios[i + 1][0] if i + 1 < len(cambios) else 1e18
        tramo = [l for l in lecturas if t0 + ASENTADO_S <= l["t"] < tfin]
        if not tramo:
            print(f"{n:>4} {'SIN DATOS':>8}")
            continue
        bien = sum(1 for l in tramo if l["det"] == n)
        ok = bien == len(tramo)
        aciertos += ok
        conf = statistics.mean(l["conf"] for l in tramo)
        leyo_pie = sum(1 for l in tramo if l["pie"] == n)
        pies += leyo_pie > 0
        cam = [t for t, m in estado.cambios if t >= t0 and m == n]
        lat = f"{cam[0] - t0:.2f}s" if cam else "—"
        if cam:
            latencias.append(cam[0] - t0)
        vistas = sorted({l["det"] for l in tramo})
        print(f"{n:>4} {str(ok):>8} {conf:>6.2f} {leyo_pie:>2}/{len(tramo):<2} "
              f"{lat:>9}  {vistas}")

    print(f"\nACIERTOS {aciertos}/{len(cambios)}   "
          f"pie leído en {pies}/{len(cambios)} láminas")
    if latencias:
        print(f"latencia t0->panel: media {statistics.mean(latencias):.2f}s  "
              f"mín {min(latencias):.2f}s  máx {max(latencias):.2f}s  "
              f"({len(latencias)}/{len(cambios)} cambiaron)")


if __name__ == "__main__":
    main()
