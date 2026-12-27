"""Autonomia de extremo a extremo: extension real en Chromium, backend real y academia por HTTP.

El modelo es SIMULADO y conoce las respuestas de la academia: se prueba el circuito del agente,
no la capacidad de Qwen3.
"""

import json
import re
import shutil
import threading
import time
from functools import partial

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import config
from backend.database.conexion import crear_motor
from backend.main import crear_app
from backend.models.tablas import EjecucionAgente, Memoria
from scripts.servidor_demo import Demo, ThreadingHTTPServer
from tests.ollama_falso import Falso
from tests.test_demo_extremo import puerto_libre

INFORME = "#agenteInforme"


class Silencio(Demo):
    def log_message(self, *_):
        pass


@pytest.fixture
def academia():
    servidor = ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(Silencio, directory=str(config.RAIZ / "demo"))
    )
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{servidor.server_address[1]}/academia/"
    servidor.shutdown()
    servidor.server_close()


@pytest.fixture
def modelo(monkeypatch):
    falso = Falso()
    monkeypatch.setenv("CERTIAGENT_IA", "ollama")
    monkeypatch.setenv("OLLAMA_URL", falso.url)
    yield falso
    falso.shutdown()
    falso.server_close()


@pytest.fixture
def montaje(academia, tmp_path):
    """(curso, abrir_panel, url_bd). abrir_panel() abre un panel nuevo, como al reabrirlo."""
    puerto = puerto_libre()
    bd = f"sqlite:///{(tmp_path / 'a.db').as_posix()}"
    servidor = uvicorn.Server(
        uvicorn.Config(crear_app(bd), host="127.0.0.1", port=puerto, log_level="warning")
    )
    hilo = threading.Thread(target=servidor.run, daemon=True)
    hilo.start()
    limite = time.time() + 15
    while not servidor.started:
        assert time.time() < limite, "el backend de prueba no arranco"
        time.sleep(0.05)

    copia = tmp_path / "extension"
    shutil.copytree(config.RAIZ / "extension", copia)
    manifiesto = json.loads((copia / "manifest.json").read_text("utf-8"))
    manifiesto["host_permissions"] = ["http://127.0.0.1/*", "http://localhost/*"]
    (copia / "manifest.json").write_text(json.dumps(manifiesto), "utf-8")
    codigo = (copia / "nucleo.js").read_text("utf-8")
    (copia / "nucleo.js").write_text(
        codigo.replace("http://127.0.0.1:8000", f"http://127.0.0.1:{puerto}"), "utf-8"
    )

    with sync_playwright() as pw:
        contexto = pw.chromium.launch_persistent_context(
            str(tmp_path / "perfil"),
            channel="chromium",
            args=[f"--disable-extensions-except={copia}", f"--load-extension={copia}"],
        )
        curso = contexto.new_page()
        curso.goto(academia + "index.html")
        trabajador = (
            contexto.service_workers[0]
            if contexto.service_workers
            else contexto.wait_for_event("serviceworker")
        )
        errores: list[str] = []

        def abrir_panel():
            panel = contexto.new_page()
            panel.on("pageerror", lambda e: errores.append(str(e)))
            panel.add_init_script(
                "const q = chrome.tabs.query.bind(chrome.tabs);"
                "chrome.tabs.query = () => q({url: ['http://127.0.0.1/*']});"
            )
            panel.goto(f"chrome-extension://{trabajador.url.split('/')[2]}/panel.html")
            expect(panel.locator("#titulo")).to_have_text(curso.title())
            return panel

        yield curso, abrir_panel, bd
        assert errores == []
        contexto.close()
    servidor.should_exit = True
    hilo.join(timeout=10)


def terminar(panel):
    expect(panel.locator("#agenteEstado")).to_contain_text("terminado", timeout=90000)
    expect(panel.locator(INFORME)).to_contain_text("INFORME", timeout=90000)
    return panel.locator(INFORME).inner_text()


def recuerdos(bd) -> list[Memoria]:
    with Session(crear_motor(bd)) as s:
        return list(s.scalars(select(Memoria)))


def test_una_sola_instruccion_recorre_todo_el_curso(modelo, montaje):
    curso, abrir_panel, bd = montaje
    pulsados = []
    curso.on("console", lambda m: pulsados.append(m.text))
    panel = abrir_panel()
    panel.click("#iniciar")  # la unica orden
    informe = terminar(panel)

    assert "terminada con pendientes" in informe
    assert "Correctos a la primera: 2" in informe and "sin resolver: 0" in informe
    for hecha in ("Equipos de red", "Modelo por capas", "Direcciones IP", "TCP y UDP"):
        assert re.search(rf"  - [\d.]+ {hecha}", informe)
    assert "Evaluacion final (Es una evaluacion: la respondes tu)" in informe
    assert "Anexo retirado (El enlace esta roto)" in informe
    # se recupero del clic que no navega
    expect(panel.locator("#agenteHistorial")).to_contain_text("no cambio a esa direccion")
    expect(panel.locator("#agentePlataforma")).to_have_text("Plataforma de ensayo")

    filas = recuerdos(bd)
    lecciones = [f for f in filas if f.tipo == "leccion"]
    assert len(lecciones) == 5 and len({f.huella for f in filas}) == len(filas)
    assert all(f.plataforma and f.curso and f.actividad and f.creado for f in filas)
    assert any("El modelo por capas" in f.contenido for f in lecciones)  # el marco
    assert {"documento", "estructura", "resultado", "estrategia"} <= {f.tipo for f in filas}
    # la evaluacion quedo sin marcar y nadie pulso "Mark complete"
    curso.goto(curso.url.rsplit("/", 1)[0] + "/evaluacion.html")
    expect(curso.locator("input:checked")).to_have_count(0)


def test_pausar_cerrar_el_panel_y_reanudar(modelo, montaje):
    curso, abrir_panel, bd = montaje
    panel = abrir_panel()
    panel.click("#iniciar")
    expect(panel.locator("#agenteHistorial li").nth(5)).to_be_attached(timeout=60000)
    panel.click("#agentePausar")
    expect(panel.locator("#agenteEstado")).to_have_text("en pausa")
    antes = curso.url
    time.sleep(2)
    assert curso.url == antes  # en pausa no toca nada
    panel.close()

    nuevo = abrir_panel()
    expect(nuevo.locator("#agenteEstado")).to_have_text("en pausa", timeout=15000)
    nuevo.click("#agenteReanudar")
    informe = terminar(nuevo)
    assert "Correctos a la primera: 2" in informe and "Anexo retirado" in informe
    assert len([f for f in recuerdos(bd) if f.tipo == "leccion"]) == 5  # sin repetidos


def test_detener_y_sin_modelo_no_responde_ejercicios(montaje):
    curso, abrir_panel, _ = montaje
    panel = abrir_panel()
    panel.click("#iniciar")
    expect(panel.locator("#agenteHistorial li").first).to_be_attached(timeout=60000)
    panel.click("#agenteDetener")
    expect(panel.locator("#agenteEstado")).to_have_text("detenido")
    panel.click("#agenteReanudar")
    informe = terminar(panel)
    assert "sin resolver: 2" in informe
    assert "Practica: equipos y direcciones (2 ejercicios sin resolver)" in informe


def test_la_tarea_sigue_con_el_panel_cerrado(modelo, montaje):
    curso, abrir_panel, bd = montaje
    panel = abrir_panel()
    panel.click("#iniciar")
    expect(panel.locator("#agenteHistorial li").first).to_be_attached(timeout=60000)
    panel.close()

    def acabada() -> bool:
        with Session(crear_motor(bd)) as s:
            return s.scalar(select(EjecucionAgente.estado)).startswith("terminada")

    limite = time.time() + 90
    while not acabada():  # reabrir a mitad del recorrido competiria con la navegacion
        assert time.time() < limite, "sin el panel la tarea no avanzo"
        curso.wait_for_timeout(500)
    assert len([f for f in recuerdos(bd) if f.tipo == "leccion"]) == 5
    assert curso.url.endswith("index.html")  # trabajo en su pestana: la tuya no se movio
    nuevo = abrir_panel()
    assert "Correctos a la primera: 2" in terminar(nuevo)
    # el modelo simulado eligio herramientas y quedo registrado quien decidio
    expect(nuevo.locator("#agenteDecisiones")).to_contain_text("modelo:")
