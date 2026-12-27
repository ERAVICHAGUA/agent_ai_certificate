"""Regresiones del índice lateral; sin acceso a cuentas ni material educativo."""
import shutil
import subprocess

import pytest

from backend.agent import autonomia
from backend.agent.observacion import Elemento, Observacion
from tests.test_autonomia import PORTAL, base, motor_de  # noqa: F401

CAP13 = PORTAL + "manipulating-text/introduction"
CAP14 = PORTAL + "network-operations/introduction"


def raiz(ref, url, nombre="Introduction", completada=False):
    return Elemento(ref=ref, nombre=nombre, href=url, tipo="enlace", navegacion=True,
                    es_leccion=True, completada=completada,
                    capitulo_pos=13 if url == CAP13 else 14, leccion_pos=1)


def tema(ref, padre, pag, nombre, completada=True, **kwargs):
    return Elemento(ref=ref, nombre=nombre, href=f"{padre}?page={pag}" if pag else None,
                    tipo=kwargs.pop("tipo", "enlace"), navegacion=True, tema=True,
                    completada=completada, padre_href=padre, **kwargs)


def vista(*extras):
    return Observacion(
        url=PORTAL + "otra/leccion", titulo="Course", elementos=[
            raiz(0, CAP13), raiz(1, CAP14), *extras,
        ],
    )


def test_enlace_real_con_expansion_es_navegable_si_esta_completado(base):  # noqa: F811
    o = vista(tema(2, CAP13, 1, "Chapter Overview", tipo="desplegable", expandido=True))
    m = motor_de(base, o, nivel="repaso")
    accion, estado = m.paso(o, [])
    assert estado == "en_curso"
    assert accion["tipo"] == "navegar"
    assert accion["href"] == CAP13 + "?page=1"


def test_tema_sin_url_pertenece_a_su_padre_no_a_la_pagina_activa(base):  # noqa: F811
    o = vista(tema(2, CAP13, None, "Learning Objectives", completada=False),
              tema(3, CAP14, None, "Other objectives", completada=False))
    o.url = CAP14 + "?page=1"
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    actividades = m.e["actividades"]
    assert actividades[CAP13]["temas_sin_direccion"] == ["Learning Objectives"]
    assert actividades[CAP14]["temas_sin_direccion"] == ["Other objectives"]
    assert autonomia.cobertura(m.e)["sin_indice_confirmado"] == 2
    # El menú se cierra o cambia de capítulo; la evidencia de omisión no desaparece.
    m.descubrir(vista())
    assert actividades[CAP13]["temas_sin_direccion"] == ["Learning Objectives"]
    # No inventar una ruta ni hacer clic en una página sin completar.
    accion, estado = m.paso(vista(*o.elementos[2:]), [])
    assert accion is None and estado == "terminada_con_pendientes"


def test_no_abre_con_marca_completada_ambigua_o_desactualizada(base):  # noqa: F811
    confirmado = vista(tema(2, CAP13, 1, "Chapter Overview"))
    m = motor_de(base, confirmado, nivel="repaso")
    m.descubrir(confirmado)
    sin_marca = vista(tema(2, CAP13, 1, "Chapter Overview", completada=None))
    accion, estado = m.paso(sin_marca, [])
    assert accion is None and estado == "terminada_con_pendientes"
    assert "completada" in m.e["actividades"][CAP13 + "?page=1"]["nota"].lower()


def test_resuelve_solo_el_subtema_sin_url_del_padre_correcto(base):  # noqa: F811
    inicial = vista(tema(2, CAP13, None, "Learning Objectives", completada=False),
                    tema(3, CAP14, None, "Learning Objectives", completada=False))
    m = motor_de(base, inicial, nivel="repaso")
    m.descubrir(inicial)
    m.descubrir(vista(tema(2, CAP13, 2, "Learning Objectives", completada=False)))
    actividades = m.e["actividades"]
    assert not actividades[CAP13].get("temas_sin_direccion")
    assert actividades[CAP14]["temas_sin_direccion"] == ["Learning Objectives"]


@pytest.mark.skipif(not shutil.which("node"), reason="Node no instalado")
def test_observador_aria_expandido_no_oculta_href_de_indice():
    js = r"""
const vm = require('node:vm'), fs = require('node:fs'), assert = require('node:assert/strict');
const raiz='https://trainingportal.linuxfoundation.org/learn/course/x/c/l';
const marca={textContent:'Lesson complete',querySelector:()=>null};
const el={tagName:'A',href:raiz+'?page=2',innerText:'Chapter Overview',
  classList:{contains:()=>false},getClientRects:()=>[1],matches:()=>false,
  closest:s=>s==='.syllabus__topics'?{}:null,
  getAttribute:n=>n==='href'?raiz+'?page=2':n==='aria-expanded'?'true':null,
  hasAttribute:n=>['href','aria-expanded'].includes(n),
  querySelector:s=>s==='.completed__indicator'?marca:null};
const ctx={URL,location:{href:raiz+'?page=1',hash:''},
  document:{documentElement:{querySelectorAll:()=>[el]},title:'Course',
    body:{innerText:'',nodeType:1,matches:()=>false,getClientRects:()=>[1],
      closest:()=>null,childNodes:[],tagName:'BODY'},
    querySelector:()=>null,querySelectorAll:()=>[]},
  getComputedStyle:()=>({visibility:'visible',display:'block'})};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('extension/observador.js','utf8'),ctx);
const [tema]=ctx.observar().elementos;
assert.equal(tema.tipo,'enlace');
assert.equal(tema.tema,true);
assert.equal(tema.href,raiz+'?page=2');
assert.equal(tema.completada,true);
"""
    r = subprocess.run([shutil.which("node"), "-e", js], capture_output=True,
                       text=True, timeout=10)
    assert r.returncode == 0, r.stderr


def test_indicadores_contradictorios_no_autorizan_navegacion(base):  # noqa: F811
    o = vista(tema(2, CAP13, 1, "Chapter Overview", completada=False),
              tema(3, CAP13, 1, "Chapter Overview", completada=True))
    m = motor_de(base, o, nivel="repaso")
    accion, estado = m.paso(o, [])
    assert accion is None and estado == "terminada_con_pendientes"


def test_recorrido_indice_en_chromium(base):  # noqa: F811
    """DOM real, rutas interceptadas y texto ficticio; cero acceso al portal."""
    import os
    from pathlib import Path

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        ruta = os.environ.get("CERTIAGENT_TEST_CHROMIUM", p.chromium.executable_path)
        if not Path(ruta).is_file():
            pytest.skip("Chromium no está instalado")
        navegador = p.chromium.launch(executable_path=ruta, args=["--no-sandbox"])
        pagina = navegador.new_page()
        visitas = []
        nombres = ["Chapter Overview", "Learning Objectives", "Pending topic"]
        contenido = "Texto ficticio para comprobar que cada contenido se verifica. " * 25

        def servir(route):
            url = route.request.url
            visitas.append(url)
            n = int(url.rsplit("page=", 1)[-1]) if "page=" in url else 0
            titulo = nombres[n - 1] if n else "Inicio"
            hijos = "".join(
                f'<li><a href="{CAP13}?page={i}" aria-expanded="true">'
                f'<span class="topic-title-text">{nombre}</span>'
                '<span class="completed__indicator">'
                f'{"Lesson complete" if i < 3 else ""}</span></a></li>'
                for i, nombre in enumerate(nombres, 1)
            )
            otros = "<button>Otro control</button>" * 610
            route.fulfill(content_type="text/html", body=f"""
                <html><head><title>{titulo}</title></head><body>
                {otros}
                <aside class="learner__sidebar-inner-list">
                  <div class="syllabus__section-title">
                    <span class="syllabus__section-title-index">13</span>Example
                  </div>
                  <div><a href="{CAP13}">
                    <span class="syllabus__lesson--title-text">Introduction</span>
                    <span class="completed__indicator"></span></a>
                    <ul class="syllabus__topics">{hijos}</ul>
                  </div>
                </aside>
                <main><h1>{titulo}</h1><p>{contenido}</p></main>
                </body></html>""")

        # Interceptar también imágenes y cualquier otro destino: no hay red real.
        pagina.route("**/*", servir)
        pagina.goto(PORTAL + "otra/leccion")
        observador = Path("extension/observador.js").read_text(encoding="utf-8")
        actuador = Path("extension/actuador.js").read_text(encoding="utf-8")

        def observar():
            return Observacion.model_validate(pagina.evaluate(observador + "\nobservar()"))

        try:
            o = observar()
            temas = [x for x in o.elementos if x.tema]
            assert len(temas) == 3 and all(x.padre_href == CAP13 for x in temas)
            assert not o.indice_truncado
            m = motor_de(base, o, nivel="repaso")
            destinos = []
            for _ in range(5):
                accion, estado = m.paso(o, [])
                if not accion:
                    break
                assert accion["tipo"] == "navegar"
                destinos.append(accion["href"])
                if len(destinos) == 1:
                    # Entre observación y actuación la plataforma puede cambiar la marca.
                    selector = f'a[href="{accion["href"]}"] .completed__indicator'
                    pagina.locator(selector).evaluate("(e) => e.textContent = ''")
                    rechazo = pagina.evaluate(
                        "(a) => {" + actuador + "\nreturn actuar(a);}", accion
                    )
                    assert rechazo["hecho"] is False
                    pagina.locator(selector).evaluate("(e) => e.textContent = 'Lesson complete'")
                resultado = pagina.evaluate("(a) => {" + actuador + "\nreturn actuar(a);}", accion)
                assert resultado["hecho"], resultado
                pagina.wait_for_url(accion["href"])
                o = observar()
                m.verificar(True, "", o)
            assert destinos == [CAP13 + "?page=1", CAP13 + "?page=2"]
            assert CAP13 + "?page=3" not in visitas
            assert estado == "terminada_con_pendientes"
            c = autonomia.cobertura(m.e)
            assert c["subpaginas_inspeccionadas"] == 2
            assert c["subpaginas_detectadas"] == 3
            assert c["lecciones_verificadas"] == 0
        finally:
            navegador.close()


def test_recupera_enlace_si_reaparece_sin_repetir_indefinidamente(base):  # noqa: F811
    o = vista(tema(2, CAP13, 1, "Chapter Overview"))
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    u = CAP13 + "?page=1"
    a = m.e["actividades"][u]
    a.update(estado=autonomia.BLOQUEADA, nota="Su enlace no esta visible en el indice del curso")
    accion, estado = m.paso(o, [])
    assert estado == "en_curso" and accion["href"] == u
    assert accion["requiere_completada"]
    a.update(estado=autonomia.BLOQUEADA, nota="Su enlace no esta visible en el indice del curso")
    accion, estado = m.paso(o, [])
    assert accion is None and estado == "terminada_con_pendientes"


def test_observacion_sin_padre_no_inventa_capitulo(base):  # noqa: F811
    o = vista(Elemento(ref=5, nombre="Unknown topic", tema=True, tipo="enlace",
                        padre_observado=True, completada=None))
    o.url = CAP14 + "?page=1"
    o.indice_truncado = True
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    assert "temas_sin_direccion" not in m.e["actividades"][CAP14]
    assert autonomia.cobertura(m.e)["temas_sin_padre"] == 1
    assert autonomia.cobertura(m.e)["indice_truncado"]
