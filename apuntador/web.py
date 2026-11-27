"""Estado compartido y panel web (servidor HTTP con eventos SSE)."""
import json
import queue
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGINA = Path(__file__).with_name("index.html")

SIN_DIAPO = {"n": 0, "titulo": "", "guion": "", "confianza": 0.0, "manual": False}


class Estado:
    def __init__(self):
        self.lineas = deque(maxlen=400)  # (t, texto)
        self.subs = []
        self.lock = threading.Lock()
        self.respuesta = ""
        self.pausa = False
        self.audio = deque(maxlen=400)  # 40 s en bloques de 100 ms
        self.ultima_voz = 0.0
        self.guion = None  # objeto diapos.Guion, si hay material
        self.diapo = dict(SIN_DIAPO)
        self.lock_diapo = threading.Lock()

    def emitir(self, tipo, datos):
        msg = f"event: {tipo}\ndata: {json.dumps(datos, ensure_ascii=False)}\n\n".encode()
        with self.lock:
            for q in list(self.subs):
                q.put(msg)

    def reciente(self, segundos):
        ahora = time.time()
        return " ".join(t for ts, t in self.lineas if ahora - ts <= segundos)

    # --- diapositiva en curso --------------------------------------------
    @property
    def total_diapos(self):
        return self.guion.total if self.guion else 0

    def fijar_diapo(self, n, confianza=1.0, manual=False):
        """Cambia la lámina en curso y la publica por SSE. n=0 vuelve a automático."""
        if self.guion is None:
            return False
        with self.lock_diapo:
            anterior = self.diapo
            if not n:  # soltar el mando: se queda donde está, pero ya no es manual
                if not anterior["manual"]:
                    return False
                ficha = dict(anterior, manual=False)
            else:
                if not self.guion.existe(n):
                    return False
                ficha = self.guion.ficha(n, confianza, manual)
                if ficha["n"] == anterior["n"] and ficha["manual"] == anterior["manual"]:
                    self.diapo = ficha  # solo refresca la confianza, sin avisar
                    return False
            self.diapo = ficha
        self.emitir("diapo", ficha)
        return True


def servidor(estado, preguntar, inyectar, host, puerto):
    """preguntar(texto|None) pide una respuesta; inyectar(texto) añade una línea de transcripción (pruebas)."""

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
            if self.path == "/eventos":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                q = queue.Queue()
                with estado.lock:
                    estado.subs.append(q)
                try:
                    hist = [t for _, t in list(estado.lineas)[-30:]]
                    ini = json.dumps({"lineas": hist, "respuesta": estado.respuesta,
                                      "diapo": estado.diapo}, ensure_ascii=False)
                    self.wfile.write(f"event: inicio\ndata: {ini}\n\n".encode())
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
                    with estado.lock:
                        estado.subs.remove(q)
                return
            if self.path == "/estado":  # para comprobar por curl sin SSE
                return self._json({"respuesta": estado.respuesta, "pausa": estado.pausa,
                                   "lineas": [t for _, t in list(estado.lineas)[-30:]],
                                   "diapo": estado.diapo})
            if self.path == "/guion":  # la diapositiva que el panel debe mostrar
                return self._json(dict(estado.diapo, total=estado.total_diapos))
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
                return self._json(self._mandar_diapo(cuerpo))
            if self.path == "/pausa":
                estado.pausa = not estado.pausa
                estado.emitir("pausa", {"pausa": estado.pausa})
            elif self.path == "/transcripcion":
                inyectar(str(cuerpo.get("texto", "")).strip())
            else:
                preguntar(str(cuerpo.get("texto", "")).strip() or None)
            self.send_response(204)
            self.end_headers()

        def _mandar_diapo(self, cuerpo):
            """POST /guion: {"n": k} fija la lámina, {"n": 0} vuelve a automático,
            {"delta": -1|1} retrocede o avanza una."""
            try:
                delta = int(cuerpo.get("delta") or 0)
                pedida = int(cuerpo.get("n", 0) or 0)
            except (TypeError, ValueError):
                delta, pedida = 0, 0
            if delta:
                total = estado.total_diapos or 1
                base = estado.diapo["n"] or 1
                pedida = min(total, max(1, base + (1 if delta > 0 else -1)))
            estado.fijar_diapo(pedida, 1.0, manual=bool(pedida))
            return dict(estado.diapo, total=estado.total_diapos)

    srv = ThreadingHTTPServer((host, puerto), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
