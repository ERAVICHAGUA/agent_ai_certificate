"""Regresión del DOM real descrito en diagnostico_0910_cap13.md, sin acceso al portal."""

import os
from pathlib import Path

import pytest

from backend.agent import autonomia
from backend.agent.observacion import Elemento, Observacion
from tests.test_autonomia import PORTAL, base, motor_de  # noqa: F401
from tests.test_indice_100 import CAP13, CAP14, raiz, tema, vista

CAT = PORTAL + "manipulating-text/cat-and-echo"


def boton(ref, padre, nombre="Introduction", abierto=False):
    return Elemento(
        ref=ref,
        tipo="desplegable",
        nombre=("Collapse " if abierto else "Expand ") + nombre,
        expandido=abierto,
        expansor_leccion=True,
        padre_href=padre,
    )


def test_recupera_subtema_con_padre_incompleto_y_homonimos(base):  # noqa: F811
    inicial = vista(tema(4, CAP13, 1, "Chapter Overview"))
    m = motor_de(base, inicial, nivel="repaso")
    m.descubrir(inicial)
    o = vista(boton(2, CAP14), boton(3, CAP13))
    accion, estado = m.paso(o, [])
    assert estado == "en_curso"
    assert accion["tipo"] == "expandir" and accion["ref"] == 3
    assert accion["padre_indice"] == CAP13
    assert accion["href"] is None
    abierta = vista(
        boton(3, CAP13, abierto=True),
        boton(2, CAP14),
        tema(4, CAP13, 1, "Chapter Overview"),
        tema(5, CAP13, 2, "Learning Objectives", completada=False),
    )
    m.verificar(True, "", abierta)
    accion, _ = m.paso(abierta, [])
    assert accion["tipo"] == "navegar" and accion["href"] == CAP13 + "?page=1"
    assert accion["requiere_completada"]


def test_confirmacion_exige_padre_correcto_y_listado_real(base):  # noqa: F811
    o = vista(boton(2, CAP13), boton(3, CAP14))
    m = motor_de(base, o, nivel="repaso")
    accion, _ = m.paso(o, [])
    assert accion["padre_indice"] == CAP13
    # Otro Introduction abierto no confirma el objetivo.
    m.verificar(
        True,
        "",
        vista(
            boton(2, CAP13), boton(3, CAP14, abierto=True), tema(4, CAP14, 1, "Chapter Overview")
        ),
    )
    assert m.e["fallos"] == 1
    assert m.e["actividades"][CAP13]["indice_leccion"] == "pendiente"
    assert autonomia.cobertura(m.e)["sin_indice_confirmado"] >= 1
    # La misma acción no se repite indefinidamente.
    accion, _ = m.paso(o, [])
    assert not accion or accion.get("padre_indice") != CAP13


def test_no_reutiliza_marca_de_leccion_padre(base):  # noqa: F811
    inicial = vista(tema(4, CAP13, 1, "Chapter Overview"))
    m = motor_de(base, inicial, nivel="repaso")
    m.descubrir(inicial)
    o = vista(boton(3, CAP13))
    accion, _ = m.paso(o, [])
    assert accion["tipo"] == "expandir"
    abierta = vista(
        boton(3, CAP13, abierto=True), tema(4, CAP13, 1, "Chapter Overview", completada=False)
    )
    m.verificar(True, "", abierta)
    accion, estado = m.paso(abierta, [])
    assert accion is None and estado == "terminada_con_pendientes"
    assert m.e["actividades"][CAP13 + "?page=1"]["estado"] != autonomia.HECHA


def test_indice_no_acepta_evaluacion_ni_control_ambiguo(base):  # noqa: F811
    o = Observacion(
        url=PORTAL + "otra/leccion",
        titulo="Course",
        elementos=[
            raiz(0, CAP13, nombre="Knowledge Check"),
            boton(1, CAP13, nombre="Knowledge Check"),
            raiz(2, CAP14),
            boton(3, CAP14).model_copy(update={"expansor_leccion": False}),
        ],
    )
    m = motor_de(base, o, nivel="repaso")
    accion, estado = m.paso(o, [])
    assert not accion and estado == "terminada_con_pendientes"


def test_dom_plegado_cap13_en_chromium(base):  # noqa: F811
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        ruta = os.environ.get("CERTIAGENT_TEST_CHROMIUM", p.chromium.executable_path)
        if not Path(ruta).is_file():
            pytest.skip("Chromium no está instalado")
        navegador = p.chromium.launch(executable_path=ruta, args=["--no-sandbox"])
        pagina = navegador.new_page()
        visitas = []
        inicios = PORTAL + "manipulating-text/summary?page=1"
        contenido = "Contenido ficticio para comprobar la lectura de un subtema. " * 30
        nombres = {
            CAP13: ["Chapter Overview", "Learning Objectives"],
            CAT: [
                "Command Line Tools for Manipulating Text Files",
                "cat",
                "Using cat",
                "Using cat interactively",
                "Try-It-Yourself: Using cat",
                "echo",
                "Practice echo",
            ],
            CAP14: ["Other Introduction", "Other objectives"],
        }

        def servir(route):
            url = route.request.url
            visitas.append(url)
            partes = []
            for i, (padre, temas) in enumerate(nombres.items()):
                titulo = "cat and echo" if padre == CAT else "Introduction"
                hijos = "".join(
                    f'<li class="syllabus__topic syllabus__topic--non-expandable">'
                    '<span class="syllabus__topic--non-expandable-title flex justify-between">'
                    f'<a href="{padre}?page={n}"><span class="sr-only">'
                    f"{'Lesson complete' if n == 1 and padre != CAP14 else 'Lesson not started'}"
                    '</span>' 
                    f'<span class="syllabus__topic--non-expandable-title-text">{nom}</span>'
                    '</a></span></li>'
                    for n, nom in enumerate(temas, 1)
                )
                partes.append(f"""
                    <span class="syllabus__lesson">
                      <button class="btn btn--link syllabus__lesson--expander"
                        aria-label="Expand {titulo}" aria-expanded="false"
                        onclick="const abierto=this.getAttribute('aria-expanded')==='true';
                          this.setAttribute('aria-expanded', String(!abierto));
                          this.setAttribute('aria-label',
                            (abierto?'Expand ':'Collapse ')+'{titulo}');
                          if(abierto) this.parentElement.querySelector('ul').remove();
                          else this.parentElement.append(
                            document.getElementById('t{i}').content.cloneNode(true))">
                        Toggle</button>
                      <a class="syllabus__lesson--title" href="{padre}?page=1">
                        <span class="completed__indicator"></span>
                        <span class="syllabus__lesson--title-text">{titulo}</span>
                      </a><template id="t{i}"><ul class="syllabus__topics">{hijos}</ul></template>
                    </span>""")
            titulo = next((ns[0] for u, ns in nombres.items() if url == u + "?page=1"), "Summary")
            route.fulfill(
                content_type="text/html",
                body=f"""
              <html><head><title>{titulo}</title></head><body>
              <aside class="learner__sidebar-inner-list">{"".join(partes)}</aside>
              <main><h1>{titulo}</h1><p>{contenido}</p></main></body></html>""",
            )

        pagina.route("**/*", servir)
        pagina.goto(inicios)
        observador = Path("extension/observador.js").read_text(encoding="utf-8")
        actuador = Path("extension/actuador.js").read_text(encoding="utf-8")

        def observar():
            return Observacion.model_validate(pagina.evaluate(observador + "\nobservar()"))

        try:
            o = observar()
            assert not any(x.tema for x in o.elementos)
            m = motor_de(base, o, nivel="repaso")
            destinos = []
            for i in range(12):
                accion, estado = m.paso(o, [])
                if not accion:
                    break
                if accion["tipo"] == "expandir":
                    assert accion.get("padre_indice") in nombres
                    if i == 0:
                        incorrecta = dict(
                            accion, padre_indice=CAP14 if accion["padre_indice"] != CAP14 else CAT
                        )
                        rechazo = pagina.evaluate(
                            "(a) => {" + actuador + "\nreturn actuar(a);}", incorrecta
                        )
                        assert not rechazo["hecho"]
                    anterior = pagina.url
                else:
                    assert accion["tipo"] == "navegar"
                    destinos.append(accion["href"])
                resultado = pagina.evaluate("(a) => {" + actuador + "\nreturn actuar(a);}", accion)
                assert resultado["hecho"], resultado
                if accion["tipo"] == "navegar":
                    pagina.wait_for_url(accion["href"])
                else:
                    assert pagina.url == anterior
                o = observar()
                m.verificar(True, "", o)
            assert destinos == [CAP13 + "?page=1", CAT + "?page=1"]
            assert set(visitas) == {inicios, *destinos}
            assert estado == "terminada_con_pendientes"
            c = autonomia.cobertura(m.e)
            assert c["subpaginas_detectadas"] == 11
            assert c["subpaginas_inspeccionadas"] == 2
            assert c["lecciones_verificadas"] == 0
            assert c["sin_indice_confirmado"] == 0
        finally:
            navegador.close()


def test_revision_recupera_tarea_anterior_sin_reiniciar(base):  # noqa: F811
    inicial = vista(tema(4, CAP13, 1, "Chapter Overview"))
    m = motor_de(base, inicial, nivel="repaso")
    m.descubrir(inicial)
    hija = CAP13 + "?page=1"
    m.e["actividades"][hija].update(
        estado=autonomia.BLOQUEADA, nota="Su enlace no esta visible en el indice del curso"
    )
    m.e["pasos"] = 31
    m.e["version_inicio"] = "0.9.10"
    assert autonomia.revisar_pendientes(m.e) == 1
    accion, _ = m.paso(vista(boton(3, CAP13)), [])
    assert accion["padre_indice"] == CAP13
    assert m.e["pasos"] == 32 and m.e["version_inicio"] == "0.9.10"


def test_no_repite_inventario_fallido_al_cambiar_de_pagina(base):  # noqa: F811
    o = vista(boton(3, CAP13))
    m = motor_de(base, o, nivel="repaso")
    accion, _ = m.paso(o, [])
    assert accion["padre_indice"] == CAP13
    m.verificar(False, "No se abrio", o)
    otra = o.model_copy(update={"url": PORTAL + "otra/otra-leccion"})
    accion, estado = m.paso(otra, [])
    assert accion is None and estado == "terminada_con_pendientes"
    assert autonomia.cobertura(m.e)["sin_indice_confirmado"] == 1
