"""API de Claude (Messages API con streaming). El prompt de sistema se marca para caché."""
from proveedores.base import Proveedor, eventos_sse, post_json

URL = "https://api.anthropic.com/v1/messages"


class Anthropic(Proveedor):
    nombre = "anthropic"

    def verificar(self):
        self.key = self.clave(self.ia["anthropic"]["clave_env"])

    def responder(self, mensaje, al_texto=None):
        cab = {"x-api-key": self.key, "anthropic-version": "2023-06-01"}
        cuerpo = {"model": self.modelo, "max_tokens": self.ia["max_tokens"], "stream": True,
                  "temperature": self.ia["temperatura"],
                  "system": [{"type": "text", "text": self.sistema, "cache_control": {"type": "ephemeral"}}],
                  "messages": [{"role": "user", "content": mensaje}]}
        texto = ""
        with post_json(URL, cuerpo, cab, self.timeout) as r:
            for ev in eventos_sse(r):
                if ev.get("type") == "content_block_delta" and ev["delta"].get("type") == "text_delta":
                    texto += ev["delta"]["text"]
                    if al_texto:
                        al_texto(texto)
        return texto
