"""Estado compartido y panel web (servidor HTTP con eventos SSE)."""
import json
import queue
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGINA = Path(__file__).with_name("index.html")


class Estado:
    def __init__(self):
        self.lineas = deque(maxlen=400)  # (t, texto)
        self.subs = []
        self.lock = threading.Lock()
        self.respuesta = ""
        self.pausa = False
        self.audio = deque(maxlen=400)  # 40 s en bloques de 100 ms
        self.ultima_voz = 0.0

    def emitir(self, tipo, datos):
        msg = f"event: {tipo}\ndata: {json.dumps(datos, ensure_ascii=False)}\n\n".encode()
        with self.lock:
            for q in list(self.subs):
                q.put(msg)

    def reciente(self, segundos):
        ahora = time.time()
        return " ".join(t for ts, t in self.lineas if ahora - ts <= segundos)


def servidor(estado, preguntar, inyectar, host, puerto):
    """preguntar(texto|None) pide una respuesta; inyectar(texto) añade una línea de transcripción (pruebas)."""

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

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
                    ini = json.dumps({"lineas": hist, "respuesta": estado.respuesta}, ensure_ascii=False)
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
                datos = json.dumps({"respuesta": estado.respuesta, "pausa": estado.pausa,
                                    "lineas": [t for _, t in list(estado.lineas)[-30:]]}, ensure_ascii=False)
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(datos.encode())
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
            if self.path == "/pausa":
                estado.pausa = not estado.pausa
                estado.emitir("pausa", {"pausa": estado.pausa})
            elif self.path == "/transcripcion":
                inyectar(str(cuerpo.get("texto", "")).strip())
            else:
                preguntar(str(cuerpo.get("texto", "")).strip() or None)
            self.send_response(204)
            self.end_headers()

    srv = ThreadingHTTPServer((host, puerto), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
