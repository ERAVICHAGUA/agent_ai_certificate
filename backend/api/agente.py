"""El agente autonomo para el panel: el panel observa y ejecuta, aqui se decide y se guarda."""

import copy
import hashlib
import threading
import time
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from backend import config
from backend.agent import autonomia, memoria, practicas
from backend.agent.observacion import Observacion, TextoMarco
from backend.api.panel import clave_curso, de_la_extension
from backend.auth.gestor import aviso_acceso_lf
from backend.core import politicas
from backend.ia import crear_ia
from backend.models.tablas import EjecucionAgente, Memoria
from backend.security.plataformas import interaccion, plataforma

router = APIRouter(prefix="/agente", tags=["agente"], dependencies=[Depends(de_la_extension)])

MATERIALES = config.RAIZ / "data" / "materiales"
PARADA = config.RAIZ / "logs" / "DETENER"  # la misma de detener.bat
MAX_DOCUMENTO = 5_000_000
ESPERA = 20  # un service worker de Chrome corta las peticiones de mas de 30 s
ABIERTOS = ("en_curso", "pausada", "esperando_permiso", "bloqueada")


class Vista(BaseModel):
    url: str = Field(max_length=500)
    observacion: Observacion
    marcos: list[TextoMarco] = Field(default_factory=list, max_length=20)
    captura: str | None = Field(None, max_length=3_000_000)  # JPEG de la pestana visible


class Inicio(Vista):
    objetivo: str = Field(min_length=3, max_length=500)
    modo: Literal["curso", "practica"] = "curso"


class Duraciones(BaseModel):
    accion_ms: float = Field(ge=0, le=86_400_000)
    observacion_ms: float = Field(ge=0, le=86_400_000)
    consulta_ms: float = Field(ge=0, le=86_400_000)


class Paso(Vista):
    hecho: bool | None = True  # None: se interrumpio, hay que comprobarlo
    motivo: str = Field("", max_length=300)
    orden: int | None = None  # a que accion responde: las repetidas se ignoran
    duraciones: Duraciones | None = None
    asentada: bool = False  # el ejecutor terminó una espera adaptativa en el marco


class Turnos:
    """Un solo hilo pensando por tarea."""

    def __init__(self):
        self.cerrojo = threading.Lock()
        self.hilos: dict[int, threading.Thread] = {}

    def ocupado(self, identificador: int) -> bool:
        hilo = self.hilos.get(identificador)
        return bool(hilo and hilo.is_alive())


def preparar(app) -> None:
    app.state.turnos = Turnos()


def _lanzar(
    request: Request, identificador: int, datos: Vista, previo: Paso | None = None,
    ligero: bool = False,
):
    """Decide en segundo plano. Sigue aunque quien pregunto se haya ido."""
    motor, turnos = request.app.state.motor, request.app.state.turnos
    salida: dict = {}

    def correr():
        try:
            with Session(motor, expire_on_commit=False) as s:
                salida["r"] = _avanzar(s, _fila(s, identificador), datos, previo, ligero)
        except Exception as error:  # sin esto la tarea quedaria en curso sin explicacion
            salida["error"] = error
            with Session(motor) as s:
                fila = _fila(s, identificador)
                if fila.estado == "en_curso":
                    fila.datos["bloqueo"] = f"Fallo interno: {error}"[:200]
                    fila.datos["accion"] = None
                    s.execute(
                        update(EjecucionAgente)
                        .where(
                            EjecucionAgente.id == identificador,
                            EjecucionAgente.estado == "en_curso",
                        )
                        .values(estado="bloqueada", datos=fila.datos)
                    )
                    s.commit()

    with turnos.cerrojo:
        if turnos.ocupado(identificador):
            return _estado(request, identificador, ligero)
        hilo = turnos.hilos[identificador] = threading.Thread(target=correr, daemon=True)
        hilo.start()
    hilo.join(ESPERA)
    if hilo.is_alive():
        return _estado(request, identificador, ligero)
    if "error" in salida:
        raise HTTPException(500, f"La tarea fallo: {salida['error']}"[:200])
    return salida["r"]


def _estado(request: Request, identificador: int, ligero: bool = False) -> dict:
    pensando = request.app.state.turnos.ocupado(identificador)
    with Session(request.app.state.motor) as s:
        fila = _fila(s, identificador)
        if PARADA.exists() and fila.estado == "en_curso":
            fila.estado = "detenida"
            fila.datos["bloqueo"] = "Parada de emergencia activa (reanudar.bat la quita)"
            fila.datos["accion"] = None
            flag_modified(fila, "datos")
            s.commit()
        accion = fila.datos.get("accion") if fila.estado == "en_curso" and not pensando else None
        # Una orden de la versión anterior no tiene una huella compatible. Reobservar, no pulsar.
        if accion and accion.get("antes") and (
            accion.get("verificador") != autonomia.VERIFICADOR_MARCO
        ):
            accion = None
        return _publico(s, fila, accion, ligero) | {"pensando": pensando}


def _libre(request: Request, identificador: int) -> None:
    if request.app.state.turnos.ocupado(identificador):
        raise HTTPException(409, "Todavia estoy pensando: vuelve a pulsar en unos segundos")


def _nivel(url: str) -> tuple[str, str]:
    nivel, motivo = interaccion(url)
    if nivel == "ninguna":
        raise HTTPException(403, f"Esta pagina no se lee: {motivo}. Registra el curso a mano.")
    return nivel, motivo


def _modelo():
    ia = crear_ia()
    return ia if ia and ia.estado().disponible else None


def _publico(
    s: Session, fila: EjecucionAgente, accion: dict | None = None, ligero: bool = False,
) -> dict:
    e = fila.datos
    # El ejecutor solo necesita la orden y el estado; no reconstruir el índice, el
    # informe ni la memoria completa dos veces por cada clic.
    respuesta = {
        "id": fila.id,
        "version_backend": autonomia.VERSION,
        "estado": fila.estado,
        "accion": accion if fila.estado == "en_curso" else None,
        "orden": e.get("orden", 0),
        "capturar": (e.get("modo") != "practica"
                     and politicas.permite(e.get("inicio", ""), "capturar")),
        "pensando": False,
        "permisos": autonomia.permisos_pendientes(e),
    }
    if ligero:
        return respuesta
    # Mostrar una proyección reparada incluso en tareas históricas, sin escribir en GET.
    e = copy.deepcopy(e)
    autonomia.reparar_jerarquia(e)
    cobertura = autonomia.cobertura(e)
    guardado = memoria.resumen(s, fila.curso)
    cerrado = fila.estado not in ("en_curso", "pausada")
    plan = autonomia.plan(e, fila.estado)
    actual = e.get("actual")
    actividad = e.get("actividades", {}).get(actual, {})
    numero = autonomia.jerarquia(e).get(actual, "")
    return respuesta | {
        "creado": fila.creado.isoformat(timespec="seconds"),
        "version_inicio": e.get("version_inicio"),
        "historica": e.get("esquema_evidencia") != autonomia.ESQUEMA_EVIDENCIA,
        "objetivo": fila.objetivo,
        "modo": e.get("modo", "curso"),
        "ejercicios": [
            {"enunciado": d["enunciado"], "estado": d["estado"],
             "intentos": len(d["probadas"]), "resultados": d.get("resultados", []),
             "motivo": d.get("motivo")}
            for d in e.get("ejercicios", {}).values()
        ],
        "total_practicas": len(e.get("inventario_practica", e.get("ejercicios", {}))),
        "plataforma": fila.plataforma,
        "curso": e["curso_titulo"],
        "curso_url": fila.curso,
        "actividad_actual": (f"{numero} {actividad['nombre']}".strip() if actividad else None),
        "avance_agente": {
            "inspeccionadas": cobertura["lecturas_distintas"],
            "detectadas": cobertura["lecturas_detectadas"],
        },
        "cobertura": cobertura,
        "ultima_revision": autonomia.resumen_medicion(e),
        "informe_final": plan[-1]["estado"] == autonomia.HECHA,
        "rendimiento": e.get("rendimiento", {}),
        "propuesta": e.get("propuesta"),
        "decisiones": [f"{d['quien']}: {d['que']}" for d in e.get("decisiones", [])][-15:],
        "plan": plan,
        "historial": e["historial"][-30:],
        "errores": e["errores"][-10:],
        "bloqueo": e["bloqueo"],
        "guardado": guardado,
        "informe": None
        if not cerrado
        else autonomia.informe(e, fila.curso, fila.plataforma, fila.estado, guardado),
    }


def _documentos(motor_agente: autonomia.Motor) -> None:
    """Copia los documentos enlazados, solo de la plataforma de ensayo."""
    e = motor_agente.e
    if not e["metas"]["documentos"]:
        return
    for url, d in e["documentos"].items():
        if d["estado"] != autonomia.PENDIENTE or not politicas.permite(url, "descargar"):
            continue
        try:
            with httpx.Client(trust_env=False, timeout=10) as cliente:
                respuesta = cliente.get(url)
                respuesta.raise_for_status()
            if len(respuesta.content) > MAX_DOCUMENTO:
                raise ValueError("pasa de 5 MB")
            extension = Path(urlsplit(url).path).suffix[:6]
            MATERIALES.mkdir(parents=True, exist_ok=True)
            archivo = MATERIALES / (hashlib.sha256(respuesta.content).hexdigest()[:24] + extension)
            archivo.write_bytes(respuesta.content)
            motor_agente.guardar("documento", url, {"nombre": d["nombre"], "archivo": archivo.name})
            d["estado"] = autonomia.HECHA
            motor_agente.anotar(f"Documento guardado: {d['nombre']}", url)
        except (httpx.HTTPError, OSError, ValueError) as error:
            d["estado"] = autonomia.BLOQUEADA
            motor_agente.anotar(f"No pude guardar {d['nombre']}: {error}"[:200], url, error=True)


def _avanzar(
    s: Session, fila: EjecucionAgente, datos: Vista, previo: Paso | None = None,
    ligero: bool = False,
) -> dict:
    inicio = time.perf_counter()
    accion = None
    for clave_, valor in (("autorizadas", []), ("decisiones", []), ("propuesta", None),
                          ("planificado", False), ("objetivo", fila.objetivo)):  # fmt: skip
        fila.datos.setdefault(clave_, valor)  # tareas guardadas por la 0.7.0
    if PARADA.exists():
        estado = "detenida"
        fila.datos["bloqueo"] = "Parada de emergencia activa (reanudar.bat la quita)"
        fila.datos["accion"] = None
    elif aviso_acceso_lf(
        datos.observacion.url,
        "\n".join([*datos.observacion.encabezados, datos.observacion.texto]),
    ):
        # No certificar el clic anterior contra una pantalla de acceso ni llamar al modelo.
        estado = "pausada"
        fila.datos.update(
            accion=None, propuesta=None,
            bloqueo="El aula pide iniciar sesion. Reanuda cuando recuperes el acceso.",
        )
        fila.datos.pop("confirmacion_pendiente", None)
    else:
        agente = autonomia.Motor(fila.datos, s, _modelo(), fila.plataforma, fila.curso)
        agente.captura = datos.captura
        if previo:
            agente.verificar(
                previo.hecho, previo.motivo, datos.observacion, datos.marcos, previo.asentada
            )
        accion, estado = agente.paso(datos.observacion, datos.marcos)
        if accion:
            fila.datos["orden"] = fila.datos.get("orden", 0) + 1
        if not PARADA.exists() and fila.datos.get("modo") != "practica":
            _documentos(agente)
        if (
            estado == "terminada"
            and fila.datos["metas"]["documentos"]
            and any(d["estado"] != autonomia.HECHA for d in fila.datos["documentos"].values())
        ):
            estado = "terminada_con_pendientes"
        if PARADA.exists():
            estado, accion = "detenida", None
            fila.datos.update(accion=None, bloqueo="Parada de emergencia activa")
    if previo and previo.duraciones:
        rendimiento = fila.datos.setdefault("rendimiento", {"pasos": 0, "sumas_ms": {}})
        rendimiento["pasos"] += 1
        tiempos = previo.duraciones.model_dump() | {
            "decision_ms": (time.perf_counter() - inicio) * 1000,
        }
        for clave, duracion in tiempos.items():
            sumas = rendimiento["sumas_ms"]
            sumas[clave] = round(sumas.get(clave, 0) + duracion, 1)
        rendimiento["ultimo_ms"] = {k: round(v, 1) for k, v in tiempos.items()}
    # No reactivar una tarea que la persona pauso o detuvo mientras Qwen pensaba.
    # La condicion se evalua en SQLite al guardar, no antes de la llamada lenta.
    s.execute(
        update(EjecucionAgente)
        .where(EjecucionAgente.id == fila.id, EjecucionAgente.estado == "en_curso")
        .values(estado=estado, datos=fila.datos)
        .execution_options(synchronize_session=False)
    )
    s.commit()
    s.refresh(fila)
    return _publico(s, fila, accion if fila.estado == "en_curso" else None, ligero)


def _fila(s: Session, identificador: int) -> EjecucionAgente:
    fila = s.get(EjecucionAgente, identificador)
    if not fila:
        raise HTTPException(404, "Esa tarea no existe")
    return fila


def _mismo_curso(fila: EjecucionAgente, url: str) -> None:
    if clave_curso(url) != fila.curso:
        raise HTTPException(409, "La pestana cambio de curso: vuelve a la del curso")


@router.post("/iniciar")
def iniciar(datos: Inicio, request: Request):
    nivel, motivo = _nivel(datos.url)
    if datos.modo == "practica" and (
        datos.url != datos.observacion.url or not practicas.elegible(datos.observacion)
        or any(m.evaluacion for m in datos.marcos)
    ):
        raise HTTPException(
            403, "No es una práctica local autorizada y compatible. No se respondió nada."
        )
    with Session(request.app.state.motor, expire_on_commit=False) as s:
        estado = autonomia.nuevo_estado(datos.objetivo, datos.observacion, nivel, motivo)
        if datos.modo == "practica":
            estado.update(
                modo="practica", metas={"practicar": True, "documentos": False},
                documento_practica=datos.observacion.documento,
                inventario_practica=[practicas.clave(datos.observacion, x)
                                     for x in datos.observacion.ejercicios],
            )
        fila = EjecucionAgente(
            objetivo=datos.objetivo, curso=clave_curso(datos.url),
            plataforma=plataforma(datos.url), estado="en_curso", datos=estado,
        )  # fmt: skip
        s.add(fila)
        s.commit()
        identificador = fila.id
    return _lanzar(request, identificador, datos)


@router.post("/{identificador}/paso")
def paso(identificador: int, datos: Paso, request: Request, ligero: bool = False):
    _nivel(datos.url)
    with Session(request.app.state.motor, expire_on_commit=False) as s:
        fila = _fila(s, identificador)
        _mismo_curso(fila, datos.url)
        if fila.estado != "en_curso":
            return _publico(s, fila, ligero=ligero)
        atrasada = datos.orden is not None and datos.orden != fila.datos.get("orden", 0)
    if atrasada or request.app.state.turnos.ocupado(identificador):
        return _estado(request, identificador, ligero)
    return _lanzar(request, identificador, datos, datos, ligero)


@router.post("/{identificador}/reanudar")
def reanudar(identificador: int, datos: Vista, request: Request):
    nivel, motivo = _nivel(datos.url)
    _libre(request, identificador)
    previo = None
    with Session(request.app.state.motor, expire_on_commit=False) as s:
        fila = _fila(s, identificador)
        _mismo_curso(fila, datos.url)
        if fila.estado not in (*ABIERTOS, "detenida", "terminada_con_pendientes"):
            raise HTTPException(409, "Esa tarea ya termino")
        e = fila.datos
        autonomia.reparar_jerarquia(e)
        autonomia.iniciar_medicion(e)
        if fila.estado == "terminada_con_pendientes":
            if not autonomia.revisar_pendientes(e):
                raise HTTPException(409, "No hay lecturas tecnicas autorizadas para revisar")

        anterior = e.get("accion") or {}
        if e.get("modo") == "practica" and anterior.get("tipo") == "responder":
            previo = Paso(**datos.model_dump(), hecho=None, motivo="Verificar sin repetir")
        else:
            e["accion"] = None
        e.update(fallos=0, bloqueo=None, nivel=nivel, motivo=motivo, desplegados=[])
        e["firmas"] = {}
        e["intervenciones"] = e.get("intervenciones", 0) + 1
        fila.estado = "en_curso"
        flag_modified(fila, "datos")
        s.commit()
    return _lanzar(request, identificador, datos, previo)


class Autorizacion(Vista):
    leccion: str = Field(max_length=500)


@router.post("/{identificador}/autorizar")
def autorizar(identificador: int, datos: Autorizacion, request: Request):
    """La persona abre UNA leccion pendiente: la que el agente le propuso."""
    nivel, motivo = _nivel(datos.url)
    _libre(request, identificador)
    with Session(request.app.state.motor, expire_on_commit=False) as s:
        fila = _fila(s, identificador)
        _mismo_curso(fila, datos.url)
        propuesta = fila.datos.get("propuesta")
        if not propuesta or propuesta["url"] != datos.leccion:
            raise HTTPException(409, "Esa leccion no es la que esta propuesta")
        fila.datos["autorizadas"] = [*fila.datos.get("autorizadas", []), datos.leccion]
        fila.datos.update(accion=None, fallos=0, bloqueo=None, propuesta=None, nivel=nivel)
        fila.datos["intervenciones"] = fila.datos.get("intervenciones", 0) + 1
        fila.estado = "en_curso"
        flag_modified(fila, "datos")
        s.commit()
    return _lanzar(request, identificador, datos)


class Denegado(BaseModel):
    origenes: list[str] = Field(max_length=20)


@router.post("/{identificador}/denegado")
def denegado(identificador: int, datos: Denegado, request: Request):
    """La persona dijo que no: se recuerda y no se vuelve a pedir."""
    with Session(request.app.state.motor, expire_on_commit=False) as s:
        fila = _fila(s, identificador)
        e = fila.datos
        e["negados"] = sorted({*e.get("negados", []), *datos.origenes})
        for a in e["actividades"].values():
            if a["estado"] == autonomia.PERMISO:
                a["nota"] = "Permiso denegado por ti: queda pendiente"
        if fila.estado == "esperando_permiso" and not autonomia.permisos_pendientes(e):
            fila.estado = "terminada_con_pendientes"
            e["bloqueo"] = "Permiso denegado: las lecciones que lo necesitan quedan pendientes"
        flag_modified(fila, "datos")
        s.commit()
        return _publico(s, fila)


@router.post("/{identificador}/{orden}")
def controlar(identificador: int, orden: Literal["pausar", "detener"], request: Request):
    with Session(request.app.state.motor) as s:
        fila = _fila(s, identificador)
        if fila.estado in ("terminada", "terminada_con_pendientes"):
            raise HTTPException(409, "Esa tarea ya termino")
        fila.estado = "pausada" if orden == "pausar" else "detenida"
        s.commit()
        return _publico(s, fila)


@router.get("/permisos")
def permisos(url: str):
    """Origenes de reproductor que conviene pedir junto con el del curso, al empezar."""
    return {"marcos": politicas.regla(url).get("marcos", []),
            "practica": practicas.disponible(url)}


@router.get("/actual")
def actual(url: str, request: Request):
    """La ultima tarea de este curso, para retomarla al volver a abrir el panel."""
    with Session(request.app.state.motor) as s:
        fila = s.scalar(
            select(EjecucionAgente)
            .where(EjecucionAgente.curso == clave_curso(url))
            .order_by(EjecucionAgente.id.desc())
        )
        return _publico(s, fila) if fila else None


@router.get("/ejecuciones")
def ejecuciones(url: str, request: Request):
    """Historial de un curso, sin iniciar, reanudar ni modificar ninguna tarea."""
    with Session(request.app.state.motor) as s:
        filas = s.scalars(
            select(EjecucionAgente)
            .where(EjecucionAgente.curso == clave_curso(url))
            .order_by(EjecucionAgente.id.desc())
        )
        resultado = []
        for fila in filas:
            e = copy.deepcopy(fila.datos)
            autonomia.reparar_jerarquia(e)
            resultado.append({
                "id": fila.id,
                "estado": fila.estado,
                "creado": fila.creado.isoformat(timespec="seconds"),
                "version_inicio": e.get("version_inicio"),
                "revisables": autonomia.cobertura(e)["revisables"],
            })
        return resultado


@router.get("/tareas/{identificador}")
def ver_tarea(identificador: int, request: Request, ligero: bool = False):
    return _estado(request, identificador, ligero)


@router.get("/memoria")
def ver_memoria(url: str, request: Request):
    with Session(request.app.state.motor) as s:
        filas = s.scalars(
            select(Memoria).where(Memoria.curso == clave_curso(url)).order_by(Memoria.id.desc())
        )
        return [
            {"tipo": m.tipo, "actividad": m.actividad, "plataforma": m.plataforma,
             "fecha": m.creado.isoformat(timespec="seconds"), "contenido": m.contenido[:200]}
            for m, _ in zip(filas, range(100), strict=False)
        ]  # fmt: skip

