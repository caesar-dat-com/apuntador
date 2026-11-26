"""Ollama local (sin clave). Streaming NDJSON en /api/chat."""
import json

from apuntador.config import ConfigError
from proveedores.base import Proveedor, post_json


class Ollama(Proveedor):
    nombre = "ollama"

    def verificar(self):
        import urllib.request
        url = self.ia["ollama"]["url"].rstrip("/")
        try:
            urllib.request.urlopen(url + "/api/tags", timeout=3).read()
        except Exception:  # noqa: BLE001
            raise ConfigError(f"No hay un servidor Ollama en {url}.\n"
                              f"  Instálalo desde https://ollama.com, arráncalo (ollama serve) y baja el modelo: "
                              f"ollama pull {self.modelo}")

    def responder(self, mensaje, al_texto=None):
        url = self.ia["ollama"]["url"].rstrip("/") + "/api/chat"
        cuerpo = {"model": self.modelo, "stream": True,
                  "options": {"temperature": self.ia["temperatura"], "num_predict": self.ia["max_tokens"]},
                  "messages": [{"role": "system", "content": self.sistema},
                               {"role": "user", "content": mensaje}]}
        texto = ""
        with post_json(url, cuerpo, {}, self.timeout) as r:
            for linea in r:
                if not linea.strip():
                    continue
                d = json.loads(linea)
                texto += (d.get("message") or {}).get("content", "")
                if al_texto and texto:
                    al_texto(texto)
                if d.get("done"):
                    break
        return texto
