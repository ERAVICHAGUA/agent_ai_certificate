"""Punto de entrada de la API. Solo atiende en este equipo."""

from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from backend import config
from backend.agent.autonomia import VERSION
from backend.api import agente, cursos, ia, importar, panel, tareas
from backend.core import recuerdos
from backend.database.conexion import Base, crear_motor
from backend.models import tablas  # noqa: F401  (registra las tablas)


def crear_app(url_bd: str | None = None) -> FastAPI:
    app = FastAPI(title="CertiAgent AI", version=VERSION)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.state.motor = crear_motor(url_bd or config.url_base_datos())
    Base.metadata.create_all(app.state.motor)
    recuerdos.preparar(app.state.motor)
    agente.preparar(app)
    app.include_router(cursos.router)
    app.include_router(tareas.router)
    app.include_router(importar.router)
    app.include_router(ia.router)
    app.include_router(panel.router)
    app.include_router(agente.router)

    @app.get("/salud")
    def salud():
        return {"estado": "ok", "presupuesto_cero": config.ZERO_BUDGET_MODE}

    return app
