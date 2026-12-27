"""Regresiones de las subpáginas, recuperación y prácticas autorizadas (sin portal real)."""

import shutil
import subprocess

import pytest
from sqlalchemy.orm import Session

from backend import config
from backend.agent import autonomia, paginas
from backend.agent.observacion import Elemento, TextoMarco
from backend.api.panel import clave_curso
from backend.models.tablas import EjecucionAgente
from tests.test_autonomia import PORTAL, Elige, base, indice, leccion, motor_de, practica  # noqa: F401
from tests.test_core import api  # noqa: F401

UNO = PORTAL + "uno"
SCORM = "https://scorm.thoughtindustries.com"


def subtema(ref, pagina, completada=True, raiz="uno"):
    return leccion(
        ref, "Introduction" if pagina == 1 else f"Tema {pagina}",
        f"{raiz}?page={pagina}", completada, tema=True,
    )


def lectura(pagina, *temas):
    o = indice(f"uno?page={pagina}", *temas)
    o.encabezados = ["Introduction" if pagina == 1 else f"Tema {pagina}"]
    o.texto = "Contenido visible de práctica y documentación sobre permisos. " * 12
    return o


def test_url_pagina_sin_tokens_y_sin_colision():
    assert paginas.canonica(UNO + "?page=2&token=secreto#texto") == UNO + "?page=2"
    assert paginas.canonica(UNO + "?page=2&page=3") == UNO
    assert paginas.canonica("https://example.com/x?page=2&token=x") == "https://example.com/x"
    assert paginas.coincide(UNO + "?page=1", UNO)
    assert not paginas.coincide(UNO + "?page=10", UNO + "?page=1")
    assert not paginas.coincide(UNO + "?page=1", UNO + "?page=2")


def test_subpaginas_no_se_mezclan_y_padre_solo_cierra_con_hijos(base):  # noqa: F811
    temas = [subtema(3, 2), subtema(4, 1)]
    o = lectura(1, *temas)
    m = motor_de(base, o, nivel="repaso")
    a, estado = m.paso(o, [])
    datos = m.e["actividades"]
    assert list(datos)[:3] == [UNO, UNO + "?page=1", UNO + "?page=2"]
    assert datos[UNO]["agrupador"] and datos[UNO]["estado"] == autonomia.PENDIENTE
    assert autonomia.evidencia_valida(datos[UNO + "?page=1"])
    assert not autonomia.evidencia_valida(datos[UNO + "?page=2"])
    assert estado == "en_curso" and a["href"] == UNO + "?page=2"
    o2 = lectura(2, *temas)
    m.verificar(True, "", o2)
    m.paso(o2, [])
    assert datos[UNO + "?page=2"]["estado"] == autonomia.HECHA
    assert datos[UNO]["estado"] == autonomia.HECHA
    assert datos[UNO]["evidencia"]["alcance"] == "subpaginas_detectadas"
    assert autonomia.cobertura(m.e)["subpaginas_inspeccionadas"] == 2


def test_tema_no_completado_no_se_abre_ni_da_por_leido(base):  # noqa: F811
    temas = [subtema(3, 1), subtema(4, 2, False)]
    o = lectura(1, *temas)
    m = motor_de(base, o, nivel="repaso")
    accion, estado = m.paso(o, [])
    a = m.e["actividades"]
    assert estado == "terminada_con_pendientes"
    assert accion is None and a[UNO + "?page=2"]["estado"] == autonomia.PERSONA
    assert a[UNO]["estado"] == autonomia.PENDIENTE
    assert not autonomia.evidencia_valida(a[UNO])


def test_pagina_sin_enlace_no_finge_cobertura_completa(base):  # noqa: F811
    o = lectura(1, Elemento(ref=4, nombre="Otro tema", tipo="enlace", tema=True))
    m = motor_de(base, o, nivel="repaso")
    _, estado = m.paso(o, [])
    assert estado == "terminada_con_pendientes"
    assert m.e["actividades"][UNO]["temas_sin_direccion"] == ["Otro tema"]
    assert autonomia.cobertura(m.e)["temas_sin_direccion"] == 1
    assert not autonomia.evidencia_valida(m.e["actividades"][UNO])
    m.descubrir(lectura(1, subtema(5, 1)))
    assert autonomia.cobertura(m.e)["temas_sin_direccion"] == 1


def test_tema_de_cuestionario_no_se_abre_aunque_aparezca_completado(base):  # noqa: F811
    o = indice("otra", subtema(9, 1, raiz="control"))
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    a = m.e["actividades"][PORTAL + "control?page=1"]
    assert a["estado"] == autonomia.PERSONA
    assert not m._permitida(PORTAL + "control?page=1", a)


def test_avance_real_supera_80_bloques_y_no_repite_estado(base):  # noqa: F811
    o = indice()
    m = motor_de(base, o, nivel="repaso")
    c = Elemento(ref=0, tipo="boton", nombre="Continue")

    def marco(n):
        return TextoMarco(
            marco=3, origen=SCORM, firma_texto=f"1000:{n}",
            texto="Contenido autorizado para repaso. " * 40, controles=[c],
        )

    for i in range(85):
        accion, estado = m.paso(o, [marco(i)])
        assert estado == "en_curso" and accion["tipo"] == "avanzar", i
        m.verificar(True, "", o, [marco(i + 1)])
    dato = m.e["actividades"][UNO]
    assert dato["visto"]["bloques"] == 85
    m.paso(o, [marco(4).model_copy(update={"marco": 88})])
    assert dato["estado"] == autonomia.BLOQUEADA
    assert "estado ya recorrido" in dato["nota"]


def test_revision_pendiente_conserva_historial_y_no_habilita_quizzes(api):  # noqa: F811
    o = indice("uno")
    e = autonomia.nuevo_estado("Completa todo lo permitido", o, "repaso", "repaso")
    e.update(pasos=505, version_inicio="0.9.5", historial=["anterior"])
    e["actividades"] = {
        UNO: dict(nombre="Uno", estado=autonomia.BLOQUEADA, tipo="leccion",
                  grupo="Capitulo", completada=True, intentos=3, nota="Fallo antiguo"),
        PORTAL + "dos": dict(nombre="Dos", estado=autonomia.PENDIENTE, tipo="leccion",
                             completada=False, grupo="Capitulo", intentos=0, nota=""),
        PORTAL + "control": dict(nombre="Knowledge Check", estado=autonomia.PERSONA,
                                 tipo="cuestionario", completada=True, grupo="Capitulo",
                                 intentos=0, nota="Evaluacion personal"),
    }
    with Session(api.app.state.motor) as s:
        fila = EjecucionAgente(
            objetivo=e["objetivo"], curso=clave_curso(o.url), plataforma="Linux Foundation",
            estado="terminada_con_pendientes", datos=e,
        )
        s.add(fila)
        s.commit()
        identificador = fila.id
    antes = api.get(f"/agente/tareas/{identificador}").json()
    assert antes["cobertura"]["revisables"] == 1
    r = api.post(
        f"/agente/{identificador}/reanudar",
        json={"url": o.url, "observacion": o.model_dump(), "marcos": []},
    )
    assert r.status_code == 200
    assert r.json()["id"] == identificador and r.json()["version_inicio"] == "0.9.5"
    with Session(api.app.state.motor) as s:
        datos = s.get(EjecucionAgente, identificador).datos
        assert datos["pasos"] >= 505 and "anterior" in datos["historial"]
        assert datos["actividades"][PORTAL + "control"]["estado"] == autonomia.PERSONA
        assert datos["actividades"][PORTAL + "dos"]["completada"] is False


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js no instalado")
def test_observador_conserva_pagina_y_descarta_otros_parametros():
    js = r"""
const vm = require('node:vm'), fs = require('node:fs'), assert = require('node:assert/strict');
const codigo = fs.readFileSync('extension/observador.js', 'utf8');
const ctx = {
  URL, location: {hash: '', href: 'https://trainingportal.linuxfoundation.org/learn/course/x/c/l?page=2&token=secreto#x'},
  document: {
    documentElement: {querySelectorAll: () => []},
    body: {innerText:'', nodeType: 1, tagName:'BODY', matches:()=>false,
      getClientRects:()=>[1], closest:()=>null, childNodes:[]},
    querySelector:()=>null, querySelectorAll:()=>[], title: 'Curso',
  },
  getComputedStyle:()=>({visibility:'visible',display:'block'}),
};
vm.createContext(ctx);
vm.runInContext(codigo,ctx);
assert.equal(ctx.observar().url, 'https://trainingportal.linuxfoundation.org/learn/course/x/c/l?page=2');
ctx.location.href='https://example.com/x?page=2&token=secreto';
assert.equal(ctx.observar().url,'https://example.com/x');
"""
    r = subprocess.run(
        [shutil.which("node"), "-e", js], cwd=config.RAIZ,
        capture_output=True, text=True, timeout=10,
    )
    assert r.returncode == 0, r.stderr


def test_no_certifica_una_subpagina_si_aun_muestra_el_tema_anterior(base):  # noqa: F811
    temas = [subtema(3, 1), subtema(4, 2)]
    o = lectura(2, *temas)
    o.encabezados = ["Introduction"]
    m = motor_de(base, o, nivel="repaso")
    accion, _ = m.paso(o, [])
    assert accion["tipo"] == "observar"
    assert not autonomia.evidencia_valida(m.e["actividades"][UNO + "?page=2"])


def test_practica_permitida_utiliza_modelo_sin_habilitar_cuestionarios_externos(base):  # noqa: F811
    o = practica()
    ia = Elige()
    m = motor_de(base, o, ia)
    a, _ = m.paso(o, [])
    assert a["tipo"] == "responder" and ia.pedidos
    m.verificar(True, "", practica("Correcto"))
    m.paso(practica("Correcto"), [])
    assert next(iter(m.e["ejercicios"].values()))["estado"] == "correcto"

    externo = indice("uno")
    externo.ejercicios = o.ejercicios
    ia = Elige()
    m = motor_de(base, externo, ia, nivel="repaso")
    a, _ = m.paso(externo, [])
    assert not a or a["tipo"] != "responder"
    assert not m.e["ejercicios"]
