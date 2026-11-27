#!/usr/bin/env python3
"""Simulador del backend de diapositivas — SOLO PARA PROBAR LA INTERFAZ.

Levanta un panel web falso que habla el mismo contrato que el apuntador real:

  GET  /            -> apuntador/index.html
  GET  /eventos     -> SSE con `inicio` (incluye `diapo`), `diapo`, `linea`, `respuesta`
  GET  /guion       -> {"n","titulo","guion","confianza","manual","total"}
  POST /guion       -> {"n": N} fija a mano · {"delta": ±1} mueve · {"n": 0} vuelve a automático

Los textos salen de material/diapos.json (19 diapositivas reales).

Uso:  .venv/bin/python pruebas/simulador_guion.py --puerto 8765 [--auto 12]
"""
import argparse
import json
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PAGINA = RAIZ / "apuntador" / "index.html"


def cargar_diapos():
    datos = json.loads((RAIZ / "material" / "diapos.json").read_text(encoding="utf-8"))
    if isinstance(datos, dict):
        datos = [datos[k] for k in sorted(datos, key=lambda k: int(k))]
    return [{"n": int(d.get("n") or i + 1), "titulo": d.get("titulo") or "",
             "guion": d.get("guion") or ""} for i, d in enumerate(datos)]


class Falso:
    def __init__(self, diapos):
        self.diapos = diapos
        self.total = len(diapos)
        self.n = 1
        self.manual = False
        self.confianza = 0.92
        self.subs = []
        self.lock = threading.Lock()

    def actual(self):
        d = dict(self.diapos[max(0, min(self.total, self.n) - 1)])
        d.update({"confianza": 1.0 if self.manual else self.confianza,
                  "manual": self.manual, "total": self.total})
        return d

    def emitir(self, tipo, datos):
        msg = f"event: {tipo}\ndata: {json.dumps(datos, ensure_ascii=False)}\n\n".encode()
        with self.lock:
            for q in list(self.subs):
                q.put(msg)

    def ir(self, n, manual=True, confianza=None):
        self.n = max(1, min(self.total, int(n)))
        self.manual = manual
        if confianza is not None:
            self.confianza = confianza
        self.emitir("diapo", self.actual())


def servir(est, host, puerto):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, datos, codigo=200):
            cuerpo = json.dumps(datos, ensure_ascii=False).encode()
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def do_GET(self):
            if self.path == "/guion":
                return self._json(est.actual())
            if self.path == "/eventos":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                q = queue.Queue()
                with est.lock:
                    est.subs.append(q)
                try:
                    ini = {"lineas": ["(simulador de diapositivas en marcha)"],
                           "respuesta": "", "diapo": est.actual()}
                    self.wfile.write(
                        f"event: inicio\ndata: {json.dumps(ini, ensure_ascii=False)}\n\n".encode())
                    self.wfile.flush()
                    while True:
                        try:
                            self.wfile.write(q.get(timeout=15))
                        except queue.Empty:
                            self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
                finally:
                    with est.lock:
                        if q in est.subs:
                            est.subs.remove(q)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(PAGINA.read_bytes())

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            try:
                cuerpo = json.loads(self.rfile.read(n) or b"{}")
            except json.JSONDecodeError:
                cuerpo = {}
            if self.path == "/guion":
                if "delta" in cuerpo:
                    est.ir(est.n + int(cuerpo["delta"]), manual=True)
                elif int(cuerpo.get("n") or 0) == 0:
                    est.manual = False
                    est.emitir("diapo", est.actual())
                else:
                    est.ir(int(cuerpo["n"]), manual=True)
                return self._json(est.actual())
            self.send_response(204)
            self.end_headers()

    srv = ThreadingHTTPServer((host, puerto), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def main():
    ap = argparse.ArgumentParser("simulador_guion")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--puerto", type=int, default=8765)
    ap.add_argument("--auto", type=float, default=0,
                    help="segundos entre avances automáticos (0 = quieto)")
    a = ap.parse_args()

    est = Falso(cargar_diapos())
    servir(est, a.host, a.puerto)
    print(f"simulador en http://{a.host}:{a.puerto}  ·  {est.total} diapositivas", flush=True)

    i = 0
    while True:
        if a.auto:
            time.sleep(a.auto)
            i += 1
            # una de cada tres con confianza baja, para ver el aviso del panel
            est.ir((est.n % est.total) + 1, manual=False,
                   confianza=0.41 if i % 3 == 0 else 0.93)
        else:
            time.sleep(3600)


if __name__ == "__main__":
    main()
