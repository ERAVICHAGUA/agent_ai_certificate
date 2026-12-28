"""Gestor de autenticacion. La persona inicia sesion; el programa solo detecta el estado.

No escribe credenciales, no lee lo que se teclea, no copia cookies y no oculta que
el navegador esta automatizado.
"""

import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error

from backend.config import RAIZ

LISTO = "listo"
GUIAS = {
    "requiere_login": "Inicia sesion tu mismo en la ventana y luego escribe: reanudar",
    "verificacion_persona": "Completa tu la verificacion (CAPTCHA o codigo) y escribe: reanudar",
    "credenciales_erroneas": "La pagina rechazo los datos. Revisalos o usa 'olvide mi clave'.",
    "navegador_rechazado": (
        "Google no permite entrar desde un navegador automatizado. Usa usuario y clave de la "
        "propia plataforma, o entra con Google en tu Chrome normal y envia el curso con la "
        "extension de CertiAgent (carpeta extension)."
    ),
}

NAVEGADORES = ("chromium", "chrome", "msedge")
PROVEEDORES = {
    "accounts.google.com",
    "login.microsoftonline.com",
    "login.live.com",
    "sso.linuxfoundation.org",
    "id.linuxfoundation.org",
    "identity.linuxfoundation.org",
}
RUTA_DE_ACCESO = re.compile(r"/(log-?in|sign-?in|sso|oauth2?|authorize|uas)(/|$)", re.I)
RECHAZO = re.compile(
    r"(browser|app) may not be secure|(navegador|aplicaci\S+)[^.]{0,40}no (sean?|es|son) segur",
    re.I,
)
CLAVE_MAL = re.compile(
    r"invalid (user ?name|password|credentials)|wrong password|incorrect password|"
    r"contrase\S+ (es )?incorrecta|usuario o (la )?contrase\S+ (no|in)",
    re.I,
)
SEGUNDO_PASO = re.compile(
    r"verification code|two.factor|2-step|c[oó]digo de verificaci[oó]n|verificaci[oó]n en dos", re.I
)
CAPTCHA = (
    'iframe[src*="recaptcha"], iframe[src*="hcaptcha"], iframe[src*="challenges.cloudflare.com"]'
)


def es_pagina_de_acceso(url: str) -> bool:
    partes = urlsplit(url)
    return (partes.hostname or "") in PROVEEDORES or bool(RUTA_DE_ACCESO.search(partes.path))


def aviso_acceso_lf(url: str, texto: str) -> bool:
    """Aviso visto en el aula real: la ruta de la lección no cambia al perder la sesión."""
    partes = urlsplit(url)
    plano = " ".join(texto.casefold().split())
    return (
        partes.scheme == "https"
        and partes.hostname in ("trainingportal.linuxfoundation.org", "linux.thoughtindustries.com")
        and partes.path.startswith("/learn/course/")
        and "sign in/register to access" in plano
        and "must be signed in to the linux foundation learner dashboard" in plano
    )


def clasificar_estado(url: str, texto: str, pide_clave: bool, captcha: bool = False) -> str:
    partes = urlsplit(url)
    if partes.hostname == "accounts.google.com" and (
        "/signin/rejected" in partes.path or RECHAZO.search(texto)
    ):
        return "navegador_rechazado"
    if not (pide_clave or es_pagina_de_acceso(url) or aviso_acceso_lf(url, texto)):
        return LISTO
    if CLAVE_MAL.search(texto):
        return "credenciales_erroneas"
    if captcha or SEGUNDO_PASO.search(texto):
        return "verificacion_persona"
    return "requiere_login"


def detectar(pagina) -> str:
    pide_clave = pagina.locator("input[type=password]:visible").count() > 0
    captcha = pagina.locator(CAPTCHA).filter(visible=True).count() > 0
    texto = pagina.inner_text("body")[:20_000]
    return clasificar_estado(pagina.url, texto, pide_clave, captcha)


def navegador_elegido() -> str:
    valor = os.getenv("CERTIAGENT_NAVEGADOR", "chromium").lower()
    return valor if valor in NAVEGADORES else "chromium"


def carpeta_perfil(navegador: str, raiz: Path = RAIZ) -> Path:
    """Un perfil propio por navegador. Nunca el perfil personal."""
    return raiz / ("browser-profile" if navegador == "chromium" else f"browser-profile-{navegador}")


def abrir_contexto(pw, navegador: str | None = None, raiz: Path = RAIZ):
    """Sesion persistente. Si el navegador pedido no esta instalado, usa Chromium."""
    navegador = navegador or navegador_elegido()
    if navegador != "chromium":
        try:
            return pw.chromium.launch_persistent_context(
                str(carpeta_perfil(navegador, raiz)), channel=navegador, headless=False
            )
        except Error:
            print(f"No se pudo abrir {navegador}; uso Chromium.")
    return pw.chromium.launch_persistent_context(
        str(carpeta_perfil("chromium", raiz)), headless=False
    )
