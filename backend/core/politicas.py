"""La puerta unica de politicas. Todo motor y toda herramienta preguntan aqui antes de actuar.

Las reglas de cada sitio son datos (sitios.json). El modelo no puede cambiarlas.
`data/autorizaciones.json` lo escribe la persona cuando tiene permiso para guardar el contenido
de un curso concreto: solo habilita guardar y capturar, nada mas.
"""

import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from backend import config

REGLAS = Path(__file__).with_name("sitios.json")
AUTORIZACIONES = config.RAIZ / "data" / "autorizaciones.json"
PRUEBAS = {"localhost", "127.0.0.1"}
DE_CONTENIDO = {"guardar_contenido", "capturar"}


@lru_cache(maxsize=1)
def _reglas() -> dict:
    return json.loads(REGLAS.read_text("utf-8"))


def de_pruebas(url: str) -> bool:
    """Paginas de ensayo en este equipo (no el propio backend)."""
    partes = urlsplit(url)
    return (
        partes.scheme == "http" and partes.hostname in PRUEBAS and partes.port not in (None, 8000)
    )


def regla(url: str) -> dict:
    """{nivel, acciones, motivo} que rige en esa direccion."""
    reglas = _reglas()
    partes = urlsplit(url)
    anfitrion = (partes.hostname or "").lower()
    if de_pruebas(url):
        return reglas["pruebas"]
    nada = {"nivel": "manual", "acciones": []}
    if partes.scheme != "https" or not anfitrion:
        return nada | {"motivo": "Solo se leen paginas https"}
    if anfitrion.endswith("linuxfoundation.org") and partes.path.startswith(
        "/certification/verify"
    ):
        return nada | {"motivo": "El verificador de certificaciones prohibe scripts"}
    # el dominio mas especifico manda
    for dominio in sorted(reglas["sitios"], key=len, reverse=True):
        if anfitrion == dominio or anfitrion.endswith(f".{dominio}"):
            return reglas["sitios"][dominio]
    return reglas["por_defecto"]


def autorizacion(url: str) -> dict | None:
    """La autorizacion vigente para guardar contenido de este curso, si la persona la declaro."""
    try:
        entradas = json.loads(AUTORIZACIONES.read_text("utf-8-sig"))
    except (OSError, ValueError):
        return None
    for e in entradas if isinstance(entradas, list) else []:
        if not isinstance(e, dict):
            continue
        curso, quien, fecha = (str(e.get(c, "")) for c in ("curso", "autorizado_por", "fecha"))
        partes = urlsplit(curso)
        # hace falta un curso concreto, no un sitio entero
        if partes.scheme != "https" or len(partes.path.strip("/")) < 3 or not quien:
            continue
        try:
            date.fromisoformat(fecha)
        except ValueError:
            continue
        if url == curso or url.startswith(curso.rstrip("/") + "/"):
            return e
    return None


def permite(url: str, accion: str) -> bool:
    r = regla(url)
    if accion in r["acciones"]:
        return True
    return accion in DE_CONTENIDO and r["nivel"] != "manual" and autorizacion(url) is not None


def motivo(url: str) -> str:
    return regla(url)["motivo"]
