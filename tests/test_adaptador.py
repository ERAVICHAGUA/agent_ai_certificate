"""Adaptador y persistencia con paginas simuladas. No prueban la plataforma real."""

from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.adapters.base import clasificar
from backend.adapters.linux_foundation import LinuxFoundationAdapter
from backend.browser import asistente
from backend.browser.motor import Navegador
from backend.database.conexion import Base, crear_motor
from backend.models.tablas import Curso
from backend.services.cursos import guardar

SIMULADA = (Path(__file__).parent / "paginas" / "lf_publica.html").read_text("utf-8")
URL = "https://training.linuxfoundation.org/training/introduction-to-linux/"


@pytest.fixture(scope="module")
def navegador(tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("adaptador")
    with Navegador(set(), perfil=carpeta / "perfil", carpeta=carpeta, visible=False) as n:
        yield n


@pytest.fixture
def pagina(navegador):
    p = navegador._contexto.new_page()
    # La peticion se responde en local: no sale a internet
    p.route("**/*", lambda r: r.fulfill(body=SIMULADA, content_type="text/html; charset=utf-8"))
    p.goto(URL + "?sesion=privada")
    yield p
    p.close()


@pytest.fixture
def motor(tmp_path):
    m = crear_motor(f"sqlite:///{(tmp_path / 'p.db').as_posix()}")
    Base.metadata.create_all(m)
    yield m
    m.dispose()


@pytest.mark.parametrize(
    "url, esperado",
    [
        (URL, True),
        ("https://trainingportal.linuxfoundation.org/learn/dashboard", True),
        ("https://linux.thoughtindustries.com/learn/course/x", True),
        ("https://training.linuxfoundation.org/certification/verify/", False),
        ("http://training.linuxfoundation.org/", False),
        ("https://training.linuxfoundation.org.atacante.net/", False),
    ],
)
def test_detecta_la_plataforma(url, esperado):
    assert LinuxFoundationAdapter.detect_platform(url) is esperado


def test_lee_curso_y_capitulos(pagina):
    info = LinuxFoundationAdapter(pagina).get_course_info()
    assert (info.codigo, info.precio_curso, info.progreso) == ("LFS101", 0.0, None)
    assert info.url == URL
    assert [m.titulo for m in info.modulos][:2] == ["Welcome!", "Chapter 1. The Linux Foundation"]
    assert len(info.modulos) == 3


def test_acciones_insignia_y_materiales(pagina):
    a = LinuxFoundationAdapter(pagina)
    reglas = {x["texto"]: x["regla"] for x in a.get_available_actions()}
    assert reglas["Enroll Today"] == "con_confirmacion"
    assert reglas["Start Final Exam"] == "de_la_persona"
    assert a.get_badge_information()["ofrece_insignia"]
    assert a.get_learning_materials()[0]["url"].endswith("material.pdf")
    assert a.get_certificate_status() == "sin_dato"


@pytest.mark.parametrize(
    "html, esperado",
    [
        ('<div role="progressbar" aria-valuenow="40"></div>', 40.0),
        ('<progress value="0.5"></progress>', 50.0),
        ('<progress value="3" max="12"></progress>', 25.0),
        ('<progress value="1"></progress><progress value="0"></progress>', None),
        ('<div role="progressbar" aria-valuenow="x"></div>', None),
    ],
)
def test_progreso(pagina, html, esperado):
    pagina.set_content(html)
    assert LinuxFoundationAdapter(pagina).get_progress() == esperado


def test_pagina_de_acceso_no_es_curso(pagina):
    pagina.set_content('<h1>Sign in</h1><input type="password">')
    assert LinuxFoundationAdapter(pagina).get_course_info() is None


@pytest.mark.parametrize(
    "titulo, tipo, persona",
    [
        ("Chapter 9. Processes", "lectura", False),
        ("Final Exam", "evaluacion_final", True),
        ("Knowledge Check 2.1", "cuestionario", True),
        ("Lab 3.1", "laboratorio", True),
        ("Video: el arranque", "video", False),
        ("Algo desconocido", "sin_clasificar", True),
    ],
)
def test_clasifica(titulo, tipo, persona):
    a = clasificar(titulo)
    assert (a.tipo, a.requiere_persona) == (tipo, persona)


def test_guarda_sin_duplicar_ni_borrar(pagina, motor):
    info = LinuxFoundationAdapter(pagina).get_course_info()
    with Session(motor) as s:
        guardar(s, "Linux Foundation", info)
        info.url, info.modulos, info.precio_curso = (
            "https://linux.thoughtindustries.com/x",
            [],
            None,
        )
        info.progreso = 10.0
        guardar(s, "Linux Foundation", info)
        curso = s.scalars(select(Curso)).one()
        assert (curso.progreso, curso.precio_curso, len(curso.modulos)) == (10.0, 0.0, 3)


def test_captura_sin_datos_sensibles(pagina):
    html = pagina.evaluate(asistente.LIMPIAR)
    for secreto in ("secreto-escrito", "oculto", "token=abc", "alumno@ejemplo.com"):
        assert secreto not in html
    assert "Chapter 1." in html


def test_asistente_respeta_la_parada(monkeypatch, tmp_path, motor):
    (tmp_path / "DETENER").touch()
    monkeypatch.setattr(asistente, "FRENO", tmp_path / "DETENER")
    assert "Parada" in asistente.analizar(None, motor)


def test_leer_la_pestana_abierta(navegador, pagina, motor, monkeypatch, tmp_path):
    monkeypatch.setattr(asistente, "FRENO", tmp_path / "DETENER")
    salida = asistente.analizar(navegador._contexto, motor)
    assert "Capitulos: 3" in salida and "Avance: sin dato" in salida
    with Session(motor) as s:
        assert s.scalars(select(Curso)).one().codigo == "LFS101"
