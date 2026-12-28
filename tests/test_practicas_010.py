"""Práctica abierta: resolución, evidencia, reanudación y política (sin portal real)."""

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.agent import practicas
from backend.agent.observacion import Observacion
from backend.main import crear_app
from backend.models.tablas import EjecucionAgente, Memoria
from tests.test_autonomia import CABECERAS, Elige, base, motor_de, practica  # noqa: F401


def modo_practica(m, o):
    m.e.update(modo="practica", documento_practica=o.documento,
               inventario_practica=[practicas.clave(o, x) for x in o.ejercicios])


def test_practica_abierta_no_navega_y_muestra_evidencia(base):  # noqa: F811
    o = practica()
    m = motor_de(base, o, Elige())
    modo_practica(m, o)
    accion, estado = m.paso(o, [])
    assert estado == "en_curso" and accion["tipo"] == "responder"
    assert accion["documento"] == o.documento and accion["opcion"] == "A"
    despues = practica("Correcto")
    m.verificar(True, "", despues)
    assert m.paso(despues, []) == (None, "terminada")
    assert list(m.e["actividades"]) == [o.url]
    assert next(iter(m.e["ejercicios"].values()))["resultados"] == [
        {"opcion": "A", "estado": "correcto", "evidencia": "Correcto"}
    ]


@pytest.mark.parametrize("situacion", ["anterior", "otro", "ambiguo", "recarga"])
def test_no_acredita_feedback_sin_evidencia_nueva(base, situacion):  # noqa: F811
    o = practica("Incorrecto")
    m = motor_de(base, o, Elige())
    modo_practica(m, o)
    accion, _ = m.paso(o, [])
    assert accion["tipo"] == "responder"
    despues = practica(
        "no es correcto" if situacion == "ambiguo" else "Correcto",
        revision=1 if situacion == "anterior" else 2,
        seleccion="2" if situacion == "otro" else "1",
    )
    if situacion == "recarga":
        despues.documento = "otro"
    m.verificar(True, "", despues)
    assert m.paso(despues, []) == (None, "terminada_con_pendientes")
    assert next(iter(m.e["ejercicios"].values()))["estado"] == "sin_verificar"


def test_preguntas_homonimas_tienen_identidad_distinta(base):  # noqa: F811
    o = practica()
    otro = o.ejercicios[0].model_copy(update={"identidad": "f2", "posicion": 1})
    o.ejercicios.append(otro)
    m = motor_de(base, o, Elige())
    modo_practica(m, o)
    a, _ = m.paso(o, [])
    o.ejercicios[0].seleccionada = "1"
    o.ejercicios[0].revision_resultado = 1
    o.ejercicios[0].resultado = "Correcto"
    m.verificar(True, "", o)
    b, _ = m.paso(o, [])
    assert a["ejercicio"] != b["ejercicio"] and b["formulario"] == "f2"


def enviar(api, ruta, o, **mas):
    return api.post(ruta, headers=CABECERAS, json={
        "url": o.url, "observacion": o.model_dump(), **mas
    })


def test_portales_y_evaluaciones_no_autorizan_responder(tmp_path, monkeypatch):
    def no_llamar():
        pytest.fail("No debe consultar el modelo para una actividad no autorizada")

    monkeypatch.setattr("backend.api.agente._modelo", no_llamar)
    api = TestClient(crear_app(f"sqlite:///{tmp_path / 'm.db'}"), base_url="http://127.0.0.1")
    for url in ("https://trainingportal.linuxfoundation.org/learn/course/x/y/z",
                "https://platzi.com/cursos/x/quiz", "https://www.coursera.org/learn/x"):
        o = practica()
        o.url = url
        r = enviar(api, "/agente/iniciar", o, objetivo="practica", modo="practica")
        assert r.status_code == 403
    o = practica(titulo="Practice exam")
    r = enviar(api, "/agente/iniciar", o, objetivo="practica", modo="practica")
    assert r.status_code == 403
    with Session(api.app.state.motor) as s:
        assert not s.scalars(select(EjecucionAgente)).all()


def test_pausa_reanuda_y_verifica_orden_sin_reenviarla(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.api.agente._modelo", Elige)
    api = TestClient(crear_app(f"sqlite:///{tmp_path / 'm.db'}"), base_url="http://127.0.0.1")
    o = practica()
    inicio = enviar(api, "/agente/iniciar", o, objetivo="practica", modo="practica").json()
    ident = inicio["id"]
    assert inicio["accion"]["tipo"] == "responder"
    assert api.post(f"/agente/{ident}/pausar", headers=CABECERAS).status_code == 200
    fin = enviar(api, f"/agente/{ident}/reanudar", practica("Correcto")).json()
    assert fin["estado"] == "terminada" and fin["accion"] is None
    assert fin["ejercicios"][0]["intentos"] == 1
    assert fin["cobertura"]["practicas_resueltas"] == 1


def test_sin_resultado_al_reanudar_no_reenvia(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.api.agente._modelo", Elige)
    api = TestClient(crear_app(f"sqlite:///{tmp_path / 'm.db'}"), base_url="http://127.0.0.1")
    o = practica()
    inicio = enviar(api, "/agente/iniciar", o, objetivo="practica", modo="practica").json()
    ident = inicio["id"]
    assert api.post(f"/agente/{ident}/pausar", headers=CABECERAS).status_code == 200
    fin = enviar(api, f"/agente/{ident}/reanudar", o).json()
    assert fin["estado"] == "terminada_con_pendientes" and fin["accion"] is None
    assert fin["ejercicios"][0]["estado"] == "sin_verificar"


def test_chromium_practica_existente_de_principio_a_fin(tmp_path, monkeypatch):
    """Ejecuta JS real, corre API y SQLite. Modelo simulado: no es benchmark de Qwen."""
    from playwright.sync_api import sync_playwright

    ia = Elige()
    monkeypatch.setattr("backend.api.agente._modelo", lambda: ia)
    api = TestClient(crear_app(f"sqlite:///{tmp_path / 'm.db'}"), base_url="http://127.0.0.1")
    url = "http://127.0.0.1:8010/academia/practica.html"
    raiz = Path("demo").resolve()
    observador = Path("extension/observador.js").read_text("utf-8")
    actuador = Path("extension/actuador.js").read_text("utf-8")
    visitas = []

    def servir(route):
        from urllib.parse import urlsplit
        camino = raiz / urlsplit(route.request.url).path.lstrip("/")
        if camino.is_file():
            route.fulfill(path=camino)
        else:
            route.abort()

    with sync_playwright() as pw:
        ruta = os.environ.get("CERTIAGENT_TEST_CHROMIUM")
        opciones = {"executable_path": ruta, "args": ["--no-sandbox"]} if ruta else {}
        navegador = pw.chromium.launch(**opciones)
        p = navegador.new_page()
        p.route("**/*", servir)
        p.on("framenavigated", lambda f: visitas.append(f.url))
        p.goto(url)

        def observar():
            return Observacion.model_validate(p.evaluate(observador + "\nobservar()"))

        o = observar()
        assert len(o.ejercicios) == 2 and practicas.elegible(o)
        inicio = enviar(api, "/agente/iniciar", o, objetivo="practica", modo="practica")
        assert inicio.status_code == 200, inicio.text
        t = inicio.json()
        ident = t["id"]
        movimientos = []
        for _ in range(5):
            if not (a := t["accion"]):
                break
            assert a["tipo"] == "responder"
            r = p.evaluate("(a) => {" + actuador + "\nreturn actuar(a);}", a)
            assert r["hecho"], r
            movimientos.append(a["opcion"])
            ultima = a
            o = observar()
            t = enviar(api, f"/agente/{ident}/paso", o, orden=t["orden"], **r).json()
        assert t["estado"] == "terminada", t
        assert movimientos == ["Switch", "Router", "La direccion IP"]
        assert t["cobertura"]["practicas_resueltas"] == 2
        assert [e["intentos"] for e in t["ejercicios"]] == [2, 1]
        assert p.locator("form [role=status]").all_inner_texts() == ["Correcto", "Correcto"]
        assert visitas == [url]
        assert len(ia.pedidos) == 3
        assert all("data-correcta" not in texto for texto in ia.pedidos)
        with Session(api.app.state.motor) as s:
            assert len(s.scalars(select(Memoria).where(Memoria.tipo == "resultado")).all()) == 3
        # La página que realmente mostró el resultado es también la que rechazará una orden vieja.
        rechazo = p.evaluate("(a) => {" + actuador + "\nreturn actuar(a);}", ultima)
        assert not rechazo["hecho"]
        navegador.close()

def test_no_reenvia_resultado_previo(base):  # noqa: F811
    o = practica("Correcto")
    ia = Elige()
    m = motor_de(base, o, ia)
    modo_practica(m, o)
    assert m.paso(o, []) == (None, "terminada")
    assert not ia.pedidos
    assert next(iter(m.e["ejercicios"].values()))["estado"] == "resultado_previo"


def test_memoria_fts_solo_material_relevante_del_curso(tmp_path):
    from backend.agent import memoria

    app = crear_app(f"sqlite:///{tmp_path / 'm.db'}")
    with Session(app.state.motor) as s:
        memoria.guardar(s, "leccion", "local", "redes", "a", "Un router conecta redes.")
        memoria.guardar(s, "leccion", "local", "otro", "b", "Router de otro curso.")
        memoria.guardar(s, "leccion", "local", "redes", "c", "Las plantas hacen fotosíntesis.")
        assert memoria.recuperar(s, "redes", "router") == "Un router conecta redes."
        assert memoria.recuperar(s, "redes", "montaña") == ""
