"""Capa de proveedores de IA intercambiables. Se elige con ia.proveedor en config.yaml."""
import importlib

from apuntador.config import ConfigError

NOMBRES = {"openai": "OpenAI", "anthropic": "Anthropic", "google": "Google", "ollama": "Ollama", "cli": "Cli"}


def crear(cfg, sistema):
    nombre = cfg["ia"]["proveedor"]
    if nombre not in NOMBRES:
        raise ConfigError(f"ia.proveedor «{nombre}» no existe. Opciones: {', '.join(NOMBRES)}.")
    clase = getattr(importlib.import_module(f"proveedores.{nombre}"), NOMBRES[nombre])
    prov = clase(cfg, sistema)
    prov.verificar()
    return prov
