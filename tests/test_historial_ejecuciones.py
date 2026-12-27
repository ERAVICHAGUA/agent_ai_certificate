"""Regresión del selector de histórico: #8 detenida no oculta #7 parcial."""

import shutil
import subprocess

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.agent import autonomia
from backend.api.panel import clave_curso
from backend.models.tablas import EjecucionAgente
from tests.test_autonomia import PORTAL, indice
from tests.test_core import api  # noqa: F401


def test_lista_por_curso_sin_alterar_ejecuciones_y_reanuda_la_elegida(api):  # noqa: F811
    o = indice("uno")
    curso = clave_curso(o.url)
    e = autonomia.nuevo_estado("Repasar", o, "repaso", "repaso")
    e["actividades"][PORTAL + "uno"] = dict(
        nombre="Uno", grupo="Capitulo", estado=autonomia.BLOQUEADA, tipo="leccion",
        completada=True, intentos=3, nota="fallo anterior",
    )
    with Session(api.app.state.motor) as s:
        for id, estado, clave in [
            (7, "terminada_con_pendientes", curso), (8, "detenida", curso),
            (9, "detenida", "https://example.com/otro"),
        ]:
            s.add(EjecucionAgente(id=id, objetivo="Repasar", curso=clave,
                                  plataforma="Linux Foundation", estado=estado, datos=e))
        s.commit()
        antes = {f.id: (f.estado, f.datos) for f in s.scalars(select(EjecucionAgente))}
    lista = api.get("/agente/ejecuciones", params={"url": o.url}).json()
    assert [x["id"] for x in lista] == [8, 7]
    assert lista[1]["revisables"] == 1
    assert api.get("/agente/actual", params={"url": o.url}).json()["id"] == 8
    assert api.get("/agente/tareas/7").json()["curso_url"] == curso
    with Session(api.app.state.motor) as s:
        assert {f.id: (f.estado, f.datos) for f in s.scalars(select(EjecucionAgente))} == antes
    r = api.post("/agente/7/reanudar", json={"url": o.url, "observacion": o.model_dump()})
    assert r.status_code == 200 and r.json()["id"] == 7
    with Session(api.app.state.motor) as s:
        assert (s.get(EjecucionAgente, 8).estado, s.get(EjecucionAgente, 8).datos) == antes[8]
        assert (s.get(EjecucionAgente, 9).estado, s.get(EjecucionAgente, 9).datos) == antes[9]
        assert len(s.scalars(select(EjecucionAgente)).all()) == 3


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js no instalado")
def test_panel_selecciona_la_7_sin_arrancar_y_revisa_solo_al_pulsar():
    js = r"""
const vm = require('node:vm'), fs = require('node:fs'), assert = require('node:assert/strict');
const nodos = new Map();
const $ = id => {
  if (!nodos.has(id)) nodos.set(id, {value: '', options: [], textContent: '',
    replaceChildren() {this.options = [];}, addEventListener() {}});
  return nodos.get(id);
};
const curso = 'https://trainingportal.linuxfoundation.org/learn/course/linux';
const base = {curso_url: curso, creado: '2026-12-27T14:00:00', version_backend: '0.9.8',
  version_inicio: '0.9.7', objetivo:'Repasar', plan: [], historial: [], errores: [],
  permisos: [], guardado: {}, cobertura:{revisables:10}};
const siete = {...base, id:7, estado:'terminada_con_pendientes'};
const ocho = {...base, id:8, estado:'detenida', cobertura:{revisables:0}};
const datos = {propia:{id:8, tabId:3}};
let ochoActivo = false;
const posts = [], mensajes = [], escrituras = [];
const ctx = {
  URL, Date, console, $, LEIBLE: /^https:/, trabajo:null,
  pestana:{id:3,url:curso+'/capitulo/leccion'},
  setTimeout(){}, clearTimeout(){}, comprensible:e=>e.message,
  crear(p, tag, texto) {
    const n={textContent:texto}; if(tag==='option') p.options.push(n); return n;
  },
  pedir:async ruta=>{
    if(ruta.startsWith('/agente/ejecuciones?')) {
      return [ocho,siete].map(e=>({...e,revisables:e.cobertura.revisables}));
    }
    if(ruta==='/agente/tareas/7') return siete;
    if(ruta==='/agente/tareas/8') return ochoActivo ? {...ocho,estado:'en_curso'} : ocho;
    if(ruta==='/openapi.json') return {info:{version:'0.9.8'}};
    throw Error(ruta);
  },
  enviar:async (ruta)=>{posts.push(ruta);return {...siete,estado:'en_curso'};},
  leerPestana:async()=>({observacion:{}}), concedidosDe:async()=>[],
  chrome:{storage:{local:{get:async()=>datos,
    set:async d=>{escrituras.push(d);Object.assign(datos,d);}}},
    tabs:{update:async()=>{},onActivated:{addListener(){}},onUpdated:{addListener(){}}},
    permissions:{request:async()=>true},
    runtime:{getManifest:()=>({version:'0.9.8'}),sendMessage:async m=>{mensajes.push(m);}},
  },
};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('extension/agente.js','utf8'),ctx);
(async()=>{
  await ctx.recuperarTarea();
  await new Promise(setImmediate);
  assert.equal($('agenteEjecucion').textContent.startsWith('#8'),true);
  assert.equal($('agenteEjecuciones').options.length,2);
  $('agenteEjecuciones').value='7';
  await ctx.seleccionarEjecucion();
  await new Promise(setImmediate);
  assert.equal($('agenteEjecucion').textContent.startsWith('#7'),true);
  assert.equal($('agenteReanudar').textContent,'Revisar pendientes');
  assert.equal($('agenteReanudar').disabled,false);
  assert.equal(datos.propia.id,8);
  assert.equal(posts.length+mensajes.length+escrituras.length,0);
  // Al recuperar por cambio de pestaña no reemplaza la selección manual con #8.
  await ctx.recuperarTarea();
  assert.equal($('agenteEjecucion').textContent.startsWith('#7'),true);
  ochoActivo = true;
  datos.tarea = {id:8,tabId:3};
  await ctx.arrancar(true);
  assert.equal(posts.length,0);
  assert.match($('agenteAviso').textContent,/otra ejecución activa/);
  ochoActivo = false;
  delete datos.tarea;
  await ctx.arrancar(true);
  assert.deepEqual(posts,['/agente/7/reanudar']);
  assert.equal(datos.propia.id,7);
  assert.equal(mensajes[0].conducir.id,7);
  assert.equal($('agenteEjecuciones').disabled,true);
})().catch(e=>{console.error(e);process.exitCode=1;});
"""
    resultado = subprocess.run([shutil.which("node"), "-e", js], capture_output=True,
                               text=True, timeout=10)
    assert resultado.returncode == 0, resultado.stderr
