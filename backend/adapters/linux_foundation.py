"""Adaptador de Linux Foundation.

Estructura observada el 2026-12-25 solo en la pagina PUBLICA de LFS101: titulo en h1,
capitulos en elementos article y precio "$0". El portal con sesion aun no se ha visto,
asi que alli no se extraen capitulos ni actividad actual.
"""

import re
from urllib.parse import urlsplit

from backend.adapters.aula import leer_aula
from backend.adapters.base import Actividad, BasePlatformAdapter, InfoCurso, clasificar
from backend.security.reglas import sin_parametros

SITIOS = {
    "training.linuxfoundation.org",
    "trainingportal.linuxfoundation.org",
    "linux.thoughtindustries.com",
}
CODIGO = re.compile(r"\bLF[A-Z]{0,2}\d{3,4}\b", re.IGNORECASE)
CAPITULO = re.compile(r"^(Chapter \d+\.|Welcome!)")


class LinuxFoundationAdapter(BasePlatformAdapter):
    plataforma = "Linux Foundation"

    @classmethod
    def detect_platform(cls, url: str) -> bool:
        partes = urlsplit(url)
        # La herramienta de verificacion de certificaciones prohibe scripts en sus terminos
        if partes.path.startswith("/certification/verify"):
            return False
        return partes.scheme == "https" and partes.hostname in SITIOS

    def get_course_info(self) -> InfoCurso | None:
        aula = leer_aula(self, CODIGO)
        if aula:
            return aula
        titulos = self.pagina.locator("h1")
        if titulos.count() == 0:
            return None
        nombre = titulos.first.inner_text().strip()
        url = sin_parametros(self.pagina.url)
        codigo = CODIGO.search(f"{nombre} {self.pagina.title()} {url}")
        modulos = self.get_course_modules()
        # Sin codigo ni capitulos puede ser el panel u otra pagina: no se guarda
        if not nombre or not (codigo or modulos):
            return None
        meta = self.pagina.locator('meta[name="description"]')
        texto = self.pagina.inner_text("body")
        return InfoCurso(
            nombre=nombre,
            url=url,
            codigo=codigo.group().upper() if codigo else None,
            descripcion=meta.first.get_attribute("content") if meta.count() else None,
            precio_curso=0.0 if re.search(r"(?<![\w.])\$0(?![\d.,])", texto) else None,
            progreso=self.get_progress(),
            modulos=modulos,
        )

    def get_course_modules(self) -> list[Actividad]:
        textos = self.pagina.get_by_role("article").all_text_contents()
        limpios = (" ".join(t.split()) for t in textos)
        return [clasificar(t) for t in dict.fromkeys(limpios) if CAPITULO.match(t)]

    def get_badge_information(self) -> dict | None:
        if self.pagina.get_by_text("Digital Badge", exact=True).count():
            return {"ofrece_insignia": True, "fuente": sin_parametros(self.pagina.url)}
        return None
