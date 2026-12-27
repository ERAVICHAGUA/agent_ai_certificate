"""Frases para medir si se entiende bien. Se acierta solo si las consultas son exactamente esas.

AJUSTE sirvio para afinar reglas y prompt. RESERVA no se usa para afinar: si se cambia algo
mirando sus fallos, deja de medir. Las tuyas van en evaluacion/mis_frases.txt.
"""

from backend import config
from backend.agent.planificador import CONSULTAS

F, P, L, E = (
    "generate_summary",
    "detect_progress",
    "list_chapter_lessons",
    "show_course_structure",
)
M, B, C, T = (
    "extract_learning_materials",
    "get_badge_information",
    "get_certificate_status",
    "suggest_activity_types",
)

AJUSTE = (
    ("que me falta para terminar", {F}),
    ("cuanto llevo avanzado", {P}),
    ("hay algo que pueda bajar para estudiar sin internet", {M}),
    ("me van a dar alguna medalla digital por esto", {B}),
    ("ya puedo sacar mi diploma", {C}),
    ("dime que lecciones tiene el capitulo en el que estoy", {L}),
    ("que clase de cosa es cada leccion", {T}),
    ("pide una pizza", set()),
    ("que actividades tengo pendientes", {F}),
    ("cual es mi porcentaje de avance", {P}),
    ("cuantos capitulos tiene este curso", {E}),
    ("lecciones del capitulo 3", {L}),
    ("identifica los capitulos y dime que me falta", {E, F}),
    ("que tal el clima hoy", set()),
    # Reserva de la 0.5.0: ya se miraron sus fallos, ahora sirven para ajustar
    ("cuanto me queda para acabar", {F}),
    ("que cosas aun no he visto", {F}),
    ("por donde voy", {P}),
    ("he adelantado bastante o poco", {P}),
    ("ensename el temario completo", {E}),
    ("de que partes se compone el curso", {E}),
    ("que se ve en text editors", {L}),
    ("abreme el detalle del modulo 12", {L}),
    ("tiene pdf o diapositivas", {M}),
    ("dan insignia en credly", {B}),
    ("como va lo de mi certificado", {C}),
    ("cuales son videos y cuales examenes", {T}),
    ("quiero ver mi progreso y lo pendiente", {P, F}),
    ("escribe un poema sobre gatos", set()),
    ("cuanto cuesta un vuelo a cusco", set()),
    ("lista los modulos", {E}),
    ("faltan muchas lecciones", {F}),
    ("que contiene la seccion 7", {L}),
    ("llevo la mitad del curso", {P}),
    ("que materiales de estudio hay", {M}),
    # Reserva de la 0.6.0 que fallo en Windows: ahora sirve para ajustar
    ("de que trata graphical interface", {L}),
    ("que trae user environment", {L}),
)
# Escritas el 2026-12-26 antes de cambiar las reglas para la 0.6.0. Las dos de system
# configuration y text editors, antes de cambiarlas para la 0.6.1
RESERVA = (
    ("cuantas cosas me quedan", {F}),
    ("aun quedan temas sin ver", {F}),
    ("me quedan hartos modulos", {F}),
    ("en que punto del curso estoy", {P}),
    ("que tanto he completado", {P}),
    ("en que consiste system configuration", {L}),
    ("que hay dentro de text editors", {L}),
    ("que se aprende en el capitulo 5", {L}),
    ("quiero el listado de secciones", {E}),
    ("como se divide este curso", {E}),
    ("hay algun documento para descargar", {M}),
    ("este curso da alguna insignia", {B}),
    ("tengo certificado", {C}),
    ("que actividades son practicas", {T}),
    ("cuanto avance tengo y que falta", {P, F}),
    ("redacta un correo para mi jefe", set()),
    ("inventa un cuento corto", set()),
    ("dibuja un perro", set()),
    ("quien gano el partido ayer", set()),
    ("pon musica", set()),
)


def propias() -> tuple:
    """Lineas "frase | herramienta, herramienta" (sin herramientas: no debe hacer nada)."""
    archivo = config.RAIZ / "evaluacion" / "mis_frases.txt"
    if not archivo.is_file():
        return ()
    casos = []
    for linea in archivo.read_text("utf-8").splitlines():
        if linea.strip() and not linea.startswith("#") and "|" in linea:
            frase, _, resto = linea.partition("|")
            casos.append((frase.strip(), {h.strip() for h in resto.split(",") if h.strip()}))
    return tuple(casos)


def acierta(elegidas: list[str], esperadas: set[str]) -> bool:
    return set(elegidas) & CONSULTAS == esperadas
