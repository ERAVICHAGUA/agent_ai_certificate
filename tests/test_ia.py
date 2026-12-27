"""IA local con un Ollama SIMULADO: no mide la calidad del modelo real."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.adapters.base import ESTADO_SUELTO
from backend.agent.planificador import NO_ENTENDI
from backend.ia import crear_ia
from backend.ia.analisis import elegir_capitulos, sugerir_tipos
from backend.ia.ollama import MAX_CARACTERES, ProveedorOllama
from backend.ia.planificador import Interpretacion, PlanificadorIA
from backend.ia.proveedor import ErrorIA
from backend.main import crear_app
from backend.services.cursos import guardar


def simulado(contenido=None, modelos=("qwen3:1.7b",), fallo=None, registro=None, **extra):
    def responder(peticion):
        if fallo:
            raise fallo("simulado", request=peticion)
        if peticion.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": m} for m in modelos]})
        if registro is not None:
            registro.append(json.loads(peticion.content))
        texto = contenido if isinstance(contenido, str) else json.dumps(contenido)
        return httpx.Response(200, json={"message": {"content": texto}, **extra})

    return ProveedorOllama("http://127.0.0.1:11434", "qwen3:1.7b", httpx.MockTransport(responder))


def pasos(plan):
    return [a.herramienta for a in plan.acciones]


def test_estado_del_modelo():
    assert simulado().estado().disponible
    assert "ollama pull" in simulado(modelos=()).estado().detalle
    assert not simulado(fallo=httpx.ConnectError).estado().disponible


def test_peticion_limitada_y_estructurada():
    registro = []
    simulado({"herramientas": []}, registro=registro).generar("s", "x" * 20_000, Interpretacion)
    cuerpo = registro[0]
    assert len(cuerpo["messages"][1]["content"]) == MAX_CARACTERES
    assert cuerpo["think"] is False and cuerpo["stream"] is False
    assert cuerpo["options"]["num_ctx"] == 4096 and "properties" in cuerpo["format"]


@pytest.mark.parametrize("url", ["http://192.168.1.5:11434", "https://ollama.example"])
def test_solo_en_este_equipo(url):
    with pytest.raises(ErrorIA, match="este equipo"):
        ProveedorOllama(url, "qwen3:1.7b").generar("s", "u", Interpretacion)


def test_sin_modelos_en_la_nube():
    with pytest.raises(ErrorIA, match="nube"):
        ProveedorOllama("http://127.0.0.1:11434", "qwen3:cloud").generar("s", "u", Interpretacion)


@pytest.mark.parametrize(
    "ia",
    [
        simulado("no es json"),
        simulado({"herramientas": ["click_element"]}),
        simulado({"herramientas": ["download_certificate"]}),
        simulado({"herramientas": []}, done_reason="length"),
        simulado(fallo=httpx.ReadTimeout),
        simulado(fallo=httpx.ConnectError),
    ],
)
def test_respuesta_invalida_o_ausente_usa_las_reglas(ia):
    plan = PlanificadorIA(ia).planear("analiza el curso")
    assert pasos(plan) == ["extract_course_information", "save_progress"]
    assert plan.mensaje.startswith("Sin IA")


def test_lenguaje_natural_y_orden_de_pasos():
    plan = PlanificadorIA(simulado({"herramientas": ["generate_summary"]})).planear(
        "que me queda pendiente de ver"
    )
    assert pasos(plan) == ["extract_course_information", "generate_summary"]
    assert "IA local" in plan.mensaje


def test_instruccion_ajena_y_avisos_fijos():
    ia = simulado({"herramientas": []})
    assert PlanificadorIA(ia).planear("pide una pizza").mensaje == NO_ENTENDI
    registro = []
    ia = simulado({"herramientas": ["generate_summary"]}, registro=registro)
    plan = PlanificadorIA(ia).planear("busca certificaciones gratuitas")
    assert not plan.acciones and not registro


def test_analisis_descarta_indices_inventados():
    tipos = {"actividades": [{"indice": 0, "tipo": "video"}, {"indice": 9, "tipo": "lectura"}]}
    assert sugerir_tipos(simulado(tipos), ["Intro"]) == [("Intro", "video")]
    assert elegir_capitulos(simulado({"indices": [1, 1, 7, -1]}), ["a", "b"]) == ["b"]


def test_ia_apagada_en_la_api(tmp_path):
    assert crear_ia() is None
    with TestClient(
        crear_app(f"sqlite:///{(tmp_path / 'a.db').as_posix()}"), base_url="http://127.0.0.1"
    ) as api:
        assert api.get("/ia/estado").json()["disponible"] is False
        datos = api.post("/ia/interpretar", json={"instruccion": "analiza el curso"}).json()
        assert datos["herramientas"][0] == "extract_course_information"


@pytest.mark.parametrize("texto", ["Lesson complete", "Completed", "Not started"])
def test_rotulos_de_estado(texto):
    assert ESTADO_SUELTO.match(texto)
    assert not ESTADO_SUELTO.match("Course Completion")


def test_limpia_rotulos_ya_guardados(tmp_path):
    from backend.adapters.base import InfoCurso, clasificar
    from backend.database.conexion import Base, crear_motor

    motor = crear_motor(f"sqlite:///{(tmp_path / 'b.db').as_posix()}")
    Base.metadata.create_all(motor)

    def info(leccion):
        capitulo = clasificar("Capitulo 1")
        capitulo.lecciones = [clasificar(leccion)]
        return InfoCurso("Curso", "https://x.example/c", modulos=[capitulo])

    with Session(motor) as s:
        guardar(s, "x", info("Lesson complete"))
        curso = guardar(s, "x", info("Core Concepts"))
        assert [x.titulo for x in curso.modulos[0].lecciones] == ["Core Concepts"]
    motor.dispose()
