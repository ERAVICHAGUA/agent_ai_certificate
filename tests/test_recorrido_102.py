"""Límite de recorrido: regresiones del informe real de #11, sin acceder al aula."""
from backend.agent import autonomia
from backend.agent.observacion import Video
from tests.test_autonomia import PORTAL, base, indice, leccion, motor_de  # noqa: F401
from tests.test_indice_100 import CAP13, tema, vista
from tests.test_indice_101 import boton


def test_no_reinicia_ronda_de_bloqueos_al_llegar_al_final(base):  # noqa: F811
    o = indice("otra")
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    a = m.e["actividades"][PORTAL + "uno"]
    a.update(estado=autonomia.BLOQUEADA, completada=True,
             causa="Solo se ve la portada de la leccion",
             nota="Solo se ve la portada de la leccion", reintentable=True, intentos=1)
    accion, estado = m.paso(o, [])
    assert accion is None and estado == "terminada_con_pendientes"
    assert a["estado"] == autonomia.BLOQUEADA and a["intentos"] == 1
    assert autonomia.cobertura(m.e)["revisables"] == 1


def test_reanudar_vieja_segunda_ronda_no_vuelve_al_inicio(base):  # noqa: F811
    o = indice("otra", leccion(3, "Ultima", "ultima", True))
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    anterior = m.e["actividades"][PORTAL + "uno"]
    anterior.update(estado=autonomia.BLOQUEADA, causa="Solo se ve la portada de la leccion",
                    nota="Solo se ve la portada de la leccion", reintentable=True)
    autonomia.reiniciar_lectura(anterior, "Segunda inspeccion tecnica; controles actualizados")
    m.e["replanificado"] = True
    m.e["version_inicio"] = "0.9.11"
    m.e.pop("version_recorrido", None)
    m = autonomia.Motor(m.e, base, None, m.plataforma, m.curso)
    accion, _ = m.paso(o, [])
    assert accion["href"] == PORTAL + "ultima"
    assert anterior["estado"] == autonomia.BLOQUEADA
    assert "portada" in anterior["nota"]


def test_repaso_maximo_dos_intentos_de_navegar(base):  # noqa: F811
    o = indice("otra", leccion(3, "Ultima", "ultima", True))
    m = motor_de(base, o, nivel="repaso")
    destinos = []
    for _ in range(4):
        accion, _ = m.paso(o, [])
        assert accion
        destinos.append(accion["href"])
        if accion["href"] == PORTAL + "ultima":
            break
        m.verificar(False, "La pagina no cambio a esa direccion", o)
    assert destinos == [PORTAL + "uno", PORTAL + "uno", PORTAL + "ultima"]


def test_recuperar_enlace_no_reinicia_presupuesto_de_aperturas(base):  # noqa: F811
    o = indice("otra", leccion(3, "Ultima", "ultima", True))
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    a = m.e["actividades"][PORTAL + "uno"]
    a.update(estado=autonomia.BLOQUEADA, aperturas_repaso=2,
             nota="Su enlace no esta visible en el indice del curso")
    accion, _ = m.paso(o, [])
    assert accion["href"] == PORTAL + "ultima"


def test_menu_que_cambia_url_no_se_vuelve_a_pulsar(base):  # noqa: F811
    o = vista(boton(3, CAP13))
    m = motor_de(base, o, nivel="repaso")
    accion, _ = m.paso(o, [])
    assert accion["padre_indice"] == CAP13
    # Observación real comunicada por el usuario: el botón cambió la URL.
    otra = o.model_copy(update={"url": CAP13 + "?page=1"})
    m.verificar(False, "Desplegar cambió la página", otra)
    assert m.e["actividades"][CAP13].get("motivo_indice") == "El menu cambio la pagina"
    assert m._desplegar_padre(otra, CAP13) is None
    assert autonomia.cobertura(m.e)["sin_indice_confirmado"] == 1
    assert autonomia.cobertura(m.e)["revisables"] == 0


def test_video_sin_texto_pasa_a_pendiente_personal_no_bucle(base):  # noqa: F811
    o = vista(tema(3, CAP13, 1, "Chapter Overview"))
    o.url = CAP13 + "?page=1"
    o.titulo = "Chapter Overview"
    o.encabezados = ["Chapter Overview"]
    o.video = Video(detectados=1)
    # La interfaz del reproductor existe, pero no se ha leído una transcripción.
    o.texto = "Chapter Overview"
    m = motor_de(base, o, nivel="repaso")
    accion, estado = m.paso(o, [])
    assert accion is None and estado == "terminada_con_pendientes"
    a = m.e["actividades"][o.url]
    assert a["estado"] == autonomia.PERSONA
    assert "video" in a["nota"].lower() and not autonomia.evidencia_valida(a)


def test_cobertura_separa_subpaginas_pendientes_de_permisos(base):  # noqa: F811
    o = vista(tema(2, CAP13, 1, "Chapter Overview"),
              tema(3, CAP13, 2, "Learning Objectives", completada=False),
              tema(4, CAP13, 3, "Otro tema", completada=None))
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    c = autonomia.cobertura(m.e)
    assert c["subpaginas_sin_completar"] == 1
    assert c["subpaginas_estado_desconocido"] == 1
    assert c["permisos_tecnicos"] == 0


def test_tope_de_fallos_del_menu_persiste_entre_paginas(base):  # noqa: F811
    o = vista(boton(3, CAP13))
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    for i in range(2):
        otra = o.model_copy(update={"url": PORTAL + f"otra/pagina-{i}"})
        accion = m._desplegar_padre(otra, CAP13)
        assert accion
        m.e["accion"] = accion
        m.verificar(False, "No se desplego", otra)
    tercera = o.model_copy(update={"url": PORTAL + "otra/pagina-2"})
    assert not m._desplegar_padre(tercera, CAP13)


def test_revisar_pendientes_no_borra_evidencia_valida_ni_habilita_quiz(base):  # noqa: F811
    o = indice("otra")
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    hecha = m.e["actividades"][PORTAL + "uno"]
    hecha.update(estado=autonomia.HECHA, evidencia={
        "esquema": autonomia.ESQUEMA_EVIDENCIA, "inspeccionada": True,
        "revision_paginas": 2, "url": PORTAL + "uno",
    })
    assert autonomia.revisar_pendientes(m.e) == 0
    assert autonomia.evidencia_valida(hecha)
    assert m.e["actividades"][PORTAL + "control"]["estado"] == autonomia.PERSONA
