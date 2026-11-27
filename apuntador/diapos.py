"""Guion por diapositiva: carga el material y adivina qué lámina está en pantalla.

El vigía de pantalla (`vigia_pantalla`) entrega las líneas de texto que el OCR
nativo lee en el monitor. Aquí las comparamos con el texto real de cada
diapositiva (`material/diapos.json`) y devolvemos el número más probable con
una confianza entre 0 y 1.

Tres señales se suman:
  · el parecido de palabras (pesadas por rareza: «cholesky» vale más que «los»),
  · el reconocimiento de LÍNEAS enteras de la lámina (el desempate fuerte
    cuando la diapositiva se ve pequeña dentro de una videollamada),
  · el número de página del pie, que Vision suele leer como una línea suelta.

Antes de puntuar se tiran las líneas que pinta la ventana de la videollamada
(«… está compartiendo pantalla», «Silenciar», «Participantes», relojes…): no
son de la diapositiva y meten palabras ajenas, incluido el nombre del que
comparte, que puede coincidir con los autores de la portada.
"""
import json
import math
import re
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# El OCR confunde unas pocas formas una y otra vez: l/I/1, O/0, S/5, c/¢.
# Las llevamos todas a una misma letra para que «Iluvia» y «lluvia» coincidan.
_CONFUSIONES = str.maketrans({
    "l": "i", "1": "i", "|": "i", "!": "i",
    "0": "o", "5": "s", "¢": "c", "€": "c", "$": "s",
})

# Palabras que salen en casi todas las láminas o no dicen nada.
_VACIAS = {
    "proyecto", "precipitacion", "precipitacioon", "vaiie", "dei", "cauca",
    "para", "con", "por", "los", "las", "del", "que", "una", "uno", "como",
    "cada", "mas", "sin", "sus", "son", "este", "esta", "entre", "segun",
    "desde", "hasta", "sobre", "todo", "toda", "pero", "solo", "tambien",
}

_SOLO_NUMERO = re.compile(r"^[oO]?(\d{1,2})$")

# --- líneas que pone la videollamada, no la diapositiva ---------------------
# Se comparan sobre el texto YA normalizado (con las confusiones del OCR
# aplanadas: l/1/| -> i, 0 -> o), por eso hay variantes como «deiar» o «vlsta».
_UI_CONTIENE = [            # basta que aparezcan dentro de la línea
    r"esta compartiendo",
    r"compartiendo (tu |ia |la )?pantaiia",
    r"presentando ahora",
]
_UI_LINEA = [               # la línea entera es ese control
    r"(deiar|dejar) de ver",
    r"opciones de vista",
    r"(siienciar|silenciar)( micr[o0]fono)?",
    r"activar (sonido|micr[o0]fono)",
    r"participantes( \(\d+\))?",
    r"chat",
    r"(finaiizar|finalizar)( iiamada| llamada)?",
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
]
_RE_UI_CONTIENE = [re.compile(p) for p in _UI_CONTIENE]
_RE_UI_LINEA = [re.compile(r"^\W*" + p + r"\W*$") for p in _UI_LINEA]

# Cuánto premia reconocer líneas enteras de la lámina, y qué hace falta para
# dar por buena una línea: 60 % de sus palabras en la misma línea de la lámina
# (o una sola palabra, si es bastante rara).
BONUS_LINEA = 0.50
SOLAPE_MIN = 0.6
MIN_RAREZA_SOLA = 2.0


def _normalizar(texto):
    """Minúsculas, sin tildes y con las confusiones del OCR aplanadas."""
    texto = unicodedata.normalize("NFKD", str(texto))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = texto.lower().translate(_CONFUSIONES)
    return re.sub(r"[^a-z0-9ñ ]+", " ", texto)


def _fichas(texto):
    """Palabras útiles (3 letras o más) de un texto ya normalizado."""
    return [p for p in _normalizar(texto).split()
            if len(p) >= 3 and p not in _VACIAS]


def es_linea_de_interfaz(linea):
    """True si la línea la pinta la videollamada y no la diapositiva."""
    t = " ".join(_normalizar(linea).split())
    if not t:
        return False
    if any(r.search(t) for r in _RE_UI_CONTIENE):
        return True
    return any(r.match(t) for r in _RE_UI_LINEA)


def _trozos(texto):
    """Fragmentos visuales: corta por saltos y por huecos de 3+ espacios.

    El texto del PDF trae las columnas de la lámina en una misma fila separadas
    por muchos espacios; el OCR, en cambio, las lee como líneas sueltas.
    """
    for fila in str(texto).splitlines():
        for trozo in re.split(r"\s{3,}", fila):
            trozo = trozo.strip()
            if trozo:
                yield trozo


def _numero_de_pagina(lineas, total):
    """Número del pie: la ÚLTIMA línea que sea solo un número de 1..total."""
    visto = 0
    for linea in lineas:
        m = _SOLO_NUMERO.match(linea.strip())
        if m:
            n = int(m.group(1))
            if 1 <= n <= total:
                visto = n
    return visto


class Guion:
    """El guion completo, con el índice de palabras de cada diapositiva."""

    def __init__(self, ruta=None):
        ruta = Path(ruta) if ruta else RAIZ / "material" / "diapos.json"
        self.ruta = ruta
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        self.diapos = {int(k): v for k, v in datos.items()}
        self.total = max(self.diapos) if self.diapos else 0

        # Lo que de verdad se VE en la lámina: título, viñetas y texto del PDF.
        # El guion hablado no entra: nadie lo proyecta.
        self.bolsas = {}
        self.lineas_lamina = {}
        for n, d in self.diapos.items():
            partes = [d.get("titulo", "")] * 3
            partes += list(d.get("en_pantalla") or [])
            partes.append(d.get("texto_pdf", ""))
            cuenta = {}
            for p in _fichas(" ".join(partes)):
                cuenta[p] = cuenta.get(p, 0) + 1
            self.bolsas[n] = cuenta

            # Las líneas visibles de la lámina, como conjuntos de palabras.
            brutas = [d.get("titulo", "")]
            brutas += list(d.get("en_pantalla") or [])
            brutas += list(_trozos(d.get("texto_pdf", "")))
            self.lineas_lamina[n] = [f for f in (frozenset(_fichas(b))
                                                 for b in brutas) if f]

        # Rareza (idf): una palabra que sale en una sola lámina la identifica.
        apariciones = {}
        for cuenta in self.bolsas.values():
            for p in cuenta:
                apariciones[p] = apariciones.get(p, 0) + 1
        n_doc = max(1, len(self.bolsas))
        self.rareza = {p: math.log(1 + n_doc / v) for p, v in apariciones.items()}
        self.peso_bolsa = {n: sum(self.rareza[p] for p in c) or 1.0
                           for n, c in self.bolsas.items()}

    # --- consulta ---------------------------------------------------------
    def existe(self, n):
        return n in self.diapos

    def ficha(self, n, confianza=0.0, manual=False):
        """El objeto que viaja por SSE y por /guion (contrato con el panel)."""
        d = self.diapos.get(n) or {}
        return {"n": int(n), "titulo": d.get("titulo", ""), "guion": d.get("guion", ""),
                "confianza": round(float(confianza), 3), "manual": bool(manual)}

    # --- detección --------------------------------------------------------
    def _acierto_de_linea(self, fichas_ocr, n):
        """Peso de la mejor línea de la lámina n que explique esta línea OCR."""
        if not fichas_ocr:
            return 0.0
        falta = max(1, int(round(SOLAPE_MIN * len(fichas_ocr))))
        mejor = 0.0
        for g in self.lineas_lamina[n]:
            inter = fichas_ocr & g
            if len(inter) < falta:
                continue
            if len(inter) == 1:
                solo = next(iter(inter))
                if self.rareza.get(solo, 0.0) < MIN_RAREZA_SOLA:
                    continue
            mejor = max(mejor, sum(self.rareza.get(p, 0.0) for p in inter))
        return mejor

    def detectar(self, lineas):
        """Devuelve (n, confianza) para las líneas que leyó el OCR."""
        if not lineas:
            return 0, 0.0
        lineas = [l for l in lineas if not es_linea_de_interfaz(l)]
        if not lineas:
            return 0, 0.0
        pagina = _numero_de_pagina(lineas, self.total)
        por_linea = [f for f in (frozenset(_fichas(l)) for l in lineas) if f]
        vistas = set()
        for f in por_linea:
            vistas |= f
        if not vistas:
            return (pagina, 0.45) if pagina else (0, 0.0)
        peso_visto = sum(self.rareza.get(p, 0.0) for p in vistas) or 1.0

        notas = {}
        for n, bolsa in self.bolsas.items():
            comun = sum(self.rareza[p] for p in vistas if p in bolsa)
            # Dice pesado: premia cubrir la lámina sin castigar de más el ruido
            # de la pantalla (barra de menús, otras ventanas, notas del ponente).
            nota = comun / (0.75 * self.peso_bolsa[n] + 0.25 * peso_visto)
            # Reconocer líneas enteras pesa mucho: cuando la lámina se ve
            # pequeña apenas se leen unas pocas, pero son las suyas. Sin esto,
            # una portada densa pierde contra una lámina corta que comparte
            # palabras genéricas.
            ganado = sum(self._acierto_de_linea(f, n) for f in por_linea)
            nota += BONUS_LINEA * min(1.0, ganado / peso_visto)
            if n == pagina:
                nota += 0.20
            notas[n] = nota

        orden = sorted(notas.items(), key=lambda kv: kv[1], reverse=True)
        mejor_n, mejor = orden[0]
        segundo = orden[1][1] if len(orden) > 1 else 0.0
        margen = (mejor - segundo) / mejor if mejor > 0 else 0.0
        confianza = min(1.0, mejor * 1.6) * (0.55 + 0.45 * margen)
        return mejor_n, round(confianza, 3)
