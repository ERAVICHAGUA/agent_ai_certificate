"""Regresiones derivadas de la auditoría de #7; datos sintéticos, no del portal real."""

import shutil
import subprocess
from copy import deepcopy

import pytest
from sqlalchemy.orm import Session

from backend.agent import autonomia
from backend.agent.observacion import Elemento, Observacion, TextoMarco
from backend.api.panel import clave_curso
from backend.models.tablas import EjecucionAgente
from tests.test_autonomia import PORTAL, base, indice, motor_de  # noqa: F401
from tests.test_core import api  # noqa: F401

SCORM = "https://scorm.thoughtindustries.com"


def evidencia(url, agregado=False):
    return {
        "esquema": autonomia.ESQUEMA_EVIDENCIA, "inspeccionada": True, "url": url,
        "huella": "abc123", "revision_paginas": 2,
        **({"alcance": "subpaginas_detectadas"} if agregado else {"caracteres": 1200}),
    }


def escenario():
    o = Observacion(url=PORTAL + "capitulo/lesson-0?page=1", titulo="Linux")
    e = autonomia.nuevo_estado("Repasar", o, "repaso", "Auditoría")
    actividades = e["actividades"]
    for i in range(74):
        url = PORTAL + f"capitulo/lesson-{i}"
        a = dict(nombre=f"Leccion {i}", grupo="Capitulo", tipo="leccion",
                 estado=autonomia.PENDIENTE, completada=i < 18, intentos=0, nota="")
        if i < 21:  # se reproduce la marca errónea comunicada en la auditoría
            a.update(tema=True, padre=PORTAL + "capitulo/lesson-20")
        if i < 8:
            a.update(estado=autonomia.HECHA, agrupador=True, evidencia=evidencia(url, True))
        elif 11 <= i < 19:
            a.update(estado=autonomia.PERSONA, evidencia=evidencia(url))
        actividades[url] = a
        if i < 11:
            hijo = url + "?page=1"
            estado = (autonomia.HECHA if i < 8 else
                      autonomia.BLOQUEADA if i < 10 else autonomia.PERSONA)
            actividades[hijo] = dict(nombre=f"Subpagina {i}", grupo="Capitulo", tipo="leccion",
                                     estado=estado, tema=True, padre=url, completada=True,
                                     nota="", intentos=0)
            if i < 8:
                actividades[hijo]["evidencia"] = evidencia(hijo)
    return o, e


def test_auditoria_conteo_y_deduplicacion_sin_modificar_base(api):  # noqa: F811
    o, e = escenario()
    with Session(api.app.state.motor) as s:
        s.add(EjecucionAgente(id=7, objetivo="Repasar", estado="terminada_con_pendientes",
                              curso=clave_curso(o.url), plataforma="Linux Foundation", datos=e))
        s.commit()
    r = api.get("/agente/tareas/7").json()
    c = r["cobertura"]
    assert (c["lecciones_detectadas"], c["subpaginas_detectadas"]) == (74, 11)
    assert (c["lecciones_verificadas"], c["lecturas_distintas"]) == (8, 16)
    assert c["bloqueos_tecnicos"] == 2 and c["practicas_resueltas"] == 0
    assert r["avance_agente"]["inspeccionadas"] == 16
    with Session(api.app.state.motor) as s:
        assert s.get(EjecucionAgente, 7).datos == e  # GET no migra la base ni abre páginas
    copia = deepcopy(e)
    autonomia.reparar_jerarquia(copia)
    raiz = PORTAL + "capitulo/lesson-20"
    assert not copia["actividades"][raiz].get("padre")
    assert not copia["actividades"][raiz].get("tema")
    assert copia["actividades"][raiz]["completada"] is False


def test_la_ultima_revision_diferencia_relecturas_de_nuevas():
    _, e = escenario()
    autonomia.reparar_jerarquia(e)
    autonomia.iniciar_medicion(e)
    vieja = PORTAL + "capitulo/lesson-0?page=1"
    nueva = PORTAL + "capitulo/lesson-8?page=1"
    e["actividades"][nueva]["evidencia"] = evidencia(nueva)
    e["ultima_revision"]["observadas"] = [vieja, vieja, nueva]
    e["pasos"] += 3
    assert autonomia.resumen_medicion(e) == {"nuevas": 1, "relecturas": 1, "pasos": 3}


def test_apertura_startup_no_es_inicio_y_sigue_exigiendo_cambio(base):  # noqa: F811
    o = indice("uno")
    control = Elemento(ref=0, tipo="desplegable", nombre="Startup applications", expandido=False)
    m = motor_de(base, o, nivel="repaso")
    marco = TextoMarco(origen=SCORM, marco=3, texto="Contenido de configuración. " * 40,
                       controles=[control])
    accion, _ = m.paso(o, [marco])
    assert accion["tipo"] == "expandir"
    abierto = control.model_copy(update={"expandido": True})
    despues = marco.model_copy(update={"controles": [abierto]})
    m.verificar(True, "", o, [despues])
    a = m.e["actividades"][PORTAL + "uno"]
    assert a["visto"]["desplegados"] == 1 and a["estado"] != autonomia.BLOQUEADA
    # Un transcript sin efecto no se da por resuelto a causa de la corrección.
    control = control.model_copy(update={"nombre": "Video Transcript"})
    marco = marco.model_copy(update={"controles": [control]})
    m = motor_de(base, o, nivel="repaso")
    m.paso(o, [marco])
    m.verificar(True, "", o, [marco])
    a = m.e["actividades"][PORTAL + "uno"]
    assert a["estado"] == autonomia.BLOQUEADA and not autonomia.evidencia_valida(a)
    assert a["visto"]["fallidos"][-1]["diagnostico"] == {
        "marco_presente": True, "huella_cambio": False, "texto_cambio": False,
        "control_visible": True,
    }


def test_raiz_ambigua_no_se_convierte_en_subtema_ni_autoriza_lectura(base):  # noqa: F811
    url = PORTAL + "capitulo/lesson"
    o = Observacion(url=url, titulo="Curso", elementos=[
        Elemento(ref=1, nombre="Lesson", tipo="enlace", href=url, navegacion=True,
                 es_leccion=True, tema=True, completada=False),
        Elemento(ref=2, nombre="Tema", tipo="enlace", href=url + "?page=1", tema=True,
                 completada=False),
    ])
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    raiz = m.e["actividades"][url]
    assert not raiz.get("tema") and raiz["completada"] is False
    assert not m._permitida(url, raiz)
    assert not m._permitida(url + "?page=1", m.e["actividades"][url + "?page=1"])


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js no instalado")
def test_observador_titulo_de_leccion_prevalece_sobre_contenedor_topics():
    js = r"""
const vm = require('node:vm'), fs = require('node:fs'), assert = require('node:assert/strict');
const raiz='https://trainingportal.linuxfoundation.org/learn/course/x/c/l';
const marca={textContent:'Lesson complete',querySelector:()=>null};
const enlace=(titulo,esLeccion)=>({tagName:'A',href:raiz+'?page=1',innerText:titulo,
  classList:{contains:()=>false},getClientRects:()=>[1],matches:()=>false,
  closest:s=>s==='.syllabus__topics'?{}:null,
  getAttribute:n=>n==='href'?raiz+'?page=1':null,hasAttribute:n=>n==='href',
  querySelector:s=>s==='.completed__indicator'?marca:
    s.includes('lesson--title-text')&&esLeccion?{textContent:titulo}:null,
});
const enlaces=[enlace('Lección',true),enlace('Página',false)];
const ctx={URL, location:{href:raiz+'?page=1',hash:''},
  document:{documentElement:{querySelectorAll:()=>enlaces},title:'Curso',
    body:{innerText:'',nodeType:1,matches:()=>false,getClientRects:()=>[1],
      closest:()=>null,childNodes:[],tagName:'BODY'},
    querySelector:()=>null,querySelectorAll:()=>[]},
  getComputedStyle:()=>({visibility:'visible',display:'block'}),
};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('extension/observador.js','utf8'),ctx);
const [leccion,tema]=ctx.observar().elementos;
assert.equal(leccion.tema,false);assert.equal(leccion.es_leccion,true);
assert.equal(leccion.href,raiz);assert.equal(leccion.completada,true);
assert.equal(tema.tema,true);assert.equal(tema.href,raiz+'?page=1');
"""
    r = subprocess.run([shutil.which("node"), "-e", js], capture_output=True, text=True, timeout=10)
    assert r.returncode == 0, r.stderr
