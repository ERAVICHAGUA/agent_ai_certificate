"""Estudio de lecciones cortas, ordenes compuestas y registro de diagnostico (0.6.2)."""

import json

import pytest

from backend.agent.ciclo import Ciclo
from backend.agent.intenciones import Estudio, Meta, estudios, metas
from backend.agent.observacion import Elemento, Observacion, TextoMarco
from backend.api.panel import clave_curso
from backend.database.conexion import Base, crear_motor
from backend.ia.ollama import ProveedorOllama
from backend.services.estudio import estudiar, hay_leccion, origen_del_texto
from tests.ollama_falso import Falso

CORTA = (
    "Direcciones IP\nUna direccion IP identifica a cada equipo dentro de una red.\n"
    "El router usa la direccion de destino para decidir por donde enviar cada paquete."
)
URL = "http://127.0.0.1:8010/leccion2.html"


@pytest.fixture
def motor(tmp_path):
    motor = crear_motor(f"sqlite:///{tmp_path}/e.db")
    Base.metadata.create_all(motor)
    return motor


@pytest.fixture
def ia():
    falso = Falso()
    yield ProveedorOllama(falso.url, "qwen3:1.7b"), falso.pedidos
    falso.shutdown()
    falso.server_close()


def leccion(**extra):
    datos = {"url": URL, "titulo": "Direcciones IP", "encabezados": ["Direcciones IP"]}
    return Observacion(**datos | {"texto": CORTA} | extra)


def pedir(motor, ia, pedido, o, marcos=()):
    registro: dict = {}
    respuesta = estudiar(
        motor, ia, pedido, "", "c", None, o, list(marcos), lambda _: None, registro
    )
    return respuesta, registro


def test_una_leccion_de_dos_frases_es_suficiente():
    assert len(CORTA) < 300 and hay_leccion(CORTA, ["Direcciones IP"])
    assert not hay_leccion("Direcciones IP\nGuia del curso", ["Direcciones IP"])


def test_la_barra_de_avance_no_cuenta_como_leccion():
    o = leccion(texto="Progreso del curso: 25 % completado", marcos=["https://m.test"])
    assert origen_del_texto(o, []) == ("", "ninguno")


def test_usa_un_marco_corto_si_la_pagina_no_trae_nada():
    o = leccion(texto="Que es una red", marcos=["https://m.test"])
    marco = TextoMarco(origen="https://m.test", texto=CORTA)
    assert origen_del_texto(o, [marco]) == (CORTA, "marco https://m.test")


@pytest.mark.parametrize(
    "pedido",
    [
        Estudio("resumir"),
        Estudio("explicar", ejemplos=True),
        Estudio("preguntas", cantidad=5),
    ],
)
def test_envia_la_leccion_corta_al_modelo_y_lo_anota(motor, ia, pedido):
    proveedor, pedidos = ia
    respuesta, registro = pedir(motor, proveedor, pedido, leccion())
    assert "SIMULAD" in respuesta
    assert registro["origen"] == "pagina" and registro["enviado_al_modelo"] is True
    assert registro["caracteres_usados"] == len(CORTA)
    assert registro["caracteres_enviados"] == len(pedidos[-1]["messages"][1]["content"])
    assert "identifica" not in json.dumps(registro)  # el registro no guarda el texto


def test_cinco_preguntas_se_exigen_en_el_esquema(motor, ia):
    proveedor, pedidos = ia
    respuesta, _ = pedir(motor, proveedor, Estudio("preguntas", cantidad=5), leccion())
    lista = pedidos[-1]["format"]["properties"]["preguntas"]
    assert lista["minItems"] == lista["maxItems"] == 5
    assert "5. respuesta 5" in respuesta


def test_los_ejemplos_se_marcan_como_inventados(motor, ia):
    respuesta, _ = pedir(motor, ia[0], Estudio("explicar", ejemplos=True), leccion())
    assert "los inventa el modelo" in respuesta


@pytest.mark.parametrize(
    "frase, esperado",
    [
        ("Explícame esta lección con ejemplos", [Estudio("explicar", ejemplos=True)]),
        ("Hazme cinco preguntas de práctica", [Estudio("preguntas", cantidad=5)]),
        ("dame 3 preguntas sobre esta leccion", [Estudio("preguntas", cantidad=3)]),
        ("Abre la lección Direcciones IP y explica su contenido", [Estudio("explicar")]),
        (
            "resume esta leccion y hazme preguntas de practica",
            [Estudio("resumir"), Estudio("preguntas")],
        ),
        ("explica que es TCP y UDP", [Estudio("explicar", tema="tcp y udp")]),
    ],
)
def test_pedidos_de_estudio(frase, esperado):
    assert estudios(frase) == esperado


@pytest.mark.parametrize(
    "frase, objetivo",
    [
        ("abre la leccion TCP y UDP", "tcp y udp"),
        ("abre la leccion TCP y UDP y resume su contenido", "tcp y udp"),
        ("Abre la lección Sesiones gráficas y resume su contenido", "sesiones graficas"),
    ],
)
def test_nombre_de_leccion_en_una_orden_compuesta(frase, objetivo):
    assert metas(frase) == [Meta("navegar", objetivo)]


def test_el_menu_del_curso_es_el_menu():
    frase = "Abre el menú Lessons del curso y pregunta lo que necesites."
    assert metas(frase) == [Meta("expandir", "menu")]


def test_menu_abierto_no_deja_la_tarea_incompleta():
    abierto = Elemento(ref=0, tipo="desplegable", nombre="Lessons", expandido=True)
    ciclo = Ciclo([Meta("expandir", "menu")], "navegar", "")
    assert ciclo.siguiente(Observacion(url=URL, elementos=[abierto])) is None
    assert ciclo.incompleta is False and "Ya estaba abierto" in ciclo.avisos[0]


def test_una_conversacion_por_curso_de_ensayo():
    assert clave_curso(URL) == clave_curso("http://127.0.0.1:8010/leccion4.html")
    assert clave_curso("https://otro.test/a/b") == "https://otro.test/a/b"
