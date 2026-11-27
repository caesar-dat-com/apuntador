"""Guion por diapositiva: carga el material y adivina qué lámina está en pantalla.

El vigía de pantalla (`vigia_pantalla`) entrega las líneas de texto que el OCR
nativo lee en el monitor. Aquí las comparamos con el texto real de cada
diapositiva (`material/diapos.json`) y devolvemos el número más probable con
una confianza entre 0 y 1.

Dos señales se suman:
  · el parecido de palabras (pesadas por rareza: «cholesky» vale más que «los»),
  · el número de página del pie, que Vision suele leer como una línea suelta.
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
        for n, d in self.diapos.items():
            partes = [d.get("titulo", "")] * 3
            partes += list(d.get("en_pantalla") or [])
            partes.append(d.get("texto_pdf", ""))
            cuenta = {}
            for p in _fichas(" ".join(partes)):
                cuenta[p] = cuenta.get(p, 0) + 1
            self.bolsas[n] = cuenta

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
    def detectar(self, lineas):
        """Devuelve (n, confianza) para las líneas que leyó el OCR."""
        if not lineas:
            return 0, 0.0
        pagina = _numero_de_pagina(lineas, self.total)
        vistas = set(_fichas(" ".join(lineas)))
        if not vistas:
            return (pagina, 0.45) if pagina else (0, 0.0)
        peso_visto = sum(self.rareza.get(p, 0.0) for p in vistas) or 1.0

        notas = {}
        for n, bolsa in self.bolsas.items():
            comun = sum(self.rareza[p] for p in vistas if p in bolsa)
            # Dice pesado: premia cubrir la lámina sin castigar de más el ruido
            # de la pantalla (barra de menús, otras ventanas, notas del ponente).
            nota = comun / (0.75 * self.peso_bolsa[n] + 0.25 * peso_visto)
            if n == pagina:
                nota += 0.20
            notas[n] = nota

        orden = sorted(notas.items(), key=lambda kv: kv[1], reverse=True)
        mejor_n, mejor = orden[0]
        segundo = orden[1][1] if len(orden) > 1 else 0.0
        margen = (mejor - segundo) / mejor if mejor > 0 else 0.0
        confianza = min(1.0, mejor * 1.6) * (0.55 + 0.45 * margen)
        return mejor_n, round(confianza, 3)
