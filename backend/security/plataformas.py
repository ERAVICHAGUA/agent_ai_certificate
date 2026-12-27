"""Que puede hacer el agente en cada sitio, segun lo revisado de sus condiciones.

manual       no se lee la pagina: importacion a mano
pedido       (sin revisar) solo lee la pagina abierta cuando la persona lo pide
vigilar      lee sola la pagina que la persona tiene abierta, sin tocarla
acciones     puede hacer clic, navegar y descargar

Ningun sitio tiene "acciones" todavia: hay que revisar sus condiciones antes.
"""

from urllib.parse import urlsplit

from backend.core import politicas
from backend.core.politicas import de_pruebas

__all__ = ["NIVELES", "de_pruebas", "interaccion", "permite", "plataforma", "politica"]

NIVELES = ("manual", "pedido", "vigilar", "acciones")

# Solo el nombre: que se reconozca una plataforma no habilita ninguna accion en ella
NOMBRES = {
    "linuxfoundation.org": "Linux Foundation",
    "linux.thoughtindustries.com": "Linux Foundation",
    "netacad.com": "Cisco Networking Academy",
    "platzi.com": "Platzi",
    "certiprof.com": "CertiProf",
    "coursera.org": "Coursera",
    "learn.microsoft.com": "Microsoft Learn",
    "edx.org": "edX",
    "skillshop.withgoogle.com": "Google Skillshop",
    "skillshop.exceedlms.com": "Google Skillshop",
    "udemy.com": "Udemy",
}


def plataforma(url: str) -> str:
    if de_pruebas(url):
        return "Plataforma de ensayo"
    anfitrion = (urlsplit(url).hostname or "").lower()
    for dominio, nombre in NOMBRES.items():
        if anfitrion == dominio or anfitrion.endswith(f".{dominio}"):
            return nombre
    return anfitrion or "desconocida"


def politica(url: str) -> tuple[str, str]:
    r = politicas.regla(url)
    return r["nivel"], r["motivo"]


def permite(nivel: str, minimo: str) -> bool:
    return NIVELES.index(nivel) >= NIVELES.index(minimo)


def interaccion(url: str) -> tuple[str, str]:
    """Lo que el agente puede hacer en la pestana, resumido a partir de la puerta de politicas.

    ninguna    nada
    desplegar  desplazar, abrir y cerrar menus, abrir documentos enlazados
    repaso     ademas, abrir lecciones que la plataforma ya marca como completadas; una
               pendiente solo se abre si la persona lo autoriza, porque puede quedar registrada
    navegar    abrir cualquier leccion (solo paginas de prueba)
    """
    nivel, motivo = politica(url)
    if nivel == "manual":
        return "ninguna", motivo
    if politicas.permite(url, "abrir_pendiente"):
        return "navegar", motivo
    if politicas.permite(url, "navegar"):
        return "repaso", motivo
    return "desplegar", "En este sitio no se abren lecciones"
