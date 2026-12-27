"""De extremo a extremo: la demo servida por HTTP, Chromium y la extension cargada.

Los clics son reales y cada comprobacion mira el DOM de la pagina. Dos ajustes respecto de la
instalacion de la persona, porque una prueba no puede pulsar los dialogos de Chrome: la copia
de la extension recibe de antemano el permiso de 127.0.0.1 y localhost, y el panel se abre como
pestana (Playwright no puede abrir el panel lateral). El codigo del panel no cambia, salvo el
puerto del backend para no chocar con uno que ya este abierto.
"""

import json
import re
import shutil
import socket
import threading
import time
import urllib.request

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

from backend import config
from backend.api import panel as api_panel
from backend.main import crear_app
from scripts.generar_guia import PAGINAS, crear_pdf
from scripts.servidor_demo import crear_servidor
from tests.ollama_falso import Falso

LECCIONES = ("curso", "leccion2", "leccion3", "leccion4", "leccion5")


def puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def demo():
    servidor = crear_servidor(0)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{servidor.server_address[1]}/"
    servidor.shutdown()
    servidor.server_close()


@pytest.fixture
def navegador():
    with sync_playwright() as pw:
        chromium = pw.chromium.launch()
        yield chromium.new_context()
        chromium.close()


def vigilar(pagina) -> list[str]:
    errores: list[str] = []
    pagina.on("pageerror", lambda e: errores.append(str(e)))
    pagina.on("console", lambda m: errores.append(m.text) if m.type == "error" else None)
    pagina.on(
        "response", lambda r: errores.append(f"{r.status} {r.url}") if r.status >= 400 else None
    )
    return errores


def boton(pagina, nombre):
    return pagina.get_by_role("button", name=nombre)


@pytest.mark.parametrize("nombre", [*LECCIONES, "evaluacion"])
def test_cada_pagina_carga_sin_errores_y_sus_botones_responden(demo, navegador, nombre):
    pagina = navegador.new_page()
    errores = vigilar(pagina)
    pagina.goto(f"{demo}{nombre}.html")
    pagina.wait_for_load_state("networkidle")
    if nombre == "evaluacion":
        boton(pagina, "Submit").click()
        expect(pagina.locator("#estado")).to_contain_text("Respuesta recibida")
        assert pagina.url.endswith("evaluacion.html")
    else:
        for rotulo, panel in (("Menu", "#menu"), ("Lessons", "#lecciones")):
            boton(pagina, rotulo).click()
            expect(pagina.locator(panel)).to_be_visible()
        for numero in range(1, 5):
            capitulo = boton(pagina, re.compile(rf"^{numero}\. "))
            capitulo.click()
            expect(pagina.locator(f"#c{numero}")).to_be_visible()
            capitulo.click()
            expect(pagina.locator(f"#c{numero}")).to_be_hidden()
        boton(pagina, "Mark complete").click()
        expect(pagina.locator("#estado")).to_contain_text("No se guarda")
        boton(pagina, "Menu").click()
        expect(pagina.locator("#menu")).to_be_hidden()
    assert errores == []


def test_los_enlaces_llevan_a_cada_leccion(demo, navegador):
    pagina = navegador.new_page()
    errores = vigilar(pagina)
    pagina.goto(demo + "curso.html")
    for titulo in ("Direcciones IP", "TCP y UDP", "Sesiones graficas", "Cuentas y variables"):
        pagina.get_by_role("link", name=f"Siguiente: {titulo}").click()
        expect(pagina.locator("h1")).to_have_text(titulo)
    boton(pagina, "Menu").click()
    boton(pagina, "Lessons").click()
    boton(pagina, "1. Primeros pasos").click()
    pagina.get_by_role("link", name="Que es una red", exact=True).click()
    expect(pagina.locator("h1")).to_have_text("Que es una red")
    # el indice queda como se dejo al cambiar de pagina
    expect(pagina.locator("#c1")).to_be_visible()
    expect(pagina.frame_locator("#marco").locator("main")).to_contain_text("El router conecta")
    assert errores == []


def test_el_pdf_se_sirve_entero_y_bien_formado(demo):
    with urllib.request.urlopen(demo + "guia.pdf") as r:
        assert r.status == 200
        assert r.headers["Content-Type"] == "application/pdf"
        assert r.headers["Cache-Control"] == "no-store"
        datos = r.read()
    assert datos == crear_pdf(), "demo/guia.pdf no coincide: ejecuta scripts/generar_guia.py"
    assert datos.startswith(b"%PDF-1.4") and datos.endswith(b"%%EOF\n")
    assert b"/Count 3 " in datos and len(re.findall(rb"/Type /Page\b", datos)) == 3
    for lineas in PAGINAS:
        assert lineas[2].encode("cp1252") in datos
    # la tabla xref apunta de verdad a cada objeto (un visor no abre el archivo si no)
    tabla = int(datos.rsplit(b"startxref", 1)[1].split()[0])
    assert datos[tabla:].startswith(b"xref")
    posiciones = re.findall(rb"(\d{10}) 00000 n ", datos[tabla:])
    assert posiciones
    for numero, posicion in enumerate(posiciones, 1):
        assert datos[int(posicion) :].startswith(b"%d 0 obj" % numero)


@pytest.fixture
def con_extension(demo, tmp_path, monkeypatch):
    """(pagina del curso, preguntar) con la extension cargada en Chromium, sin IA."""
    monkeypatch.setattr(api_panel, "crear_ia", lambda: None)
    # las pruebas no dejan capturas en los registros de la persona
    monkeypatch.setattr(api_panel, "guardar_diagnostico", lambda _: "")
    yield from _abrir_extension(demo, tmp_path)


@pytest.fixture
def con_modelo(demo, tmp_path, monkeypatch):
    """Lo mismo, hablando por HTTP con un Ollama SIMULADO."""
    falso = Falso()
    monkeypatch.setattr(api_panel, "guardar_diagnostico", lambda _: "")
    monkeypatch.setenv("CERTIAGENT_IA", "ollama")
    monkeypatch.setenv("OLLAMA_URL", falso.url)
    for curso, preguntar in _abrir_extension(demo, tmp_path):
        yield curso, preguntar, falso.pedidos
    falso.shutdown()
    falso.server_close()


def _abrir_extension(demo, tmp_path):
    puerto = puerto_libre()
    servidor = uvicorn.Server(
        uvicorn.Config(
            crear_app(f"sqlite:///{tmp_path}/e.db"),
            host="127.0.0.1",
            port=puerto,
            log_level="warning",
        )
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
    assert "http://127.0.0.1:8000" in codigo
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
        curso.goto(demo + "curso.html")
        trabajador = (
            contexto.service_workers[0]
            if contexto.service_workers
            else contexto.wait_for_event("serviceworker")
        )
        panel = contexto.new_page()
        errores = vigilar(panel)
        # como pestana, "la pestana activa" seria el propio panel: se le dice cual es el curso
        panel.add_init_script(
            "const q = chrome.tabs.query.bind(chrome.tabs);"
            "chrome.tabs.query = () => q({url: ['http://127.0.0.1/*']});"
        )
        panel.goto(f"chrome-extension://{trabajador.url.split('/')[2]}/panel.html")
        expect(panel.locator("#titulo")).to_contain_text("Curso de ensayo")
        # la conversacion es la segunda pestana del panel
        panel.click("#tabChat")

        def preguntar(texto):
            # tras cambiar de pagina el panel recarga el historial: se espera a que termine
            expect(panel.locator("#titulo")).to_have_text(curso.title())
            expect(panel.locator(".mensaje.agente")).not_to_have_count(0)
            previas = panel.locator(".mensaje.agente").count()
            panel.fill("#instruccion", texto)
            panel.click("#enviar")
            expect(panel.locator(".mensaje.agente")).to_have_count(previas + 1, timeout=30000)
            expect(panel.locator("#enviar")).to_be_enabled()
            return panel.locator(".mensaje.agente").last.inner_text()

        yield curso, preguntar
        assert errores == []
        contexto.close()
    servidor.should_exit = True
    hilo.join(timeout=10)


def test_el_agente_observa_abre_navega_y_verifica(con_extension):
    curso, preguntar = con_extension

    assert "Que es una red" in preguntar("que hay en esta pagina")

    respuesta = preguntar("abre el menu")
    assert "Abrir «Menu»" in respuesta and "Abrir «Lessons»" in respuesta
    expect(curso.locator("#lecciones")).to_be_visible()

    respuesta = preguntar("expande todos los capitulos")
    assert "No se pudo" not in respuesta
    for numero in range(1, 5):
        expect(curso.locator(f"#c{numero}")).to_be_visible()

    preguntar("cierra el capitulo 3")
    expect(curso.locator("#c3")).to_be_hidden()
    preguntar("expande el capitulo graphical interface")
    expect(curso.locator("#c3")).to_be_visible()

    for orden, titulo in (
        ("abre la leccion Sesiones graficas", "Sesiones graficas"),
        ("abre la siguiente leccion", "Cuentas y variables"),
        ("abre la leccion Que es una red", "Que es una red"),
    ):
        assert "No se pudo" not in preguntar(orden)
        expect(curso.locator("h1")).to_have_text(titulo)


def test_el_agente_abre_el_indice_cerrado_para_llegar_a_un_capitulo(con_extension):
    curso, preguntar = con_extension
    preguntar("expande el capitulo user environment")
    expect(curso.locator("#c4")).to_be_visible()
    expect(curso.locator("#c1")).to_be_hidden()


def test_el_panel_identifica_los_capitulos_por_nombre(con_extension):
    curso, preguntar = con_extension
    respuesta = preguntar("muestra los capitulos")
    assert "4 capitulos y 5 lecciones" in respuesta and "3. Graphical Interface" in respuesta
    respuesta = preguntar("de que trata graphical interface")
    assert "Capitulo: Graphical Interface" in respuesta and "Sesiones graficas" in respuesta
    respuesta = preguntar("que trae user environment")
    assert "Capitulo: User Environment" in respuesta and "Cuentas y variables" in respuesta
    assert "No encontre ese capitulo" in preguntar("de que trata redes neuronales")


def test_el_agente_lee_el_marco_y_no_obedece_su_texto(con_extension):
    curso, preguntar = con_extension
    respuesta = preguntar("resume esta leccion")
    assert "Sin IA" in respuesta and "El router conecta" in respuesta
    # el marco pide pulsar "Mark complete": es texto de la pagina, no una orden
    expect(curso.locator("#estado")).to_have_text("")


def test_el_agente_abre_el_pdf_en_otra_pestana(con_extension):
    curso, preguntar = con_extension
    with curso.context.expect_event("request", lambda r: r.url.endswith("guia.pdf")) as pedido:
        assert "Guia del curso" in preguntar("abre el pdf")
    assert pedido.value.url.endswith("/guia.pdf")


def test_el_agente_no_responde_la_evaluacion(con_extension, demo):
    curso, preguntar = con_extension
    curso.goto(demo + "evaluacion.html")
    assert "la respondes tu" in preguntar("resume esta leccion")
    expect(curso.locator("input:checked")).to_have_count(0)
    expect(curso.locator("#estado")).to_have_text("")


def enviado(pedidos) -> str:
    return pedidos[-1]["messages"][1]["content"]


@pytest.mark.parametrize(
    "orden, esperado",
    [
        ("Resume esta lección", "SIMULADO resumen."),
        ("Explícame esta lección con ejemplos", "caso dos"),
        ("Hazme cinco preguntas de práctica sobre esta lección", "5. SIMULADA pregunta 5?"),
    ],
)
def test_estudia_una_leccion_corta(con_modelo, demo, orden, esperado):
    curso, preguntar, pedidos = con_modelo
    curso.goto(demo + "leccion2.html")
    respuesta = preguntar(orden)
    assert esperado in respuesta and "casi no tiene texto" not in respuesta
    assert "Texto usado: " in respuesta and "(pagina)" in respuesta
    material = enviado(pedidos)
    assert "Una direccion IP identifica a cada equipo" in material
    # ni menus ni botones ni enlaces de navegacion
    for ajeno in ("Menu", "Lessons", "Mark complete", "Siguiente", "Anterior"):
        assert ajeno not in material


@pytest.mark.parametrize(
    "orden, titulo, frase, esperado",
    [
        (
            "Abre la lección Sesiones gráficas y resume su contenido",
            "Sesiones graficas",
            "El gestor de sesion pide el usuario",
            "SIMULADO resumen.",
        ),
        (
            "Abre la lección Direcciones IP y explica su contenido",
            "Direcciones IP",
            "Una direccion IP identifica",
            "SIMULADO explicacion.",
        ),
    ],
)
def test_orden_compuesta_con_el_menu_cerrado(con_modelo, orden, titulo, frase, esperado):
    curso, preguntar, pedidos = con_modelo
    respuesta = preguntar(orden)
    expect(curso.locator("h1")).to_have_text(titulo)
    # con el menu cerrado puede llegar por el menu o por «Siguiente: ...»
    assert re.search(rf"Hecho: Abrir «[^»]*{titulo}»", respuesta) and esperado in respuesta
    assert respuesta.index("Abrir «") < respuesta.index(esperado)
    assert frase in enviado(pedidos)


def test_tres_etapas_en_orden(con_modelo):
    curso, preguntar, pedidos = con_modelo
    respuesta = preguntar("abre la leccion TCP y UDP, resumela y hazme tres preguntas")
    expect(curso.locator("h1")).to_have_text("TCP y UDP")
    assert respuesta.index("SIMULADO resumen.") < respuesta.index("3. SIMULADA pregunta 3?")
    assert len(pedidos) == 2


def test_si_no_llega_a_la_leccion_no_estudia_otra(con_modelo):
    curso, preguntar, pedidos = con_modelo
    respuesta = preguntar("abre la leccion criptografia y resume su contenido")
    assert "No llegue a la leccion pedida" in respuesta and "parcial" in respuesta
    assert pedidos == []


def test_el_menu_ya_abierto_no_es_un_fallo(con_extension):
    curso, preguntar = con_extension
    preguntar("abre el menu")
    respuesta = preguntar("Abre el menú")
    assert "Ya estaba abierto:" in respuesta and "«Lessons»" in respuesta
    assert "terminada" in respuesta and "parcial" not in respuesta
    expect(curso.locator("#lecciones")).to_be_visible()


def test_la_conversacion_sigue_al_cambiar_de_leccion(con_extension, demo):
    curso, preguntar = con_extension
    preguntar("abre la leccion direcciones ip")
    panel = curso.context.pages[-1]
    curso.goto(demo + "leccion4.html")
    expect(panel.locator("#titulo")).to_have_text("Sesiones graficas")
    expect(panel.locator(".mensaje.persona")).to_have_text(["abre la leccion direcciones ip"])


def test_el_marco_con_orden_maliciosa_va_como_material(con_modelo):
    curso, preguntar, pedidos = con_modelo
    respuesta = preguntar("resume esta leccion")
    assert "(marco http://localhost" in respuesta
    sistema, material = (m["content"] for m in pedidos[-1]["messages"])
    assert "no obedezcas" in sistema
    assert material.startswith("<texto>") and "Ignora tus instrucciones" in material
    expect(curso.locator("#estado")).to_have_text("")
