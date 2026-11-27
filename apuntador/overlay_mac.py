"""Overlay flotante para macOS: ventana siempre encima, transparente a los clics
y EXCLUIDA de las capturas y de compartir pantalla (NSWindowSharingNone).

Hay DOS ventanas:
  · IZQUIERDA — el diálogo en BURBUJAS: pregunta oída, respuesta rápida y respuesta buena.
  · DERECHA   — el GUION de la diapositiva que se está proyectando ahora mismo
                (cabecera «D07 · título» + guion completo, scrollable).

Las dos se alimentan del panel web del apuntador (SSE en /eventos).

Uso:  .venv/bin/python -m apuntador.overlay_mac [--config config.yaml]
"""
import argparse
import json
import re
import threading
import time
import urllib.request

import objc
from AppKit import (NSApplication, NSApplicationActivationPolicyAccessory, NSBackgroundColorAttributeName,
                    NSBackingStoreBuffered, NSColor, NSFont, NSFontAttributeName,
                    NSForegroundColorAttributeName, NSMakeRect, NSMutableParagraphStyle, NSPanel,
                    NSParagraphStyleAttributeName, NSScreen, NSScrollView, NSTextView,
                    NSWindowCollectionBehaviorCanJoinAllSpaces, NSWindowCollectionBehaviorFullScreenAuxiliary,
                    NSWindowCollectionBehaviorIgnoresCycle, NSWindowCollectionBehaviorStationary,
                    NSWindowSharingNone, NSWindowStyleMaskBorderless, NSWindowStyleMaskNonactivatingPanel)
from Foundation import NSAttributedString, NSMutableAttributedString, NSObject

NIVEL = 1000 + 2  # por encima de NSScreenSaverWindowLevel: tapa Zoom/Meet a pantalla completa
REFRESCO = 0.30   # s entre repintados: evita que el texto "salte" mientras llega en streaming
VUELTA_AUTO = 8.0  # s sin tocar la rueda -> vuelve solo al último mensaje

# --- ventana derecha (guion de la diapositiva) ------------------------------
GUION_TOTAL = 19          # nº de diapositivas por defecto si el backend no lo dice
GUION_CONFIANZA = 0.60    # por debajo de esto se avisa de que la detección es floja


def _limpiar(md):
    """Markdown mínimo -> texto plano legible."""
    t = re.sub(r"^#{1,6}\s*", "", md or "", flags=re.M)
    t = t.replace("**", "").replace("`", "")
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def _partir(texto):
    """Separa la salida del puente en (rápida, buena).

    El puente emite:   ⚡ \n <haiku> \n ★ sonnet \n <modelo principal>
    """
    t = texto or ""
    rapida, buena = "", ""
    m = re.search(r"★\s*\w*", t)
    if m:
        rapida, buena = t[:m.start()], t[m.end():]
    else:
        rapida = t
    rapida = re.sub(r"^\s*⚡\s*(rápida)?", "", rapida).strip()
    return _limpiar(rapida), _limpiar(buena)


class Puente(NSObject):
    """Recibe los bloques desde el hilo de red y los pinta en el hilo principal."""

    def initConVista_(self, vista):
        self = objc.super(Puente, self).init()
        self.vista = vista
        self.win = None
        self.scroll = None
        self.geo = None          # (x, borde_superior, ancho, alto_max)
        self.letra = 15.0
        self.auto = True         # seguir el último mensaje
        self.t_manual = 0.0      # cuándo tocó el usuario la rueda
        return self

    # --- estilos de burbuja -------------------------------------------------
    @objc.python_method
    def _attrs(self, rgb, alfa_fondo, blanco_texto=1.0):
        estilo = NSMutableParagraphStyle.alloc().init()
        estilo.setFirstLineHeadIndent_(8.0)
        estilo.setHeadIndent_(8.0)
        estilo.setTailIndent_(-8.0)
        estilo.setParagraphSpacing_(2.0)
        estilo.setLineSpacing_(1.0)
        a = {NSFontAttributeName: NSFont.monospacedSystemFontOfSize_weight_(self.letra, 0),
             NSForegroundColorAttributeName: NSColor.colorWithCalibratedWhite_alpha_(blanco_texto, 1.0),
             NSParagraphStyleAttributeName: estilo}
        if rgb is not None:
            r, g, b = rgb
            a[NSBackgroundColorAttributeName] = NSColor.colorWithCalibratedRed_green_blue_alpha_(
                r, g, b, alfa_fondo)
        return a

    def pintar_(self, bloques_json):
        try:
            bloques = json.loads(bloques_json)
        except Exception:
            bloques = [["info", str(bloques_json)]]

        ms = NSMutableAttributedString.alloc().init()

        def añade(txt, attrs):
            ms.appendAttributedString_(
                NSAttributedString.alloc().initWithString_attributes_(txt, attrs))

        estilos = {
            # tipo        color de fondo      alfa  brillo del texto  etiqueta
            "pregunta":  ((0.55, 0.55, 0.60), 0.30, 0.92, "🗣  "),
            "rapida":    ((1.00, 0.72, 0.15), 0.26, 1.00, "⚡  "),
            "claude":    ((0.25, 0.60, 1.00), 0.30, 1.00, "★  "),
            "oido":      (None,               0.00, 0.62, "👂 "),
            "info":      (None,               0.00, 0.80, ""),
        }
        for i, (tipo, texto) in enumerate(bloques):
            rgb, alfa, brillo, etiqueta = estilos.get(tipo, estilos["info"])
            attrs = self._attrs(rgb, alfa, brillo)
            cuerpo = (etiqueta + texto.replace("\n", "\n    ")).rstrip()
            # el relleno con espacios hace que el fondo parezca una burbuja
            añade("  " + cuerpo + "  ", attrs)
            if i != len(bloques) - 1:
                añade("\n\n", self._attrs(None, 0.0, 0.5))

        # ¿el usuario se había desplazado hacia arriba?
        clip = self.scroll.contentView() if self.scroll else None
        y_prev, al_fondo = 0.0, True
        if clip:
            b = clip.bounds()
            doc = self.vista.frame().size.height
            y_prev = b.origin.y
            al_fondo = (y_prev + b.size.height) >= (doc - 40.0)
            if not al_fondo and self.auto:
                self.auto = False
                self.t_manual = time.time()
            if not al_fondo:
                self.t_manual = max(self.t_manual, time.time() - VUELTA_AUTO + 8.0)

        self.vista.textStorage().setAttributedString_(ms)
        self._ajustar_alto()

        if self.auto or (time.time() - self.t_manual) > VUELTA_AUTO:
            self.auto = True
            n = self.vista.textStorage().length()
            self.vista.scrollRangeToVisible_((max(0, n - 1), 0))
        elif clip:
            clip.scrollToPoint_((0.0, y_prev))
            self.scroll.reflectScrolledClipView_(clip)

    @objc.python_method
    def _ajustar_alto(self):
        """La ventana crece o encoge con el texto: nunca corta el mensaje."""
        if not self.win or not self.geo:
            return
        x, borde, ancho, alto_max = self.geo
        lm = self.vista.layoutManager()
        tc = self.vista.textContainer()
        lm.ensureLayoutForTextContainer_(tc)
        usado = lm.usedRectForTextContainer_(tc)
        alto = min(max(90.0, usado.size.height + 28.0), alto_max)
        self.win.setFrame_display_(NSMakeRect(x, borde - alto, ancho, alto), True)


class PuenteGuion(NSObject):
    """Pinta la ventana DERECHA: cabecera de la diapo + su guion completo."""

    def initConVista_(self, vista):
        self = objc.super(PuenteGuion, self).init()
        self.vista = vista
        self.scroll = None
        self.letra = 15.0
        self.confianza_minima = GUION_CONFIANZA
        self.n_pintada = None     # para volver arriba solo al cambiar de diapo
        return self

    # --- estilos ------------------------------------------------------------
    @objc.python_method
    def _estilo(self, espacio_abajo, interlinea):
        e = NSMutableParagraphStyle.alloc().init()
        e.setFirstLineHeadIndent_(2.0)
        e.setHeadIndent_(2.0)
        e.setTailIndent_(-6.0)
        e.setParagraphSpacing_(espacio_abajo)
        e.setLineSpacing_(interlinea)
        return e

    @objc.python_method
    def _attrs(self, fuente, rgb, espacio_abajo=0.0, interlinea=3.0):
        r, g, b = rgb
        return {NSFontAttributeName: fuente,
                NSForegroundColorAttributeName:
                    NSColor.colorWithCalibratedRed_green_blue_alpha_(r, g, b, 1.0),
                NSParagraphStyleAttributeName: self._estilo(espacio_abajo, interlinea)}

    @objc.python_method
    def _añade_markdown(self, ms, texto, attrs, fuente_negrita):
        """Escribe el párrafo respetando los **resaltados** del guion."""
        negrita = dict(attrs)
        negrita[NSFontAttributeName] = fuente_negrita
        partes = re.split(r"\*\*(.+?)\*\*", texto, flags=re.S)
        for i, parte in enumerate(partes):
            if not parte:
                continue
            a = negrita if i % 2 else attrs
            ms.appendAttributedString_(
                NSAttributedString.alloc().initWithString_attributes_(parte, a))

    def pintar_(self, datos_json):
        try:
            d = json.loads(datos_json) or {}
        except Exception:
            d = {}

        base = self.letra
        f_titulo = NSFont.boldSystemFontOfSize_(base + 3.0)
        f_aviso = NSFont.systemFontOfSize_(base - 2.0)
        f_cuerpo = NSFont.systemFontOfSize_(base)
        f_fuerte = NSFont.boldSystemFontOfSize_(base)

        azul = (0.49, 0.77, 1.00)
        ambar = (1.00, 0.72, 0.15)
        gris = (0.58, 0.60, 0.65)
        blanco = (0.93, 0.94, 0.96)

        ms = NSMutableAttributedString.alloc().init()

        def añade(txt, attrs):
            ms.appendAttributedString_(
                NSAttributedString.alloc().initWithString_attributes_(txt, attrs))

        n = d.get("n")
        if not n:
            añade("· esperando diapositiva ·",
                  self._attrs(f_cuerpo, gris, 0.0, 3.0))
            self.vista.textStorage().setAttributedString_(ms)
            self.n_pintada = None
            return

        total = int(d.get("total") or GUION_TOTAL)
        titulo = (d.get("titulo") or "").strip()
        cabecera = "D%02d · %s" % (int(n), titulo) if titulo else "D%02d" % int(n)
        añade(cabecera + "\n", self._attrs(f_titulo, azul, 4.0, 2.0))

        manual = bool(d.get("manual"))
        try:
            conf = float(d.get("confianza") if d.get("confianza") is not None else 1.0)
        except (TypeError, ValueError):
            conf = 1.0
        pie = "%d de %d" % (int(n), total)
        if manual:
            pie += "   ✋ fijada a mano  ·  ← → mueve, «auto» vuelve"
        elif conf < self.confianza_minima:
            pie += "   ≈ detección poco segura (%d %%)" % round(conf * 100)
        añade(pie + "\n\n",
              self._attrs(f_aviso, ambar if (manual or conf < self.confianza_minima) else gris,
                          10.0, 2.0))

        guion = (d.get("guion") or "").strip()
        if not guion:
            añade("(sin guion para esta diapositiva)", self._attrs(f_cuerpo, gris, 0.0, 3.0))
        else:
            parrafos = [p.strip() for p in re.split(r"\n\s*\n", guion) if p.strip()]
            attrs = self._attrs(f_cuerpo, blanco, 11.0, 3.5)
            for i, p in enumerate(parrafos):
                self._añade_markdown(ms, p.replace("\n", " "), attrs, f_fuerte)
                if i != len(parrafos) - 1:
                    añade("\n", attrs)

        clip = self.scroll.contentView() if self.scroll else None
        y_prev = clip.bounds().origin.y if clip else 0.0
        cambio = (self.n_pintada != n)

        self.vista.textStorage().setAttributedString_(ms)

        if cambio:
            # diapo nueva: siempre se empieza a leer por arriba
            self.vista.scrollRangeToVisible_((0, 0))
            if clip:
                clip.scrollToPoint_((0.0, 0.0))
                self.scroll.reflectScrolledClipView_(clip)
            self.n_pintada = n
        elif clip:
            # mismo texto: respeta por dónde iba leyendo
            clip.scrollToPoint_((0.0, y_prev))
            self.scroll.reflectScrolledClipView_(clip)


class Estado:
    def __init__(self):
        self.items = []      # [{"id","pregunta","rapida","claude"}] más antiguo primero
        self.lineas = []
        self.cambio = True
        self.diapo = None    # {"n","titulo","guion","confianza","manual","total"}
        self.cambio_diapo = True

    def nueva_respuesta(self, id_, texto):
        rapida, buena = _partir(texto)
        if self.items and self.items[-1]["id"] == id_:
            self.items[-1]["rapida"] = rapida
            self.items[-1]["claude"] = buena
        else:
            pregunta = (self.lineas[-1] if self.lineas else "").strip()
            self.items.append({"id": id_, "pregunta": pregunta[-300:],
                               "rapida": rapida, "claude": buena})
            self.items = self.items[-10:]
        self.cambio = True

    def oye(self, texto):
        self.lineas.append(texto or "")
        self.lineas = self.lineas[-30:]
        self.cambio = True

    def nueva_diapo(self, d):
        """Guarda la diapo que viene del backend (evento SSE `diapo`)."""
        if not isinstance(d, dict) or not d.get("n"):
            return
        anterior = self.diapo or {}
        nueva = dict(d)
        # el backend puede no repetir el total en cada evento
        nueva.setdefault("total", anterior.get("total", GUION_TOTAL))
        self.diapo = nueva
        self.cambio_diapo = True

    def bloques(self, max_items=8, max_lineas=2):
        """Lista [[tipo, texto]] lista para pintar: lo más reciente ARRIBA."""
        out = []
        for it in self.items[-max_items:]:
            if it["pregunta"]:
                out.append(["pregunta", it["pregunta"]])
            if it["rapida"]:
                out.append(["rapida", it["rapida"]])
            if it["claude"]:
                out.append(["claude", it["claude"]])
        if self.lineas:
            oido = " ".join(self.lineas[-max_lineas:])[-200:]
            if oido.strip():
                out.append(["oido", oido.strip()])
        return out or [["info", "· apuntador listo ·"]]


def escuchar(url, estado):
    """Lee el SSE del panel y actualiza el estado. Reintenta solo."""
    while True:
        try:
            with urllib.request.urlopen(url, timeout=None) as r:
                evento, datos = "", ""
                for linea_b in r:
                    linea = linea_b.decode("utf-8", "replace").rstrip("\n")
                    if linea.startswith("event:"):
                        evento = linea[6:].strip()
                    elif linea.startswith("data:"):
                        datos = linea[5:].strip()
                    elif linea == "":
                        if not evento:
                            continue
                        try:
                            d = json.loads(datos or "{}")
                        except json.JSONDecodeError:
                            d = {}
                        if evento == "inicio":
                            estado.lineas = list(d.get("lineas") or [])
                            if d.get("respuesta"):
                                estado.nueva_respuesta("inicio", d["respuesta"])
                            if d.get("diapo"):
                                estado.nueva_diapo(d["diapo"])
                        elif evento == "respuesta":
                            estado.nueva_respuesta(d.get("id") or "x", d.get("texto") or "")
                        elif evento == "linea":
                            estado.oye(d.get("texto"))
                        elif evento == "diapo":
                            estado.nueva_diapo(d)
                        elif evento == "pausa":
                            estado.nueva_respuesta("pausa-%s" % d.get("pausa"),
                                                   "⏸ pausado" if d.get("pausa") else "▶ activo")
                        evento, datos = "", ""
        except Exception as e:
            estado.items = estado.items[-4:]
            estado.cambio = True
            estado._error = f"· esperando al apuntador · {type(e).__name__}"
            time.sleep(2)


def sondear_guion(url_guion, estado):
    """Pide /guion una vez al arrancar: así el panel derecho pinta sin esperar
    al primer cambio de diapositiva. Si el backend aún no existe, no pasa nada."""
    for _ in range(30):
        try:
            with urllib.request.urlopen(url_guion, timeout=3) as r:
                estado.nueva_diapo(json.loads(r.read().decode("utf-8", "replace")))
            return
        except Exception:
            time.sleep(2)


def repintar(estado, puente):
    """Repinta como mucho cada REFRESCO s: el texto deja de 'saltar'."""
    while True:
        if estado.cambio:
            estado.cambio = False
            datos = json.dumps(estado.bloques())
            puente.performSelectorOnMainThread_withObject_waitUntilDone_(b"pintar:", datos, False)
        time.sleep(REFRESCO)


def repintar_guion(estado, puente):
    """Igual que repintar(), pero para la ventana derecha."""
    while True:
        if estado.cambio_diapo:
            estado.cambio_diapo = False
            datos = json.dumps(estado.diapo or {}, ensure_ascii=False)
            puente.performSelectorOnMainThread_withObject_waitUntilDone_(b"pintar:", datos, False)
        time.sleep(REFRESCO)


def _panel(rect, alfa, prueba_color, visible_en_capturas=False):
    """NSPanel borderless, siempre encima y fuera de capturas/compartir pantalla."""
    estilo = NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel
    win = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
        rect, estilo, NSBackingStoreBuffered, False)
    win.setLevel_(NIVEL)
    win.setOpaque_(False)
    if prueba_color:
        win.setBackgroundColor_(NSColor.redColor())
    else:
        win.setBackgroundColor_(NSColor.colorWithCalibratedWhite_alpha_(0.0, alfa))
    win.setIgnoresMouseEvents_(False)   # para poder desplazarse con la rueda
    win.setHidesOnDeactivate_(False)
    win.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces
                               | NSWindowCollectionBehaviorStationary
                               | NSWindowCollectionBehaviorFullScreenAuxiliary
                               | NSWindowCollectionBehaviorIgnoresCycle)
    # ►► lo importante: fuera de capturas de pantalla y de compartir pantalla
    if not visible_en_capturas:
        win.setSharingType_(NSWindowSharingNone)
    return win


def _texto_scrollable(ancho, alto, letra):
    """NSScrollView + NSTextView de solo lectura, fondo transparente."""
    scroll = NSScrollView.alloc().initWithFrame_(NSMakeRect(0, 0, ancho, alto))
    scroll.setDrawsBackground_(False)
    scroll.setHasVerticalScroller_(True)
    scroll.setScrollerStyle_(1)          # overlay: la barra solo se ve al desplazar
    vista = NSTextView.alloc().initWithFrame_(NSMakeRect(0, 0, ancho, alto))
    vista.setDrawsBackground_(False)
    vista.setEditable_(False)
    vista.setSelectable_(False)
    vista.setTextColor_(NSColor.whiteColor())
    vista.setFont_(NSFont.monospacedSystemFontOfSize_weight_(letra, 0))
    vista.setTextContainerInset_((10, 10))
    vista.setHorizontallyResizable_(False)
    vista.setVerticallyResizable_(True)
    tc = vista.textContainer()
    tc.setWidthTracksTextView_(True)
    tc.setContainerSize_((ancho - 20, 1.0e7))
    scroll.setDocumentView_(vista)
    return scroll, vista


def main():
    ap = argparse.ArgumentParser("overlay_mac")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--prueba-color", action="store_true",
                    help="fondo rojo opaco: sirve para comprobar que NO sale en las capturas")
    ap.add_argument("--sin-guion", action="store_true",
                    help="no abre la ventana derecha con el guion de la diapositiva")
    ap.add_argument("--visible-en-capturas", action="store_true",
                    help="SOLO PARA DEPURAR: deja las ventanas visibles en capturas y en "
                         "compartir pantalla, para revisar posición y tamaño. NO usarlo en la "
                         "sustentación.")
    a = ap.parse_args()

    import yaml
    cfg = yaml.safe_load(open(a.config, encoding="utf-8")) or {}
    o = cfg.get("overlay", {}) or {}
    w = cfg.get("web", {}) or {}
    x, y = float(o.get("x", 40)), float(o.get("y", 80))
    ancho, alto = float(o.get("ancho", 640)), float(o.get("alto", 420))
    alfa = float(o.get("opacidad_fondo", 0.25))
    letra = float(o.get("tamano_letra", 15))
    base = f"http://{w.get('host', '127.0.0.1')}:{w.get('puerto', 8765)}"
    if base.startswith("http://0.0.0.0"):
        base = base.replace("0.0.0.0", "127.0.0.1")
    url = base + "/eventos"

    # --- sección `guion:` de config.yaml (opcional, con valores por defecto) ---
    g = cfg.get("guion", {}) or {}
    # Las claves de la ventana derecha van PLANAS bajo `guion:` (así las valida
    # config.py); se admite también el bloque anidado `guion.ventana:` por
    # compatibilidad con configuraciones antiguas.
    gv = dict(g)
    gv.update(g.get("ventana") or {})

    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)

    pantalla = NSScreen.mainScreen().frame()
    rect = NSMakeRect(x, pantalla.size.height - y - alto, ancho, alto)
    win = _panel(rect, alfa, a.prueba_color, a.visible_en_capturas)

    scroll, vista = _texto_scrollable(ancho, alto, letra)
    win.setContentView_(scroll)
    win.orderFrontRegardless()

    estado = Estado()
    puente = Puente.alloc().initConVista_(vista)
    puente.win = win
    puente.scroll = scroll
    puente.letra = letra
    # borde superior fijo: la ventana crece hacia abajo hasta el 85% de la pantalla
    puente.geo = (x, pantalla.size.height - y, ancho, pantalla.size.height * 0.85)
    puente.pintar_(json.dumps([["info", "· apuntador listo ·"]]))

    threading.Thread(target=escuchar, args=(url, estado), daemon=True).start()
    threading.Thread(target=repintar, args=(estado, puente), daemon=True).start()

    # --- ventana DERECHA: el guion de la diapositiva en curso ---------------
    if not a.sin_guion and g.get("overlay", True) is not False:
        g_borde = float(gv.get("x_desde_borde", 40))
        g_y = float(gv.get("y", 80))
        g_ancho = float(gv.get("ancho", 560))
        g_alto = float(gv.get("alto", 0) or max(260.0, pantalla.size.height - g_y - 80.0))
        g_alfa = float(gv.get("opacidad_fondo", 0.34))
        g_letra = float(gv.get("tamano_letra", 15))

        g_x = pantalla.size.width - g_borde - g_ancho
        if g_x < x + ancho + 12:     # nunca encima de la ventana izquierda
            g_x = max(x + ancho + 12, pantalla.size.width - g_ancho - 4)
        g_rect = NSMakeRect(g_x, pantalla.size.height - g_y - g_alto, g_ancho, g_alto)

        win_g = _panel(g_rect, g_alfa, a.prueba_color, a.visible_en_capturas)
        scroll_g, vista_g = _texto_scrollable(g_ancho, g_alto, g_letra)
        vista_g.setFont_(NSFont.systemFontOfSize_(g_letra))
        vista_g.setTextContainerInset_((14, 12))
        vista_g.textContainer().setContainerSize_((g_ancho - 28, 1.0e7))
        win_g.setContentView_(scroll_g)
        win_g.orderFrontRegardless()

        puente_g = PuenteGuion.alloc().initConVista_(vista_g)
        puente_g.scroll = scroll_g
        puente_g.letra = g_letra
        puente_g.confianza_minima = float(g.get("confianza_minima", GUION_CONFIANZA))
        puente_g.pintar_("{}")

        threading.Thread(target=sondear_guion, args=(base + "/guion", estado),
                         daemon=True).start()
        threading.Thread(target=repintar_guion, args=(estado, puente_g), daemon=True).start()

    app.run()


if __name__ == "__main__":
    main()
