"""Reglas que se comprueban antes de que el navegador haga algo."""

import re
import unicodedata
from urllib.parse import urlsplit

# Acciones que necesitan que la persona confirme
SENSIBLES = (
    "comprar",
    "pagar",
    "pago",
    "suscribir",
    "inscribir",
    "enviar",
    "confirmar",
    "aceptar",
    "eliminar",
    "borrar",
    "buy",
    "pay",
    "purchase",
    "checkout",
    "subscribe",
    "enroll",
    "submit",
    "send",
    "confirm",
    "accept",
    "agree",
    "delete",
    "remove",
)
# Evaluaciones: las completa la persona
EVALUACIONES = ("examen", "evaluacion", "cuestionario", "exam", "quiz", "assessment")


class AccionBloqueada(Exception):
    """La regla no permite la accion."""


def validar_url(url: str, dominios: set[str]) -> str:
    partes = urlsplit(url)
    anfitrion = (partes.hostname or "").lower()
    if partes.scheme not in ("http", "https") or not anfitrion:
        raise AccionBloqueada("Solo se permiten direcciones web http o https")
    if partes.username or partes.password:
        raise AccionBloqueada("La direccion no puede llevar usuario ni clave")
    if not any(anfitrion == d or anfitrion.endswith(f".{d}") for d in dominios):
        raise AccionBloqueada(f"Dominio no autorizado: {anfitrion}")
    return url


def sin_parametros(url: str) -> str:
    """Para los registros: los parametros pueden llevar tokens."""
    partes = urlsplit(url)
    return f"{partes.scheme}://{partes.netloc}{partes.path}"


def _palabras(texto: str) -> set[str]:
    plano = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return set(re.findall(r"[a-z]+", plano))


def revisar_clic(texto: str, confirmado: bool) -> None:
    palabras = _palabras(texto)
    if palabras & set(EVALUACIONES):
        raise AccionBloqueada("Es una evaluacion: debes completarla tu")
    if palabras & set(SENSIBLES) and not confirmado:
        raise AccionBloqueada(f"Accion sensible, necesita tu confirmacion: {texto!r}")
