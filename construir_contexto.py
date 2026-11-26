#!/usr/bin/env python3
"""Arma el prompt de sistema: prompt_base.md + todo el material de una carpeta.

Uso:  python construir_contexto.py [carpeta] [--salida archivo] [--max-caracteres N] [--config ruta]
Sin argumentos usa contexto.carpeta de config.yaml (o ./material si no hay config).

Formatos: .md .txt (texto), .pdf (texto, requiere pypdf), .csv (cabecera + resumen), .docx (requiere python-docx).

CRITERIO DE RECORTE si el total supera el máximo (contexto.max_caracteres):
  1. Los archivos cuyo nombre empieza por el prefijo núcleo (por defecto «00») se conservan completos primero.
  2. El presupuesto restante se reparte en partes iguales entre los demás archivos; los que ocupan menos
     que su parte se dejan enteros y lo que sobra se reparte entre los más grandes.
  3. Cada archivo recortado conserva su INICIO y termina con la marca «[… recortado …]».
"""
import argparse
import csv
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
EXT = {".md", ".txt", ".pdf", ".csv", ".docx"}
IGNORAR = {".venv", "node_modules", ".git", "__pycache__"}
MARCA = "\n[… recortado …]"
CABECERA = "\n\n######## MATERIAL DEL PROYECTO ########"


def leer_pdf(ruta):
    try:
        from pypdf import PdfReader
    except ImportError:
        return None, "falta pypdf (pip install pypdf)"
    return "\n".join((p.extract_text() or "") for p in PdfReader(str(ruta)).pages), None


def leer_docx(ruta):
    try:
        import docx
    except ImportError:
        return None, "falta python-docx (pip install python-docx)"
    return "\n".join(p.text for p in docx.Document(str(ruta)).paragraphs), None


def leer_csv(ruta):
    with open(ruta, newline="", encoding="utf-8", errors="ignore") as f:
        filas = list(csv.reader(f))
    if not filas:
        return "(CSV vacío)", None
    cab, datos = filas[0], filas[1:]
    out = [f"Columnas ({len(cab)}): {', '.join(cab)}", f"Filas de datos: {len(datos)}", "Primeras filas:"]
    out += [", ".join(r) for r in datos[:5]]
    for i, nombre in enumerate(cab):
        vals = []
        for r in datos:
            try:
                vals.append(float(r[i].replace(",", ".")))
            except (ValueError, IndexError):
                pass
        if datos and len(vals) >= 0.8 * len(datos):
            out.append(f"- {nombre}: min {min(vals):g}, max {max(vals):g}, media {sum(vals) / len(vals):.4g}")
    return "\n".join(out), None


def leer(ruta):
    ext = ruta.suffix.lower()
    if ext == ".pdf":
        return leer_pdf(ruta)
    if ext == ".docx":
        return leer_docx(ruta)
    if ext == ".csv":
        return leer_csv(ruta)
    return ruta.read_text(encoding="utf-8", errors="ignore"), None


def repartir(tamanos, presupuesto):
    """Reparto equitativo con redistribución del sobrante. Devuelve el límite por elemento."""
    limites = [0] * len(tamanos)
    orden = sorted(range(len(tamanos)), key=lambda i: tamanos[i])
    resto = presupuesto
    for pos, i in enumerate(orden):
        parte = resto // (len(orden) - pos)
        limites[i] = min(tamanos[i], parte)
        resto -= limites[i]
    return limites


def recoger(carpeta, prefijo_nucleo):
    """Devuelve lista de (ruta_relativa, texto, es_nucleo) y avisos."""
    carpeta = Path(carpeta).expanduser()
    avisos, docs = [], []
    if not carpeta.exists():
        return docs, [f"La carpeta {carpeta} no existe."]
    archivos = [carpeta] if carpeta.is_file() else sorted(carpeta.rglob("*"))
    for f in archivos:
        if not f.is_file() or f.suffix.lower() not in EXT or any(p in IGNORAR for p in f.parts):
            continue
        texto, error = leer(f)
        rel = f.name if carpeta.is_file() else str(f.relative_to(carpeta))
        if error:
            avisos.append(f"Se omite {rel}: {error}")
            continue
        if texto and texto.strip():
            docs.append((rel, texto.strip(), bool(prefijo_nucleo) and f.name.startswith(prefijo_nucleo)))
    return docs, avisos


def armar(base, docs, max_caracteres):
    """Devuelve (prompt, info)."""
    marcos = [f"\n\n===== {r} =====\n" for r, _, _ in docs]
    total_orig = sum(len(m) + len(t) for m, (_, t, _) in zip(marcos, docs))
    presupuesto = max_caracteres - len(base) - len(CABECERA)
    textos = [t for _, t, _ in docs]
    recortados = []
    if sum(len(m) for m in marcos) + sum(map(len, textos)) > presupuesto:
        libre = presupuesto - sum(len(m) for m in marcos)
        nucleo = [i for i, d in enumerate(docs) if d[2]]
        otros = [i for i, d in enumerate(docs) if not d[2]]
        lim = {}
        for i, l in zip(nucleo, repartir([len(textos[i]) for i in nucleo], max(0, libre))):
            lim[i] = l
        usado_nucleo = sum(lim.values())
        for i, l in zip(otros, repartir([len(textos[i]) for i in otros], max(0, libre - usado_nucleo))):
            lim[i] = l
        # los núcleo solo se recortan si ni ellos solos caben: el reparto anterior les dio prioridad total
        for i, l in lim.items():
            if l < len(textos[i]):
                textos[i] = textos[i][:max(0, l - len(MARCA))] + MARCA
                recortados.append(docs[i][0])
    cuerpo = "".join(m + t for m, t in zip(marcos, textos))
    prompt = base + CABECERA + cuerpo
    info = {"archivos": len(docs), "caracteres": len(prompt), "original": total_orig + len(base) + len(CABECERA),
            "tokens": len(prompt) // 4, "recortados": recortados}
    return prompt, info


def resumen(info):
    s = (f"{info['archivos']} archivos, {info['caracteres']:,} caracteres (~{info['tokens']:,} tokens aprox.)")
    if info["recortados"]:
        s += (f" — RECORTADO desde {info['original']:,} caracteres: " + ", ".join(info["recortados"]))
    return s


def construir(cfg, carpeta=None, max_caracteres=None):
    from apuntador.config import ConfigError, ruta_relativa
    c = cfg["contexto"]
    base_ruta = ruta_relativa(c["prompt_base"])
    if not base_ruta.is_file():
        raise ConfigError(f"No encuentro el prompt base: {base_ruta} (contexto.prompt_base).")
    base = base_ruta.read_text(encoding="utf-8").strip()
    docs, avisos = recoger(ruta_relativa(carpeta or c["carpeta"]), c["archivos_nucleo_prefijo"])
    for av in avisos:
        print(f"[contexto] aviso: {av}", file=sys.stderr)
    if not docs:
        print("[contexto] aviso: no hay material (.md .txt .pdf .csv .docx) en la carpeta; "
              "la IA responderá solo con conocimiento general.", file=sys.stderr)
    prompt, info = armar(base, docs, max_caracteres or c["max_caracteres"])
    return prompt, resumen(info)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("carpeta", nargs="?", help="carpeta con el material (por defecto contexto.carpeta)")
    ap.add_argument("--salida", help="escribir el prompt en este archivo en vez de imprimirlo")
    ap.add_argument("--max-caracteres", type=int)
    ap.add_argument("--base", help="prompt base alternativo (por defecto prompt_base.md)")
    ap.add_argument("--config")
    ap.add_argument("--nucleo-prefijo", default="00")
    a = ap.parse_args()
    sys.path.insert(0, str(RAIZ))
    from apuntador.config import ConfigError, DEFECTOS, cargar
    import copy
    try:
        try:
            cfg = cargar(a.config)
        except ConfigError:
            if a.config:
                raise
            cfg = copy.deepcopy(DEFECTOS)  # sin config.yaml también se puede usar esta herramienta suelta
        if a.base:
            cfg["contexto"]["prompt_base"] = a.base
        cfg["contexto"]["archivos_nucleo_prefijo"] = a.nucleo_prefijo if a.nucleo_prefijo != "00" else \
            cfg["contexto"]["archivos_nucleo_prefijo"]
        prompt, res = construir(cfg, a.carpeta, a.max_caracteres)
    except ConfigError as e:
        print(f"\n✗ {e}\n", file=sys.stderr)
        sys.exit(2)
    if a.salida:
        Path(a.salida).write_text(prompt, encoding="utf-8")
    else:
        print(prompt)
    print(f"\n[contexto] {res}", file=sys.stderr)


if __name__ == "__main__":
    main()
