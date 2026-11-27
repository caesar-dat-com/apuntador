"""Detector experimental con perillas, para barrer variantes sin tocar producción.

Andamio de exploración: la variante GANADORA (filtro de interfaz + bonus de
línea 0.50) ya está aplicada en `apuntador/diapos.py`, que es lo que corre de
verdad. Esto se queda para poder volver a barrer si cambia el escenario.

Reimplementa `Guion` permitiendo ajustar:
  · filtro_ui      : quitar las líneas de la ventana de videollamada
  · peso_titulo    : cuántas veces pesa el título en la bolsa
  · bonus_linea    : premio por reconocer LÍNEAS enteras de la lámina
  · mezcla         : reparto recall/precisión del denominador
"""
import json
import math
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from apuntador.diapos import _fichas, _normalizar, _numero_de_pagina  # noqa: E402

# Líneas que pone la ventana de la videollamada, no la diapositiva.
# Se comparan sobre el texto YA normalizado (con las confusiones del OCR
# aplanadas: l/1/| -> i, 0 -> o), por eso aparecen variantes como «deiar».
_UI_CONTIENE = [
    r"esta compartiendo",
    r"compartiendo (tu |la )?pantaiia",
    r"presentando ahora",
]
_UI_LINEA = [
    r"(deiar|dejar) de ver",
    r"opciones de vista",
    r"(siienciar|silenciar)( micr[o0]fono)?",
    r"activar (sonido|micr[o0]fono)",
    r"participantes",
    r"chat",
    r"finaiizar( iiamada)?",
    r"finalizar( llamada)?",
    r"reacciones",
    r"compartir pantaiia",
    r"detener( de)? compartir",
    r"saiir de ia iiamada",
    r"ievantar ia mano",
    r"mas opciones",
    r"(camara|microfono|micr[o0]fono)",
    r"pantaiia compieta",
    r"disenos?",
    r"(fijar|quitar fijacion)",
    r"grabando",
    r"unirse",
    r"vista de( ia)? cuadricuia",
    r"\d{1,2} ?: ?\d{2}( ?[ap] ?m)?",
    r"(ios |ias )?participantes? \(\d+\)",
]
_RE_UI_CONTIENE = [re.compile(p) for p in _UI_CONTIENE]
_RE_UI_LINEA = [re.compile(r"^\W*" + p + r"\W*$") for p in _UI_LINEA]


def es_linea_de_interfaz(linea):
    """True si la línea la pinta la videollamada y no la diapositiva."""
    t = " ".join(_normalizar(linea).split())
    if not t:
        return False
    if any(r.search(t) for r in _RE_UI_CONTIENE):
        return True
    return any(r.match(t) for r in _RE_UI_LINEA)


def _trozos(texto):
    """Fragmentos visuales: corta por saltos y por huecos de 3+ espacios."""
    for fila in str(texto).splitlines():
        for trozo in re.split(r"\s{3,}", fila):
            trozo = trozo.strip()
            if trozo:
                yield trozo


class GuionVar:
    def __init__(self, ruta=None, filtro_ui=True, peso_titulo=3,
                 bonus_linea=0.35, mezcla=0.75, min_rareza_sola=2.0):
        ruta = Path(ruta) if ruta else RAIZ / "material" / "diapos.json"
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        self.diapos = {int(k): v for k, v in datos.items()}
        self.total = max(self.diapos) if self.diapos else 0
        self.filtro_ui = filtro_ui
        self.bonus_linea = bonus_linea
        self.mezcla = mezcla
        self.min_rareza_sola = min_rareza_sola

        self.bolsas = {}
        self.lineas_lamina = {}
        for n, d in self.diapos.items():
            partes = [d.get("titulo", "")] * peso_titulo
            partes += list(d.get("en_pantalla") or [])
            partes.append(d.get("texto_pdf", ""))
            cuenta = {}
            for p in _fichas(" ".join(partes)):
                cuenta[p] = cuenta.get(p, 0) + 1
            self.bolsas[n] = cuenta

            # Líneas visibles de la lámina, como conjuntos de fichas.
            brutas = [d.get("titulo", "")]
            brutas += list(d.get("en_pantalla") or [])
            brutas += list(_trozos(d.get("texto_pdf", "")))
            conj = []
            for b in brutas:
                f = frozenset(_fichas(b))
                if f:
                    conj.append(f)
            self.lineas_lamina[n] = conj

        apariciones = {}
        for cuenta in self.bolsas.values():
            for p in cuenta:
                apariciones[p] = apariciones.get(p, 0) + 1
        n_doc = max(1, len(self.bolsas))
        self.rareza = {p: math.log(1 + n_doc / v) for p, v in apariciones.items()}
        self.peso_bolsa = {n: sum(self.rareza[p] for p in c) or 1.0
                           for n, c in self.bolsas.items()}

    def _acierto_de_linea(self, fichas_ocr, n):
        """Peso de la mejor línea de la lámina n que explique esta línea OCR."""
        if not fichas_ocr:
            return 0.0
        mejor = 0.0
        for g in self.lineas_lamina[n]:
            inter = fichas_ocr & g
            if not inter:
                continue
            if len(inter) < max(1, int(round(0.6 * len(fichas_ocr)))):
                continue
            if len(inter) == 1:
                solo = next(iter(inter))
                if self.rareza.get(solo, 0.0) < self.min_rareza_sola:
                    continue
            mejor = max(mejor, sum(self.rareza.get(p, 0.0) for p in inter))
        return mejor

    def detectar(self, lineas):
        if not lineas:
            return 0, 0.0
        if self.filtro_ui:
            lineas = [l for l in lineas if not es_linea_de_interfaz(l)]
            if not lineas:
                return 0, 0.0
        pagina = _numero_de_pagina(lineas, self.total)
        fichas_por_linea = [frozenset(_fichas(l)) for l in lineas]
        fichas_por_linea = [f for f in fichas_por_linea if f]
        vistas = set()
        for f in fichas_por_linea:
            vistas |= f
        if not vistas:
            return (pagina, 0.45) if pagina else (0, 0.0)
        peso_visto = sum(self.rareza.get(p, 0.0) for p in vistas) or 1.0

        notas = {}
        for n, bolsa in self.bolsas.items():
            comun = sum(self.rareza[p] for p in vistas if p in bolsa)
            nota = comun / (self.mezcla * self.peso_bolsa[n]
                            + (1 - self.mezcla) * peso_visto)
            if self.bonus_linea:
                ganado = sum(self._acierto_de_linea(f, n)
                             for f in fichas_por_linea)
                nota += self.bonus_linea * min(1.0, ganado / peso_visto)
            if n == pagina:
                nota += 0.20
            notas[n] = nota

        orden = sorted(notas.items(), key=lambda kv: kv[1], reverse=True)
        mejor_n, mejor = orden[0]
        segundo = orden[1][1] if len(orden) > 1 else 0.0
        margen = (mejor - segundo) / mejor if mejor > 0 else 0.0
        confianza = min(1.0, mejor * 1.6) * (0.55 + 0.45 * margen)
        return mejor_n, round(confianza, 3)
