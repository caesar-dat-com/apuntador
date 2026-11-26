"""Interfaz común de los proveedores de IA y utilidades HTTP (solo librería estándar)."""
import json
import os
import urllib.error
import urllib.request

from apuntador.config import ConfigError


class ErrorProveedor(Exception):
    """Fallo al hablar con la IA (red, clave inválida, límite de uso...)."""


class Proveedor:
    """Todos los proveedores implementan lo mismo:

    - __init__(cfg, sistema): cfg es el config completo; sistema, el prompt de sistema con el material.
    - verificar(): lanza ConfigError si falta algo (clave, comando...). Se llama al arrancar.
    - responder(mensaje, al_texto): envía el mensaje y devuelve la respuesta completa. Si el proveedor
      soporta streaming llama a al_texto(texto_acumulado) mientras llega.
    - cerrar(): libera recursos (procesos, conexiones).
    """

    nombre = "base"

    def __init__(self, cfg, sistema):
        self.cfg = cfg
        self.ia = cfg["ia"]
        self.sistema = sistema
        self.modelo = self.ia["modelo"]
        self.timeout = self.ia["timeout_s"]

    def verificar(self):
        pass

    def responder(self, mensaje, al_texto=None):
        raise NotImplementedError

    def cerrar(self):
        pass

    # ---- utilidades
    def clave(self, nombre_env, requerida=True):
        valor = os.environ.get(nombre_env, "").strip()
        if not valor and requerida:
            raise ConfigError(
                f"Falta la clave de API: la variable de entorno {nombre_env} está vacía.\n"
                f"  Ponla en el archivo .env (copia .env.example) como  {nombre_env}=tu_clave\n"
                "  o expórtala en la terminal. Nunca la escribas en config.yaml.")
        return valor


def post_json(url, cuerpo, cabeceras, timeout):
    """POST JSON y devuelve el objeto HTTP abierto (para leer en streaming). Traduce errores."""
    req = urllib.request.Request(url, json.dumps(cuerpo).encode(), {"Content-Type": "application/json", **cabeceras})
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        detalle = e.read().decode("utf-8", "ignore")[:300]
        raise ErrorProveedor(f"HTTP {e.code} de {url.split('?')[0]}: {detalle}")
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise ErrorProveedor(f"No se pudo conectar con {url.split('?')[0]}: {e}")


def eventos_sse(resp):
    """Itera los JSON de un flujo Server-Sent Events (líneas «data: {...}»)."""
    for linea in resp:
        linea = linea.decode("utf-8", "ignore").strip()
        if not linea.startswith("data:"):
            continue
        carga = linea[5:].strip()
        if carga == "[DONE]":
            return
        try:
            yield json.loads(carga)
        except json.JSONDecodeError:
            continue
