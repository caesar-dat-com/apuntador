"""Orquesta todo: contexto → proveedor de IA → transcripción → panel web → overlay."""
import argparse
import queue
import re
import subprocess
import sys
import threading
import time

import numpy as np

import proveedores
from apuntador import audio as audio_mod
from apuntador import web
from apuntador.config import ConfigError, cargar, main_seguro
from apuntador.transcripcion import crear_motor

CUES = re.compile(
    r"[¿?]|\b(qu[eé]|c[oó]mo|por\s*qu[eé]|cu[aá]l(es)?|cu[aá]nt[oa]s?|d[oó]nde|cu[aá]ndo|qui[eé]n|"
    r"expli(ca|que|quen|car|came|quenos)|podr[ií]a[ns]?|puede[ns]?|pod[eé]s|me\s+dices|nos\s+dices|"
    r"justifi|ventaja|desventaja|diferencia|por\s+qu[eé]\s+no|qu[eé]\s+pasa\s+si)\b",
    re.I,
)


class Sesion:
    """Envuelve al proveedor: una pregunta a la vez, emite el streaming al panel web."""

    def __init__(self, estado, prov):
        self.estado, self.prov = estado, prov
        self.id = 0
        self.lock = threading.Lock()

    def enviar(self, texto):
        with self.lock:
            self.id += 1
            id_, t0 = self.id, time.time()
            self.estado.emitir("respuesta", {"id": id_, "texto": "…", "fin": False})
            try:
                final = self.prov.responder(
                    texto, lambda t: self.estado.emitir("respuesta", {"id": id_, "texto": t, "fin": False}))
            except Exception as e:  # noqa: BLE001
                final = f"⚠️ error de la IA: {e}"
            final = final or "(respuesta vacía)"
            self.estado.respuesta = final
            self.estado.emitir("respuesta", {"id": id_, "texto": final, "fin": True,
                                             "seg": round(time.time() - t0, 1)})


def args_cli():
    ap = argparse.ArgumentParser(prog="apuntador", description="Apuntador en vivo con IA (ver README.md).")
    ap.add_argument("--config", help="ruta a config.yaml (por defecto ./config.yaml)")
    ap.add_argument("--sin-audio", action="store_true",
                    help="no capturar audio ni cargar transcripción: solo panel + IA (pruebas; inyecta con POST /transcripcion)")
    ap.add_argument("--manual", action="store_true", help="no responder solo; únicamente con el botón")
    ap.add_argument("--overlay", action="store_true", help="abrir solo la ventana flotante (con el programa ya en marcha)")
    return ap.parse_args()


def principal():
    main_seguro(_principal)


def _principal():
    a = args_cli()
    if a.overlay:
        from apuntador.overlay import principal as overlay
        return overlay()
    cfg = cargar(a.config)
    cp, ct = cfg["comportamiento"], cfg["transcripcion"]
    from construir_contexto import construir
    sistema, resumen = construir(cfg)
    print(f"[contexto] {resumen}")
    prov = proveedores.crear(cfg, sistema)
    print(f"[ia] {cfg['ia']['proveedor']} / {cfg['ia']['modelo']}")

    estado = web.Estado()
    sesion = Sesion(estado, prov)
    motor = None if a.sin_audio else crear_motor(ct)
    lock_motor = threading.Lock()
    ultimo = [0.0]
    cola_texto = queue.Queue()

    def hilo(f, *args):
        threading.Thread(target=f, args=args, daemon=True).start()

    def preguntar(manual=None):
        ultimo[0] = time.time()
        msg = f"TRANSCRIPCIÓN RECIENTE por frases (más nuevo al final):\n{estado.reciente(cp['ventana_transcripcion_s']) or '(vacía)'}"
        if manual:
            msg += f"\n\nPREGUNTA ESCRITA POR EL USUARIO: {manual}"
        sesion.enviar(msg)

    def nueva_linea(texto):
        estado.lineas.append((time.time(), texto))
        estado.emitir("linea", {"texto": texto})
        print("›", texto)

    pendiente = threading.Event()
    desde = [0.0]
    trabajando = threading.Event()
    frases = queue.Queue()

    def procesar_texto(texto):
        if not texto or len(texto) < 4:
            return
        nueva_linea(texto)
        if not a.manual and cp["automatico"] and CUES.search(texto) and time.time() - ultimo[0] > 4:
            if not pendiente.is_set():
                desde[0] = time.time()
            pendiente.set()
            estado.emitir("linea", {"texto": "   ⏳ pregunta detectada; espero a que terminen…"})

    def inyectar(texto):
        hilo(procesar_texto, texto)

    srv = web.servidor(estado, lambda m: hilo(preguntar, m), inyectar, cfg["web"]["host"], cfg["web"]["puerto"])
    print(f"[web] http://{cfg['web']['host']}:{cfg['web']['puerto']}")

    overlay_proc = None
    if cfg["overlay"]["activo"]:
        overlay_proc = subprocess.Popen([sys.executable, "-m", "apuntador", "--overlay"] +
                                        (["--config", a.config] if a.config else []))

    if cp["mensaje_calentamiento"]:
        hilo(sesion.enviar, "CALENTAR")

    def vigia():
        while True:
            time.sleep(0.2)
            if pendiente.is_set() and (
                    (frases.empty() and not trabajando.is_set()
                     and time.time() - estado.ultima_voz >= cp["espera_s"])
                    or time.time() - desde[0] >= 4):  # con ruido de fondo nunca hay silencio total
                pendiente.clear()
                if not estado.pausa:
                    preguntar()

    threading.Thread(target=vigia, daemon=True).start()

    if not a.sin_audio:
        devs = audio_mod.dispositivos(cfg)
        crudo = queue.Queue()
        threading.Thread(target=audio_mod.captura, args=(devs, crudo, cfg["audio"]["usuario_audio"]), daemon=True).start()
        threading.Thread(target=audio_mod.segmentador, args=(crudo, frases, estado, cfg["segmentador"]),
                         daemon=True).start()
        print(f"[audio] escuchando {devs}. Ctrl+C para salir.")
    else:
        print("[audio] desactivado (--sin-audio). Ctrl+C para salir.")

    try:
        while True:
            if a.sin_audio:
                time.sleep(0.5)
                continue
            audio = [frases.get()]
            trabajando.set()
            while not frases.empty():  # si hay atraso, una sola pasada
                audio.append(frases.get())
            audio = np.concatenate(audio)[-audio_mod.SR * 28:]
            try:
                with lock_motor:
                    texto = motor(audio)
            except Exception as e:  # noqa: BLE001
                print("[transcripción] error:", e)
                texto = ""
            trabajando.clear()
            procesar_texto(texto)
    except KeyboardInterrupt:
        pass
    finally:
        if overlay_proc:
            overlay_proc.terminate()
        srv.shutdown()
        prov.cerrar()
