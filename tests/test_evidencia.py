"""Regresiones del nucleo: evidencia, jerarquia y estados en tareas autorizadas."""

import time

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.agent import autonomia, memoria
from backend.agent.observacion import Elemento, TextoMarco
from backend.api import agente as api_agente
from backend.models.tablas import EjecucionAgente, Memoria
from tests.test_autonomia import ENSAYO, PORTAL, base, indice, leccion, motor_de  # noqa: F401
from tests.test_core import api, vista  # noqa: F401

SCORM = "https://scorm.thoughtindustries.com"
UNO = PORTAL + "uno"


def portada(texto="Select Begin Lesson to get started."):
    return TextoMarco(
        origen=SCORM, marco=3, texto=texto,
        controles=[Elemento(ref=0, tipo="enlace", nombre="Begin Lesson", ancla="#/one")],
    )  # fmt: skip


def iniciar(base, marco):  # noqa: F811
    o = indice("uno")
    m = motor_de(base, o, nivel="repaso")
    accion, estado = m.paso(o, [marco])
    assert estado == "en_curso" and accion["tipo"] == "avanzar"
    return m, o, accion


def test_proponer_no_equivale_a_ejecutar(base):  # noqa: F811
    m, _, _ = iniciar(base, portada())
    visto = m.e["actividades"][UNO]["visto"]
    assert visto["bloques"] == 0 and visto["hechos"] == []
    assert not visto.get("confirmados")


@pytest.mark.parametrize("hecho", [True, False, None])
def test_clic_sin_cambio_no_cuenta_y_no_se_repite(base, hecho):  # noqa: F811
    p = portada()
    m, o, _ = iniciar(base, p)
    m.verificar(hecho, "Sin efecto", o, [p])
    a = m.e["actividades"][UNO]
    assert a["estado"] == "bloqueada"
    assert a["visto"]["bloques"] == 0 and a["visto"]["hechos"] == []
    assert len(a["visto"]["fallidos"]) == 1
    assert not autonomia.evidencia_valida(a)
    accion, estado = m.paso(o, [p])
    assert not accion or accion["tipo"] != "avanzar"
    assert estado != "terminada"


def test_cambio_en_otro_marco_no_verifica_el_objetivo(base):  # noqa: F811
    p = portada()
    otro = TextoMarco(origen=SCORM, marco=88, texto="Otro marco")
    m, o, _ = iniciar(base, p)
    m.verificar(True, "", o, [p, otro])
    assert m.e["actividades"][UNO]["estado"] == "bloqueada"


def test_marco_desaparecido_no_es_exito(base):  # noqa: F811
    m, o, _ = iniciar(base, portada())
    m.verificar(True, "", o, [])
    assert m.e["actividades"][UNO]["estado"] == "bloqueada"


def test_cambio_verificado_se_cuenta_una_sola_vez(base):  # noqa: F811
    m, o, _ = iniciar(base, portada())
    siguiente = TextoMarco(origen=SCORM, marco=3, texto="Texto sobre redes y rutas. " * 45)
    m.verificar(True, "", o, [siguiente])
    visto = m.e["actividades"][UNO]["visto"]
    assert visto["bloques"] == 1
    assert len(visto["confirmados"]) == 1
    assert visto["confirmados"][0]["cambio_texto"]
    m.verificar(True, "", o, [siguiente])
    assert visto["bloques"] == 1
    m.paso(o, [siguiente])
    assert autonomia.evidencia_valida(m.e["actividades"][UNO])


def test_portada_no_es_contenido_tras_click(base):  # noqa: F811
    o = indice("uno")
    m = motor_de(base, o, nivel="repaso")
    a = {"nombre": "Uno", "visto": {"bloques": 1, "confirmados": [{"cambio_texto": True}]}}
    assert m._solo_portada(a, "Select Begin Lesson to get started. " * 30, True)
    a["visto"]["confirmados"] = [{"cambio_texto": False}]
    assert m._solo_portada(a, "Texto sin cambio de 306 caracteres. " * 8, True)


def test_sin_evidencia_no_se_escribe_marca_entera(base):  # noqa: F811
    m = motor_de(base, indice("uno"), nivel="repaso")
    m.descubrir(indice("uno"))
    m.e["actividades"][UNO]["estado"] = autonomia.HECHA
    m._cerrar_recorridas(UNO)
    filas = base.scalars(select(Memoria).where(Memoria.tipo == autonomia.RECORRIDA)).all()
    assert filas == []


def test_hijo_descubierto_tarde_no_se_omite_por_memoria(base):  # noqa: F811
    memoria.guardar(base, "revisada", "Linux Foundation", ENSAYO, UNO, "ok")
    memoria.guardar(
        base,
        autonomia.RECORRIDA,
        "Linux Foundation",
        ENSAYO,
        UNO,
        {"alcance": "descendientes_conocidos"},
    )
    o = indice("uno", leccion(8, "Introduction", "uno/intro", True, tema=True))
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    assert m.e["actividades"][UNO]["estado"] == autonomia.PENDIENTE
    assert m.e["actividades"][UNO + "/intro"]["estado"] == autonomia.PENDIENTE


def test_temas_nuevos_conservan_orden_del_indice(base):  # noqa: F811
    o = indice("uno", leccion(8, "A", "uno/a", True, tema=True))
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    o.elementos.append(leccion(9, "B", "uno/b", True, tema=True))
    m.descubrir(o)
    assert list(m.e["actividades"])[:3] == [UNO, UNO + "/a", UNO + "/b"]
    assert autonomia.jerarquia(m.e)[UNO + "/b"] == "1.1.2"


def test_padre_con_hijo_pendiente_no_se_cierra(base):  # noqa: F811
    o = indice("uno", leccion(8, "Hijo", "uno/h", True, tema=True))
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    a = m.e["actividades"][UNO]
    a.update(
        estado=autonomia.HECHA,
        evidencia={
            "esquema": 1,
            "inspeccionada": True,
            "huella": "abc",
        },
    )
    m._cerrar_recorridas(UNO)
    assert base.scalars(select(Memoria).where(Memoria.tipo == autonomia.RECORRIDA)).all() == []


def test_tarea_antigua_revalida_marcas_sin_evidencia(base):  # noqa: F811
    m = motor_de(base, indice("uno"), nivel="repaso")
    m.descubrir(indice("uno"))
    e = m.e
    e.pop("esquema_evidencia")
    e["actividades"][UNO].update(estado=autonomia.HECHA, visto={"bloques": 9})
    autonomia.preparar_evidencia(e)
    assert e["actividades"][UNO]["estado"] == autonomia.PENDIENTE
    assert "visto" not in e["actividades"][UNO]
    assert e["actividades"][PORTAL + "control"]["estado"] == autonomia.PERSONA


def test_fin_con_pendientes_no_es_final(base, monkeypatch):  # noqa: F811
    o = indice("otra")
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    # Representa cualquier estrategia que devuelva None dejando trabajo autorizado.
    for a in m.e["actividades"].values():
        a["completada"] = True
        a["estado"] = autonomia.PENDIENTE
    monkeypatch.setattr(m, "_decidir", lambda *_: None)
    assert m.paso(o, []) == (None, "terminada_con_pendientes")
    paso = autonomia.plan(m.e, "terminada_con_pendientes")[-1]
    assert paso["texto"] == "Informe provisional" and paso["estado"] == "pendiente"


def test_pausa_no_es_sobrescrita_por_planificacion_lenta(api, monkeypatch):  # noqa: F811
    real = autonomia.Motor.paso

    def lento(self, *args):
        time.sleep(0.35)
        return real(self, *args)

    monkeypatch.setattr(autonomia.Motor, "paso", lento)
    monkeypatch.setattr(api_agente, "ESPERA", 0.03)
    r = api.post("/agente/iniciar", json=vista(objetivo="recorre el curso")).json()
    assert r["pensando"]
    pausa = api.post(f"/agente/{r['id']}/pausar")
    assert pausa.json()["estado"] == "pausada"
    for _ in range(40):
        nueva = api.get(f"/agente/tareas/{r['id']}").json()
        if not nueva["pensando"]:
            break
        time.sleep(0.05)
    assert nueva["estado"] == "pausada" and nueva["accion"] is None


def test_no_salta_lectura_por_modelo_antes_de_agotar_intentos(base, monkeypatch):  # noqa: F811
    o = indice("otra", leccion(9, "Tres", "tres", True))
    m = motor_de(base, o, object(), nivel="repaso")
    m.descubrir(o)
    m.e["fallos"] = 1
    m.e["actividades"][UNO]["intentos"] = 1

    def no_llamar(*args):
        raise AssertionError("No usar el modelo para saltar una lectura en orden")

    monkeypatch.setattr(autonomia.razonamiento, "decidir", no_llamar)
    accion = m._siguiente_actividad(o)
    assert m.e["actividades"][UNO]["estado"] == "pendiente"
    assert accion["href"] == UNO
    m.e["actividades"][UNO]["intentos"] = autonomia.MAX_INTENTOS
    accion = m._siguiente_actividad(o)
    assert m.e["actividades"][UNO]["estado"] == "bloqueada"
    assert accion["href"] == PORTAL + "tres"


def test_cambio_de_controles_sin_texto_no_basta_para_portada(base):  # noqa: F811
    texto = "Instrucciones iniciales para consultar el material. " * 5
    m, o, _ = iniciar(base, portada(texto))
    otra_vista = TextoMarco(origen=SCORM, marco=3, texto=texto)
    m.verificar(True, "", o, [otra_vista])
    a = m.e["actividades"][UNO]
    assert a["visto"]["bloques"] == 1
    assert not a["visto"]["confirmados"][0]["cambio_texto"]
    assert m._solo_portada(a, texto, True)


def test_historial_antiguo_no_parece_una_ejecucion_nueva(api):  # noqa: F811
    url = PORTAL + "uno"
    e = autonomia.nuevo_estado("Objetivo antiguo", indice("uno"), "repaso", "")
    e.pop("esquema_evidencia")
    e.pop("version_inicio")
    e["actividades"][url] = {
        "nombre": "Uno", "grupo": "Capitulo", "estado": autonomia.HECHA, "nota": "",
    }
    with Session(api.app.state.motor) as s:
        fila = EjecucionAgente(
            objetivo="Objetivo antiguo", curso="c", plataforma="Linux Foundation",
            estado="terminada_con_pendientes", datos=e,
        )  # fmt: skip
        s.add(fila)
        s.commit()
        identificador = fila.id
    visto = api.get(f"/agente/tareas/{identificador}").json()
    assert visto["historica"] and visto["version_inicio"] is None
    assert visto["avance_agente"] == {"inspeccionadas": 0, "detectadas": 1}
    assert visto["plan"][1]["estado"] == autonomia.PENDIENTE
    assert "Marcas historicas sin evidencia: 1" in visto["informe"]
    assert "Leidas o resueltas" not in visto["informe"]
    assert visto["creado"] and not visto["informe_final"]
    with Session(api.app.state.motor) as s:
        assert s.get(EjecucionAgente, identificador).datos == e


def test_nueva_ejecucion_identificada_por_version_y_objetivo(api):  # noqa: F811
    r = api.post("/agente/iniciar", json=vista(objetivo="Mi nueva tarea")).json()
    assert r["id"] and r["objetivo"] == "Mi nueva tarea" and r["creado"]
    assert not r["historica"] and r["version_inicio"] == autonomia.VERSION
    assert r["version_backend"] == autonomia.VERSION
    assert api.get("/openapi.json").json()["info"]["version"] == autonomia.VERSION
