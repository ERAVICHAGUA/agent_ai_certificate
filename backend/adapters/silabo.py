"""Indice lateral del reproductor de Thought Industries (Linux Foundation y otros sitios).

Estructura observada el 2026-12-26 en una copia real de LFS101. Se reconoce por el HTML, no
por el dominio. La marca de completada se toma solo de lo que la pagina declara.
"""

from backend.adapters.base import Actividad, clasificar

SILABO_JS = """() => [...document.querySelectorAll('.learner__sidebar-inner-list')].map(s => {
  const limpio = e => (e ? e.textContent : '').replace(/\\s+/g, ' ').trim();
  const cabecera = s.querySelector('.syllabus__section-title');
  const numero = cabecera && cabecera.querySelector('.syllabus__section-title-index');
  return {
    titulo: limpio(cabecera).replace(limpio(numero), '').trim(),
    lecciones: [...s.querySelectorAll(':scope > ul > li')].map(li => {
      const enlace = li.querySelector('a.syllabus__lesson--title');
      if (!enlace) return null;
      const marca = enlace.querySelector('.completed__indicator');
      // Marca puesta: completada. Hueco vacio: la pagina no la marca. Otra cosa: sin dato.
      let hecha = null;
      if (marca && /^lesson complete$/i.test(limpio(marca))) hecha = true;
      else if (marca && !limpio(marca) && !marca.querySelector('i')) hecha = false;
      return {
        titulo: limpio(enlace.querySelector('.syllabus__lesson--title-text')),
        hecha, activa: enlace.classList.contains('active'),
        temas: [...li.querySelectorAll('.syllabus__topics [class*=title-text]')].map(limpio),
      };
    }).filter(l => l && l.titulo),
  };
}).filter(s => s.titulo)"""

CERRADO = "#menu Lessons cerrado"


def leer_silabo(pagina) -> list[Actividad]:
    modulos = []
    for seccion in pagina.evaluate(SILABO_JS):
        lecciones = []
        for dato in seccion["lecciones"]:
            a = clasificar(dato["titulo"])
            a.titulo, a.completada = dato["titulo"][:250], dato["hecha"]
            a.activa, a.temas = dato["activa"], [t[:250] for t in dato["temas"] if t]
            lecciones.append(a)
        modulos.append(
            Actividad(
                seccion["titulo"][:250],
                "capitulo",
                False,
                lecciones=lecciones,
                activa=any(x.activa for x in lecciones),
            )
        )
    return modulos


def menu_cerrado(pagina) -> bool:
    return (
        bool(pagina.locator("nav.learner__sidebar").count())
        and not pagina.locator(".learner__sidebar-inner-list").count()
    )
