"""Guarda en SQLite lo que un adaptador leyo, sin borrar datos con vacios."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.adapters.aula import clave
from backend.adapters.base import ESTADO_SUELTO, InfoCurso
from backend.models.tablas import (
    ActividadActual,
    Curso,
    IndicadorModulo,
    Leccion,
    Modulo,
    Plataforma,
)


def _quitar_sobrantes(guardados, leidos) -> None:
    """Con el indice completo a la vista, lo que no esta en el fue una mala lectura."""
    vigentes = {clave(a.titulo) for a in leidos}
    for x in [x for x in guardados if clave(x.titulo) not in vigentes]:
        guardados.remove(x)


def _guardar_lecciones(modulo: Modulo, lecciones) -> None:
    # Versiones anteriores guardaron rotulos de estado como si fueran lecciones
    for x in [x for x in modulo.lecciones if ESTADO_SUELTO.match(x.titulo)]:
        modulo.lecciones.remove(x)
    conocidas = {clave(x.titulo): x for x in modulo.lecciones}
    for a in lecciones:
        leccion = conocidas.get(clave(a.titulo))
        if leccion is None:
            leccion = Leccion(
                titulo=a.titulo,
                posicion=len(modulo.lecciones),
                tipo=a.tipo,
                requiere_persona=a.requiere_persona,
            )
            modulo.lecciones.append(leccion)
            conocidas[clave(a.titulo)] = leccion
        if a.completada is not None:
            leccion.completado = a.completada
        if a.indicador:
            leccion.indicador = a.indicador


def guardar(s: Session, nombre_plataforma: str, info: InfoCurso) -> Curso:
    plataforma = s.scalar(select(Plataforma).where(Plataforma.nombre == nombre_plataforma))
    plataforma = plataforma or Plataforma(nombre=nombre_plataforma)
    curso = None
    if info.codigo and plataforma.id:
        curso = s.scalar(
            select(Curso).where(Curso.plataforma_id == plataforma.id, Curso.codigo == info.codigo)
        )
    curso = curso or s.scalar(select(Curso).where(Curso.url == info.url))
    if curso is None and plataforma.id:
        # La pagina publica y la interna tienen direcciones distintas
        mismos = s.scalars(select(Curso).where(Curso.plataforma_id == plataforma.id))
        curso = next((c for c in mismos if clave(c.nombre) == clave(info.nombre)), None)
    if curso is None:
        curso = Curso(plataforma=plataforma, nombre=info.nombre, url=info.url)
        s.add(curso)
    for campo in ("codigo", "descripcion", "precio_curso", "progreso"):
        valor = getattr(info, campo)
        if valor not in (None, ""):
            setattr(curso, campo, valor)
    # Una lectura parcial (menu plegado) nunca borra capitulos ya guardados
    if info.indice_completo:
        _quitar_sobrantes(curso.modulos, info.modulos)
    conocidos = {clave(m.titulo): m for m in curso.modulos}
    for a in info.modulos:
        modulo = conocidos.get(clave(a.titulo))
        if modulo is None:
            modulo = Modulo(
                titulo=a.titulo,
                posicion=len(curso.modulos),
                tipo=a.tipo,
                requiere_persona=a.requiere_persona,
            )
            curso.modulos.append(modulo)
            conocidos[clave(a.titulo)] = modulo
        if a.completada is not None:
            modulo.completado = a.completada
        if a.indicador:
            modulo.marca = modulo.marca or IndicadorModulo(texto=a.indicador)
            modulo.marca.texto = a.indicador
        if info.indice_completo and a.lecciones:
            _quitar_sobrantes(modulo.lecciones, a.lecciones)
        _guardar_lecciones(modulo, a.lecciones)
        if info.indice_completo:
            orden = {clave(x.titulo): i for i, x in enumerate(a.lecciones)}
            for x in modulo.lecciones:
                x.posicion = orden.get(clave(x.titulo), x.posicion)
    s.flush()
    if info.capitulo or info.actividad:
        actual = s.get(ActividadActual, curso.id) or ActividadActual(curso_id=curso.id)
        actual.capitulo = info.capitulo or actual.capitulo
        if info.actividad:
            actual.actividad, actual.tipo = info.actividad.titulo, info.actividad.tipo
        actual.visto = datetime.now()
        s.add(actual)
    s.commit()
    return curso
