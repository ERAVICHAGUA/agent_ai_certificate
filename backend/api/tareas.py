"""Consultar, pausar y detener tareas. La ejecucion ocurre en leer-curso.bat."""

from typing import Literal

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from backend.api.cursos import SesionBD
from backend.models.tablas import Tarea
from backend.schemas.tareas import TareaSalida

router = APIRouter(prefix="/tareas", tags=["tareas"])
NUEVO = {"pausar": "pausada", "detener": "detenida"}
ABIERTAS = ("en_curso", "pausada")


@router.get("", response_model=list[TareaSalida])
def historial(s: SesionBD):
    return s.scalars(select(Tarea).order_by(Tarea.id.desc()).limit(100)).all()


@router.get("/{tarea_id}", response_model=TareaSalida)
def estado(tarea_id: int, s: SesionBD):
    tarea = s.get(Tarea, tarea_id)
    if tarea is None:
        raise HTTPException(404, "Tarea no encontrada")
    return tarea


@router.post("/{tarea_id}/{orden}", response_model=TareaSalida)
def controlar(tarea_id: int, orden: Literal["pausar", "detener"], s: SesionBD):
    tarea = estado(tarea_id, s)
    if tarea.estado not in ABIERTAS:
        raise HTTPException(409, f"La tarea ya esta {tarea.estado}")
    tarea.estado = NUEVO[orden]
    s.commit()
    return tarea
