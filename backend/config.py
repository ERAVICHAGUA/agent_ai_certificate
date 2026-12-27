"""Configuracion leida de variables de entorno."""

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def url_base_datos() -> str:
    return os.getenv("DATABASE_URL") or f"sqlite:///{(RAIZ / 'data' / 'certiagent.db').as_posix()}"


ZERO_BUDGET_MODE = os.getenv("ZERO_BUDGET_MODE", "true").lower() != "false"


def ia_activa() -> bool:
    return os.getenv("CERTIAGENT_IA", "ollama").lower() != "off"


def modelo_ia() -> str:
    return os.getenv("CERTIAGENT_MODELO", "qwen3:1.7b")


def url_ollama() -> str:
    return os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
