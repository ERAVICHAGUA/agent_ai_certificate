"""Interfaz de los proveedores de IA. Otro modelo u otro motor solo tiene que cumplirla."""

from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import BaseModel

Respuesta = TypeVar("Respuesta", bound=BaseModel)


class ErrorIA(Exception):
    """No hay respuesta utilizable: quien llama sigue sin IA."""


@dataclass
class EstadoIA:
    disponible: bool
    modelo: str
    detalle: str


class ProveedorIA(Protocol):
    modelo: str

    def estado(self) -> EstadoIA: ...

    def generar(
        self, sistema: str, usuario: str, formato: type[Respuesta], limite: int = 600
    ) -> Respuesta:
        """Respuesta JSON ya validada contra `formato`, o ErrorIA."""
        ...
