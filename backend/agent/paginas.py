"""Identidades de páginas del aula: solo conserva el parámetro público de paginación."""
import re
from urllib.parse import parse_qs, urlsplit

_AULAS = {"trainingportal.linuxfoundation.org", "linux.thoughtindustries.com"}


def numero(url: str) -> int | None:
    u = urlsplit(url)
    if u.scheme != "https" or u.hostname not in _AULAS or not u.path.startswith("/learn/course/"):
        return None
    valores = parse_qs(u.query).get("page", [])
    if len(valores) == 1 and re.fullmatch(r"[1-9][0-9]{0,4}", valores[0]):
        return int(valores[0])
    return None


def base(url: str) -> str:
    return urlsplit(url)._replace(query="", fragment="").geturl()


def canonica(url: str) -> str:
    n = numero(url)
    return base(url) + (f"?page={n}" if n is not None else "")


def coincide(actual: str, destino: str) -> bool:
    """Nunca confundir dos subpáginas; la portada puede redirigir a la primera."""
    n = numero(destino)
    if n is not None:
        return base(actual) == base(destino) and numero(actual) == n
    ruta, esperada = base(actual), base(destino)
    return ruta == esperada or ruta.startswith(esperada.rstrip("/") + "/")
