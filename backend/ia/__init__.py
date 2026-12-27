"""IA local. Todo lo que propone pasa despues por el motor del agente."""

from backend import config
from backend.ia.proveedor import ProveedorIA


def crear_ia() -> ProveedorIA | None:
    """None si la IA esta apagada (CERTIAGENT_IA=off)."""
    if not config.ia_activa():
        return None
    from backend.ia.ollama import ProveedorOllama

    return ProveedorOllama(config.url_ollama(), config.modelo_ia())
