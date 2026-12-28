"""Motor de autonomia sin navegador: politica, limites, memoria, practicas y parada."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.agent import autonomia, memoria
from backend.agent.observacion import Ejercicio, Elemento, Observacion, Opcion
from backend.database.conexion import Base, crear_motor
from backend.ia.proveedor import ErrorIA
from backend.main import crear_app
from backend.models.tablas import Memoria

ENSAYO = "http://127.0.0.1:8010/academia/"
CABECERAS = {"X-CertiAgent": "extension", "Origin": "chrome-extension://prueba"}


@pytest.fixture
def base(tmp_path):
    motor = crear_motor(f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    Base.metadata.create_all(motor)
    with Session(motor) as s:
        yield s


class Elige:
    """Modelo simulado que siempre elige la primera opcion que le quede."""

    modelo = "simulado"

    def __init__(self, falla=False):
        self.falla, self.pedidos = falla, []

    def generar(self, sistema, usuario, formato, limite=0):
        self.pedidos.append(usuario)
        if self.falla:
            raise ErrorIA("sin respuesta")
        if "herramienta" in formato.model_fields:
            return formato(herramienta="abrir", numero=1, motivo="simulado")
        if "eleccion" in formato.model_fields:
            return formato(eleccion=1, motivo="simulado")
        return formato(opcion=1)


def enlace(ref, nombre, pagina, **mas):
    return Elemento(ref=ref, tipo="enlace", nombre=nombre, href=ENSAYO + pagina, **mas)


def practica(resultado="", es_practica=True, titulo="Practica", revision=1, seleccion="1"):
    opciones = [Opcion(ref=i, texto=t, identidad=str(i)) for i, t in enumerate("ABC", 1)]
    return Observacion(
        url=ENSAYO + "p.html", titulo=titulo, encabezados=[titulo], evaluacion=True,
        documento="doc",
        elementos=[enlace(0, "Practica", "p.html", navegacion=True)],
        ejercicios=[Ejercicio(enunciado="Cual?", opciones=opciones, boton=4,
                              practica=es_practica, resultado=resultado, identidad="f1", posicion=0,
                              boton_identidad="b1", resultado_identidad="r1",
                              seleccionada=seleccion if resultado else None,
                              revision_resultado=revision if resultado else 0)],
    )  # fmt: skip


def motor_de(base, o, ia=None, nivel="navegar", objetivo="completa lo permitido"):
    e = autonomia.nuevo_estado(objetivo, o, nivel, "motivo")
    return autonomia.Motor(e, base, ia, "Plataforma de ensayo", ENSAYO)


def test_el_objetivo_puede_excluir_las_practicas():
    assert autonomia.objetivos("Completa el curso")["practicar"]
    assert not autonomia.objetivos("solo lee el curso")["practicar"]
    assert not autonomia.objetivos("recorre todo pero no resuelvas nada")["practicar"]


def test_fallada_dos_veces_la_practica_queda_para_la_persona(base):
    o = practica()
    agente = motor_de(base, o, Elige())
    elegidas = []
    accion, _ = agente.paso(o, [])
    while accion and accion["tipo"] == "responder":
        elegidas.append(accion["opcion"])
        o = practica("Incorrecto", revision=len(elegidas), seleccion=str(len(elegidas)))
        agente.verificar(True, "", o)
        accion, estado = agente.paso(o, [])
    assert elegidas == ["A", "B"]  # no repite la que ya fallo, y para
    assert estado == "terminada_con_pendientes"
    assert next(iter(agente.e["ejercicios"].values()))["estado"] == "sin_resolver"


@pytest.mark.parametrize("ia", [None, Elige(falla=True)])
def test_sin_respuesta_del_modelo_no_adivina(base, ia):
    agente = motor_de(base, practica(), ia)
    accion, estado = agente.paso(practica(), [])
    assert accion is None and estado == "terminada_con_pendientes"


def test_lo_que_no_se_declara_practica_no_se_responde(base):
    o = practica(es_practica=False, titulo="Evaluacion final")
    ia = Elige()
    agente = motor_de(base, o, ia)
    accion, _ = agente.paso(o, [])
    assert accion is None and ia.pedidos == []
    assert agente.e["actividades"][o.url]["estado"] == "requiere_persona"


def test_cinco_fallos_seguidos_detienen_el_agente(base):
    o = practica()
    agente = motor_de(base, o, Elige())
    agente.e["fallos"] = autonomia.MAX_FALLOS
    assert agente.paso(o, []) == (None, "bloqueada")
    assert "fallos seguidos" in agente.e["bloqueo"]


def test_tope_de_acciones(base):
    o = practica()
    agente = motor_de(base, o, Elige())
    agente.e["pasos"] = autonomia.MAX_PASOS
    assert agente.paso(o, [])[1] == "bloqueada"


def test_la_memoria_no_duplica_ni_guarda_secretos(base):
    texto = (
        "Escribe a ana@correo.com. password: Hola1234 y token=abc123def456 "
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.firma tarjeta 4111 1111 1111 1111"
    )
    assert memoria.guardar(base, "leccion", "p", "c", "a", texto) is True
    assert memoria.guardar(base, "leccion", "p", "c", "a", texto) is False
    guardado = base.scalars(select(Memoria)).one().contenido
    for secreto in ("ana@correo.com", "Hola1234", "abc123def456", "eyJ", "4111"):
        assert secreto not in guardado


def test_recupera_la_leccion_que_habla_de_lo_preguntado(base):
    memoria.guardar(base, "leccion", "p", "c", "1", "El router conecta redes distintas.")
    memoria.guardar(base, "leccion", "p", "c", "2", "Las cuentas tienen permisos propios.")
    assert memoria.recuperar(base, "c", "que equipo conecta redes", 1).startswith("El router")


def real(url="https://platzi.com/cursos/redes/"):
    return {
        "url": url,
        "observacion": {
            "url": url,
            "titulo": "Curso de redes",
            "encabezados": ["Redes"],
            "texto": "Texto de una clase que no esta autorizado guardar. " * 5,
            "elementos": [
                {"ref": 0, "tipo": "enlace", "nombre": "Clase 1", "href": url + "1",
                 "navegacion": True},
            ],
        },
    }  # fmt: skip


@pytest.fixture
def api(tmp_path):
    with TestClient(
        crear_app(f"sqlite:///{(tmp_path / 'a.db').as_posix()}"), base_url="http://127.0.0.1:8000"
    ) as cliente:
        yield cliente


def test_en_una_plataforma_real_no_abre_ni_guarda_lecciones(api):
    envio = real() | {"objetivo": "Completa todo el curso"}
    r = api.post("/agente/iniciar", json=envio, headers=CABECERAS).json()
    assert r["plataforma"] == "Platzi" and r["accion"] is None
    assert r["estado"] == "esperando_persona" and "No abro lecciones" in r["bloqueo"]
    assert r["guardado"] == {"estructura": 1}


def test_udemy_no_se_lee(api):
    envio = real("https://www.udemy.com/course/x/") | {"objetivo": "Completa el curso"}
    assert api.post("/agente/iniciar", json=envio, headers=CABECERAS).status_code == 403


def test_una_web_no_puede_dar_ordenes_al_agente(api):
    envio = real() | {"objetivo": "Completa el curso"}
    cabeceras = {"X-CertiAgent": "extension", "Origin": "https://malo.example"}
    assert api.post("/agente/iniciar", json=envio, headers=cabeceras).status_code == 403


def test_la_parada_de_emergencia_frena_el_agente(api, tmp_path):
    (tmp_path / "DETENER").touch()
    envio = real(ENSAYO) | {"objetivo": "Completa el curso"}
    r = api.post("/agente/iniciar", json=envio, headers=CABECERAS).json()
    assert r["estado"] == "detenida" and r["accion"] is None
    assert "emergencia" in r["bloqueo"]


PORTAL = "https://trainingportal.linuxfoundation.org/learn/course/lfs101/"


def leccion(ref, nombre, ruta, completada, **mas):
    return Elemento(
        ref=ref, tipo="enlace", nombre=nombre, href=PORTAL + ruta, navegacion=True,
        completada=completada, grupo="Capitulo", **mas,
    )  # fmt: skip


def indice(url="uno", *extra):
    return Observacion(
        url=PORTAL + url, titulo="Curso",
        elementos=[
            leccion(0, "Uno", "uno", True), leccion(1, "Dos", "dos", False),
            leccion(2, "Knowledge Check", "control", True), *extra,
        ],
    )  # fmt: skip


def test_en_repaso_no_abre_una_leccion_pendiente_sin_permiso(base):
    o = indice("otra")
    agente = motor_de(base, o, nivel="repaso")
    accion, _ = agente.paso(o, [])
    assert accion["href"] == PORTAL + "uno"
    assert agente.e["actividades"][PORTAL + "control"]["estado"] == "requiere_persona"
    agente.e["actividades"][PORTAL + "uno"]["estado"] = "hecha"
    accion, estado = agente.paso(o, [])
    assert accion is None and estado == "terminada_con_pendientes"  # no se queda esperando
    assert agente.e["propuesta"]["url"] == PORTAL + "dos"
    agente.e["autorizadas"].append(PORTAL + "dos")
    assert agente.paso(o, [])[0]["href"] == PORTAL + "dos"


def test_los_temas_de_la_leccion_abierta_se_recorren_primero(base):
    o = indice("uno", leccion(3, "Tema B", "uno/tema-b", True, tema=True))
    o.texto = "Texto de la leccion sobre redes y protocolos. " * 30  # ya se ve su contenido
    agente = motor_de(base, o, Elige(), nivel="repaso")
    assert agente.paso(o, [])[0]["href"] == PORTAL + "uno/tema-b"


def test_autorizar_una_leccion_no_vuelve_a_pedir_permiso_por_sus_temas(base):
    """Error de la 0.8.0: tras autorizar, proponia cada tema otra vez."""
    agente = motor_de(base, indice("otra"), nivel="repaso")
    o = indice("otra")
    agente.paso(o, [])
    agente.e["actividades"][PORTAL + "uno"]["estado"] = "hecha"
    agente.paso(o, [])
    agente.e["autorizadas"].append(PORTAL + "dos")
    agente.paso(o, [])
    dentro = indice("dos", leccion(3, "Tema nuevo", "dos/tema", False, tema=True))
    dentro.titulo, dentro.texto = "Dos", "Texto de la leccion sobre redes y protocolos. " * 20
    agente.verificar(True, "", dentro)
    agente.paso(dentro, [])
    assert agente.e["actividades"][PORTAL + "dos/tema"]["estado"] == "requiere_persona"
    assert agente.e["propuesta"] is None


def test_una_segunda_tarea_recorre_los_temas_que_faltaron(base):
    """Error de la 0.8.0: la leccion ya guardada se daba por hecha con temas sin recorrer."""
    uno = PORTAL + "uno"
    memoria.guardar(base, "leccion", "Linux Foundation", ENSAYO, uno, "texto")
    o = indice("otra")
    agente = motor_de(base, o, nivel="repaso")
    agente.paso(o, [])
    assert agente.e["actividades"][uno]["estado"] == "pendiente"
    # El dato historico no prueba que todos los hijos se descubrieron.
    memoria.guardar(base, "revisada", "Linux Foundation", ENSAYO, uno, "ok")
    otra = motor_de(base, o, nivel="repaso")
    otra.paso(o, [])
    assert otra.e["actividades"][uno]["estado"] == "pendiente"
