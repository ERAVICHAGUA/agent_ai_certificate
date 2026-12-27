import pytest
from fastapi.testclient import TestClient

from backend.main import crear_app

CURSO = {
    "plataforma": "Plataforma de prueba",
    "nombre": "Curso de ejemplo",
    "url": "https://example.com/curso",
    "categoria": "Linux",
}


@pytest.fixture
def cliente(tmp_path):
    app = crear_app(f"sqlite:///{(tmp_path / 'prueba.db').as_posix()}")
    with TestClient(app, base_url="http://127.0.0.1") as c:
        yield c
    app.state.motor.dispose()


def test_salud(cliente):
    assert cliente.get("/salud").json() == {"estado": "ok", "presupuesto_cero": True}


def test_registrar_y_filtrar(cliente):
    assert cliente.post("/cursos", json=CURSO).status_code == 201
    assert len(cliente.get("/cursos", params={"categoria": "Linux"}).json()) == 1
    assert cliente.get("/cursos", params={"categoria": "Redes"}).json() == []


def test_no_duplica_url(cliente):
    cliente.post("/cursos", json=CURSO)
    assert cliente.post("/cursos", json=CURSO).status_code == 409


@pytest.mark.parametrize(
    "precios, fecha, gratis",
    [
        ((0, 0, 0), "2026-12-24", True),
        ((0, 0, 99), "2026-12-24", False),
        ((0, 0, None), "2026-12-24", False),
        ((0, 0, 0), None, False),
    ],
)
def test_gratis_solo_si_esta_verificado(cliente, precios, fecha, gratis):
    claves = ("precio_curso", "precio_examen", "precio_certificado")
    datos = CURSO | dict(zip(claves, precios, strict=True)) | {"fecha_verificacion": fecha}
    assert cliente.post("/cursos", json=datos).json()["totalmente_gratis"] is gratis


def test_rechaza_url_no_web(cliente):
    assert cliente.post("/cursos", json=CURSO | {"url": "file:///C:/secreto"}).status_code == 422


def test_rechaza_otro_host(cliente):
    assert cliente.get("/salud", headers={"host": "atacante.example"}).status_code == 400


def test_modulos_de_un_curso(cliente):
    curso = cliente.post("/cursos", json=CURSO).json()
    assert cliente.get(f"/cursos/{curso['id']}/modulos").json() == []
    assert cliente.get("/cursos/999/modulos").status_code == 404
