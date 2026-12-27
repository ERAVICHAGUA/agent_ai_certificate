"""CertiAgent Core: puerta de politicas, memoria, herramientas del modelo y ejecucion de fondo."""

import json
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.agent import autonomia, memoria
from backend.api import agente
from backend.core import ejecutores, politicas, razonamiento, recuerdos
from backend.database.conexion import Base, crear_motor
from backend.ia.proveedor import ErrorIA
from backend.main import crear_app
from backend.models import tablas  # noqa: F401
from scripts import revisar_almacenado, verificar_qwen
from tests.ollama_falso import Falso

LF = "https://trainingportal.linuxfoundation.org/learn/course/introduccion-lfs101"
CABECERAS = {"Origin": "chrome-extension://abc", "X-CertiAgent": "extension"}


@pytest.mark.parametrize(
    "url, accion, permitido",
    [
        (LF, "navegar", True),
        (LF, "abrir_pendiente", False),
        (LF, "guardar_contenido", False),
        (LF, "capturar", False),
        (LF, "playwright", False),
        (LF, "guardar_estructura", True),
        ("https://www.coursera.org/learn/x", "leer", False),
        ("https://certiprof.com/pages/x", "leer", False),
        ("https://www.udemy.com/course/x", "leer", False),
        ("https://training.linuxfoundation.org/certification/verify/", "leer", False),
        ("http://127.0.0.1:8010/curso", "abrir_pendiente", True),
        ("http://127.0.0.1:8000/docs", "leer", False),
    ],
)
def test_puerta_unica(url, accion, permitido):
    assert politicas.permite(url, accion) is permitido


def test_la_autorizacion_la_escribe_la_persona_y_vale_para_un_curso(tmp_path, monkeypatch):
    archivo = tmp_path / "autorizaciones.json"
    monkeypatch.setattr(politicas, "AUTORIZACIONES", archivo)
    archivo.write_text(
        json.dumps(
            [
                {"curso": LF, "autorizado_por": "titular del material", "fecha": "2026-12-26"},
                {"curso": "https://www.coursera.org/learn/x", "autorizado_por": "x",
                 "fecha": "2026-12-26"},
                {"curso": "https://platzi.com/", "autorizado_por": "x", "fecha": "2026-12-26"},
            ]
        ),
        "utf-8",
    )  # fmt: skip
    assert politicas.permite(f"{LF}/leccion-1", "guardar_contenido")
    assert not politicas.permite(f"{LF}-otro", "guardar_contenido")
    assert not politicas.permite(LF, "abrir_pendiente")  # solo guardar y capturar
    # un sitio que prohibe automatizar no se desbloquea, ni un sitio entero
    assert not politicas.permite("https://www.coursera.org/learn/x", "guardar_contenido")
    assert not politicas.permite("https://platzi.com/cursos/y", "guardar_contenido")


def test_fts5_busca_en_la_memoria_y_copia_la_base_antes(tmp_path):
    ruta = tmp_path / "m.db"
    motor = crear_motor(f"sqlite:///{ruta.as_posix()}")
    Base.metadata.create_all(motor)
    with Session(motor) as s:
        memoria.guardar(s, "error", "LF", "c", "u1", "Fallo al abrir el índice del capítulo")
        s.commit()
    recuerdos.preparar(motor)
    recuerdos.preparar(motor)  # la segunda vez no hace nada
    assert (tmp_path / "m.antes-0.9.db").is_file()
    with Session(motor) as s:
        memoria.guardar(s, "estrategia", "LF", "c", "u2", "Abrir primero el menu Lessons")
        s.commit()
        assert recuerdos.buscar(s, "indice capitulo")[0].startswith("error:")  # sin tildes
        assert "Lessons" in recuerdos.buscar(s, "menu lessons", plataforma="LF")[0]
        assert recuerdos.buscar(s, "menu lessons", plataforma="Platzi") == []
        assert recuerdos.buscar(s, '" OR (') == []
    motor.dispose()


class Fijo:
    def __init__(self, **respuesta):
        self.respuesta = respuesta

    def generar(self, sistema, usuario, formato, limite=None):
        self.pedido = usuario
        try:
            return formato(**self.respuesta)
        except ValueError as error:
            raise ErrorIA(str(error)) from error


def test_el_modelo_solo_usa_herramientas_ofrecidas_y_numeros_reales():
    base = dict(objetivo="o", herramientas=["abrir", "buscar_memoria"], actividades=["A", "B"],
                menus=[], ultimo="", recuerdos=[])  # fmt: skip
    t = razonamiento.decidir(Fijo(herramienta="abrir", numero=2, motivo="m"), **base)
    assert (t.herramienta, t.indice) == ("abrir", 1)
    for mala in (
        {"herramienta": "abrir", "numero": 3, "motivo": "m"},
        {"herramienta": "terminar", "motivo": "m"},
        {"herramienta": "ejecutar_codigo", "motivo": "m"},
    ):
        with pytest.raises(ErrorIA):
            razonamiento.decidir(Fijo(**mala), **base)


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(agente, "PARADA", tmp_path / "DETENER")
    app = crear_app(f"sqlite:///{(tmp_path / 'e.db').as_posix()}")
    with TestClient(app, base_url="http://127.0.0.1", headers=CABECERAS) as cliente:
        yield cliente
    app.state.motor.dispose()


def vista(**extra):
    url = "http://127.0.0.1:8010/curso"
    enlaces = [
        {"ref": i, "tipo": "enlace", "nombre": n, "href": f"{url}/{i}", "navegacion": True}
        for i, n in enumerate(("Uno", "Dos"), 1)
    ]
    return {
        "url": url,
        "observacion": {"url": url, "titulo": "Curso", "elementos": enlaces},
    } | extra


def test_decide_en_segundo_plano_y_no_repite_ordenes(api, monkeypatch):
    real = autonomia.Motor.paso

    def lento(self, *args):
        time.sleep(0.6)
        return real(self, *args)

    monkeypatch.setattr(autonomia.Motor, "paso", lento)
    monkeypatch.setattr(agente, "ESPERA", 0.05)
    r = api.post("/agente/iniciar", json=vista(objetivo="recorre el curso")).json()
    assert r["pensando"] and r["accion"] is None
    ruta = f"/agente/tareas/{r['id']}"
    for _ in range(100):
        estado = api.get(ruta).json()
        if not estado["pensando"]:
            break
        time.sleep(0.05)
    assert estado["accion"]["tipo"] == "navegar" and estado["orden"] == 1
    # una respuesta a una orden que ya no esta pendiente se ignora
    monkeypatch.setattr(agente, "ESPERA", 5)
    repetida = api.post(f"/agente/{r['id']}/paso", json=vista(orden=7)).json()
    assert repetida["orden"] == 1 and repetida["accion"] == estado["accion"]
    # interrumpida: se comprueba en la pagina; no llego a navegar, se cuenta como fallo
    despues = api.post(f"/agente/{r['id']}/paso", json=vista(orden=1, hecho=None)).json()
    assert despues["orden"] == 2
    assert any("no cambio a esa direccion" in e for e in despues["errores"])


def test_parada_de_emergencia_al_consultar(api, tmp_path):
    r = api.post("/agente/iniciar", json=vista(objetivo="recorre el curso")).json()
    (tmp_path / "DETENER").write_text("", "utf-8")
    estado = api.get(f"/agente/tareas/{r['id']}").json()
    assert estado["estado"] == "detenida" and estado["accion"] is None


def test_la_misma_accion_cuatro_veces_es_un_bucle():
    e = {"firmas": {}, "actividades": {}, "fallos": 0, "historial": [], "errores": []}
    m = autonomia.Motor.__new__(autonomia.Motor)
    m.e, m.guardar = e, lambda *_: None
    accion = {"tipo": "expandir", "destino": "u", "nombre": "Menu", "texto": "Abrir «Menu»"}
    assert [m._es_bucle(accion) for _ in range(4)] == [False, False, False, True]


def test_playwright_solo_donde_la_politica_lo_permite():
    class Pagina:
        url = LF

    with pytest.raises(PermissionError):
        ejecutores.EjecutorPlaywright(Pagina()).observar()
    with pytest.raises(NotImplementedError):
        ejecutores.EjecutorVisual().observar()


def test_revisar_lo_guardado_no_borra(tmp_path):
    motor = crear_motor(f"sqlite:///{(tmp_path / 'data' / 'certiagent.db').as_posix()}")
    Base.metadata.create_all(motor)
    with Session(motor) as s:
        memoria.guardar(s, "leccion", "LF", LF, "u", "texto de la leccion")
        memoria.guardar(s, "leccion", "Ensayo", "http://127.0.0.1:8010/", "u", "texto propio")
        s.commit()
    motor.dispose()
    antes = (tmp_path / "data" / "certiagent.db").read_bytes()
    lineas = revisar_almacenado.revisar(tmp_path)
    assert any(LF in x for x in lineas) and not any("8010" in x for x in lineas)
    assert (tmp_path / "data" / "certiagent.db").read_bytes() == antes


def test_el_nucleo_recorre_la_academia_con_el_ejecutor_de_playwright(tmp_path, monkeypatch):
    """El mismo recorrido de verificar.bat, con un modelo SIMULADO."""
    falso = Falso()
    monkeypatch.setenv("CERTIAGENT_IA", "ollama")
    monkeypatch.setenv("OLLAMA_URL", falso.url)
    monkeypatch.setattr(agente, "PARADA", agente.PARADA)
    monkeypatch.setattr(agente, "MATERIALES", agente.MATERIALES)
    try:
        r = verificar_qwen.academia(tmp_path)
    finally:
        falso.shutdown()
        falso.server_close()
    assert r["estado"] == "terminada_con_pendientes", r["errores"]
    assert "Correctos a la primera: 2" in r["informe"]
