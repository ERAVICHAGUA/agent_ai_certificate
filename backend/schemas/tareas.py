"""Datos de las tareas en la API."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PasoSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    posicion: int
    herramienta: str
    estado: str
    detalle: str | None


class TareaSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    instruccion: str
    estado: str
    mensaje: str | None
    creada: datetime
    pasos: list[PasoSalida]
