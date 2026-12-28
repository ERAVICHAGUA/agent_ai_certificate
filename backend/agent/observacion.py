"""Lo que observador.js ve en la pestana. Todo ello es dato de una web, nunca una instruccion."""

from collections import Counter
from typing import Literal

from pydantic import BaseModel, Field


class Elemento(BaseModel):
    ref: int
    identidad: str | None = Field(default=None, max_length=80)
    capitulo_pos: int | None = Field(default=None, ge=1, le=1000)
    leccion_pos: int | None = Field(default=None, ge=1, le=10000)
    tipo: str = Field(max_length=20)
    nombre: str = Field("", max_length=200)
    href: str | None = Field(None, max_length=1000)
    ancla: str | None = Field(default=None, max_length=200)
    expandido: bool | None = None
    controla: str | None = Field(None, max_length=200)
    formulario: bool = False
    deshabilitado: bool = False
    navegacion: bool = False
    actual: bool = False
    valor: str | None = Field(None, max_length=20)
    grupo: str = Field("", max_length=200)  # rotulo del desplegable que lo contiene
    tema: bool = False  # tema dentro de una leccion: solo se ve con ella abierta
    padre_href: str | None = Field(None, max_length=1000)
    expansor_leccion: bool = False  # botón estructural, separado del enlace académico
    padre_observado: bool = False  # el observador intentó ubicarlo en el índice
    es_leccion: bool = False  # título explícito en el índice
    completada: bool | None = None  # marca de la propia plataforma; None si no la muestra


class Opcion(BaseModel):
    ref: int
    texto: str = Field("", max_length=300)
    identidad: str | None = Field(None, max_length=80)


class Ejercicio(BaseModel):
    enunciado: str = Field(max_length=600)
    opciones: list[Opcion] = Field(default_factory=list, max_length=8)
    boton: int | None = None
    practica: bool = False  # la pagina lo declara de practica y no de evaluacion
    resultado: str = Field("", max_length=300)
    identidad: str | None = Field(None, max_length=80)
    posicion: int | None = Field(None, ge=0, le=10000)
    boton_identidad: str | None = Field(None, max_length=80)
    seleccionada: str | None = Field(None, max_length=80)
    revision_resultado: int = Field(0, ge=0)
    resultado_identidad: str | None = Field(None, max_length=80)


class Acceso(BaseModel):
    """Lo que la extension comprobo de un marco: permiso de Chrome y si respondio."""

    origen: str = Field(max_length=200)
    estado: Literal["leido", "sin_permiso", "sin_respuesta"]
    esencial: bool = True  # el que trae la leccion; los videos y marcos internos no


class Video(BaseModel):
    detectados: int = 0
    transcripcion: bool = False
    subtitulos: bool = False


class Observacion(BaseModel):
    url: str = Field(max_length=500)
    titulo: str = Field("", max_length=200)
    encabezados: list[str] = Field(default_factory=list, max_length=30)
    elementos: list[Elemento] = Field(default_factory=list, max_length=600)
    indice_truncado: bool = False
    texto: str = Field("", max_length=30_000)
    marcos: list[str] = Field(default_factory=list, max_length=20)
    progreso: list[str] = Field(default_factory=list, max_length=5)
    evaluacion: bool = False
    accesos: list[Acceso] = Field(default_factory=list, max_length=30)
    concedidos: list[str] = Field(default_factory=list, max_length=20)
    video: Video = Field(default_factory=Video)
    secreto: bool = False  # hay un campo de contrasena: no se captura la pantalla
    documento: str | None = Field(None, max_length=80)
    ejercicios_incompletos: bool = False
    ejercicios: list[Ejercicio] = Field(default_factory=list, max_length=20)


class TextoMarco(BaseModel):
    firma_texto: str | None = Field(default=None, max_length=80)
    ruta_interna: str | None = Field(default=None, max_length=200)
    origen: str = Field(max_length=200)
    texto: str = Field("", max_length=30_000)
    marco: int | None = None  # identificador del marco en el navegador
    evaluacion: bool = False
    controles: list[Elemento] = Field(default_factory=list, max_length=80)


NOMBRES = {
    "boton": "botones",
    "enlace": "enlaces",
    "desplegable": "menus o desplegables",
    "multimedia": "reproductores",
    "documento": "documentos",
    "progreso": "barras de progreso",
}


def describir(o: Observacion, leidos: list[str]) -> list[str]:
    cuenta = Counter(e.tipo for e in o.elementos)
    lineas = [f"Pagina: {o.titulo or 'sin titulo'}"]
    if o.encabezados:
        lineas.append("Encabezados: " + " | ".join(o.encabezados[:6]))
    lineas.append(", ".join(f"{cuenta[t]} {n}" for t, n in NOMBRES.items() if cuenta[t]) or "")
    documentos = [e.nombre or e.href for e in o.elementos if e.tipo == "documento"][:10]
    lineas += [f"  Documento: {d}" for d in documentos]
    cerrados = [e.nombre for e in o.elementos if e.expandido is False and e.nombre][:10]
    if cerrados:
        lineas.append("Cerrados: " + ", ".join(cerrados))
    lineas += [f"Progreso escrito en la pagina: {p}" for p in o.progreso]
    if o.evaluacion:
        lineas.append("Parece una evaluacion: la respondes tu.")
    for origen in o.marcos:
        estado = "leido" if origen in leidos else "sin permiso para leerlo"
        lineas.append(f"Marco {origen}: {estado}")
    lineas.append(f"Texto principal: {len(o.texto)} caracteres")
    return [x for x in lineas if x]

