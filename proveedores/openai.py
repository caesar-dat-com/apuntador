"""OpenAI y cualquier servidor compatible (LM Studio, vLLM, OpenRouter, Groq...) vía base_url."""
from urllib.parse import urlparse

from apuntador.config import ConfigError
from proveedores.base import Proveedor, eventos_sse, post_json


class OpenAI(Proveedor):
    nombre = "openai"

    def __init__(self, cfg, sistema):
        super().__init__(cfg, sistema)
        self.c = self.ia["openai"]
        self.base = self.c["base_url"].rstrip("/")

    def _local(self):
        return urlparse(self.base).hostname in ("localhost", "127.0.0.1", "::1")

    def verificar(self):
        self.key = self.clave(self.c["clave_env"], requerida=not self._local())

    def responder(self, mensaje, al_texto=None):
        cab = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        cuerpo = {"model": self.modelo, "stream": True, "max_tokens": self.ia["max_tokens"],
                  "temperature": self.ia["temperatura"],
                  "messages": [{"role": "system", "content": self.sistema},
                               {"role": "user", "content": mensaje}]}
        texto = ""
        with post_json(f"{self.base}/chat/completions", cuerpo, cab, self.timeout) as r:
            for ev in eventos_sse(r):
                for ch in ev.get("choices", []):
                    parte = (ch.get("delta") or {}).get("content") or ""
                    if parte:
                        texto += parte
                        if al_texto:
                            al_texto(texto)
        return texto
