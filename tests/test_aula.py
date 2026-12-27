"""Paginas internas de aprendizaje. DATOS SIMULADOS: la estructura real aun no se ha visto."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.adapters import adaptador_para
from backend.adapters.aula import desde_slug, ruta_de_aula
from backend.agent.herramientas import Contexto
from backend.agent.motor import Agente
from backend.browser import asistente
from backend.browser.motor import Navegador
from backend.database.conexion import Base, crear_motor
from backend.models.tablas import ActividadActual, Curso
from backend.services.cursos import guardar

CURSO = "https://trainingportal.linuxfoundation.org/learn/course/introduction-to-linux-lfs101"
URL = CURSO + "/linux-philosophy-and-concepts/knowledge-check"
# Sin h1, como la pagina que fallo
SIN_MENU = "<title>Portal</title><h2>Chapter 2 Quiz</h2>"
CON_MENU = """<title>Introduction to Linux (LFS101)</title>
<nav><ul><li><a>Inicio</a></li><li><a>Ayuda</a></li></ul></nav>
<aside><ul>
<li><span aria-label="Completed"></span>The Linux Foundation</li>
<li>Linux Philosophy and Concepts<ul><li>Introduction</li><li>Knowledge Check</li></ul></li>
<li><span title="Not started"></span>Linux Basics and System Startup</li>
</ul></aside>
<div role="progressbar" aria-valuenow="12"></div>
<h2>Chapter 2 Quiz</h2><fieldset><legend>Pregunta privada</legend></fieldset>"""


@pytest.fixture(scope="module")
def navegador(tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("aula")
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


def analizar(pagina, motor, tmp_path):
    c = Contexto(pagina, adaptador_para(pagina), motor, "vigilar", "prueba")
    agente = Agente(c, freno=tmp_path / "DETENER")
    tarea = agente.ejecutar("analiza el curso")
    return tarea, agente.informe(tarea)


@pytest.mark.parametrize(
    "url, esperado",
    [
        (URL, ("introduction-to-linux-lfs101", "linux-philosophy-and-concepts", "knowledge-check")),
        ("https://x.example/course/sql/learn/lecture/7", ("sql", "lecture", "7")),
        ("https://x.example/courses/introduction-to-linux-lfs101", None),
        ("https://x.example/cursos/categoria/redes", None),
        ("https://x.example/blog/learn/linux", None),
    ],
)
def test_ruta(url, esperado):
    ruta = ruta_de_aula(url)
    assert (ruta[:3] if ruta else None) == esperado


def test_nombre_desde_la_direccion():
    assert desde_slug("introduction-to-linux-lfs101") == "Introduction to Linux (LFS101)"


@pytest.mark.parametrize("url", [URL, "https://otra.example/learn/course/curso-de-redes/capa/quiz"])
def test_reconoce_sin_titulo_principal(abrir, url):
    info = adaptador_para(abrir(SIN_MENU, url)).get_course_info()
    assert info.actividad.tipo == "cuestionario" and info.actividad.requiere_persona
    assert info.url == ruta_de_aula(url)[3] and info.progreso is None
    assert "lista de capitulos" in info.faltantes


def test_capitulos_actividad_y_avance(abrir):
    info = adaptador_para(abrir(CON_MENU)).get_course_info()
    assert (info.codigo, info.nombre) == ("LFS101", "Introduction to Linux (LFS101)")
    assert info.capitulo == "Linux Philosophy and Concepts"
    assert info.actividad.titulo == "Chapter 2 Quiz"
    assert [m.titulo for m in info.modulos] == [
        "The Linux Foundation",
        "Linux Philosophy and Concepts",
        "Linux Basics and System Startup",
    ]
    assert [m.completada for m in info.modulos] == [True, None, False]
    assert info.progreso == 12.0 and info.faltantes == []


def test_resultado_parcial_y_completo_sin_duplicar_ni_borrar(abrir, motor, tmp_path):
    publico = abrir(
        "<h1>Introduction to Linux (LFS101)</h1><article>Chapter 2. Linux Philosophy and Concepts"
        '</article><meta name="description" content="Publica">',
        "https://training.linuxfoundation.org/training/introduction-to-linux/",
    )
    with Session(motor) as s:
        guardar(s, "Linux Foundation", adaptador_para(publico).get_course_info())

    tarea, informe = analizar(abrir(CON_MENU), motor, tmp_path)
    assert tarea.estado == "terminada" and "la haces tu" in informe
    tarea, informe = analizar(abrir(SIN_MENU), motor, tmp_path)
    assert tarea.estado == "parcial" and "Lectura parcial" in informe

    with Session(motor) as s:
        curso = s.scalars(select(Curso)).one()
        assert (curso.progreso, curso.descripcion, len(curso.modulos)) == (12.0, "Publica", 3)
        actual = s.get(ActividadActual, curso.id)
        assert actual.tipo == "cuestionario"


def test_progreso_se_actualiza(abrir, motor, tmp_path):
    analizar(abrir(CON_MENU), motor, tmp_path)
    analizar(abrir(CON_MENU.replace('valuenow="12"', 'valuenow="20"')), motor, tmp_path)
    with Session(motor) as s:
        assert s.scalars(select(Curso)).one().progreso == 20.0


@pytest.mark.parametrize(
    "url",
    ["https://otra.example/perfil", "https://trainingportal.linuxfoundation.org/account"],
)
def test_pagina_no_reconocida_falla(abrir, motor, tmp_path, url):
    tarea, _ = analizar(abrir("<h2>Mi cuenta</h2>", url), motor, tmp_path)
    assert tarea.estado == "fallida"
    with Session(motor) as s:
        assert s.scalars(select(Curso)).all() == []


def test_espera_contenido_dinamico(abrir):
    cuerpo = CON_MENU.split("</title>")[1]
    pagina = abrir(
        f"<body><div id=app></div><template id=t>{cuerpo}</template><script>"
        "setTimeout(() => app.append(t.content.cloneNode(true)), 400)</script>"
    )
    asistente.esperar_contenido(pagina)
    assert len(adaptador_para(pagina).get_course_info().modulos) == 3


def test_copia_incluye_componentes_y_omite_respuestas(abrir):
    pagina = abrir(CON_MENU + "<div id=c></div><iframe srcdoc='<p>Dentro del marco</p>'></iframe>")
    pagina.evaluate("c.attachShadow({mode:'open'}).innerHTML = '<h3>En componente</h3>'")
    pagina.wait_for_timeout(300)
    html = pagina.evaluate(asistente.LIMPIAR)
    assert "En componente" in html and "Dentro del marco" in html
    assert "Pregunta privada" not in html


def test_migas_y_marcas_anidadas_no_confunden(abrir):
    migas = "<ol><li>Introduction to Linux (LFS101)</li><li>Linux Philosophy and Concepts</li></ol>"
    html = migas + CON_MENU.replace(
        "<li>Introduction</li>", '<li><span aria-label="Completed"></span>Introduction</li>'
    )
    modulos = adaptador_para(abrir(html)).get_course_info().modulos
    assert len(modulos) == 3 and modulos[1].completada is None


def test_copia_de_diagnostico_solo_si_se_pide(tmp_path, monkeypatch):
    import json

    from fastapi.testclient import TestClient

    from backend import config
    from backend.core import politicas
    from backend.main import crear_app

    app = crear_app(f"sqlite:///{(tmp_path / 'i.db').as_posix()}")
    monkeypatch.setattr(config, "RAIZ", tmp_path)
    cabeceras = {"Origin": "chrome-extension://abc", "X-CertiAgent": "extension"}
    with TestClient(app, base_url="http://127.0.0.1") as api:
        datos = {"url": URL, "html": SIN_MENU}
        api.post("/importar", json=datos, headers=cabeceras)
        assert not (tmp_path / "logs" / "capturas").exists()
        con_copia = {**datos, "diagnostico": True}
        r = api.post("/importar", json=con_copia, headers=cabeceras)
        assert "sin autorizacion" in r.json()["informe"]
        assert not (tmp_path / "logs" / "capturas").exists()
        (tmp_path / "permisos.json").write_text(
            json.dumps([{"curso": URL, "autorizado_por": "prueba", "fecha": "2026-12-26"}]), "utf-8"
        )
        monkeypatch.setattr(politicas, "AUTORIZACIONES", tmp_path / "permisos.json")
        api.post("/importar", json=con_copia, headers=cabeceras)
        assert len(list((tmp_path / "logs" / "capturas").glob("*-extension.html"))) == 1
    app.state.motor.dispose()


def test_api_actividad_actual(tmp_path, abrir):
    from fastapi.testclient import TestClient

    from backend.main import crear_app

    app = crear_app(f"sqlite:///{(tmp_path / 'c.db').as_posix()}")
    with Session(app.state.motor) as s:
        guardar(s, "Linux Foundation", adaptador_para(abrir(CON_MENU)).get_course_info())
    with TestClient(app, base_url="http://127.0.0.1") as api:
        assert api.get("/cursos/1/actividad").json()["actividad"] == "Chapter 2 Quiz"
        assert api.get("/cursos/9/actividad").status_code == 404
    app.state.motor.dispose()


def capitulo(nombre, lecciones="", extra=""):
    return (
        f'<div class="cap"><div class="cab"><span class="ico"></span><span>{nombre}</span>'
        f'{extra}</div><div class="hijos">{lecciones}</div></div>'
    )


def leccion(nombre, extra=""):
    return f'<div class="lec"><span>{nombre}</span>{extra}</div>'


# Menu hecho solo con bloques div, con contadores y lecciones anidadas
MENU_DIV = (
    "<title>Introduction to Linux (LFS101)</title><div id=menu>"
    + capitulo("1. The Linux Foundation", extra="<span>3/3</span>")
    + capitulo(
        "2. Linux Philosophy and Concepts",
        leccion("Introduction", '<i aria-label="Completed"></i>')
        + leccion("Lab 2.1")
        + leccion("Knowledge Check", "<b>0%</b>"),
        '<div role="progressbar" aria-valuenow="33"></div>',
    )
    + capitulo("3. Linux Basics and System Startup")
    + "</div>"
)


def test_menu_de_bloques_con_lecciones_e_indicadores(abrir):
    info = adaptador_para(abrir(MENU_DIV)).get_course_info()
    uno, dos, tres = info.modulos
    assert info.capitulo == dos.titulo and not any("capitulo " in f for f in info.faltantes)
    assert [m.indicador for m in info.modulos] == ["3/3", "33", None]
    assert uno.completada is None and dos.completada is None and tres.lecciones == []
    assert [(x.titulo, x.completada, x.indicador) for x in dos.lecciones] == [
        ("Introduction", True, None),
        ("Lab 2.1", None, None),
        ("Knowledge Check", None, "0%"),
    ]
    assert dos.lecciones[1].requiere_persona


def test_lecciones_se_guardan_sin_duplicar_ni_borrar(abrir, motor, tmp_path):
    analizar(abrir(MENU_DIV), motor, tmp_path)
    plegado = MENU_DIV.replace(leccion("Lab 2.1"), "")
    _, informe = analizar(abrir(plegado), motor, tmp_path)
    assert "Knowledge Check" in informe
    with Session(motor) as s:
        modulo = s.scalars(select(Curso)).one().modulos[1]
        assert len(modulo.lecciones) == 3 and modulo.indicador == "33"


@pytest.mark.parametrize(
    "html, esperado",
    [
        ("<p>40% Complete</p>", 40.0),
        ("<p>40% complete</p><p>10% complete</p>", None),
        ("<p>Aprueba con 70%</p>", None),
    ],
)
def test_porcentaje_escrito(abrir, html, esperado):
    assert adaptador_para(abrir(html)).get_progress() == esperado


def test_pistas_cuando_no_hay_indice(abrir, motor, tmp_path):
    html = (
        "<h2>Linux Philosophy and Concepts</h2>"
        '<div data-certiagent="marco-externo" data-origen="https://otro.example/x"></div>'
    )
    _, informe = analizar(abrir(html), motor, tmp_path)
    assert "aparece 1" in informe and "otro.example" in informe


def test_rotulo_de_estado_antes_del_nombre(abrir):
    """El rotulo no sustituye al nombre ni junta todas las lecciones en una."""
    leccion = "<li><span class=sr>Lesson complete</span><a>{}</a></li>"
    menu = (
        "<title>Portal</title><ul><li>The Linux Foundation<ul></ul></li>"
        "<li>Linux Philosophy and Concepts<ul>"
        + "".join(leccion.format(n) for n in ("Introduction", "Core Concepts", "Knowledge Check"))
        + "</ul></li><li>Linux Basics and System Startup</li></ul>"
    )
    info = adaptador_para(abrir(menu)).get_course_info()
    actual = next(m for m in info.modulos if m.titulo == "Linux Philosophy and Concepts")
    assert [x.titulo for x in actual.lecciones] == [
        "Introduction",
        "Core Concepts",
        "Knowledge Check",
    ]
    assert all(x.completada is None for x in actual.lecciones)


def test_video_solo_si_hay_reproductor(abrir):
    url = CURSO + "/linux-philosophy-and-concepts/core-concepts"
    sin = adaptador_para(abrir("<h2>Core Concepts</h2>", url)).get_course_info()
    con = adaptador_para(abrir("<h2>Core Concepts</h2><video></video>", url)).get_course_info()
    assert (sin.actividad.tipo, con.actividad.tipo) == ("sin_clasificar", "video")
