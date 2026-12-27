"""Conversacion con el panel lateral de la extension.

Cada mensaje es un trabajo en segundo plano: el panel consulta sus pasos mientras avanza.
Solo responde a peticiones con la cabecera de la extension, que una web no puede enviar.
"""

import json
import threading
import uuid
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend import config
from backend.adapters import adaptador_para
from backend.adapters.aula import ruta_de_aula
from backend.agent.ciclo import Ciclo
from backend.agent.consultas import completar_con_memoria
from backend.agent.herramientas import Contexto
from backend.agent.intenciones import Meta, estudios, metas
from backend.agent.motor import Agente
from backend.agent.observacion import Observacion, TextoMarco
from backend.agent.planificador import (
    CONSULTAS,
    Accion,
    Plan,
    PlanificadorDeterminista,
    seguimiento,
    senales,
)
from backend.api.importar import Pagina, abrir_copia, guardar_diagnostico
from backend.core import politicas
from backend.ia import crear_ia
from backend.ia.planificador import PlanificadorIA
from backend.models.tablas import AccionRegistrada, Conocimiento, MensajeChat, Tarea
from backend.security.plataformas import de_pruebas, interaccion, politica
from backend.security.reglas import sin_parametros
from backend.services.estudio import estudiar

DESCRIPCIONES = {
    "show_course_structure": "Lista capitulos y lecciones",
    "list_chapter_lessons": "Lecciones de un capitulo",
    "generate_summary": "Que esta pendiente",
    "detect_progress": "Avance que declara la pagina",
    "extract_learning_materials": "Archivos descargables",
    "get_badge_information": "Insignias anunciadas",
    "get_certificate_status": "Estado del certificado",
    "suggest_activity_types": "Tipos sugeridos por la IA",
    "check_permissions": "Que permite el sitio",
}


def de_la_extension(
    request: Request,
    x_certiagent: Annotated[str, Header()] = "",
    origin: Annotated[str, Header()] = "",
) -> None:
    ajeno = request.method != "GET" and not origin.startswith("chrome-extension://")
    if x_certiagent != "extension" or ajeno:
        raise HTTPException(403, "Solo el panel de CertiAgent")


router = APIRouter(prefix="/panel", tags=["panel"], dependencies=[Depends(de_la_extension)])
TRABAJOS: dict[str, dict] = {}
REGISTRO_ESTUDIO = config.RAIZ / "logs" / "estudio.jsonl"


class Vista(Pagina):
    """La copia de la pagina y lo que se observa en ella."""

    observacion: Observacion | None = None
    marcos: list[TextoMarco] = Field(default_factory=list, max_length=20)


class Mensaje(Vista):
    instruccion: str


class Resultado(Vista):
    """Lo que paso al ejecutar la accion pedida."""

    hecho: bool
    motivo: str = Field("", max_length=300)


def clave_curso(url: str) -> str:
    """La clave de la conversacion y de lo estudiado: no cambia al pasar de leccion."""
    ruta = ruta_de_aula(url)
    if ruta:
        return ruta[3]
    if de_pruebas(url):
        partes = urlsplit(url)
        return f"{partes.scheme}://{partes.netloc}/"
    return sin_parametros(url)


class _Fijo:
    def __init__(self, plan: Plan):
        self.plan = plan

    def planear(self, _):
        return self.plan


def interpretar(instruccion: str, anteriores: list[str], ia) -> Plan:
    plan = seguimiento(instruccion, anteriores)
    if plan is None:
        planificador = PlanificadorIA(ia) if ia else PlanificadorDeterminista()
        plan = planificador.planear(instruccion)
    pasos = [a.herramienta for a in plan.acciones]
    # Lo leido se guarda siempre: es la memoria del curso
    if "extract_course_information" in pasos and "save_progress" not in pasos:
        plan.acciones.insert(pasos.index("extract_course_information") + 1, Accion("save_progress"))
    return plan


def _trabajar(motor, trabajo: dict, datos: Pagina, nivel: str, motivo: str) -> None:
    try:
        with abrir_copia(datos.url, datos.html) as pagina:
            ia = crear_ia()
            c = Contexto(
                pagina,
                adaptador_para(pagina),
                motor,
                nivel,
                motivo,
                importado=True,
                ia=ia,
                conciso=True,
            )
            if trabajo["tarea_id"] is None:
                plan = interpretar(trabajo["instruccion"], trabajo["anteriores"], ia)
                trabajo["motor"] = plan.motor
                agente = Agente(c, _Fijo(plan))
                trabajo["tarea_id"] = agente.crear(trabajo["instruccion"])
                trabajo["herramientas"] = [a.herramienta for a in plan.acciones]
            else:
                agente = Agente(c)
            if trabajo["pedido"]:  # pausar o detener mientras el modelo pensaba
                with Session(motor) as s:
                    s.get(Tarea, trabajo["tarea_id"]).estado = trabajo["pedido"]
                    s.commit()
                trabajo.update(fase=trabajo["pedido"], respuesta=f"Tarea {trabajo['pedido']}.")
                return
            trabajo["fase"] = "ejecutando"
            tarea = agente.continuar(trabajo["tarea_id"])
            lineas = [*c.salida, *([tarea.mensaje] if tarea.mensaje else [])]
            lineas += [p.detalle for p in tarea.pasos if p.estado not in ("hecho", "pendiente")]
            if datos.diagnostico:
                guardar_diagnostico(datos)
            respuesta = "\n".join(filter(None, lineas)) or "No hay nada que mostrar."
            _terminar(motor, trabajo, datos, tarea.estado, respuesta)
    except Exception as error:  # el panel necesita saber que fallo, sea lo que sea
        trabajo.update(fase="error", respuesta=f"Error: {str(error).splitlines()[0][:300]}")


def _guardar_respuesta(motor, curso: str, texto: str, herramientas: list) -> None:
    with Session(motor) as s:
        s.add(MensajeChat(curso=curso, rol="agente", texto=texto[:6000], herramientas=herramientas))
        s.commit()


def _anotar(registro: dict) -> None:
    """Cuanto se extrajo y si fue al modelo. No guarda el texto."""
    try:
        REGISTRO_ESTUDIO.parent.mkdir(parents=True, exist_ok=True)
        with REGISTRO_ESTUDIO.open("a", encoding="utf-8") as archivo:
            archivo.write(json.dumps(registro, ensure_ascii=False) + "\n")
    except OSError:
        pass  # el diagnostico nunca impide responder


def _estudio(motor, trabajo: dict, datos: Vista) -> None:
    pedidos = trabajo["estudio"]
    info = None
    if any(p.tipo != "observar" for p in pedidos):
        with abrir_copia(datos.url, datos.html) as pagina:
            adaptador = adaptador_para(pagina)
            info = adaptador.get_course_info()
            if info:
                completar_con_memoria(motor, info)
    ia = crear_ia()
    if ia and not ia.estado().disponible:
        ia = None
    respuestas = []
    for pedido in pedidos:
        registro = {
            "hora": datetime.now().isoformat(timespec="seconds"),
            "url": sin_parametros(datos.url),
            "pedido": pedido.tipo,
            "modelo": ia.modelo if ia else None,
        }
        respuestas.append(
            estudiar(
                motor,
                ia,
                pedido,
                trabajo["instruccion"],
                clave_curso(datos.url),
                info,
                datos.observacion,
                datos.marcos,
                trabajo["parcial"].append,
                registro,
            )
        )
        _anotar(registro)
    # lo que se hizo en la pagina antes de estudiar, para que se vean las etapas en orden
    hechas = "\n".join(f"Hecho: {h}" for h in trabajo["hechas"])
    respuesta = "\n\n".join(filter(None, [hechas, *respuestas]))
    trabajo["motor"] = "ollama" if "(Generado por" in respuesta else "reglas"
    incompleta = trabajo["ciclo"] and trabajo["ciclo"].incompleta
    _terminar(motor, trabajo, datos, "parcial" if incompleta else "terminada", respuesta)


def _terminar(motor, trabajo: dict, datos: Vista, fase: str, respuesta: str) -> None:
    avisos = trabajo["ciclo"].avisos if trabajo["ciclo"] else []
    respuesta = "\n".join(filter(None, [*avisos, respuesta])) or "Hecho."
    guardada = respuesta
    if trabajo.get("estudio") and not politicas.permite(datos.url, "guardar_contenido"):
        guardada = "(Respuesta sobre la leccion no guardada: sin autorizacion para este sitio.)"
    _guardar_respuesta(motor, clave_curso(datos.url), guardada, trabajo["herramientas"])
    trabajo.update(fase=fase, respuesta=respuesta, accion=None)


def _avanzar(motor, trabajo: dict, datos: Vista, nivel: str, motivo: str) -> None:
    """Pide la siguiente accion o, si no quedan, responde."""
    try:
        ciclo = trabajo["ciclo"]
        if ciclo and datos.observacion:
            accion = ciclo.siguiente(datos.observacion)
            if trabajo["pedido"]:
                trabajo.update(fase=trabajo["pedido"], respuesta=f"Tarea {trabajo['pedido']}.")
                return
            if accion:
                trabajo.update(accion=accion, fase="accion")
                return
        if trabajo["estudio"] and ciclo and ciclo.sin_destino:
            # estudiar la pagina actual seria contestar sobre otra leccion
            _terminar(
                motor,
                trabajo,
                datos,
                "parcial",
                "No llegue a la leccion pedida, asi que no estudio otra en su lugar.",
            )
        elif trabajo["estudio"] and datos.observacion:
            trabajo["fase"] = "ejecutando"
            _estudio(motor, trabajo, datos)
        elif trabajo["consultar"]:
            _trabajar(motor, trabajo, datos, nivel, motivo)
        else:
            hechas = trabajo["hechas"]
            _terminar(
                motor,
                trabajo,
                datos,
                "parcial" if ciclo and ciclo.incompleta else "terminada",
                "\n".join(f"Hecho: {h}" for h in hechas),
            )
    except Exception as error:  # el panel necesita saber que fallo, sea lo que sea
        trabajo.update(fase="error", respuesta=f"Error: {str(error).splitlines()[0][:300]}")


def _revisar(url: str) -> tuple[str, str]:
    nivel, motivo = politica(url)
    if nivel == "manual":
        raise HTTPException(403, f"Esta pagina no se lee: {motivo}. Registra el curso a mano.")
    return nivel, motivo


def _lanzar(request: Request, trabajo: dict, datos: Vista) -> dict:
    nivel, motivo = _revisar(datos.url)
    identificador = uuid.uuid4().hex
    while len(TRABAJOS) >= 20:
        TRABAJOS.pop(next(iter(TRABAJOS)))
    TRABAJOS[identificador] = trabajo
    _en_hilo(request, trabajo, datos, nivel, motivo)
    return {"trabajo": identificador}


def _en_hilo(request: Request, trabajo: dict, datos: Vista, nivel: str, motivo: str) -> None:
    threading.Thread(
        target=_avanzar,
        args=(request.app.state.motor, trabajo, datos, nivel, motivo),
        daemon=True,
    ).start()


@router.get("/estado")
def estado():
    ia = crear_ia()
    if ia is None:
        ollama = {"disponible": False, "modelo": None, "detalle": "IA apagada"}
    else:
        e = ia.estado()
        ollama = {"disponible": e.disponible, "modelo": e.modelo, "detalle": e.detalle}
    herramientas = [{"nombre": n, "descripcion": d} for n, d in DESCRIPCIONES.items()]
    return {"backend": "ok", "ollama": ollama, "herramientas": herramientas}


@router.post("/mensajes")
def enviar(datos: Mensaje, request: Request):
    texto = datos.instruccion.strip()[:500]
    if not texto:
        raise HTTPException(422, "Escribe que quieres saber")
    _revisar(datos.url)
    curso = clave_curso(datos.url)
    with Session(request.app.state.motor) as s:
        anteriores = next(
            (
                m.herramientas
                for m in s.scalars(
                    select(MensajeChat)
                    .where(MensajeChat.curso == curso, MensajeChat.rol == "agente")
                    .order_by(MensajeChat.id.desc())
                )
                if CONSULTAS & set(m.herramientas)
            ),
            [],
        )
        s.add(MensajeChat(curso=curso, rol="persona", texto=texto))
        s.commit()
    trabajo = {
        "fase": "interpretando",
        "instruccion": texto,
        "anteriores": anteriores,
        "herramientas": [],
        "tarea_id": None,
        "pedido": None,
        "motor": None,
        "respuesta": None,
        "accion": None,
        "hechas": [],
        "parcial": [],
    }
    _preparar(trabajo, datos)
    return _lanzar(request, trabajo, datos)


INDICE_NECESARIO = {"generate_summary", "list_chapter_lessons", "show_course_structure"}


def _preparar(trabajo: dict, datos: Mensaje) -> None:
    """Decide que hay que hacer: actuar, estudiar, consultar o varias cosas."""
    texto, o = trabajo["instruccion"], datos.observacion
    pedidos = estudios(texto) if o else []
    acciones = metas(texto) if o else []
    consultar = not pedidos and (not acciones or bool(senales(texto)))
    nivel, motivo = interaccion(datos.url)
    # Las ordenes de la conversacion no abren lecciones en portales reales
    nivel = "desplegar" if nivel == "repaso" else nivel
    # Si la pregunta necesita el indice y esta cerrado, se abre antes de responder
    cerrado = "learner__sidebar" in datos.html and "learner__sidebar-inner-list" not in datos.html
    if o and consultar and not acciones and INDICE_NECESARIO & set(senales(texto)) and cerrado:
        acciones = [Meta("expandir", "menu")]
    trabajo["estudio"] = pedidos
    trabajo["consultar"] = consultar
    trabajo["ciclo"] = Ciclo(acciones, nivel, motivo) if acciones else None


def _trabajo(identificador: str) -> dict:
    if identificador not in TRABAJOS:
        raise HTTPException(404, "Ese trabajo ya no esta: el backend se reinicio")
    return TRABAJOS[identificador]


@router.get("/trabajos/{identificador}")
def consultar(identificador: str, request: Request):
    t = _trabajo(identificador)
    pasos = []
    if t["tarea_id"]:
        with Session(request.app.state.motor) as s:
            pasos = [
                {"herramienta": p.herramienta, "estado": p.estado, "detalle": p.detalle}
                for p in s.get(Tarea, t["tarea_id"]).pasos
            ]
    campos = ("fase", "tarea_id", "motor", "respuesta", "accion", "parcial")
    return {k: t[k] for k in campos} | {"pasos": pasos}


@router.post("/trabajos/{identificador}/resultado")
def resultado(identificador: str, datos: Resultado, request: Request):
    t = _trabajo(identificador)
    if t["fase"] not in ("accion", "pausada") or t["accion"] is None or not datos.observacion:
        raise HTTPException(409, "No hay ninguna accion pendiente")
    nivel, motivo = _revisar(datos.url)
    hecho, texto = t["ciclo"].verificar(datos.hecho, datos.motivo, datos.observacion)
    t["accion"] = None
    if hecho:
        t["hechas"].append(texto)
    t["parcial"].append(("Hecho: " if hecho else "Fallo: ") + texto)
    with Session(request.app.state.motor) as s:
        s.add(AccionRegistrada(curso=clave_curso(datos.url), detalle=texto[:300], hecho=hecho))
        s.commit()
    if t["pedido"]:
        t.update(fase=t["pedido"], respuesta=f"Tarea {t['pedido']}.")
    else:
        t["fase"] = "ejecutando"
        _en_hilo(request, t, datos, nivel, motivo)
    return {"verificado": hecho}


@router.post("/trabajos/{identificador}/reanudar")
def reanudar(identificador: str, datos: Vista, request: Request):
    anterior = _trabajo(identificador)
    if anterior["fase"] != "pausada":
        raise HTTPException(409, "La tarea no esta pausada")
    if anterior["ciclo"]:
        anterior["ciclo"].devolver()
    trabajo = anterior | {"fase": "ejecutando", "pedido": None, "respuesta": None, "accion": None}
    return _lanzar(request, trabajo, datos)


@router.post("/trabajos/{identificador}/{orden}")
def controlar(identificador: str, orden: Literal["pausar", "detener"], request: Request):
    t = _trabajo(identificador)
    if t["fase"] not in ("interpretando", "ejecutando", "accion", "pausada"):
        raise HTTPException(409, f"La tarea ya termino: {t['fase']}")
    nuevo = {"pausar": "pausada", "detener": "detenida"}[orden]
    t["pedido"] = nuevo
    if t["tarea_id"]:
        with Session(request.app.state.motor) as s:
            s.get(Tarea, t["tarea_id"]).estado = nuevo
            s.commit()
    if t["fase"] in ("pausada", "accion"):
        t["fase"] = nuevo
    return {"pedido": nuevo}


@router.get("/historial")
def historial(url: str, request: Request):
    with Session(request.app.state.motor) as s:
        filas = s.scalars(
            select(MensajeChat)
            # tambien lo guardado antes por direccion de pagina
            .where(MensajeChat.curso.in_([clave_curso(url), sin_parametros(url)]))
            .order_by(MensajeChat.id.desc())
            .limit(40)
        ).all()
    return [{"rol": m.rol, "texto": m.texto} for m in reversed(filas)]


@router.delete("/historial")
def borrar_historial(request: Request):
    with Session(request.app.state.motor) as s:
        s.execute(delete(MensajeChat))
        s.commit()
    return {"borrado": True}


@router.get("/acciones")
def acciones(url: str, request: Request):
    with Session(request.app.state.motor) as s:
        filas = s.scalars(
            select(AccionRegistrada)
            .where(AccionRegistrada.curso == clave_curso(url))
            .order_by(AccionRegistrada.id.desc())
            .limit(30)
        ).all()
    return [{"hora": f"{a.creado:%H:%M:%S}", "detalle": a.detalle, "hecho": a.hecho} for a in filas]


@router.get("/conocimiento")
def conocimiento(url: str, request: Request):
    with Session(request.app.state.motor) as s:
        filas = s.scalars(
            select(Conocimiento)
            .where(Conocimiento.curso == clave_curso(url))
            .order_by(Conocimiento.id)
        ).all()
    return [
        {"capitulo": f.capitulo, "leccion": f.leccion, "resumen": f.datos["resumen"]} for f in filas
    ]


@router.delete("/conocimiento")
def borrar_conocimiento(request: Request):
    with Session(request.app.state.motor) as s:
        s.execute(delete(Conocimiento))
        s.commit()
    return {"borrado": True}
