"""Tu navegas y escribes lo que quieres; el agente lee la pagina abierta.

En los sitios actuales no hace clics ni abre paginas por su cuenta.
"""

import re
import time
from datetime import datetime

from playwright.sync_api import Error, sync_playwright
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import config
from backend.adapters import adaptador_para
from backend.agent.herramientas import Contexto
from backend.agent.motor import FRENO, Agente
from backend.auth import gestor
from backend.core import politicas
from backend.database.conexion import Base, crear_motor
from backend.ia import crear_ia
from backend.ia.planificador import PlanificadorIA
from backend.models.tablas import Tarea
from backend.security.plataformas import permite, politica

LIMPIAR = (config.RAIZ / "extension" / "limpiar.js").read_text("utf-8")
# Playwright reconoce la funcion si el texto empieza por ella
LIMPIAR = LIMPIAR[LIMPIAR.index("function limpiar") : LIMPIAR.index("// Espera a que")]


def elegir_pagina(contexto):
    """La ultima pestana web abierta."""
    for pagina in reversed(contexto.pages):
        if pagina.url.startswith("http"):
            return pagina
    return None


def esperar_contenido(pagina, maximo: float = 5, calma: float = 0.6):
    """Las aplicaciones de una sola pagina cargan por partes: espera a que se estabilice."""
    fin, anterior = time.monotonic() + maximo, None
    while time.monotonic() < fin:
        largo = pagina.evaluate("document.body ? document.body.innerHTML.length : 0")
        if largo == anterior:
            return
        anterior = largo
        pagina.wait_for_timeout(calma * 1000)


def crear_agente(pagina, motor) -> Agente:
    nivel, motivo = politica(pagina.url)
    ia = crear_ia()
    c = Contexto(pagina, adaptador_para(pagina), motor, nivel, motivo, ia=ia)
    return Agente(c, PlanificadorIA(ia) if ia else None, freno=FRENO)


def analizar(contexto, motor, instruccion: str = "analiza el curso abierto") -> str:
    if FRENO.exists():
        return "Parada de emergencia activa. Usa reanudar.bat."
    pagina = elegir_pagina(contexto)
    if pagina is None:
        return "No hay ninguna pagina abierta."
    nivel, motivo = politica(pagina.url)
    if nivel == "manual":
        return f"Esta pagina no se lee: {motivo}. Registra el curso a mano."
    esperar_contenido(pagina)
    agente = crear_agente(pagina, motor)
    return agente.informe(agente.ejecutar(instruccion))


def reanudar(contexto, motor) -> str:
    pagina = elegir_pagina(contexto)
    with Session(motor) as s:
        tarea_id = s.scalar(
            select(Tarea.id).where(Tarea.estado == "pausada").order_by(Tarea.id.desc())
        )
    if tarea_id is None or pagina is None:
        return "No hay ninguna tarea pausada que se pueda reanudar."
    agente = crear_agente(pagina, motor)
    return agente.informe(agente.continuar(tarea_id))


def vigilar(contexto, motor, minutos: float = 10, intervalo: float = 3, maximo: int = 50):
    """Lee sola cada curso que abras, solo en sitios que lo permiten."""
    fin = time.monotonic() + minutos * 60
    vistas, lecturas = set(), 0
    while time.monotonic() < fin and lecturas < maximo and not FRENO.exists():
        pagina = elegir_pagina(contexto)
        if pagina is None:
            break
        if permite(politica(pagina.url)[0], "vigilar"):
            clave = (pagina.url, len(pagina.inner_text("body")))
            if clave not in vistas:
                vistas.add(clave)
                if adaptador_para(pagina).get_course_info():
                    lecturas += 1
                    yield analizar(contexto, motor)
        pagina.wait_for_timeout(intervalo * 1000)


def capturar(contexto) -> str:
    """Guarda la pagina para poder programar un adaptador con su estructura real."""
    pagina = elegir_pagina(contexto)
    if pagina is None or politica(pagina.url)[0] == "manual":
        return "Esta pagina no se captura."
    if gestor.detectar(pagina) != gestor.LISTO:
        return "No capturo pantallas de inicio de sesion."
    if not politicas.permite(pagina.url, "guardar_contenido"):
        return "No guardo copia de esta pagina: falta autorizacion (data/autorizaciones.json)."
    carpeta = config.RAIZ / "logs" / "capturas"
    carpeta.mkdir(parents=True, exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d-%H%M%S")
    cuenta = 0
    for numero, marco in enumerate(pagina.frames):
        if not re.match("https?://", marco.url):
            continue
        try:
            html = marco.evaluate(LIMPIAR)
        except Error:
            continue
        direccion = marco.url.split("?")[0].split("#")[0]
        (carpeta / f"{marca}-{numero}.html").write_text(
            f"<!-- {direccion} -->\n{html}", encoding="utf-8"
        )
        cuenta += 1
    return f"{cuenta} archivo(s) en logs/capturas. Pueden contener tu nombre: revisalos."


def main():
    motor = crear_motor(config.url_base_datos())
    Base.metadata.create_all(motor)
    with sync_playwright() as pw:
        contexto = gestor.abrir_contexto(pw)
        pagina = contexto.pages[0] if contexto.pages else contexto.new_page()
        pagina.goto("https://training.linuxfoundation.org/training/introduction-to-linux/")
        print("Inicia sesion si hace falta y abre tu curso en el navegador.")
        print("Entra con usuario y clave: Google rechaza este navegador (usa la extension).")
        print("Escribe lo que quieres, por ejemplo: que modulos me faltan")
        print("Ordenes: vigilar (Ctrl+C para parar) | reanudar | c (capturar) | s (salir)")
        while True:
            orden = input("\n> ").strip()
            if orden.lower() == "s":
                break
            try:
                if not contexto.pages:
                    print("Cerraste el navegador.")
                    break
                contexto.pages[0].wait_for_timeout(300)  # actualiza la lista de pestanas
                if orden.lower() == "c":
                    print(capturar(contexto))
                elif orden.lower() == "vigilar":
                    for informe in vigilar(contexto, motor):
                        print(informe)
                    print("Vigilancia terminada.")
                elif orden.lower() == "reanudar":
                    print(reanudar(contexto, motor))
                else:
                    print(analizar(contexto, motor, orden or "analiza el curso abierto"))
            except KeyboardInterrupt:
                print("Vigilancia detenida.")
            except Error as error:
                print(f"No se pudo leer: {error.message.splitlines()[0]}")
        contexto.close()
    motor.dispose()


if __name__ == "__main__":
    main()
