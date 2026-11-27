#!/usr/bin/env python3
"""Prueba del contrato HTTP/SSE del panel de guion, sin IA ni audio.

    .venv/bin/python pruebas/probar_panel.py

Levanta el servidor real de apuntador/web.py, comprueba /guion (GET y POST),
el evento «diapo» por SSE, el «inicio» con la diapo dentro, y la histéresis
del vigía alimentada con las líneas reales del OCR de las 19 láminas.
"""
import json
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from apuntador import web, vigia  # noqa: E402
from apuntador.diapos import Guion  # noqa: E402

BASE = "http://127.0.0.1:8799"
fallos = []


def comprobar(nombre, condicion, detalle=""):
    print(f"  {'✓' if condicion else '✗'} {nombre}{(' — ' + str(detalle)) if detalle else ''}")
    if not condicion:
        fallos.append(nombre)


def get(ruta):
    with urllib.request.urlopen(BASE + ruta, timeout=5) as r:
        return json.loads(r.read())


def post(ruta, cuerpo):
    pet = urllib.request.Request(BASE + ruta, data=json.dumps(cuerpo).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(pet, timeout=5) as r:
        crudo = r.read()
    return json.loads(crudo) if crudo else None


def escuchar(eventos, listo):
    """Hilo que lee el SSE y guarda (tipo, datos)."""
    with urllib.request.urlopen(BASE + "/eventos", timeout=20) as r:
        tipo = None
        listo.set()
        for linea in r:
            linea = linea.decode().strip()
            if linea.startswith("event:"):
                tipo = linea.split(":", 1)[1].strip()
            elif linea.startswith("data:") and tipo:
                eventos.append((tipo, json.loads(linea.split(":", 1)[1].strip())))


def main():
    estado = web.Estado()
    estado.guion = Guion()
    srv = web.servidor(estado, lambda m: None, lambda t: None, "127.0.0.1", 8799)
    time.sleep(0.3)

    print("\n[1] estado inicial")
    g = get("/guion")
    comprobar("GET /guion responde el contrato",
              set(g) == {"n", "titulo", "guion", "confianza", "manual", "total"}, sorted(g))
    comprobar("total = 19", g["total"] == 19, g["total"])
    comprobar("arranca sin diapositiva", g["n"] == 0 and not g["manual"])

    print("\n[2] SSE: inicio trae la diapo")
    eventos, listo = [], threading.Event()
    threading.Thread(target=escuchar, args=(eventos, listo), daemon=True).start()
    listo.wait(5)
    time.sleep(0.4)
    ini = [d for t, d in eventos if t == "inicio"]
    comprobar("evento inicio recibido", bool(ini))
    comprobar("inicio incluye «diapo»", bool(ini) and "diapo" in ini[0], ini[0] if ini else "")

    print("\n[3] POST /guion {n: 7} (manual)")
    r = post("/guion", {"n": 7})
    comprobar("responde la diapo 7", r["n"] == 7 and r["manual"] is True)
    comprobar("trae el título real", r["titulo"].startswith("Construir curvas"), r["titulo"])
    comprobar("trae el guion", len(r["guion"]) > 400, f"{len(r['guion'])} caracteres")
    time.sleep(0.4)
    dia = [d for t, d in eventos if t == "diapo"]
    comprobar("llegó el evento SSE diapo", bool(dia) and dia[-1]["n"] == 7, dia[-1] if dia else "")
    comprobar("el evento cumple el contrato",
              bool(dia) and set(dia[-1]) == {"n", "titulo", "guion", "confianza", "manual"},
              sorted(dia[-1]) if dia else "")

    print("\n[4] POST /guion {delta: ±1}")
    comprobar("delta +1 -> 8", post("/guion", {"delta": 1})["n"] == 8)
    comprobar("delta -1 -> 7", post("/guion", {"delta": -1})["n"] == 7)
    post("/guion", {"n": 19})
    comprobar("delta +1 no pasa de 19", post("/guion", {"delta": 1})["n"] == 19)
    post("/guion", {"n": 1})
    comprobar("delta -1 no baja de 1", post("/guion", {"delta": -1})["n"] == 1)
    comprobar("diapo inexistente se ignora", post("/guion", {"n": 99})["n"] == 1)

    print("\n[5] vigía: histéresis con el OCR real de las láminas")
    cfg = {"binario": "vigia_pantalla", "intervalo_s": 1.5, "ancho": 1400, "pantalla": 0,
           "umbral": 0.45, "umbral_fuerte": 0.8, "confirmaciones": 2}
    v = vigia.Vigia(estado, cfg)
    post("/guion", {"n": 3})  # el usuario manda
    comprobar("una lectura floja no mueve nada",
              v.proponer(12, 0.30) is False and estado.diapo["n"] == 3)
    comprobar("una lectura segura rompe el modo manual",
              v.proponer(12, 0.91) is True and estado.diapo["n"] == 12
              and estado.diapo["manual"] is False)
    comprobar("una sola lectura media no cambia de lámina", v.proponer(5, 0.50) is False)
    comprobar("dos lecturas medias seguidas sí", v.proponer(5, 0.50) is True
              and estado.diapo["n"] == 5)
    post("/guion", {"n": 0})
    comprobar("POST {n:0} vuelve a automático", get("/guion")["manual"] is False)

    print("\n[6] secuencia completa de las 19 láminas por el vigía")
    dumps = RAIZ / "pruebas" / "ocr_diapos.jsonl"
    if dumps.is_file():
        estado.diapo = dict(web.SIN_DIAPO)
        v = vigia.Vigia(estado, cfg)
        bien, visto = 0, []
        for linea in dumps.read_text(encoding="utf-8").splitlines():
            if not linea.strip():
                continue
            esperado, _, crudo = linea.partition(" ")
            d = json.loads(crudo)
            v._lectura(json.dumps(d))
            v._lectura(json.dumps(d))  # dos lecturas = una diapo estable
            visto.append(estado.diapo["n"])
            bien += estado.diapo["n"] == int(esperado)
        comprobar(f"el vigía sigue las 19 en orden ({bien}/19)", bien == 19, visto)
    else:
        print(f"  (sin {dumps.name}: ejecuta primero pruebas/probar_diapos.py --guardar)")

    srv.shutdown()
    print(f"\n  {'TODO BIEN' if not fallos else 'FALLOS: ' + ', '.join(fallos)}\n")
    return 1 if fallos else 0


if __name__ == "__main__":
    raise SystemExit(main())
