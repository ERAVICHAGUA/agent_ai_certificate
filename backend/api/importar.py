"""Recibe de la extension la pagina que la persona ve en su navegador normal.

La copia se abre sin JavaScript y sin red, y se lee con los mismos adaptadores.
"""

from contextlib import contextmanager
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request
from playwright.sync_api import sync_playwright
from pydantic import BaseModel, Field

from backend import config
from backend.adapters import adaptador_para
from backend.agent.herramientas import Contexto
from backend.agent.motor import Agente
from backend.core import politicas
from backend.ia import crear_ia
from backend.ia.planificador import PlanificadorIA
from backend.security.plataformas import politica

router = APIRouter(tags=["importar"])


class Pagina(BaseModel):
    url: str = Field(max_length=500, pattern=r"^(https://|http://(localhost|127\.0\.0\.1):\d+/)")
    html: str = Field(max_length=3_000_000)
    diagnostico: bool = False
    instruccion: str | None = Field(None, max_length=500)  # solo de la persona


def guardar_diagnostico(datos: Pagina) -> str:
    carpeta = config.RAIZ / "logs" / "capturas"
    carpeta.mkdir(parents=True, exist_ok=True)
    archivo = carpeta / f"{datetime.now():%Y%m%d-%H%M%S}-extension.html"
    archivo.write_text(f"<!-- {datos.url.split('?')[0]} -->\n{datos.html}", encoding="utf-8")
    return f"Copia guardada en logs/capturas/{archivo.name}"


@contextmanager
def abrir_copia(url: str, html: str):
    """La copia recibida, sin JavaScript y sin red."""
    with sync_playwright() as pw:
        navegador = pw.chromium.launch()
        contexto = navegador.new_context(java_script_enabled=False)
        pendiente = [html]

        def servir(ruta):
            if pendiente and ruta.request.is_navigation_request():
                return ruta.fulfill(body=pendiente.pop(), content_type="text/html; charset=utf-8")
            return ruta.abort()

        contexto.route("**/*", servir)
        pagina = contexto.new_page()
        pagina.goto(url)
        yield pagina
        navegador.close()


@router.post("/importar")
def importar(
    datos: Pagina,
    request: Request,
    origin: Annotated[str, Header()] = "",
    x_certiagent: Annotated[str, Header()] = "",
):
    # Una pagina web no puede falsificar el origen ni enviar esta cabecera sin permiso
    if x_certiagent != "extension" or not origin.startswith("chrome-extension://"):
        raise HTTPException(403, "Solo la extension de CertiAgent puede importar")
    nivel, motivo = politica(datos.url)
    if nivel == "manual":
        raise HTTPException(403, f"Esta pagina no se lee: {motivo}. Registra el curso a mano.")

    with abrir_copia(datos.url, datos.html) as pagina:
        ia = crear_ia()
        c = Contexto(
            pagina,
            adaptador_para(pagina),
            request.app.state.motor,
            nivel,
            motivo,
            importado=True,
            ia=ia,
        )
        instruccion = (datos.instruccion or "").strip()
        # El analisis normal no espera al modelo
        agente = Agente(c, PlanificadorIA(ia) if ia and instruccion else None)
        tarea = agente.ejecutar(instruccion or "analiza el curso")
        respuesta = {"estado": tarea.estado, "informe": agente.informe(tarea)}
        if datos.diagnostico:
            nota = (
                guardar_diagnostico(datos)
                if politicas.permite(datos.url, "guardar_contenido")
                else "No guardo copia de esta pagina: sin autorizacion."
            )
            respuesta["informe"] += "\n" + nota
    return respuesta
