"""Proveedor genérico: ejecuta un comando externo por cada pregunta.

El comando recibe por stdin «prompt de sistema + mensaje» y su stdout es la respuesta
(se lee en streaming línea a línea). Es el mecanismo original de la herramienta.
Ejemplos en config.yaml:  comando: ["mi-ia", "--modelo", "{modelo}"]
"""
import shutil
import subprocess

from apuntador.config import ConfigError
from proveedores.base import ErrorProveedor, Proveedor


class Cli(Proveedor):
    nombre = "cli"

    def _cmd(self):
        cmd = self.ia["cli"]["comando"]
        if not isinstance(cmd, list) or not cmd:
            raise ConfigError("ia.cli.comando debe ser una lista, p. ej.: [\"mi-ia\", \"--modelo\", \"{modelo}\"]")
        return [str(c).replace("{modelo}", str(self.modelo)) for c in cmd]

    def verificar(self):
        cmd = self._cmd()
        if shutil.which(cmd[0]) is None:
            raise ConfigError(f"El comando «{cmd[0]}» (ia.cli.comando) no existe o no está en el PATH.")

    def responder(self, mensaje, al_texto=None):
        entrada = f"{self.sistema}\n\n---\n\n{mensaje}\n"
        proc = subprocess.Popen(self._cmd(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            proc.stdin.write(entrada)
            proc.stdin.close()
        except BrokenPipeError:
            pass
        texto = ""
        try:
            for linea in proc.stdout:
                texto += linea
                if al_texto:
                    al_texto(texto.rstrip())
            proc.wait(timeout=self.timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise ErrorProveedor(f"El comando tardó más de {self.timeout} s")
        if proc.returncode not in (0, None):
            raise ErrorProveedor(f"El comando terminó con código {proc.returncode}: {proc.stderr.read()[:300]}")
        return texto.strip()
