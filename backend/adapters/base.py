"""Interfaz comun de los adaptadores.

Un adaptador solo LEE la pagina que la persona tiene abierta. Lo que no se puede
saber se devuelve como None o lista vacia ("sin dato"); nunca se supone.
"""

import re
import unicodedata
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from backend.security.reglas import AccionBloqueada, revisar_clic, sin_parametros

# Orden de revision: lo mas delicado primero. (tipo, palabras, requiere a la persona)
TIPOS = (
    ("evaluacion_final", ("final exam", "examen final"), True),
    (
        "cuestionario",
        ("quiz", "knowledge check", "assessment", "cuestionario", "exam", "examen"),
        True,
    ),
    ("laboratorio", ("lab", "laboratorio"), True),
    ("practica", ("exercise", "try-it-yourself", "assignment", "ejercicio"), True),
    ("certificado", ("certificate", "certificado"), False),
    ("insignia", ("badge", "insignia"), False),
    ("video", ("video",), False),
    ("descargable", ("download", "descargar", "pdf"), False),
    ("administrativa", ("feedback", "survey", "encuesta", "enroll", "inscripcion"), True),
    ("lectura", ("chapter", "capitulo", "welcome", "reading", "lectura"), False),
)

# Rotulos de estado que un menu pone junto a cada elemento: no son nombres de leccion
ESTADO_SUELTO = re.compile(
    r"^\s*((lesson|chapter|module|section|lecci[oó]n)\s+)?"
    r"(complete|completed|incomplete|not started|in progress|completad[ao])\s*$",
    re.IGNORECASE,
)


@dataclass
class Actividad:
    titulo: str
    tipo: str
    requiere_persona: bool
    completada: bool | None = None
    indicador: str | None = None  # tal como lo muestra la pagina: "3/5", "40%"
    lecciones: list["Actividad"] = field(default_factory=list)
    temas: list[str] = field(default_factory=list)  # apartados dentro de una leccion
    activa: bool = False  # la que la persona esta viendo


@dataclass
class InfoCurso:
    nombre: str
    url: str
    codigo: str | None = None
    descripcion: str | None = None
    precio_curso: float | None = None
    progreso: float | None = None
    modulos: list[Actividad] = field(default_factory=list)
    # Solo en paginas internas del curso
    capitulo: str | None = None
    actividad: Actividad | None = None
    faltantes: list[str] = field(default_factory=list)
    pistas: str | None = None
    indice_completo: bool = False  # se leyo el indice entero: lo guardado de mas sobra
    notas: list[str] = field(default_factory=list)  # lo que la pagina no ofrece


def clasificar(titulo: str) -> Actividad:
    plano = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode().lower()
    for tipo, palabras, requiere in TIPOS:
        if any(re.search(rf"\b{re.escape(p)}(s|zes)?\b", plano) for p in palabras):
            return Actividad(titulo, tipo, requiere)
    return Actividad(titulo, "sin_clasificar", True)


class BasePlatformAdapter(ABC):
    plataforma: str

    def __init__(self, pagina):
        self.pagina = pagina

    @classmethod
    @abstractmethod
    def detect_platform(cls, url: str) -> bool: ...

    @abstractmethod
    def get_course_info(self) -> InfoCurso | None:
        """None si la pagina abierta no es un curso reconocible."""

    def get_course_modules(self) -> list[Actividad]:
        return []

    def get_current_activity(self) -> Actividad | None:
        return None

    def get_progress(self) -> float | None:
        """Solo cuando hay un unico indicador; con varios no se sabe cual es el del curso."""
        valores = self.pagina.locator("progress, [role=progressbar]").evaluate_all(
            """els => els.map(e => [e.getAttribute('aria-valuenow') ?? e.getAttribute('value'),
                e.getAttribute('aria-valuemax') ?? e.getAttribute('max')])"""
        )
        if not valores:
            return self._porcentaje_escrito()
        if len(valores) != 1 or valores[0][0] is None:
            return None
        try:
            actual = float(valores[0][0])
            maximo = float(valores[0][1] or (1 if actual <= 1 else 100))
        except ValueError:
            return None
        return round(100 * actual / maximo, 1) if 0 <= actual <= maximo and maximo else None

    def _porcentaje_escrito(self) -> float | None:
        """ "40% complete" escrito en la pagina. Con valores distintos no se sabe cual es."""
        hallados = re.findall(
            r"(?<![\d.])(\d{1,3})\s?% (?:complete|completed|completado)\b",
            self.pagina.inner_text("body"),
            re.IGNORECASE,
        )
        unicos = {float(n) for n in hallados if int(n) <= 100}
        return unicos.pop() if len(unicos) == 1 else None

    def get_available_actions(self) -> list[dict]:
        textos = self.pagina.locator("main a, main button, a, button").all_inner_texts()
        acciones = []
        for texto in dict.fromkeys(t.strip() for t in textos if t.strip()):
            try:
                revisar_clic(texto, confirmado=False)
                regla = "libre"
            except AccionBloqueada as motivo:
                regla = "de_la_persona" if "evaluacion" in str(motivo) else "con_confirmacion"
            acciones.append({"texto": texto, "regla": regla})
        return acciones

    def get_learning_materials(self) -> list[dict]:
        enlaces = self.pagina.locator("a[href]").evaluate_all(
            "els => els.map(a => [a.innerText.trim(), a.href])"
        )
        return [
            {"texto": t, "url": sin_parametros(u)}
            for t, u in enlaces
            if sin_parametros(u).lower().endswith((".pdf", ".zip", ".pptx"))
        ]

    def check_activity_requirements(self, titulo: str) -> Actividad:
        return clasificar(titulo)

    def get_certificate_status(self) -> str:
        return "sin_dato"

    def download_certificate(self, navegador):
        raise NotImplementedError("Falta ver donde muestra el portal el certificado")

    def get_badge_information(self) -> dict | None:
        return None
