"""0.9.1 y 0.9.2: orden estricto, jerarquia y lecciones cuyo contenido vive en un reproductor."""

import threading
from functools import partial

import pytest
from playwright.sync_api import expect

from backend import config
from backend.agent import autonomia
from backend.agent.observacion import Acceso, Elemento, Observacion, TextoMarco, Video
from scripts.servidor_demo import ThreadingHTTPServer
from tests.test_academia_extremo import Silencio, modelo, montaje, recuerdos, terminar  # noqa: F401
from tests.test_autonomia import PORTAL, Elige, base, indice, leccion, motor_de  # noqa: F401

PULSADOS: list[str] = []
SCORM = "https://scorm.thoughtindustries.com"


class Anota(Silencio):
    def do_GET(self):
        if "/pulsado?" in self.path:
            PULSADOS.append(self.path.split("?", 1)[1])
        super().do_GET()


@pytest.fixture
def academia():
    PULSADOS.clear()
    carpeta = str(config.RAIZ / "tests" / "paginas" / "reproductor")
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), partial(Anota, directory=carpeta))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{servidor.server_address[1]}/"
    servidor.shutdown()
    servidor.server_close()


def test_entra_en_el_reproductor_y_lo_recorre_entero(modelo, montaje):  # noqa: F811
    _, abrir_panel, bd = montaje
    panel = abrir_panel()
    panel.click("#iniciar")
    informe = terminar(panel)
    assert "Reproductores revisados: 2; bloques mostrados: 4; secciones abiertas: 2" in informe
    lecciones = [f.contenido for f in recuerdos(bd) if f.tipo == "leccion"]
    assert len(lecciones) == 2
    for texto in lecciones:
        assert "Primer bloque" in texto and "Transcripcion" in texto and "Segundo bloque" in texto
    assert not any("Mark" in p for p in PULSADOS)
    # el video de otro origen no pide permiso ni detiene nada, y queda dicho que no se reprodujo
    assert "Lecciones con video: 2; con transcripcion: 2. Ningun video se reprodujo." in informe
    expect(panel.locator("#agentePermitir")).to_be_hidden()


def test_va_en_orden_aunque_el_modelo_prefiera_otra(base):  # noqa: F811
    o = indice("otra", leccion(3, "Tres", "tres", True))
    ia = Elige()
    agente = motor_de(base, o, ia, nivel="repaso")
    assert agente.paso(o, [])[0]["href"] == PORTAL + "uno"
    assert not ia.pedidos  # sin fallos no hay nada que el modelo deba reordenar


def test_los_temas_quedan_bajo_su_leccion_con_numero_propio(base):  # noqa: F811
    o = indice("uno", leccion(3, "Introduction", "uno/intro", True, tema=True))
    agente = motor_de(base, o, nivel="repaso")
    agente.paso(o, [])
    urls = list(agente.e["actividades"])
    assert urls[:3] == [PORTAL + "uno", PORTAL + "uno/intro", PORTAL + "dos"]
    numeros = autonomia.jerarquia(agente.e)
    assert [numeros[u] for u in urls[:3]] == ["1.1", "1.1.1", "1.2"]


def test_el_curso_no_toma_el_nombre_de_la_leccion():
    raiz = "https://trainingportal.linuxfoundation.org/learn/course/introduction-to-linux-lfs101"
    o = Observacion(
        url=raiz + "/printing/summary", titulo="x", encabezados=["PRINTING Summary"],
        elementos=[Elemento(ref=0, tipo="enlace", nombre="Introduction to Linux (LFS101)",
                            href="https://trainingportal.linuxfoundation.org/courses/x")],
    )  # fmt: skip
    assert autonomia.nombre_curso(o) == "Introduction to Linux (LFS101)"


def test_un_marco_sin_permiso_detiene_antes_de_dar_nada_por_visto(base):  # noqa: F811
    o = indice("otra", leccion(3, "Tres", "tres", True))
    agente = motor_de(base, o, nivel="repaso")
    agente.paso(o, [])
    dentro = indice("uno", leccion(3, "Tres", "tres", True))
    dentro.marcos = ["https://scorm.thoughtindustries.com"]
    dentro.texto = "Portada de la leccion con instrucciones de navegacion. " * 40
    dentro.accesos = [Acceso(origen=SCORM, estado="sin_permiso")]
    agente.verificar(True, "", dentro)
    accion, estado = agente.paso(dentro, [])
    # no se da por vista, se pone en cola y se sigue con la siguiente
    assert agente.e["actividades"][PORTAL + "uno"]["estado"] == "falta_permiso"
    assert estado == "en_curso" and accion["href"] == PORTAL + "tres"
    assert autonomia.permisos_pendientes(agente.e) == [SCORM]

    tres = indice("tres", leccion(3, "Tres", "tres", True))
    tres.accesos = [Acceso(origen=SCORM, estado="sin_permiso")]
    agente.verificar(True, "", tres)
    accion, estado = agente.paso(tres, [])
    assert accion is None and estado == "esperando_permiso"
    assert "2 en cola" in agente.e["bloqueo"]

    # reanudar sin haber concedido nada no vuelve a recorrer: no hay bucle
    assert agente.paso(tres, []) == (None, "esperando_permiso")

    otra = indice("otra", leccion(3, "Tres", "tres", True))
    otra.concedidos = [SCORM]
    accion, estado = agente.paso(otra, [])
    assert estado == "en_curso" and accion["href"] == PORTAL + "uno"
    assert not autonomia.permisos_pendientes(agente.e)


def test_un_permiso_denegado_no_se_vuelve_a_pedir(base):  # noqa: F811
    o = indice("otra", leccion(3, "Tres", "tres", True))
    agente = motor_de(base, o, nivel="repaso")
    agente.paso(o, [])
    agente.e["negados"] = [SCORM]
    estado = "en_curso"
    for pagina in ("uno", "tres"):
        dentro = indice(pagina, leccion(3, "Tres", "tres", True))
        dentro.accesos = [Acceso(origen=SCORM, estado="sin_permiso")]
        agente.verificar(True, "", dentro)
        _, estado = agente.paso(dentro, [])
    assert estado == "terminada_con_pendientes"
    assert not autonomia.permisos_pendientes(agente.e)


@pytest.mark.parametrize("estado_marco", ["sin_respuesta", "leido"])
def test_un_marco_ilegible_tiene_reintentos_y_causa(base, estado_marco):  # noqa: F811
    o = indice("otra", leccion(3, "Tres", "tres", True))
    agente = motor_de(base, o, Elige(), nivel="repaso")
    agente.paso(o, [])
    dentro = indice("uno", leccion(3, "Tres", "tres", True))
    dentro.accesos = [Acceso(origen=SCORM, estado=estado_marco)]
    agente.verificar(True, "", dentro)
    acciones = []
    accion, _ = agente.paso(dentro, [])
    while accion and accion["tipo"] == "observar":
        acciones.append(accion)
        agente.verificar(True, "", dentro)
        accion, _ = agente.paso(dentro, [])
    uno = agente.e["actividades"][PORTAL + "uno"]
    assert len(acciones) == 2 and uno["estado"] == "bloqueada"
    assert "marco" in uno["nota"] or "reproductor" in uno["nota"]
    assert accion["href"] == PORTAL + "tres"  # sigue con lo demas
    assert any(d["quien"] == "modelo" for d in agente.e["decisiones"])
    assert any(d["quien"] == "memoria" for d in agente.e["decisiones"])


def test_un_video_o_marco_interno_no_pide_permiso(base):  # noqa: F811
    o = indice("otra", leccion(3, "Tres", "tres", True))
    agente = motor_de(base, o, nivel="repaso")
    agente.paso(o, [])
    dentro = indice("uno", leccion(3, "Tres", "tres", True))
    dentro.accesos = [
        Acceso(origen=SCORM, estado="leido"),
        Acceso(origen="https://embed.articulateusercontent.com", estado="sin_permiso",
               esencial=False),
    ]  # fmt: skip
    dentro.video = Video(detectados=2, transcripcion=True)
    marco = TextoMarco(origen=SCORM, marco=3, texto="Un proceso es un programa en marcha. " * 30)
    dentro.marcos = [SCORM, "https://embed.articulateusercontent.com"]  # como en el aula
    agente.verificar(True, "", dentro)
    _, estado = agente.paso(dentro, [marco])
    uno = agente.e["actividades"][PORTAL + "uno"]
    assert uno["estado"] == "hecha" and "transcripcion" in uno["nota"]
    assert not autonomia.permisos_pendientes(agente.e) and estado == "en_curso"


def test_los_controles_de_video_no_son_menus(base):  # noqa: F811
    o = indice("otra")
    o.elementos += [
        Elemento(ref=90 + i, tipo="desplegable", nombre=n, expandido=False)
        for i, n in enumerate(["Show captions menu", "Show settings menu"])
    ]
    assert motor_de(base, o, nivel="repaso")._cerrados(o) == []


def test_en_un_sitio_real_no_recorre_una_leccion_sin_completar(base):  # noqa: F811
    o = indice("dos")
    agente = motor_de(base, o, nivel="repaso")
    agente.descubrir(o)
    marco = TextoMarco(
        origen="https://scorm.thoughtindustries.com", marco=7,
        controles=[Elemento(ref=0, tipo="boton", nombre="Begin Lesson")],
    )  # fmt: skip
    assert agente.percibir(o, [marco]) is None
    assert agente.e["actividades"][PORTAL + "dos"]["estado"] == "requiere_persona"


def test_dos_reproductores_abiertos_se_explica_y_no_se_pulsa_nada(base):  # noqa: F811
    o = indice("otra")
    agente = motor_de(base, o, nivel="repaso")
    agente.paso(o, [])
    dentro = indice("uno")
    dentro.accesos = [Acceso(origen=SCORM, estado="leido")]
    aviso = TextoMarco(
        origen=SCORM, marco=3, texto="Inicio simultáneo de SCORM detectado",
        controles=[Elemento(ref=0, tipo="boton", nombre="Continue")],
    )  # fmt: skip
    agente.verificar(True, "", dentro)
    accion, _ = agente.paso(dentro, [aviso])
    while accion and accion["tipo"] == "observar":
        agente.verificar(True, "", dentro)
        accion, _ = agente.paso(dentro, [aviso])
    assert "dos reproductores" in agente.e["actividades"][PORTAL + "uno"]["nota"]
    assert not any(a in (accion or {}).get("tipo", "") for a in ("avanzar", "expandir"))


def _en_reproductor(base, marco, nombre="uno"):  # noqa: F811
    o = indice("otra", leccion(3, "Tres", "tres", True))
    agente = motor_de(base, o, nivel="repaso")
    agente.paso(o, [])
    dentro = indice(nombre, leccion(3, "Tres", "tres", True))
    dentro.accesos = [Acceso(origen=SCORM, estado="leido")]
    agente.verificar(True, "", dentro)
    accion, _ = agente.paso(dentro, [marco])
    return agente, dentro, accion


def _portada(texto="Select Begin Lesson to get started.", **extra):
    boton = Elemento(ref=0, tipo="enlace", nombre="BEGIN LESSON", ancla="#/lessons/a")
    return TextoMarco(origen=SCORM, marco=3, texto=texto, controles=[boton], **extra)


def test_pulsa_la_portada_que_es_un_enlace_y_comprueba_que_cambio(base):  # noqa: F811
    agente, dentro, accion = _en_reproductor(base, _portada())
    assert accion["tipo"] == "avanzar" and accion["nombre"] == "BEGIN LESSON"
    agente.verificar(True, "", dentro, [_portada()])  # la pagina sigue igual
    assert "no cambio nada" in agente.e["errores"][-1]
    siguiente, _ = agente.paso(dentro, [_portada()])
    assert (siguiente or {}).get("tipo") != "avanzar"  # no repite lo que no funciono


def test_un_quiz_formativo_no_bloquea_la_lectura(base):  # noqa: F811
    marco = _portada("Knowledge check. " + "Un proceso es un programa en marcha. " * 30,
                     evaluacion=True)  # fmt: skip
    agente, _, accion = _en_reproductor(base, marco)
    assert accion["tipo"] == "avanzar"
    assert agente.e["actividades"][PORTAL + "uno"]["componentes"] == ["quiz formativo"]


def test_una_evaluacion_calificada_dentro_no_se_toca(base):  # noqa: F811
    agente, _, _ = _en_reproductor(base, _portada("Graded final exam", evaluacion=True))
    uno = agente.e["actividades"][PORTAL + "uno"]
    assert uno["estado"] == "requiere_persona" and "calificada" in uno["nota"]


def test_la_misma_causa_no_se_reintenta_en_cada_leccion(base):  # noqa: F811
    o = indice("otra", leccion(3, "Tres", "tres", True))
    agente = motor_de(base, o, Elige(), nivel="repaso")
    for i in range(3):
        a = {"nombre": f"L{i}", "estado": "bloqueada", "reintentable": True, "causa": "x"}
        agente.e["actividades"][f"{PORTAL}l{i}"] = a
    assert not agente.replanificar()
    assert agente.e["evitadas"] == 3


def test_no_da_por_leida_la_pagina_de_otra_leccion(base):  # noqa: F811
    o = indice("otra", leccion(3, "Tres", "tres", True))
    agente = motor_de(base, o, nivel="repaso")
    agente.paso(o, [])
    uno = agente.e["actividades"][PORTAL + "uno"]
    dentro = indice("uno", leccion(3, "Tres", "tres", True))
    dentro.titulo = f"Capitulo - Curso - {agente.e['actividades'][PORTAL + 'tres']['nombre']} | LF"
    assert agente._muestra_otra(PORTAL + "uno", uno, dentro) == "Tres"
