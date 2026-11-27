"""Barre variantes del detector sobre los DOS juegos de datos ya capturados.

Puntúa igual que pruebas/medir_maqueta.py (acierto por lámina una vez asentada
la imagen + histéresis real del vigía) y lista las combinaciones que dan 9/9.
"""
import itertools
import json
import statistics
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from apuntador.vigia import Vigia  # noqa: E402
from detector_variante import GuionVar  # noqa: E402

ASENTADO_S = 2.2


class EstadoFalso:
    def __init__(self):
        self.diapo = {"n": 0, "manual": False}
        self.cambios = []
        self.t = 0.0

    def fijar_diapo(self, n, confianza=1.0, manual=False):
        if self.diapo["n"] == n and self.diapo["manual"] == manual:
            return False
        self.diapo = {"n": n, "manual": manual}
        self.cambios.append((self.t, n))
        return True


def cargar(jsonl, tsv):
    lec = [json.loads(l) for l in Path(jsonl).read_text(encoding="utf-8").splitlines()
           if l.strip().startswith("{")]
    cam = []
    for linea in Path(tsv).read_text(encoding="utf-8").splitlines():
        if linea.strip():
            t0, n = linea.split("\t")
            cam.append((float(t0), int(n)))
    return lec, cam


def evaluar(guion, lecturas, cambios, umbral):
    det = [(l["t"], *guion.detectar(l.get("lineas") or [])) for l in lecturas]
    estado = EstadoFalso()
    vigia = Vigia(estado, {"umbral": umbral, "umbral_fuerte": 0.8,
                           "confirmaciones": 2})
    for t, n, c in det:
        estado.t = t
        vigia.proponer(n, c)

    aciertos = 0
    confs = []
    lats = []
    fallos = []
    for i, (t0, n) in enumerate(cambios):
        tfin = cambios[i + 1][0] if i + 1 < len(cambios) else 1e18
        tramo = [d for d in det if t0 + ASENTADO_S <= d[0] < tfin]
        if not tramo:
            fallos.append(f"{n}:sindatos")
            continue
        ok = all(d[1] == n for d in tramo)
        aciertos += ok
        c = statistics.mean(d[2] for d in tramo)
        confs.append(c)
        if not ok:
            fallos.append(f"{n}->{sorted({d[1] for d in tramo})}")
        cam = [t for t, m in estado.cambios if t >= t0 and m == n]
        if cam:
            lats.append(cam[0] - t0)
        elif ok:
            fallos.append(f"{n}:nollega(conf{c:.2f})")
    espurias = sorted({m for _, m in estado.cambios
                       if m not in {n for _, n in cambios}})
    return {"aciertos": aciertos, "total": len(cambios),
            "conf_min": min(confs) if confs else 0,
            "lat": statistics.mean(lats) if lats else 0,
            "n_lat": len(lats), "fallos": fallos, "espurias": espurias}


def main():
    datos = {
        "65": cargar("/tmp/vigia_65.jsonl", "/tmp/cambios_65.tsv"),
        "40": cargar("/tmp/vigia_40.jsonl", "/tmp/cambios_40.tsv"),
    }
    rejilla = list(itertools.product(
        [True, False],            # filtro_ui
        [3, 5],                   # peso_titulo
        [0.0, 0.25, 0.35, 0.5],   # bonus_linea
        [0.75, 0.6],              # mezcla
        [0.45, 0.38],             # umbral
    ))
    buenas = []
    print(f"{'ui':>5} {'tit':>3} {'bon':>5} {'mez':>5} {'umb':>5} "
          f"{'65':>5} {'40':>5} {'cmin65':>7} {'cmin40':>7}  notas")
    for ui, tit, bon, mez, umb in rejilla:
        g = GuionVar(filtro_ui=ui, peso_titulo=tit, bonus_linea=bon, mezcla=mez)
        r = {k: evaluar(g, *v, umb) for k, v in datos.items()}
        nota = []
        for k in ("65", "40"):
            if r[k]["fallos"]:
                nota.append(f"{k}:{','.join(r[k]['fallos'])}")
            if r[k]["espurias"]:
                nota.append(f"{k}!esp{r[k]['espurias']}")
        linea = (f"{str(ui):>5} {tit:>3} {bon:>5.2f} {mez:>5.2f} {umb:>5.2f} "
                 f"{r['65']['aciertos']}/{r['65']['total']:<3} "
                 f"{r['40']['aciertos']}/{r['40']['total']:<3} "
                 f"{r['65']['conf_min']:>7.2f} {r['40']['conf_min']:>7.2f}  "
                 f"{'; '.join(nota)}")
        print(linea)
        if (r["65"]["aciertos"] == r["65"]["total"]
                and r["40"]["aciertos"] == r["40"]["total"]
                and not any(r[k]["fallos"] or r[k]["espurias"] for k in r)):
            buenas.append((ui, tit, bon, mez, umb, r))

    print("\n=== COMBINACIONES 9/9 y 9/9 SIN FALLOS NI ESPURIAS ===")
    for ui, tit, bon, mez, umb, r in buenas:
        print(f"ui={ui} titulo=x{tit} bonus={bon} mezcla={mez} umbral={umb} "
              f"| conf_min 65={r['65']['conf_min']:.2f} 40={r['40']['conf_min']:.2f} "
              f"| lat 65={r['65']['lat']:.2f}s({r['65']['n_lat']}) "
              f"40={r['40']['lat']:.2f}s({r['40']['n_lat']})")
    if not buenas:
        print("(ninguna)")


if __name__ == "__main__":
    main()
