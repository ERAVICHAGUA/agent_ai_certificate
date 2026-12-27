"""Paginas internas de un curso (reproductor), de cualquier plataforma.

No usa selectores de un sitio concreto. Parte de la direccion, que identifica curso,
capitulo y actividad, y confirma los nombres con el texto de la pagina. La lista de
capitulos solo se acepta si contiene el capitulo que se esta viendo.
"""

import re
import unicodedata
from urllib.parse import urlsplit

from backend.adapters.base import Actividad, InfoCurso, clasificar
from backend.adapters.silabo import leer_silabo, menu_cerrado
from backend.security.reglas import sin_parametros

COLECCIONES = {"course", "courses", "curso", "cursos"}
MENORES = {"a", "and", "de", "del", "el", "in", "la", "of", "on", "the", "to", "y"}

TEXTOS_JS = """() => [document.title, ...[...document.querySelectorAll(
  'h1,h2,h3,h4,[role=heading],[aria-current],li,a,summary,[role=treeitem],button')]
  .map(e => (e.innerText || e.textContent || '').trim().split('\\n')[0].trim())]
  .filter(t => t && t.length < 200)"""

# Busca el capitulo actual en la pagina y toma como indice los elementos que se repiten a su
# mismo nivel, sean listas, arboles o bloques div. No depende de clases de un sitio concreto.
INDICE_JS = """([buscado, curso, actividad]) => {
  const clave = t => t.normalize('NFKD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase().trim()
    .replace(/^(chapter|capitulo|module|modulo)\\s*\\d+\\s*[.:-]?/, '')
    .replace(/^\\s*\\d+\\s*[.):-]/, '')
    .replace(/\\(?\\d+\\s*\\/\\s*\\d+\\)?\\s*$|\\d{1,3}\\s*%\\s*$/, '')
    .replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  const trozos = e => {
    const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT), r = [];
    while (w.nextNode()) {
      const x = w.currentNode.textContent.replace(/\\s+/g, ' ').trim();
      if (x) r.push(x);
    }
    return r;
  };
  // Primer texto que nombra algo (no un numero, contador o "Chapter 2:")
  const estado = new RegExp('^((lesson|chapter|module|section)\\\\s+)?'
    + '(complete|completed|incomplete|not started|in progress)$', 'i');
  const titulo = e => trozos(e).find(x => /[a-z]/i.test(x) && !estado.test(x) && clave(x)) || '';
  const lista = e => e.matches('li,[role=treeitem]');
  const parecidos = (a, b) => a.tagName === b.tagName && (lista(a)
    || (!a.classList.length && !b.classList.length)
    || [...a.classList].some(c => b.classList.contains(c)));
  const hermanos = e => [...e.parentElement.children].filter(h => parecidos(e, h) && titulo(h));

  const marcas = (nodo, hijos) => {
    const propios = [nodo, ...nodo.querySelectorAll('*')]
      .filter(e => !hijos.some(h => h === e || h.contains(e)));
    const etiquetas = propios.map(e =>
      (e.getAttribute('aria-label') || e.getAttribute('title') || '').trim());
    let hecho = null;
    if (etiquetas.some(m => /^((lesson|chapter) )?(completed?|completado)$/i.test(m))) hecho = true;
    else if (etiquetas.some(m => /^(incomplete|not started|in progress|pendiente)$/i.test(m)))
      hecho = false;
    // El indicador se copia tal como lo muestra la pagina; no se calcula
    let indicador = null;
    for (const e of propios) {
      const propio = [...e.childNodes].filter(n => n.nodeType === 3)
        .map(n => n.textContent).join('').trim();
      const barra = e.matches('progress,[role=progressbar]')
        && (e.getAttribute('aria-valuetext') || e.getAttribute('aria-valuenow'));
      const escrito = propio.match(/^\\(?\\d+\\s*\\/\\s*\\d+\\)?$|^\\d{1,3}\\s?%( completed?)?$/i);
      if (barra || escrito) { indicador = barra || escrito[0]; break; }
    }
    return [hecho, indicador];
  };

  const lecciones = (capitulo, nombre) => {
    let items = [...capitulo.querySelectorAll('li,[role=treeitem]')].filter(titulo);
    if (!items.length) {
      for (const caja of [capitulo, ...capitulo.querySelectorAll('*')]) {
        const grupo = [...caja.children].filter(titulo);
        if (grupo.length > items.length && grupo.every(h => parecidos(h, grupo[0]))
            && !grupo.some(h => clave(titulo(h)) === nombre)) items = grupo;
      }
    }
    return items;
  };

  let mejor = [];
  for (const nodo of document.body.querySelectorAll('*')) {
    if (clave(titulo(nodo)) !== buscado) continue;
    // Sube hasta el primer nivel donde hay varios elementos del mismo tipo
    for (let e = nodo; e && e !== document.body; e = e.parentElement) {
      const grupo = hermanos(e);
      const nombres = grupo.map(h => clave(titulo(h)));
      // Menos de 3, o con el curso o la actividad: son migas de navegacion u otra cosa
      if (grupo.length < 3 || new Set(nombres).size < grupo.length
          || nombres.includes(curso) || nombres.includes(actividad)) continue;
      if (grupo.length > mejor.length) mejor = grupo;
      break;
    }
  }
  return mejor.map(c => {
    const hijos = lecciones(c, clave(titulo(c)));
    return [titulo(c), ...marcas(c, hijos),
      hijos.map(h => [titulo(h), ...marcas(h, [...h.querySelectorAll('li,[role=treeitem]')])])];
  });
}"""

# Datos para saber por que no se leyo el indice, sin copiar contenido
PISTAS_JS = """([buscado]) => {
  const plano = t => t.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  const veces = [...document.body.querySelectorAll('*')].filter(e => !e.children.length
    && plano(e.textContent || '').endsWith(buscado)).length;
  const marcos = [...document.querySelectorAll('[data-certiagent=marco-externo],iframe[src]')]
    .map(e => { try { return new URL(e.dataset.origen || e.src, location.href).hostname; }
                catch { return ''; } })
    .filter(h => h && h !== location.hostname);
  return [veces, [...new Set(marcos)], document.querySelectorAll('li').length];
}"""


VIDEO = ", ".join(
    ["video"]
    + [
        f"iframe[{a}*='{s}']"
        for a in ("src", "data-origen")
        for s in ("vimeo.com", "youtube.com", "youtube-nocookie.com", "wistia.")
    ]
)


def pistas(pagina, capitulo: str) -> str:
    veces, marcos, elementos = pagina.evaluate(PISTAS_JS, [clave(capitulo)])
    texto = f"El nombre del capitulo aparece {veces} vez/veces; hay {elementos} elementos de lista"
    if marcos:
        texto += f"; hay marcos de otro dominio que no se leen: {', '.join(marcos[:3])}"
    return texto


def clave(texto: str) -> str:
    """'Chapter 2. Linux Philosophy' y 'linux-philosophy' dan lo mismo."""
    plano = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    plano = re.sub(r"^(chapter|capitulo|module|modulo)\s*\d+\s*[.:-]?", "", plano.strip())
    plano = re.sub(r"^\s*\d+\s*[.):-]", "", plano)
    plano = re.sub(r"\(?\d+\s*/\s*\d+\)?\s*$|\d{1,3}\s*%\s*$", "", plano)
    return re.sub(r"[^a-z0-9]+", "-", plano).strip("-")


def desde_slug(slug: str) -> str:
    partes = slug.split("-")
    codigo = partes.pop() if re.fullmatch(r"[a-z]{2,5}\d{3,4}", partes[-1], re.I) else None
    palabras = [p if i and p in MENORES else p.capitalize() for i, p in enumerate(partes)]
    nombre = " ".join(palabras)
    return f"{nombre} ({codigo.upper()})" if codigo else nombre


def ruta_de_aula(url: str) -> tuple[str, str | None, str | None, str] | None:
    """(curso, capitulo, actividad, direccion del curso) si la ruta es de un reproductor."""
    partes = urlsplit(url)
    trozos = [t for t in partes.path.split("/") if t]
    for i, trozo in enumerate(trozos[:-1]):
        if trozo.lower() not in COLECCIONES:
            continue
        resto = trozos[i + 2 :]
        # Sin "learn" puede ser un catalogo o una pagina de venta
        if "learn" not in [t.lower() for t in [*trozos[:i], *resto[:1]]]:
            return None
        if resto and resto[0].lower() == "learn":
            resto = resto[1:]
        base = f"{partes.scheme}://{partes.netloc}/" + "/".join(trozos[: i + 2])
        return (
            trozos[i + 1],
            resto[0] if resto else None,
            resto[1] if len(resto) > 1 else None,
            base,
        )
    return None


def _leccion(titulo, hecho, indicador) -> Actividad:
    a = clasificar(titulo)
    a.titulo, a.completada = titulo[:250], hecho
    a.indicador = indicador and indicador[:40]
    return a


def leer_aula(adaptador, patron_codigo=None) -> InfoCurso | None:
    ruta = ruta_de_aula(adaptador.pagina.url)
    if ruta is None:
        return None
    curso, capitulo, actividad, base = ruta
    textos = adaptador.pagina.evaluate(TEXTOS_JS)
    faltantes = []

    def nombrar(slug, que):
        for texto in textos:
            if clave(texto) == clave(slug):
                return texto
        faltantes.append(f"{que} deducido de la direccion")
        return desde_slug(slug)

    nombre = nombrar(curso, "nombre del curso")
    codigo = patron_codigo.search(curso) if patron_codigo else None
    info = InfoCurso(
        nombre=nombre,
        url=sin_parametros(base),
        codigo=codigo.group().upper() if codigo else None,
        progreso=adaptador.get_progress(),
    )
    silabo = leer_silabo(adaptador.pagina)
    if capitulo:
        info.capitulo = nombrar(capitulo, "capitulo")
        indice = []
        if not silabo:
            indice = adaptador.pagina.evaluate(
                INDICE_JS, [clave(capitulo), clave(curso), clave(actividad or "")]
            )
        info.modulos = [
            Actividad(
                titulo[:250],
                "capitulo",
                False,
                hecho,
                indicador=indicador and indicador[:40],
                lecciones=[_leccion(*datos) for datos in hijos],
            )
            for titulo, hecho, indicador, hijos in indice
        ]
        if silabo:
            info.modulos, info.indice_completo = silabo, True
        # El nombre escrito en el menu es mejor que el deducido de la direccion
        actual = next((m for m in info.modulos if clave(m.titulo) == clave(capitulo)), None)
        if actual:
            info.capitulo = actual.titulo
            faltantes[:] = [f for f in faltantes if not f.startswith("capitulo ")]
    if actividad:
        tipo = clasificar(actividad.replace("-", " "))
        # El encabezado visible es mas descriptivo que la direccion, si es del mismo tipo
        titulos = adaptador.pagina.locator("h1,h2,h3,[role=heading]").all_inner_texts()
        titulo = next(
            (t.strip() for t in titulos if clasificar(t).tipo == tipo.tipo != "sin_clasificar"),
            desde_slug(actividad),
        )
        # El menu dice cual es la leccion abierta y como se llama
        abierta = next((x for m in silabo for x in m.lecciones if x.activa), None)
        if abierta:
            titulo, tipo = abierta.titulo, clasificar(abierta.titulo)
        info.actividad = Actividad(titulo[:250], tipo.tipo, tipo.requiere_persona)
        # Sin pista en el nombre: un reproductor de video en la pagina si es un dato
        if tipo.tipo == "sin_clasificar" and adaptador.pagina.locator(VIDEO).count():
            info.actividad = Actividad(titulo[:250], "video", False)
    if not info.modulos:
        faltantes.append("lista de capitulos")
        if capitulo:
            info.pistas = pistas(adaptador.pagina, capitulo)
        if menu_cerrado(adaptador.pagina):
            info.pistas = "El menu Lessons esta cerrado"
    if info.progreso is None:
        if info.indice_completo:
            # No es un fallo de lectura: el reproductor no lo ofrece
            info.notas.append("La pagina no muestra un porcentaje de avance del curso.")
        else:
            faltantes.append("porcentaje de avance")
    info.faltantes = faltantes
    return info
