"""Gemini (Google AI Studio) con streamGenerateContent por SSE."""
from proveedores.base import Proveedor, eventos_sse, post_json

BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class Google(Proveedor):
    nombre = "google"

    def verificar(self):
        self.key = self.clave(self.ia["google"]["clave_env"])

    def responder(self, mensaje, al_texto=None):
        url = f"{BASE}/{self.modelo}:streamGenerateContent?alt=sse"
        cuerpo = {"systemInstruction": {"parts": [{"text": self.sistema}]},
                  "contents": [{"role": "user", "parts": [{"text": mensaje}]}],
                  "generationConfig": {"maxOutputTokens": self.ia["max_tokens"],
                                       "temperature": self.ia["temperatura"]}}
        texto = ""
        with post_json(url, cuerpo, {"x-goog-api-key": self.key}, self.timeout) as r:
            for ev in eventos_sse(r):
                for cand in ev.get("candidates", []):
                    for p in (cand.get("content") or {}).get("parts", []):
                        texto += p.get("text", "")
                if al_texto and texto:
                    al_texto(texto)
        return texto
