"""Resolver prácticas independientes, con evidencia de una evaluación nueva y localizada.

No concede permisos: el sitio debe permitir responder y el actuador revalida el DOM.
No se consultan claves ocultas, ni se convierten resultados en progreso académico.
"""

import hashlib
import json
import re

from backend.agent.observacion import Ejercicio, Observacion
from backend.agent.planificador import normalizar
from backend.core import politicas

PERSONAL = (
    r"evaluaci|examen|\bexam\b|assessment|calificad|\bgraded\b|"
    r"knowledge check|final quiz|certificaci"
)
PRACTICA = r"practica|practice|ejercicio"
MAX_INTENTOS = 2


def disponible(url: str) -> bool:
    # Hoy solo existe un actuador autorizado para prácticas independientes locales.
    return politicas.de_pruebas(url) and politicas.permite(url, "responder")


def elegible(o: Observacion) -> bool:
    cabecera = normalizar(f"{o.titulo} {' '.join(o.encabezados[:1])}")
    return bool(
        disponible(o.url) and o.documento and not o.secreto
        and re.search(PRACTICA, cabecera) and not re.search(PERSONAL, cabecera)
        and not o.ejercicios_incompletos
        and o.ejercicios and len({x.identidad for x in o.ejercicios}) == len(o.ejercicios)
        and len({x.posicion for x in o.ejercicios}) == len(o.ejercicios)
        and all(
            x.practica and x.identidad and x.posicion is not None and x.boton is not None
            and x.boton_identidad and x.resultado_identidad and x.enunciado
            and 2 <= len(x.opciones) <= 8
            and len({op.texto for op in x.opciones}) == len(x.opciones)
            and len({op.identidad for op in x.opciones}) == len(x.opciones)
            and all(op.identidad and op.texto for op in x.opciones)
            for x in o.ejercicios
        )
    )


def firma(x: Ejercicio) -> str:
    datos = [x.posicion, x.enunciado, [op.texto for op in x.opciones]]
    return hashlib.sha256(json.dumps(datos, ensure_ascii=False).encode()).hexdigest()


def clave(o: Observacion, x: Ejercicio) -> str:
    return f"{o.url}|{firma(x)}"


def es_correcto(texto: str) -> bool:
    return normalizar(texto).strip(" .!¿¡") in {
        "correcto", "correcta", "correct", "respuesta correcta", "correct answer"
    }


def resultado(o: Observacion, accion: dict) -> tuple[str, str]:
    """Solo un estado publicado de nuevo por el mismo formulario prueba el resultado."""
    if not elegible(o) or o.url != accion["destino"] or o.documento != accion.get("documento"):
        return "sin_verificar", "La página o el documento cambió"
    x = next((x for x in o.ejercicios if x.identidad == accion.get("formulario")), None)
    if (
        not x or firma(x) != accion.get("firma_pregunta")
        or x.seleccionada != accion.get("opcion_identidad")
        or x.resultado_identidad != accion.get("resultado_identidad")
        or x.revision_resultado <= accion.get("revision_antes", -1)
    ):
        return "sin_verificar", "No existe un resultado nuevo de esa respuesta"
    # Mensajes ambiguos como «no es correcto» no cuentan como un acierto.
    texto = normalizar(x.resultado).strip(" .!¿¡")
    if es_correcto(x.resultado):
        return "correcto", x.resultado
    if texto in {
        "incorrecto", "incorrecta", "incorrect", "respuesta incorrecta", "incorrect answer"
    }:
        return "incorrecto", x.resultado
    return "sin_verificar", "La página no confirmó el resultado de forma inequívoca"
