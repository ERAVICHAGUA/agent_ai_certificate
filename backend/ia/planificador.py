"""Entiende instrucciones en lenguaje natural. El modelo solo elige herramientas de lectura."""

import json
from typing import Literal, get_args

from pydantic import BaseModel, Field

from backend.agent.planificador import (
    NO_ENTENDI,
    Accion,
    Plan,
    Planificador,
    PlanificadorDeterminista,
    senales,
)
from backend.ia.proveedor import ErrorIA, ProveedorIA

# Sin clics, navegacion ni descargas: el modelo no puede pedirlos
Permitida = Literal[
    "extract_course_information",
    "save_progress",
    "generate_summary",
    "detect_progress",
    "extract_learning_materials",
    "get_badge_information",
    "get_certificate_status",
    "check_permissions",
    "suggest_activity_types",
    "show_course_structure",
    "list_chapter_lessons",
]
DESCRIPCIONES = (
    "solo leer o analizar el curso en general",
    "guardar lo leido",
    "QUE FALTA: lecciones pendientes, por hacer o sin terminar",
    "CUANTO lleva: avance, progreso o porcentaje ya hecho",
    "archivos para descargar",
    "insignias, medallas o Credly",
    "certificado o diploma del curso",
    "que permite hacer este sitio",
    "de que tipo es cada actividad (video, lectura, cuestionario)",
    "lista de CAPITULOS o modulos del curso completo",
    "lecciones o temas de UN capitulo (el actual o uno nombrado)",
)
# Ejemplos distintos de las frases con las que se evalua
EJEMPLOS = (
    ("cuales actividades aun no hago", ["generate_summary"]),
    ("en que porcentaje voy", ["detect_progress"]),
    ("que temas trae la seccion 4", ["list_chapter_lessons"]),
    ("como esta organizado el curso", ["show_course_structure"]),
    ("muestrame los modulos y lo que me queda", ["show_course_structure", "generate_summary"]),
    ("recomiendame una pelicula", []),
)
SISTEMA = (
    "Eres el planificador de un asistente de cursos. Elige todas las herramientas que la "
    "instruccion pide, y ninguna mas. Puede pedir varias cosas. Si no trata de ninguna, "
    'devuelve "herramientas": [].\n'
    + "\n".join(f"- {n}: {d}" for n, d in zip(get_args(Permitida), DESCRIPCIONES, strict=True))
    + "\nEjemplos:\n"
    + "\n".join(f'"{f}" -> {json.dumps(h)}' for f, h in EJEMPLOS)
)
# Las reglas deciden entre estas cuando reconocen la frase
CONFUSABLES = {
    "generate_summary",
    "detect_progress",
    "show_course_structure",
    "list_chapter_lessons",
}
NECESITAN_LECTURA = {
    "save_progress",
    "generate_summary",
    "suggest_activity_types",
    "show_course_structure",
    "list_chapter_lessons",
}


class Interpretacion(BaseModel):
    herramientas: list[Permitida] = Field(max_length=6)


class PlanificadorIA:
    def __init__(self, ia: ProveedorIA, respaldo: Planificador | None = None):
        self.ia = ia
        self.respaldo = respaldo or PlanificadorDeterminista()

    def planear(self, instruccion: str) -> Plan:
        reglas = self.respaldo.planear(instruccion)
        # Los avisos de las reglas (lo que no se hace o no existe) no los decide el modelo
        if reglas.mensaje and reglas.mensaje != NO_ENTENDI:
            return reglas
        try:
            elegidas = self.ia.generar(SISTEMA, instruccion, Interpretacion).herramientas
        except ErrorIA as error:
            aviso = f"Sin IA ({error}); uso las reglas fijas."
            return Plan(reglas.acciones, " ".join(filter(None, [aviso, reglas.mensaje])))
        pasos = self.ajustar(instruccion, elegidas)
        if not pasos:
            return reglas
        ajuste = " Ajustado con reglas." if set(pasos) != set(elegidas) else ""
        if NECESITAN_LECTURA & set(pasos):
            pasos = list(dict.fromkeys(["extract_course_information", *pasos]))
        aviso = f"Instruccion interpretada con IA local ({self.ia.modelo}).{ajuste}"
        motor = "ollama+reglas" if ajuste else "ollama"
        return Plan([Accion(p) for p in pasos], aviso, motor)

    @staticmethod
    def ajustar(instruccion: str, elegidas: list[str]) -> list[str]:
        claras = senales(instruccion)
        if claras:
            elegidas = [*claras, *[h for h in elegidas if h not in CONFUSABLES]]
        return list(dict.fromkeys(elegidas))
