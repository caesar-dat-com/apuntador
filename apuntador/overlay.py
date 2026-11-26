#!/usr/bin/env python3
"""Ventana flotante transparente del apuntador (GTK3, siempre encima). Solo Linux/X11.

Ratón: arrastrar con clic izquierdo · clic derecho: fijar/soltar · doble clic: responder ya
Rueda: tamaño de letra · Ctrl+rueda: opacidad del fondo · clic central: redimensionar
Teclas (configurables en overlay.atajos): cerrar, responder, fijar.
Ejecutar:  ./apuntador.sh --overlay   (con el programa principal ya en marcha)
"""
import json
import threading
import time
import urllib.request

from apuntador.config import ConfigError, cargar, main_seguro

try:
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GLib, Gtk, Pango
except (ImportError, ValueError):
    Gtk = None


class Overlay(Gtk.Window if Gtk else object):
    def __init__(self, cfg):
        super().__init__(title="Apuntador")
        o = cfg["overlay"]
        self.url = f"http://127.0.0.1:{cfg['web']['puerto']}"
        self.atajos = {k: v.lower() for k, v in o["atajos"].items()}
        self.alfa, self.letra = o["opacidad_fondo"], o["tamano_letra"]
        self.pausa = False
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_default_size(o["ancho"], o["alto"])
        self.move(o["x"], o["y"])
        vis = self.get_screen().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.connect("button-press-event", self.clic)
        self.connect("scroll-event", self.rueda)
        self.connect("key-press-event", self.tecla)
        self.add_events(0xFFFFFF)

        caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=12)
        self.estado = self.etiqueta(0.6)
        self.resp = self.etiqueta(1.0)
        self.vieja = self.etiqueta(0.55)
        self.trans = self.etiqueta(0.6)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        dentro = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        dentro.pack_start(self.resp, False, False, 0)
        dentro.pack_start(self.vieja, False, False, 0)
        scroll.add(dentro)
        caja.pack_start(self.estado, False, False, 0)
        caja.pack_start(scroll, True, True, 0)
        caja.pack_start(self.trans, False, False, 0)
        self.add(caja)

        css = Gtk.CssProvider()
        css.load_from_data(b"""
            * { background: transparent; color: #fff;
                text-shadow: 0 0 3px #000, 0 0 2px #000, 1px 1px 2px #000; }
            scrollbar { opacity: 0.3; }""")
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        self.css_fondo = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), self.css_fondo,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self.fondo()
        self.actual = ""
        self.aplicar_letra()
        self.estado.set_text("conectando…")
        threading.Thread(target=self.escuchar, daemon=True).start()

    def etiqueta(self, opac):
        lab = Gtk.Label(xalign=0, yalign=0)
        lab.set_line_wrap(True)
        lab.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        lab.set_opacity(opac)
        lab.set_selectable(False)
        return lab

    def aplicar_letra(self):
        for lab, f in ((self.resp, 1.0), (self.vieja, 0.75), (self.trans, 0.7), (self.estado, 0.65)):
            lab.modify_font(Pango.FontDescription(f"Sans {max(7, round(self.letra * f))}"))

    def fondo(self):
        self.css_fondo.load_from_data(f"window {{ background-color: rgba(0,0,0,{self.alfa:.2f}); }}".encode())

    def tecla(self, w, e):
        nombre = (Gdk.keyval_name(e.keyval) or "").lower()
        if nombre == self.atajos["cerrar"]:
            Gtk.main_quit()
        elif nombre == self.atajos["responder"]:
            self.post("/preguntar", {"texto": ""})
        elif nombre == self.atajos["fijar"]:
            self.post("/pausa", {})

    def clic(self, w, e):
        if e.button == 1 and e.type == Gdk.EventType.DOUBLE_BUTTON_PRESS:
            self.post("/preguntar", {"texto": ""})
        elif e.button == 1:
            self.begin_move_drag(e.button, int(e.x_root), int(e.y_root), e.time)
        elif e.button == 3:
            self.post("/pausa", {})
        elif e.button == 2:
            self.begin_resize_drag(Gdk.WindowEdge.SOUTH_EAST, e.button, int(e.x_root), int(e.y_root), e.time)

    def rueda(self, w, e):
        arriba = e.direction == Gdk.ScrollDirection.UP or (
            e.direction == Gdk.ScrollDirection.SMOOTH and e.delta_y < 0)
        if e.state & Gdk.ModifierType.CONTROL_MASK:
            self.alfa = min(0.9, max(0.0, self.alfa + (0.05 if arriba else -0.05)))
            self.fondo()
        else:
            self.letra = min(40, max(8, self.letra + (1 if arriba else -1)))
            self.aplicar_letra()
        return True

    def post(self, ruta, datos):
        def ir():
            try:
                urllib.request.urlopen(urllib.request.Request(self.url + ruta, json.dumps(datos).encode()), timeout=5)
            except Exception:  # noqa: BLE001
                pass
        threading.Thread(target=ir, daemon=True).start()

    def evento(self, tipo, d):
        if tipo == "inicio":
            self.resp.set_text(d.get("respuesta") or "Esperando pregunta…")
            self.actual = d.get("respuesta") or ""
            self.trans.set_text(" · ".join(d.get("lineas", [])[-2:]))
            self.estado.set_text("● escuchando" + ("  ⏸ FIJADA" if self.pausa else ""))
        elif tipo == "linea":
            self.trans.set_text(d["texto"])
        elif tipo == "respuesta":
            if d.get("id") != getattr(self, "id_actual", None):
                if self.actual and self.actual != "listo":
                    self.vieja.set_text("— anterior —\n" + self.actual)
                self.id_actual = d.get("id")
            self.actual = d["texto"]
            self.resp.set_text(d["texto"])
            fin = f"✓ {d['seg']} s" if d.get("fin") and d.get("seg") else ("" if d.get("fin") else "pensando…")
            self.estado.set_text(f"● {fin}" + ("  ⏸ FIJADA" if self.pausa else ""))
        elif tipo == "pausa":
            self.pausa = d["pausa"]
            self.estado.set_text("● " + ("⏸ FIJADA (clic derecho para soltar)" if self.pausa else "auto"))
        return False

    def escuchar(self):
        while True:
            try:
                with urllib.request.urlopen(self.url + "/eventos", timeout=60) as r:
                    tipo = None
                    for linea in r:
                        linea = linea.decode().rstrip("\n")
                        if linea.startswith("event: "):
                            tipo = linea[7:]
                        elif linea.startswith("data: ") and tipo:
                            GLib.idle_add(self.evento, tipo, json.loads(linea[6:]))
            except Exception:  # noqa: BLE001
                GLib.idle_add(self.estado.set_text, "⚠️ sin conexión con el apuntador, reintentando…")
                time.sleep(2)


def principal():
    cfg = cargar()
    if Gtk is None:
        raise ConfigError("El overlay necesita GTK3 para Python (PyGObject).\n"
                          "  Instálalo con: sudo apt install python3-gi gir1.2-gtk-3.0\n"
                          "  y recrea el entorno con ./instalar.sh (usa --system-site-packages).\n"
                          "  Mientras tanto puedes usar el panel web.")
    w = Overlay(cfg)
    w.connect("destroy", Gtk.main_quit)
    w.show_all()
    Gtk.main()


if __name__ == "__main__":
    main_seguro(principal)
