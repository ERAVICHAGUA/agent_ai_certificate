"""Pedidos de actuar en la pagina o de estudiar su contenido.

Los reconocen solo reglas: el modelo nunca decide un clic.
"""

import re
from dataclasses import dataclass

from backend.agent.planificador import normalizar, senales


@dataclass
class Meta:
    tipo: str  # desplazar, expandir, contraer, navegar, abrir_recurso
    objetivo: str = ""  # nombre o numero pedido; "todo" para todos


@dataclass
class Estudio:
    tipo: str  # resumir, explicar, conceptos, preguntas, observar
    alcance: str = "leccion"  # leccion, capitulo, curso
    tema: str = ""
    ejemplos: bool = False
    cantidad: int = 0  # preguntas pedidas; 0 si no se dijo cuantas


INICIO = r"^\W*(?:por favor )?(?:puedes )?"
ARTICULO = r"(?:(?:el|la|los|las|todos|todas|de) )*"
# Donde empieza otra orden dentro del mismo mensaje
VERBOS = (
    r"(?:resum|explic|hazme|haz |dame|genera|crea|formula|plantea|dime|analiza|observa"
    r"|abre|expande|cierra|muestra|baja|sube)"
)
UNION = (
    rf"(?:\by\b|\bpara\b|\bluego\b|\bdespues\b|[,.;])\s*(?=(?:(?:luego|despues) )?(?:me )?{VERBOS})"
)
NUMEROS = "una dos tres cuatro cinco seis siete ocho nueve diez".split()
MAX_PREGUNTAS = 8


def metas(instruccion: str) -> list[Meta]:
    plano = normalizar(instruccion)
    if m := re.match(
        INICIO + r"(baja|sube|desplazate|ve al final|ve al inicio)\b(?!.*(pdf|archivo|document))",
        plano,
    ):
        arriba = m[1] in ("sube", "ve al inicio")
        return [Meta("desplazar", "arriba" if arriba else "abajo")]
    if m := re.match(
        INICIO + r"(?:abre|abreme|ve a|entra a|llevame a) (?:la )?(siguiente )?leccion\b ?(.*)",
        plano,
    ):
        return [Meta("navegar", "siguiente" if m[1] else _nombre(m[2]))]
    if re.match(INICIO + r"(?:siguiente leccion)\b", plano):
        return [Meta("navegar", "siguiente")]
    if m := re.match(
        INICIO + r"(?:abre|abreme) (?:el |la )?(?:documento|recurso|pdf|enlace|archivo)\b ?(.*)",
        plano,
    ):
        return [Meta("abrir_recurso", _nombre(m[1]))]
    patron = (
        INICIO + r"(abre|abreme|despliega|expande|cierra|contrae|oculta) "
        rf"{ARTICULO}(menus?|capitulos?|secciones|seccion|modulos?|indice|temario|todo)\b ?(.*)"
    )
    if (m := re.match(patron, plano)) and "detalle" not in plano:
        tipo = "contraer" if m[1] in ("cierra", "contrae", "oculta") else "expandir"
        nombre = _nombre(m[3])
        if m[2] in ("menu", "indice", "temario"):
            # "el menu Lessons del curso" es el menu del curso, no otro nombre
            nombre = re.split(r"\by\b", nombre)[0]
            nombre = re.sub(r"\b(lessons|lecciones|del|de|curso|contenido)\b", "", nombre).strip()
            nombre = nombre or "menu"
        if not nombre and m[2] in ("menus", "todo"):
            nombre = "todo"
        if not nombre and m[2] in ("capitulos", "secciones", "modulos"):
            nombre = "capitulos"
        return [Meta(tipo, nombre)]
    return []


def _nombre(resto: str) -> str:
    """Lo pedido, sin lo que sigue en la frase."""
    # "TCP y UDP" es un nombre; "... y resume" es otra orden
    resto = re.split(rf"{UNION}|\b(?:para|luego|despues)\b|[,.;?]", resto)[0]
    return re.sub(r"^(?:de |del |la |el |llamad[oa] )+", "", resto.strip())


def estudios(instruccion: str) -> list[Estudio]:
    """Todos los pedidos de estudio del mensaje, en el orden en que se dicen."""
    hallados: list[Estudio] = []
    for parte in re.split(UNION, normalizar(instruccion)):
        if not parte or metas(parte):
            continue
        pedido = estudio(parte)
        if pedido and all(pedido.tipo != p.tipo for p in hallados):
            hallados.append(pedido)
    if not hallados and (pedido := estudio(instruccion)):
        hallados.append(pedido)
    return hallados


def estudio(instruccion: str) -> Estudio | None:
    plano = normalizar(instruccion)
    alcance = "leccion"
    if re.search(r"\bcurso\b", plano):
        alcance = "curso"
    elif re.search(r"\b(capitulo|modulo|seccion)\b", plano):
        alcance = "capitulo"
    if re.search(r"\b(pagina|pantalla)\b", plano) and re.search(
        r"\b(que (hay|ves|se ve)|analiza|observa|inspecciona)\b", plano
    ):
        return Estudio("observar")
    ejemplos = bool(re.search(r"\bejemplos?\b", plano))
    if re.search(
        r"preguntas? (de practica|para practicar)|\b(examiname|ponme a prueba|quiero practicar)\b"
        r"|\b(hazme|haz|dame|genera|crea|formula|plantea)\b.{0,25}\bpreguntas?\b",
        plano,
    ):
        return Estudio("preguntas", alcance, cantidad=_cantidad(plano))
    if re.search(r"\bconceptos\b|\bideas (importantes|clave|principales)\b", plano):
        return Estudio("conceptos", alcance)
    if re.search(r"\b(resume(la|lo)?|resumen|resumeme|resumir(la|lo)?|sintetiza)\b", plano):
        return Estudio("resumir", alcance)
    if not senales(instruccion):
        if m := re.search(
            r"\bexplica(?:me|la|lo)?\b ?(.*)|^\W*que (?:es|son|significa) (?!lo que)(.+)", plano
        ):
            tema = _tema(m[1] or m[2] or "")
            return Estudio("explicar", alcance, tema, ejemplos)
        if ejemplos and re.search(r"\b(dame|pon|muestra\w*|quiero)\b", plano):
            return Estudio("explicar", alcance, ejemplos=True)
    return None


def _cantidad(plano: str) -> int:
    m = re.search(rf"\b(\d{{1,2}}|{'|'.join(NUMEROS)}) preguntas?\b", plano)
    if not m:
        return 0
    n = int(m[1]) if m[1].isdigit() else NUMEROS.index(m[1]) + 1
    return min(n, MAX_PREGUNTAS)


def _tema(resto: str) -> str:
    """El tema pedido, o "" si se refiere a la leccion entera."""
    resto = re.sub(
        r"\b(con (un |unos |algunos )?(\w+ )?ejemplos?|de (forma|manera) \w+|por favor)\b",
        "",
        resto,
    )
    resto = " ".join(resto.split()).strip(" ?.!,")
    entera = (
        r"(((esta|la|su|el|este|esa|ese) )?(leccion|contenido|tema|texto|pagina)( actual)?"
        r"|esto|eso)?( (de|del) (esta |la )?(leccion|pagina))?"
    )
    if re.fullmatch(entera, resto):
        return ""
    return re.sub(r"^(que es |el |la |los |las )+", "", resto)
