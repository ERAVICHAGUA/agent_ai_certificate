"""Respuestas armadas por codigo a partir de lo leido. El modelo no escribe ningun dato."""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.adapters.aula import clave
from backend.adapters.base import Actividad, InfoCurso
from backend.models.tablas import Curso

MAXIMO = 12


def completar_con_memoria(motor, info: InfoCurso) -> str | None:
    """Con el menu cerrado, usa el indice guardado y lo dice."""
    if info.modulos:
        return None
    with Session(motor) as s:
        curso = s.scalar(select(Curso).where(Curso.url == info.url))
        if curso is None:
            curso = next(
                (c for c in s.scalars(select(Curso)) if clave(c.nombre) == clave(info.nombre)), None
            )
        if curso is None or not curso.modulos:
            return None
        for m in curso.modulos:
            actual = clave(m.titulo) == clave(info.capitulo or "")
            info.modulos.append(
                Actividad(
                    m.titulo,
                    m.tipo,
                    m.requiere_persona,
                    m.completado,
                    lecciones=[
                        Actividad(x.titulo, x.tipo, x.requiere_persona, x.completado)
                        for x in m.lecciones
                    ],
                    activa=actual,
                )
            )
    return "El indice viene de la ultima lectura guardada: abre el menu Lessons para actualizarlo."


def _lecciones(info: InfoCurso) -> list[tuple[Actividad, Actividad]]:
    return [(m, x) for m in info.modulos for x in m.lecciones]


def conteo(info: InfoCurso) -> str | None:
    """None si la pagina no declara marcas de completada."""
    todas = [x for _, x in _lecciones(info)]
    con_dato = [x for x in todas if x.completada is not None]
    if not con_dato:
        return None
    hechas = sum(x.completada for x in con_dato)
    texto = f"Lecciones marcadas como completadas por la pagina: {hechas} de {len(todas)}."
    if len(con_dato) < len(todas):
        texto += f" Sin dato: {len(todas) - len(con_dato)}."
    return texto


def pendientes(info: InfoCurso) -> list[str]:
    total = conteo(info)
    if total is None:
        return []
    faltan = [(m, x) for m, x in _lecciones(info) if x.completada is False]
    lineas = [total, f"Sin marca de completada: {len(faltan)}."]
    if faltan:
        lineas.append(f"Siguiente: {faltan[0][1].titulo} ({faltan[0][0].titulo}).")
    capitulos = [(m, [x for x in m.lecciones if x.completada is False]) for m in info.modulos]
    capitulos = [(m, v) for m, v in capitulos if v]
    for m, v in capitulos[:MAXIMO]:
        lineas.append(f"  - {m.titulo}: {', '.join(x.titulo for x in v)}")
    if len(capitulos) > MAXIMO:
        resto = sum(len(v) for _, v in capitulos[MAXIMO:])
        lineas.append(f"  ... y {resto} lecciones en otros {len(capitulos) - MAXIMO} capitulos.")
    return lineas


def buscar_capitulo(info: InfoCurso, instruccion: str) -> Actividad | None:
    """Por numero, por nombre o, si no se dice, el actual."""
    numero = re.search(
        r"(?:cap[ií]tulo|m[oó]dulo|secci[oó]n|\bdel?|\bel)\s*(\d+)\b", instruccion, re.I
    )
    if numero:
        i = int(numero.group(1)) - 1
        return info.modulos[i] if 0 <= i < len(info.modulos) else None
    plano = f"-{clave(instruccion)}-"
    nombrados = [m for m in info.modulos if f"-{clave(m.titulo)}-" in plano]
    if nombrados:
        return max(nombrados, key=lambda m: len(m.titulo))
    # "de que trata X" con un nombre que no existe: no se contesta con otro capitulo
    if re.search(
        r"(de qu[eé] (trata|va)|qu[eé] trae) (?!(el|este) (cap|m[oó]dulo|secci))", instruccion, re.I
    ):
        return None
    return next(
        (m for m in info.modulos if m.activa or clave(m.titulo) == clave(info.capitulo or "")), None
    )


def lecciones_de(capitulo: Actividad) -> list[str]:
    marcas = {True: " [completada]", False: " [sin marca]", None: ""}
    lineas = [f"Capitulo: {capitulo.titulo} ({len(capitulo.lecciones)} lecciones)"]
    for x in capitulo.lecciones:
        lineas.append(f"  - {x.titulo}{marcas[x.completada]}")
        lineas += [f"      . {t}" for t in x.temas]
    return lineas


def estructura(info: InfoCurso) -> list[str]:
    total = sum(len(m.lecciones) for m in info.modulos)
    lineas = [f"{len(info.modulos)} capitulos y {total} lecciones:"]
    for i, m in enumerate(info.modulos, 1):
        hechas = sum(x.completada is True for x in m.lecciones)
        detalle = f"{len(m.lecciones)} lecciones" + (f", {hechas} completadas" if hechas else "")
        lineas.append(f"  {i}. {m.titulo} ({detalle})" if m.lecciones else f"  {i}. {m.titulo}")
    return lineas
