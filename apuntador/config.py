"""Lectura de config.yaml y .env con mensajes de error claros (sin stacktraces)."""
import copy
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

DEFECTOS = {
    "ia": {"proveedor": "openai", "modelo": "gpt-4o-mini", "max_tokens": 600, "temperatura": 0.3,
           "timeout_s": 60,
           "openai": {"base_url": "https://api.openai.com/v1", "clave_env": "OPENAI_API_KEY"},
           "anthropic": {"clave_env": "ANTHROPIC_API_KEY"},
           "google": {"clave_env": "GOOGLE_API_KEY"},
           "ollama": {"url": "http://localhost:11434"},
           "cli": {"comando": ["cat"]}},
    "transcripcion": {"motor": "faster-whisper", "modelo": "small", "idioma": "es", "hilos_cpu": 4, "dispositivo": "cpu",
                      "url": "http://127.0.0.1:8766/inference", "vocabulario": "",
                      "carpeta_modelos": "modelos"},
    "contexto": {"carpeta": "material", "prompt_base": "prompt_base.md", "max_caracteres": 400000,
                 "archivos_nucleo_prefijo": "00"},
    "audio": {"fuente": "reunion", "dispositivo_salida": "auto", "dispositivo_mic": "auto",
              "usuario_audio": ""},
    "segmentador": {"umbral_silencio": 0.008, "silencio_s": 1.1, "max_frase_s": 18, "previo_s": 0.5,
                    "min_frase_s": 1.0},
    "comportamiento": {"automatico": True, "espera_s": 1.2, "ventana_transcripcion_s": 90,
                       "mensaje_calentamiento": True},
    "web": {"host": "127.0.0.1", "puerto": 8765},
    "diapos": {"activo": True, "archivo": "material/diapos.json", "binario": "vigia_pantalla",
               "vigia": True, "intervalo_s": 1.5, "ancho": 1400, "pantalla": 0,
               "umbral": 0.45, "umbral_fuerte": 0.8, "confirmaciones": 2},
    "guion": {"overlay": True, "x_desde_borde": 40, "y": 80, "ancho": 560, "alto": 0,
               "tamano_letra": 15, "opacidad_fondo": 0.34, "confianza_minima": 0.6},
    "overlay": {"activo": False, "x": 40, "y": 80, "ancho": 560, "alto": 380, "opacidad_fondo": 0.25,
                "tamano_letra": 15,
                "atajos": {"cerrar": "Escape", "responder": "space", "fijar": "p"}},
}


class ConfigError(Exception):
    """Error de configuración que se muestra al usuario sin traza."""


def _mezclar(base, extra, ruta=""):
    for k, v in extra.items():
        if k not in base:
            raise ConfigError(f"Opción desconocida en config.yaml: «{ruta}{k}». Revisa CONFIGURACION.md.")
        if isinstance(base[k], dict):
            if not isinstance(v, dict):
                raise ConfigError(f"En config.yaml, «{ruta}{k}» debe ser un bloque con subopciones.")
            _mezclar(base[k], v, f"{ruta}{k}.")
        else:
            base[k] = v
    return base


def cargar_env(ruta=None):
    """Carga un .env sencillo (CLAVE=valor). Las variables ya definidas en el entorno tienen prioridad."""
    ruta = Path(ruta) if ruta else RAIZ / ".env"
    if not ruta.is_file():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        k, v = linea.split("=", 1)
        v = v.strip().strip('"').strip("'")
        if v:
            os.environ.setdefault(k.strip(), v)


def cargar(ruta=None):
    """Devuelve la configuración (dict) o lanza ConfigError."""
    cargar_env()
    ruta = Path(ruta or os.environ.get("APUNTADOR_CONFIG") or RAIZ / "config.yaml")
    if not ruta.is_file():
        raise ConfigError(f"No existe {ruta}.\n  Créalo con:  cp config.example.yaml config.yaml\n"
                          "  y edítalo (ver CONFIGURACION.md).")
    try:
        import yaml
    except ImportError:
        raise ConfigError("Falta la librería PyYAML. Ejecuta ./instalar.sh (o: pip install pyyaml).")
    try:
        datos = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise ConfigError(f"{ruta} no es un YAML válido: {e}")
    if not isinstance(datos, dict):
        raise ConfigError(f"{ruta} debe contener bloques «clave: valor».")
    cfg = _mezclar(copy.deepcopy(DEFECTOS), datos)
    cfg["_ruta"] = str(ruta)
    return cfg


def ruta_relativa(texto):
    """Rutas del config: relativas a la raíz del repositorio; admite ~."""
    p = Path(texto).expanduser()
    return p if p.is_absolute() else RAIZ / p


def main_seguro(fn):
    """Ejecuta fn y convierte ConfigError en un mensaje limpio con código de salida 2."""
    try:
        return fn()
    except ConfigError as e:
        print(f"\n✗ {e}\n", file=sys.stderr)
        sys.exit(2)
