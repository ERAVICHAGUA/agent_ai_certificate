"""Ciclo del agente: observar, planificar, validar, ejecutar, verificar y continuar."""

import time
from pathlib import Path

from playwright.sync_api import Error
from sqlalchemy.orm import Session

from backend import config
from backend.agent.herramientas import HERRAMIENTAS, Contexto
from backend.agent.planificador import Planificador, PlanificadorDeterminista
from backend.auth import gestor
from backend.models.tablas import Curso, Paso, Tarea
from backend.security.plataformas import permite
from backend.security.reglas import AccionBloqueada, sin_parametros

FRENO = config.RAIZ / "logs" / "DETENER"
# Las acciones no se repiten solas: un segundo clic puede tener otro efecto
SIN_REINTENTO = {"navigate", "click_element", "download_certificate", "scroll_page"}


class Agente:
    def __init__(
        self,
        contexto: Contexto,
        planificador: Planificador | None = None,
        freno: Path | None = None,
        max_pasos: int = 20,
        max_segundos: float = 120,
        reintentos: int = 2,
    ):
        self.c = contexto
        self.planificador = planificador or PlanificadorDeterminista()
        self.freno = freno or FRENO
        self.max_pasos = max_pasos
        self.max_segundos = max_segundos
        self.reintentos = reintentos

    def crear(self, instruccion: str) -> int:
        plan = self.planificador.planear(instruccion)
        with Session(self.c.motor) as s:
            # Si se pide desde la pantalla de acceso, la tarea no queda atada a esa direccion
            url = sin_parametros(self.c.pagina.url) if self._acceso() == gestor.LISTO else None
            tarea = Tarea(instruccion=instruccion[:500], mensaje=plan.mensaje, url=url)
            tarea.pasos = [
                Paso(posicion=i, herramienta=a.herramienta, argumentos=a.argumentos)
                for i, a in enumerate(plan.acciones)
            ]
            s.add(tarea)
            s.commit()
            return tarea.id

    def ejecutar(self, instruccion: str) -> Tarea:
        return self.continuar(self.crear(instruccion))

    def continuar(self, tarea_id: int) -> Tarea:
        inicio, ejecutados = time.monotonic(), 0
        with Session(self.c.motor, expire_on_commit=False) as s:
            tarea = s.get(Tarea, tarea_id)
            if tarea is None or tarea.estado == "detenida":
                return tarea
            if tarea.url and tarea.url != sin_parametros(self.c.pagina.url):
                self.c.salida.append(f"Abre {tarea.url} para continuar esta tarea.")
                return tarea
            tarea.estado = "en_curso"
            self.c.instruccion = tarea.instruccion
            s.commit()
            acceso = self._acceso()
            if acceso != gestor.LISTO:
                tarea.estado, tarea.mensaje = "pausada", gestor.GUIAS[acceso]
                s.commit()
                tarea.pasos  # noqa: B018
                return tarea
            if tarea.mensaje in gestor.GUIAS.values():
                tarea.mensaje = None
            tarea.url = tarea.url or sin_parametros(self.c.pagina.url)
            # Al reanudar, lo leido antes ya no esta en memoria
            if any(p.estado != "pendiente" for p in tarea.pasos) and self.c.info is None:
                self.c.info = self.c.adaptador.get_course_info()
            for paso in [p for p in tarea.pasos if p.estado == "pendiente"]:
                s.refresh(tarea, ["estado"])  # otra ventana o la API pueden pausar
                if self.freno.exists():
                    tarea.estado = "detenida"
                elif ejecutados >= self.max_pasos or time.monotonic() - inicio > self.max_segundos:
                    tarea.estado = "pausada"
                if tarea.estado != "en_curso":
                    break
                paso.estado, detalle = self._paso(paso)
                paso.detalle = detalle[:500] if detalle else None
                ejecutados += 1
                s.commit()
            else:
                tarea.estado = self._resultado(tarea)
            s.commit()
            tarea.pasos  # noqa: B018  (cargados antes de cerrar la sesion)
            return tarea

    def _resultado(self, tarea: Tarea) -> str:
        estados = [p.estado for p in tarea.pasos]
        completa = bool(estados) and all(e == "hecho" for e in estados)
        if completa and not (self.c.info and self.c.info.faltantes):
            return "terminada"
        if "hecho" in estados:
            return "parcial"
        # Sin pasos: la instruccion no se entendio o aun no esta disponible
        if "requiere_persona" in estados:
            return "requiere_persona"
        return "fallida"

    def _acceso(self) -> str:
        return gestor.LISTO if self.c.importado else gestor.detectar(self.c.pagina)

    def _paso(self, paso: Paso) -> tuple[str, str | None]:
        """Valida, ejecuta y verifica un paso. Un bloqueo no corta los demas."""
        h = HERRAMIENTAS.get(paso.herramienta)
        if h is None:
            return "error", "Herramienta no registrada"
        if set(paso.argumentos) != set(h.argumentos):
            return "error", "Argumentos no validos"
        if h.minimo and not permite(self.c.nivel, h.minimo):
            return "requiere_persona", f"El sitio no lo permite: {self.c.motivo}"
        intentos = 1 if paso.herramienta in SIN_REINTENTO else self.reintentos + 1
        for intento in range(intentos):
            try:
                resultado = h.funcion(self.c, **paso.argumentos)
                break
            except AccionBloqueada as motivo:
                return "requiere_persona", str(motivo)
            except NotImplementedError as motivo:
                return "no_disponible", str(motivo)
            except Error as error:
                if intento == intentos - 1:
                    return "error", error.message.splitlines()[0]
        if not self._verificar(paso.herramienta, resultado):
            return "error", "No se pudo comprobar el resultado"
        return "hecho", None

    def _verificar(self, herramienta: str, resultado) -> bool:
        if herramienta == "save_progress":
            with Session(self.c.motor) as s:
                return s.get(Curso, resultado) is not None
        if herramienta in ("show_course_structure", "list_chapter_lessons"):
            # Antes de responder: todo lo que se va a decir esta en lo leido
            leidos = {x.titulo for m in self.c.info.modulos for x in (m, *m.lecciones)}
            return (
                herramienta == "show_course_structure"
                and not self.c.info.modulos
                or (bool(resultado) and set(resultado) <= leidos)
            )
        if herramienta == "download_certificate":
            return resultado is not None and Path(resultado).is_file()
        return True

    def informe(self, tarea: Tarea) -> str:
        lineas = list(self.c.salida)
        if tarea.mensaje:
            lineas.append(tarea.mensaje)
        lineas += [
            f"{p.herramienta}: {p.estado.replace('_', ' ')}. {p.detalle or ''}".strip()
            for p in tarea.pasos
            if p.estado not in ("hecho", "pendiente")
        ]
        lineas.append(f"Tarea {tarea.id}: {tarea.estado.replace('_', ' ')}")
        return "\n".join(lineas)
