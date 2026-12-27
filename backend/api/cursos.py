"""Rutas de cursos."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models.tablas import ActividadActual, Curso, Plataforma
from backend.schemas.cursos import ActividadSalida, CursoNuevo, CursoSalida, ModuloSalida

router = APIRouter(prefix="/cursos", tags=["cursos"])


def sesion(request: Request) -> Iterator[Session]:
    with Session(request.app.state.motor) as s:
        yield s


SesionBD = Annotated[Session, Depends(sesion)]


def a_salida(curso: Curso) -> CursoSalida:
    campos = {c.name: getattr(curso, c.name) for c in Curso.__table__.columns}
    campos.pop("plataforma_id")
    return CursoSalida(plataforma=curso.plataforma.nombre, **campos)


@router.get("", response_model=list[CursoSalida])
def listar(s: SesionBD, categoria: str | None = None):
    consulta = select(Curso).order_by(Curso.nombre)
    if categoria:
        consulta = consulta.where(Curso.categoria == categoria)
    return [a_salida(c) for c in s.scalars(consulta)]


@router.post("", response_model=CursoSalida, status_code=201)
def registrar(datos: CursoNuevo, s: SesionBD):
    plataforma = s.scalar(select(Plataforma).where(Plataforma.nombre == datos.plataforma))
    campos = datos.model_dump(exclude={"plataforma", "url"})
    curso = Curso(
        plataforma=plataforma or Plataforma(nombre=datos.plataforma), url=str(datos.url), **campos
    )
    s.add(curso)
    try:
        s.commit()
    except IntegrityError:
        s.rollback()
        raise HTTPException(409, "Ya existe un curso con esa URL") from None
    return a_salida(curso)


@router.get("/{curso_id}/modulos", response_model=list[ModuloSalida])
def modulos(curso_id: int, s: SesionBD):
    curso = s.get(Curso, curso_id)
    if curso is None:
        raise HTTPException(404, "Curso no encontrado")
    return curso.modulos


@router.get("/{curso_id}/actividad", response_model=ActividadSalida)
def actividad_actual(curso_id: int, s: SesionBD):
    actual = s.get(ActividadActual, curso_id)
    if actual is None:
        raise HTTPException(404, "Sin actividad registrada")
    return actual
