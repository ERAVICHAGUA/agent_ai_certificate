"""Estado de la IA local y prueba de interpretacion (no ejecuta nada)."""

from dataclasses import asdict

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.agent.planificador import PlanificadorDeterminista
from backend.ia import crear_ia
from backend.ia.planificador import PlanificadorIA

router = APIRouter(prefix="/ia", tags=["ia"])


class Instruccion(BaseModel):
    instruccion: str = Field(min_length=1, max_length=500)


@router.get("/estado")
def estado():
    ia = crear_ia()
    if ia is None:
        return {"disponible": False, "modelo": None, "detalle": "IA apagada (CERTIAGENT_IA=off)"}
    return asdict(ia.estado())


@router.post("/interpretar")
def interpretar(datos: Instruccion):
    ia = crear_ia()
    planificador = PlanificadorIA(ia) if ia else PlanificadorDeterminista()
    plan = planificador.planear(datos.instruccion)
    return {"herramientas": [a.herramienta for a in plan.acciones], "mensaje": plan.mensaje}
