"""Indice del reproductor, consultas, memoria y API del panel.

DATOS SIMULADOS que imitan la estructura observada en LFS101; el modelo no se ejecuta.
"""

import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.adapters import adaptador_para
from backend.adapters.base import Actividad, InfoCurso, clasificar
from backend.agent.herramientas import Contexto
from backend.agent.motor import Agente
from backend.agent.planificador import PlanificadorDeterminista, seguimiento, senales
from backend.browser.motor import Navegador
from backend.database.conexion import Base, crear_motor
from backend.ia.evaluacion import AJUSTE, RESERVA, acierta
from backend.ia.planificador import PlanificadorIA
from backend.main import crear_app
from backend.models.tablas import Curso
from backend.services.cursos import guardar

URL = "https://trainingportal.linuxfoundation.org/learn/course/curso-de-redes/capa-fisica/conceptos"
HECHA = "<span class=sr-only><span>Lesson complete</span></span><i class=icon-check></i>"


def leccion(titulo, hecha=False, activa=False, tema=""):
    temas = (
        f"<ul class=syllabus__topics><li><a><span class=sr-only>Lesson complete</span>"
        f"<span class=syllabus__topic--non-expandable-title-text>{tema}</span></a></li></ul>"
        if tema
        else ""
    )
    return (
        f"<li><button>x</button><a class='syllabus__lesson--title{' active' if activa else ''}'>"
        f"<span class=completed__indicator>{HECHA if hecha else ''}</span>"
        f"<span class=syllabus__lesson--title-text>{titulo}</span></a>{temas}</li>"
    )


def seccion(numero, titulo, *lecciones):
    return (
        "<li class=learner__sidebar-inner-list><span class=syllabus__section-title>"
        f"<span class=syllabus__section-title-index>{numero:02}.</span>{titulo}</span>"
        f"<ul class=syllabus__section-list>{''.join(lecciones)}</ul></li>"
    )


CABECERA = "<title>Curso de Redes</title><a class=course-title>Curso de Redes</a>"
ABIERTO = (
    CABECERA
    + "<nav class=learner__sidebar aria-label=Lessons><ul>"
    + seccion(
        1,
        "Capa fisica",
        leccion("Conceptos", hecha=True, activa=True, tema="Cables y señales"),
        leccion("Knowledge Check"),
    )
    + seccion(2, "Capa de enlace", leccion("Tramas"), leccion("Summary"))
    + "</ul></nav><div class=section-progress-bar><span style='width:50%'></span></div>"
)
CERRADO = CABECERA + "<nav class=learner__sidebar aria-label=Lessons><ul></ul></nav>"
EXTENSION = {"X-CertiAgent": "extension", "Origin": "chrome-extension://abc"}


@pytest.fixture(scope="module")
def navegador(tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("panel")
    with Navegador(set(), perfil=carpeta / "perfil", carpeta=carpeta, visible=False) as n:
        yield n


@pytest.fixture
def abrir(navegador):
    paginas = []

    def _abrir(html, url=URL):
        p = navegador._contexto.new_page()
        p.route("**/*", lambda r: r.fulfill(body=html, content_type="text/html; charset=utf-8"))
        p.goto(url)
        paginas.append(p)
        return p

    yield _abrir
    for p in paginas:
        p.close()


@pytest.fixture
def motor(tmp_path):
    m = crear_motor(f"sqlite:///{(tmp_path / 'a.db').as_posix()}")
    Base.metadata.create_all(m)
    yield m
    m.dispose()


def preguntar(pagina, motor, tmp_path, texto):
    c = Contexto(pagina, adaptador_para(pagina), motor, "vigilar", "prueba", conciso=True)
    agente = Agente(c, freno=tmp_path / "DETENER")
    tarea = agente.ejecutar(texto)
    return tarea, agente.informe(tarea)


def test_indice_y_marcas(abrir):
    info = adaptador_para(abrir(ABIERTO)).get_course_info()
    assert [m.titulo for m in info.modulos] == ["Capa fisica", "Capa de enlace"]
    primera = info.modulos[0].lecciones[0]
    assert (primera.completada, primera.activa, primera.temas) == (True, True, ["Cables y señales"])
    assert [x.completada for m in info.modulos for x in m.lecciones] == [True, False, False, False]
    assert info.progreso is None and info.indice_completo
    assert not info.faltantes and "porcentaje" in info.notas[0]
    assert info.actividad.titulo == "Conceptos"


def test_menu_cerrado_se_avisa(abrir):
    info = adaptador_para(abrir(CERRADO)).get_course_info()
    assert not info.modulos and "cerrado" in info.pistas


def test_pendientes(abrir, motor, tmp_path):
    tarea, informe = preguntar(abrir(ABIERTO), motor, tmp_path, "que me falta para terminar")
    assert tarea.estado == "terminada"
    assert "1 de 4" in informe and "Siguiente: Knowledge Check (Capa fisica)" in informe


def test_progreso_no_inventa_porcentaje(abrir, motor, tmp_path):
    _, informe = preguntar(abrir(ABIERTO), motor, tmp_path, "cuanto llevo de avance")
    assert "Progreso: sin dato" in informe and "1 de 4" in informe and "50" not in informe


@pytest.mark.parametrize(
    "boton, esperado",
    [
        ("¿Qué me falta?", "Siguiente:"),
        ("¿Cuánto llevo?", "1 de 4"),
        ("Muestra los capítulos", "2 capitulos"),
        ("Lecciones de este capítulo", "Capitulo: Capa fisica"),
    ],
)
def test_botones_del_panel_sin_ia(abrir, motor, tmp_path, boton, esperado):
    _, informe = preguntar(abrir(ABIERTO), motor, tmp_path, boton)
    assert esperado in informe


def test_instruccion_no_entendida_no_queda_terminada(abrir, motor, tmp_path):
    tarea, _ = preguntar(abrir(ABIERTO), motor, tmp_path, "pide una pizza")
    assert tarea.estado == "fallida"


@pytest.mark.parametrize(
    "texto, capitulo",
    [
        ("lecciones del capitulo 2", "Capa de enlace"),
        ("que temas tiene el capitulo en el que estoy", "Capa fisica"),
        ("que lecciones tiene el modulo capa de enlace", "Capa de enlace"),
    ],
)
def test_lecciones_de_un_capitulo(abrir, motor, tmp_path, texto, capitulo):
    _, informe = preguntar(abrir(ABIERTO), motor, tmp_path, texto)
    assert f"Capitulo: {capitulo} (2 lecciones)" in informe


def test_capitulo_inexistente(abrir, motor, tmp_path):
    tarea, informe = preguntar(abrir(ABIERTO), motor, tmp_path, "lecciones del capitulo 9")
    assert tarea.estado == "parcial" and "No encontre" in informe


def test_varias_consultas_en_una(abrir, motor, tmp_path):
    texto = "identifica los capitulos y dime que me falta"
    _, informe = preguntar(abrir(ABIERTO), motor, tmp_path, texto)
    assert "2 capitulos y 4 lecciones" in informe and "Siguiente:" in informe


def test_memoria_con_el_menu_cerrado(abrir, motor, tmp_path):
    preguntar(abrir(ABIERTO), motor, tmp_path, "analiza el curso")
    _, informe = preguntar(abrir(CERRADO), motor, tmp_path, "que me falta para terminar")
    assert "ultima lectura guardada" in informe and "1 de 4" in informe


def test_indice_completo_limpia_lecturas_malas(motor):
    def info(completo, *lecciones):
        capitulo = Actividad("Capa fisica", "capitulo", False)
        capitulo.lecciones = [clasificar(t) for t in lecciones]
        return InfoCurso(
            "Redes", "https://x.example/c", modulos=[capitulo], indice_completo=completo
        )

    with Session(motor) as s:
        guardar(s, "x", info(False, "Conceptos", "Subtema mal leido"))
        guardar(s, "x", info(False, "Conceptos"))
        assert len(s.scalar(select(Curso)).modulos[0].lecciones) == 2
        guardar(s, "x", info(True, "Conceptos"))
        assert [x.titulo for x in s.scalar(select(Curso)).modulos[0].lecciones] == ["Conceptos"]


@pytest.mark.parametrize(
    "texto, esperadas",
    [
        ("que me falta para terminar", ["generate_summary"]),
        ("dime que lecciones tiene el capitulo en el que estoy", ["list_chapter_lessons"]),
        ("cuantos capitulos tiene", ["show_course_structure"]),
        ("cuanto llevo", ["detect_progress"]),
    ],
)
def test_las_reglas_corrigen_al_modelo(texto, esperadas):
    assert senales(texto) == esperadas
    equivocado = ["extract_course_information", "detect_progress", "show_course_structure"]
    assert PlanificadorIA.ajustar(texto, equivocado) == [*esperadas, "extract_course_information"]


def test_seguimiento():
    previas = ["extract_course_information", "save_progress", "list_chapter_lessons"]
    plan = seguimiento("¿y del 2?", previas)
    assert plan.motor == "memoria" and plan.acciones[-1].herramienta == "list_chapter_lessons"
    assert seguimiento("¿y del 2?", []) is None
    assert seguimiento("que me falta", previas) is None


def test_frases_de_evaluacion_separadas():
    assert not {f for f, _ in AJUSTE} & {f for f, _ in RESERVA}
    assert acierta(["extract_course_information", "generate_summary"], {"generate_summary"})
    assert not acierta(["generate_summary", "detect_progress"], {"generate_summary"})
    reglas = PlanificadorDeterminista()
    assert acierta([a.herramienta for a in reglas.planear(AJUSTE[0][0]).acciones], AJUSTE[0][1])


@pytest.fixture
def api(tmp_path):
    app = crear_app(f"sqlite:///{(tmp_path / 'p.db').as_posix()}")
    with TestClient(app, base_url="http://127.0.0.1") as cliente:
        yield cliente


def esperar(api, trabajo):
    for _ in range(200):
        datos = api.get(f"/panel/trabajos/{trabajo}", headers=EXTENSION).json()
        if datos["fase"] not in ("interpretando", "ejecutando"):
            return datos
        time.sleep(0.1)
    raise AssertionError("el trabajo no termino")


def enviar(api, texto, html=ABIERTO):
    datos = {"url": URL, "html": html, "instruccion": texto}
    return api.post("/panel/mensajes", json=datos, headers=EXTENSION)


def test_panel_solo_para_la_extension(api):
    assert api.get("/panel/estado").status_code == 403
    web = {"X-CertiAgent": "extension", "Origin": "https://atacante.example"}
    assert api.post("/panel/trabajos/x/detener", headers=web).status_code == 403
    estado = api.get("/panel/estado", headers={"X-CertiAgent": "extension"}).json()
    assert estado["backend"] == "ok" and not estado["ollama"]["disponible"]


def test_conversacion_historial_y_seguimiento(api):
    primera = esperar(api, enviar(api, "lecciones del capitulo 1").json()["trabajo"])
    assert primera["fase"] == "terminada" and primera["motor"] == "reglas"
    assert [p["estado"] for p in primera["pasos"]] == ["hecho"] * 3
    segunda = esperar(api, enviar(api, "¿y del 2?").json()["trabajo"])
    assert segunda["motor"] == "memoria" and "Capa de enlace" in segunda["respuesta"]
    filas = api.get("/panel/historial", params={"url": URL}, headers=EXTENSION).json()
    assert [f["rol"] for f in filas] == ["persona", "agente"] * 2
    assert api.delete("/panel/historial", headers=EXTENSION).status_code == 200
    assert api.get("/panel/historial", params={"url": URL}, headers=EXTENSION).json() == []


@pytest.mark.parametrize("orden, fase", [("detener", "detenida"), ("pausar", "pausada")])
def test_pausar_y_detener_mientras_interpreta(api, monkeypatch, orden, fase):
    from backend.api import panel

    original = panel.interpretar

    def lenta(*argumentos):
        time.sleep(1.5)
        return original(*argumentos)

    monkeypatch.setattr(panel, "interpretar", lenta)
    trabajo = enviar(api, "que me falta").json()["trabajo"]
    assert api.post(f"/panel/trabajos/{trabajo}/{orden}", headers=EXTENSION).status_code == 200
    datos = esperar(api, trabajo)
    assert datos["fase"] == fase and all(p["estado"] == "pendiente" for p in datos["pasos"])
    if orden == "pausar":
        ruta = f"/panel/trabajos/{trabajo}/reanudar"
        nuevo = api.post(ruta, json={"url": URL, "html": ABIERTO}, headers=EXTENSION).json()
        assert "Siguiente:" in esperar(api, nuevo["trabajo"])["respuesta"]


def test_panel_no_lee_sitios_manuales(api):
    datos = {"url": "https://www.udemy.com/course/x", "html": "<h1>x</h1>", "instruccion": "hola"}
    assert api.post("/panel/mensajes", json=datos, headers=EXTENSION).status_code == 403
