"""Datos que entran y salen de la API."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, computed_field


class CursoNuevo(BaseModel):
    plataforma: str = Field(min_length=2, max_length=120)
    nombre: str = Field(min_length=2, max_length=250)
    url: HttpUrl
    categoria: str | None = Field(default=None, max_length=80)
    precio_curso: float | None = Field(default=None, ge=0)
    precio_examen: float | None = Field(default=None, ge=0)
    precio_certificado: float | None = Field(default=None, ge=0)
    fecha_verificacion: date | None = None


class CursoSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plataforma: str
    nombre: str
    url: str
    codigo: str | None
    descripcion: str | None
    progreso: float | None
    categoria: str | None
    precio_curso: float | None
    precio_examen: float | None
    precio_certificado: float | None
    fecha_verificacion: date | None

    @computed_field
    @property
    def totalmente_gratis(self) -> bool:
        """Gratis solo si los tres precios estan verificados en cero."""
        precios = (self.precio_curso, self.precio_examen, self.precio_certificado)
        return self.fecha_verificacion is not None and all(p == 0 for p in precios)


class LeccionSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    titulo: str
    tipo: str
    requiere_persona: bool
    completado: bool | None
    indicador: str | None


class ModuloSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    posicion: int
    titulo: str
    tipo: str
    requiere_persona: bool
    completado: bool | None
    indicador: str | None
    lecciones: list[LeccionSalida]


class ActividadSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    capitulo: str | None
    actividad: str | None
    tipo: str | None
    visto: datetime | None
