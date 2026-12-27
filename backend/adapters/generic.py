"""Lee cursos de plataformas sin adaptador propio.

Usa datos estructurados (JSON-LD), encabezados, listas y roles de accesibilidad.
Es menos preciso que un adaptador especializado: si no hay indicios de curso, devuelve None.
"""

import json
import re
from urllib.parse import urlsplit

from backend.adapters.aula import leer_aula
from backend.adapters.base import (
    ESTADO_SUELTO,
    Actividad,
    BasePlatformAdapter,
    InfoCurso,
    clasificar,
)
from backend.security.plataformas import de_pruebas
from backend.security.reglas import sin_parametros

# "Module 1", "Capitulo 3:", "Semana 2"...
NUMERADO = (
    r"^(m[oó]dulo|module|cap[ií]tulo|chapter|lecci[oó]n|lesson|unidad|unit|secci[oó]n|section|"
    r"clase|semana|week)\s*\d+"
)
TEMARIO = (
    r"^(temario|contenido( del curso)?|curriculum|syllabus|course (outline|content)|"
    r"m[oó]dulos|modules|lo que ver[aá]s)$"
)
RUTA_DE_CURSO = re.compile(r"(course|curso|learn|training|module|path)", re.IGNORECASE)

MODULOS_JS = """([numerado, temario]) => {
  const linea = e => (e.innerText || e.textContent || '').trim().split('\\n')[0].trim();
  const n = new RegExp(numerado, 'i'), t = new RegExp(temario, 'i');
  const sel = 'h2,h3,h4,summary,li,article,[role=heading],[role=treeitem],button[aria-expanded]';
  const numerados = [...document.querySelectorAll(sel)].map(linea).filter(x => n.test(x));
  if (numerados.length) return numerados;
  for (const h of document.querySelectorAll('h2,h3,h4,[role=heading]')) {
    if (!t.test(linea(h))) continue;
    for (let s = h.nextElementSibling; s && !/^H[1-4]$/.test(s.tagName); s = s.nextElementSibling) {
      const items = [...s.querySelectorAll('li,article,[role=treeitem],summary')];
      if (items.length) return items.map(linea);
    }
  }
  return [];
}"""


# Indice hecho con desplegables numerados ("3. Titulo") que controlan una lista de enlaces
INDICE_JS = """() => {
  const limpio = t => (t || '').replace(/\\s+/g, ' ').trim();
  const salida = [];
  for (const b of document.querySelectorAll('[aria-expanded][aria-controls]')) {
    const m = limpio(b.textContent).match(/^\\d{1,2}[.)]\\s+(.+)$/);
    const panel = m && document.getElementById(b.getAttribute('aria-controls'));
    const enlaces = panel ? [...panel.querySelectorAll('a[href]')] : [];
    if (!enlaces.length) continue;
    salida.push({titulo: m[1], lecciones: enlaces.map(a => limpio(a.textContent)),
      activa: enlaces.some(a => a.hasAttribute('aria-current'))});
  }
  return salida;
}"""


def _cursos_json_ld(nodo):
    if isinstance(nodo, list):
        for hijo in nodo:
            yield from _cursos_json_ld(hijo)
    elif isinstance(nodo, dict):
        tipos = nodo.get("@type")
        if "Course" in (tipos if isinstance(tipos, list) else [tipos]):
            yield nodo
        yield from _cursos_json_ld(nodo.get("@graph", []))


class GenericPlatformAdapter(BasePlatformAdapter):
    @classmethod
    def detect_platform(cls, url: str) -> bool:
        return urlsplit(url).scheme == "https" or de_pruebas(url)

    @property
    def plataforma(self) -> str:
        return (urlsplit(self.pagina.url).hostname or "").removeprefix("www.")

    def _datos_estructurados(self) -> dict:
        bloques = self.pagina.locator('script[type="application/ld+json"]').all_text_contents()
        for bloque in bloques:
            try:
                for curso in _cursos_json_ld(json.loads(bloque)):
                    return curso
            except (ValueError, RecursionError):
                continue
        return {}

    def _indice(self) -> list[Actividad]:
        capitulos = []
        for c in self.pagina.evaluate(INDICE_JS):
            modulo = clasificar(c["titulo"][:250])
            modulo.lecciones = [clasificar(t[:250]) for t in c["lecciones"] if t]
            modulo.activa = c["activa"]
            capitulos.append(modulo)
        return capitulos

    def get_course_modules(self) -> list[Actividad]:
        if capitulos := self._indice():
            return capitulos
        textos = self.pagina.evaluate(MODULOS_JS, [NUMERADO, TEMARIO])
        limpios = (" ".join(t.split())[:250] for t in textos)
        return [clasificar(t) for t in dict.fromkeys(limpios) if t and not ESTADO_SUELTO.match(t)]

    def get_course_info(self) -> InfoCurso | None:
        aula = leer_aula(self)
        if aula:
            return aula
        datos = self._datos_estructurados()
        titulos = self.pagina.locator("h1")
        nombre = datos.get("name") or (titulos.first.inner_text() if titulos.count() else "")
        nombre = " ".join(str(nombre).split())[:250]
        url = sin_parametros(self.pagina.url)
        modulos = self.get_course_modules()
        progreso = self.get_progress()
        con_avance = progreso is not None and RUTA_DE_CURSO.search(url)
        if not nombre or not (datos or modulos or con_avance):
            return None
        meta = self.pagina.locator('meta[name="description"], meta[property="og:description"]')
        descripcion = datos.get("description") or (
            meta.first.get_attribute("content") if meta.count() else None
        )
        oferta = datos.get("offers")
        oferta = oferta[0] if isinstance(oferta, list) and oferta else oferta
        gratis = isinstance(oferta, dict) and str(oferta.get("price")) in ("0", "0.0", "0.00")
        return InfoCurso(
            nombre=nombre,
            url=url,
            descripcion=str(descripcion)[:2000] if descripcion else None,
            precio_curso=0.0 if gratis else None,
            progreso=progreso,
            modulos=modulos,
        )

    def get_badge_information(self) -> dict | None:
        enlaces = self.pagina.locator('a[href*="credly.com"]')
        credly = enlaces.first.get_attribute("href") if enlaces.count() else None
        texto = self.pagina.inner_text("body")
        if credly or re.search(r"digital badge|insignia digital|credly", texto, re.IGNORECASE):
            return {
                "ofrece_insignia": True,
                "enlace_credly": sin_parametros(credly) if credly else None,
                "fuente": sin_parametros(self.pagina.url),
            }
        return None
