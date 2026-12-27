"""Convierte una instruccion en pasos. La instruccion solo viene de la persona.

Un proveedor de IA local debe cumplir la misma interfaz; el motor valida lo que proponga.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class Accion:
    herramienta: str
    argumentos: dict = field(default_factory=dict)


@dataclass
class Plan:
    acciones: list[Accion]
    mensaje: str | None = None
    motor: str = "reglas"  # quien interpreto: reglas, ollama, ollama+reglas o memoria


class Planificador(Protocol):
    def planear(self, instruccion: str) -> Plan: ...


LEER = ["extract_course_information", "save_progress"]

# (patron, pasos, aviso). Se usa la primera coincidencia.
INTENCIONES = (
    (r"descarg\w* .*certificado", ["get_certificate_status", "download_certificate"], None),
    (r"certificaciones? gratuit", [], "El buscador de certificaciones todavia no existe."),
    (r"certificado", ["get_certificate_status"], None),
    (r"que tipo|clasifica", ["extract_course_information", "suggest_activity_types"], None),
    (r"insignia|credly|badge", ["get_badge_information"], None),
    (r"material", ["extract_learning_materials"], None),
    (r"progreso|avance", ["detect_progress", *LEER], None),
    (
        r"contin[uú]a",
        ["check_permissions", *LEER, "generate_summary"],
        "Ningun sitio tiene clics habilitados todavia: solo leo y ordeno.",
    ),
    (r"pendiente|requisito|falta", [*LEER, "generate_summary"], None),
    (r"analiza|lee|curso|modulo", LEER, None),
)


NO_ENTENDI = "No entendi la instruccion."
FUERA = "Solo respondo sobre el curso que tienes abierto."
# Encargos que no son del curso, salvo que lo mencionen
ENCARGO = r"^\W*(escribe|redacta|inventa|compon|dibuja|canta|cuentame|traduce|programa|pon)\b"
DEL_CURSO = r"leccion|capitulo|curso|modulo|seccion|tema|certific|insignia|esto"


def fuera_de_tema(instruccion: str) -> bool:
    plano = normalizar(instruccion)
    return bool(re.search(ENCARGO, plano)) and not re.search(DEL_CURSO, plano)


# Frases inequivocas. Deciden entre consultas que un modelo pequeno confunde.
SENALES = (
    (
        "generate_summary",
        r"(que|cuant\w+|cuales)\b.{0,30}\b(me )?(faltan?|quedan?|pendientes?)\b"
        r"|\b(por|sin) (hacer|ver|terminar|completar)\b|\b(me falta|pendientes?)\b"
        r"|\b(faltan?|quedan?)\b.{0,25}\b(lecciones|temas|capitulos|modulos|actividades)\b",
    ),
    ("detect_progress", r"\b(avance|progreso|porcentaje|avanzad[oa])\b|cuanto llevo"),
    (
        "list_chapter_lessons",
        r"\b(lecciones|temas|contenido)\b.{0,40}\b(capitulo|modulo|seccion)\b"
        r"|\b(capitulo|modulo|seccion) \d+"
        # "que se ve en <nombre de capitulo>", pero no en el curso entero
        r"|\bque (se ve|hay|contiene|incluye) en (?!(el|este|la|esta) (curso|pagina|pantalla))\w"
        # "de que trata <nombre>", salvo el curso, la leccion o la pagina
        r"|\b(de que (trata|va)|que trae) "
        r"(?!(el |este |la |esta |un |una |mi )?(curso|leccion|pagina|pantalla|video|certificad"
        r"|insignia|esto\b))\w",
    ),
    (
        "show_course_structure",
        r"\b(cuantos|que|cuales|lista\w*|identifica\w*|muestra\w*)\b.{0,20}"
        r"\b(capitulos|modulos|secciones)\b|\b(estructura|temario|indice del curso)\b",
    ),
)
NUEVAS = {"list_chapter_lessons", "show_course_structure"}


def normalizar(texto: str) -> str:
    plano = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(plano.lower().split())


CONSULTAS = {
    "generate_summary",
    "detect_progress",
    "list_chapter_lessons",
    "show_course_structure",
    "extract_learning_materials",
    "get_badge_information",
    "get_certificate_status",
    "suggest_activity_types",
}


def seguimiento(instruccion: str, anteriores: list[str]) -> Plan | None:
    """ "¿y del 5?" repite la consulta anterior."""
    previas = [h for h in anteriores if h in CONSULTAS]
    corta = re.match(r"^\W*(y|tambien|ahora|entonces)\b", normalizar(instruccion))
    if not (previas and corta) or senales(instruccion):
        return None
    pasos = ["extract_course_information", "save_progress", *previas]
    return Plan([Accion(p) for p in pasos], motor="memoria")


def senales(instruccion: str) -> list[str]:
    plano = normalizar(instruccion)
    halladas = [h for h, patron in SENALES if re.search(patron, plano)]
    # "que lecciones faltan del capitulo 3" pregunta por ese capitulo
    if "list_chapter_lessons" in halladas:
        halladas = [h for h in halladas if h != "show_course_structure"]
    return halladas


class PlanificadorDeterminista:
    def planear(self, instruccion: str) -> Plan:
        plano = normalizar(instruccion)
        if fuera_de_tema(instruccion):
            return Plan([], FUERA)
        halladas = senales(instruccion)
        # Varias consultas a la vez, o las de capitulos: se planifican todas
        if len(halladas) > 1 or NUEVAS & set(halladas):
            pasos = ["extract_course_information", "save_progress", *halladas]
            return Plan([Accion(p) for p in pasos])
        for patron, pasos, aviso in INTENCIONES:
            if re.search(patron, plano):
                return Plan([Accion(p) for p in pasos], aviso)
        if halladas:
            return Plan([Accion(p) for p in ["extract_course_information", *halladas]])
        return Plan([], NO_ENTENDI)
