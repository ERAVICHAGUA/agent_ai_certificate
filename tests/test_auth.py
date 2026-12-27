"""Gestor de autenticacion e importacion desde la extension, con datos simulados."""

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import Error
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.adapters import adaptador_para
from backend.agent.herramientas import Contexto
from backend.agent.motor import Agente
from backend.auth import gestor
from backend.browser.motor import Navegador
from backend.database.conexion import Base, crear_motor
from backend.main import crear_app
from backend.models.tablas import Curso

GOOGLE = "https://accounts.google.com/v3/signin/identifier"
LOGIN = '<h1>Sign in</h1><input type="password">'
CURSO = "<h1>Redes</h1><h3>Module 1: Capas</h3>"


@pytest.mark.parametrize(
    "url, texto, clave, esperado",
    [
        (GOOGLE, "Es posible que el navegador o la aplicación no sean seguros", False, None),
        (GOOGLE, "This browser or app may not be secure.", False, None),
        ("https://accounts.google.com/v3/signin/rejected", "", False, None),
        (GOOGLE, "Iniciar sesión", False, "requiere_login"),
        (
            "https://sso.linuxfoundation.org/login",
            "Invalid password",
            True,
            "credenciales_erroneas",
        ),
        (GOOGLE, "Verificación en dos pasos", False, "verificacion_persona"),
        ("https://escuela.example/curso", "Curso", True, "requiere_login"),
        ("https://escuela.example/curso", "Clase sobre 2-step verification", False, "listo"),
        ("https://escuela.example/blog", "browser may not be secure", False, "listo"),
    ],
)
def test_estado(url, texto, clave, esperado):
    assert gestor.clasificar_estado(url, texto, clave) == (esperado or "navegador_rechazado")


class Falso:
    def __init__(self, falla_canal=False):
        self.llamadas, self.falla_canal, self.chromium = [], falla_canal, self

    def launch_persistent_context(self, perfil, **opciones):
        if self.falla_canal and "channel" in opciones:
            raise Error("no instalado")
        self.llamadas.append((perfil, opciones))
        return "contexto"


def test_navegadores_sin_ocultar_automatizacion(tmp_path):
    pw = Falso()
    gestor.abrir_contexto(pw, "chrome", tmp_path)
    perfil, opciones = pw.llamadas[0]
    assert opciones == {"channel": "chrome", "headless": False}
    assert perfil.endswith("browser-profile-chrome")


def test_sin_chrome_usa_chromium(tmp_path):
    pw = Falso(falla_canal=True)
    assert gestor.abrir_contexto(pw, "chrome", tmp_path) == "contexto"
    assert pw.llamadas[0][0].endswith("browser-profile")


def test_navegador_desconocido(monkeypatch):
    monkeypatch.setenv("CERTIAGENT_NAVEGADOR", "otro")
    assert gestor.navegador_elegido() == "chromium"


@pytest.fixture(scope="module")
def navegador(tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("auth")
    with Navegador(set(), perfil=carpeta / "perfil", carpeta=carpeta, visible=False) as n:
        yield n


def test_tarea_se_pausa_en_el_acceso_y_sigue_despues(navegador, tmp_path):
    motor = crear_motor(f"sqlite:///{(tmp_path / 'a.db').as_posix()}")
    Base.metadata.create_all(motor)
    pagina = navegador._contexto.new_page()
    paginas = {"/login": LOGIN, "/curso": CURSO}
    pagina.route(
        "**/*",
        lambda r: r.fulfill(
            body=paginas["/" + r.request.url.rsplit("/", 1)[1]], content_type="text/html"
        ),
    )

    def agente():
        c = Contexto(pagina, adaptador_para(pagina), motor, "pedido", "prueba")
        return Agente(c, freno=tmp_path / "DETENER")

    pagina.goto("https://escuela.example/login")
    tarea = agente().ejecutar("analiza el curso")
    assert tarea.estado == "pausada" and "Inicia sesion" in tarea.mensaje
    assert all(p.estado == "pendiente" for p in tarea.pasos)
    pagina.goto("https://escuela.example/curso")
    final = agente().continuar(tarea.id)
    assert (final.estado, final.mensaje) == ("terminada", None)
    pagina.close()
    motor.dispose()


EXTENSION = {"Origin": "chrome-extension://abc", "X-CertiAgent": "extension"}


@pytest.fixture
def api(tmp_path):
    app = crear_app(f"sqlite:///{(tmp_path / 'i.db').as_posix()}")
    with TestClient(app, base_url="http://127.0.0.1") as cliente:
        yield cliente
    app.state.motor.dispose()


def test_importa_desde_la_extension(api):
    datos = {
        "url": "https://escuela.example/curso/redes",
        "html": CURSO + '<form hidden><input type="password"></form>',
    }
    respuesta = api.post("/importar", json=datos, headers=EXTENSION)
    assert respuesta.status_code == 200 and respuesta.json()["estado"] == "terminada"
    with Session(api.app.state.motor) as s:
        assert s.scalars(select(Curso)).one().nombre == "Redes"


@pytest.mark.parametrize(
    "cabeceras, url",
    [
        ({}, "https://escuela.example/curso"),
        ({**EXTENSION, "Origin": "https://atacante.example"}, "https://escuela.example/curso"),
        (EXTENSION, "https://www.udemy.com/course/x"),
    ],
)
def test_importacion_rechazada(api, cabeceras, url):
    respuesta = api.post("/importar", json={"url": url, "html": CURSO}, headers=cabeceras)
    assert respuesta.status_code == 403
