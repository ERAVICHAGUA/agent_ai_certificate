"""Prueba la logica JS de la extension sin necesitar descargar un navegador."""

import shutil
import subprocess
from pathlib import Path

import pytest

from backend import config


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js no instalado")
def test_no_duplica_aula_real_y_no_solicita_permisos_de_otra_pestana():
    js = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
let nuevas = 0;
const permisos = [];
const contexto = {
  URL, console,
  LEIBLE: /^https:/,
  pestana: {id: 8, url: 'https://a.example/curso'},
  $: () => ({addEventListener() {}}),
  setTimeout() {},
  cargada: async () => {}, asentada: async () => {},
  pedir: async () => ({marcos: ['https://marco-a.example']}),
  chrome: {
    storage: {local: {get: async () => ({})}},
    tabs: {
      get: async () => {throw Error('No tab');},
      create: async () => {nuevas++; return {id: 99};},
      update: async () => {},
      onActivated: {addListener() {}}, onUpdated: {addListener() {}},
    },
    permissions: {request: async ({origins}) => {permisos.push(origins); return true;}},
  },
};
vm.createContext(contexto);
vm.runInContext(fs.readFileSync('extension/agente.js', 'utf8'), contexto);
(async () => {
  assert.equal(await contexto.pestanaPropia(), 8);
  assert.equal(nuevas, 0);
  await contexto.consultarMarcos();
  await contexto.permisosDelCurso();
  assert.deepEqual(Array.from(permisos.at(-1)), ['https://a.example/*','https://marco-a.example/*']);
  contexto.pestana = {id: 9, url: 'https://b.example/otro'};
  await contexto.permisosDelCurso();
  assert.deepEqual(Array.from(permisos.at(-1)), ['https://b.example/*']);
  contexto.pestana = {id: 10, url: 'http://127.0.0.1:8010/curso.html'};
  assert.equal(await contexto.pestanaPropia(), 99);
  assert.equal(nuevas, 1);
})().catch(e => {console.error(e); process.exitCode = 1;});
"""
    salida = subprocess.run(
        [shutil.which("node"), "-e", js],
        cwd=Path(config.RAIZ),
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert salida.returncode == 0, salida.stderr


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js no instalado")
def test_inicio_no_confunde_tarea_historica_y_rechaza_backend_antiguo():
    js = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const elementos = new Map();
const $ = (id) => {
  if (!elementos.has(id)) elementos.set(id, {
    value: 'Mi nuevo objetivo', textContent: '', disabled: false, options: [],
    addEventListener() {}, replaceChildren() {},
  });
  return elementos.get(id);
};
const vieja = {id: 4, estado: 'terminada_con_pendientes', objetivo: 'Objetivo previo',
  historica: true, version_backend: '0.9.5', plan: [], historial: [], errores: [],
  guardado: {}, permisos: []};
const nueva = {...vieja, id: 5, estado: 'en_curso', historica: false,
  objetivo: 'Mi nuevo objetivo'};
let resolverVieja;
let permitir;
let versionServidor = '0.9.4';
let inicios = 0;
const contexto = {
  URL, Date, console, LEIBLE: /^https:/, $,
  pestana: {id: 8, url: 'https://a.example/curso'}, trabajo: null,
  crear() {}, comprensible: e => e.message, setTimeout() {}, clearTimeout() {},
  leerPestana: async () => ({observacion: {}}), concedidosDe: async () => [],
  pedir: async ruta => {
    if (ruta === '/openapi.json') return {info: {version: versionServidor}};
    if (ruta.includes('/tareas/')) return new Promise(r => { resolverVieja = r; });
    throw Error(ruta);
  },
  enviar: async (ruta, cuerpo) => {
    assert.equal(ruta, '/agente/iniciar');
    assert.equal(cuerpo.objetivo, nueva.objetivo);
    inicios++;
    return nueva;
  },
  chrome: {
    storage: {local: {get: async () => ({propia: {id: 4, tabId: 8}}), set: async () => {}}},
    tabs: {update: async () => {}, onActivated: {addListener() {}}, onUpdated: {addListener() {}}},
    permissions: {request: async () => new Promise(r => { permitir = r; })},
    runtime: {getManifest: () => ({version: '0.9.5'}), sendMessage: async () => true},
  },
};
vm.createContext(contexto);
vm.runInContext(fs.readFileSync('extension/agente.js', 'utf8'), contexto);
(async () => {
  await contexto.mostrar(vieja);
  const recuperar = contexto.recuperarTarea();
  await Promise.resolve();
  const arranque = contexto.arrancar(false);
  assert.equal($('agenteAviso').textContent, 'Iniciando nueva tarea…');
  assert.equal($('agentePausar').disabled, true);
  assert.equal($('agenteDetener').disabled, true);
  await contexto.arrancar(false); // doble clic mientras espera el permiso
  permitir(true);
  await arranque;
  assert.equal(inicios, 0);
  assert.match($('agenteAviso').textContent, /Versión del backend: 0.9.4/);
  versionServidor = '0.9.5';
  const arranqueReal = contexto.arrancar(false);
  permitir(true);
  await arranqueReal;
  resolverVieja(vieja);
  await recuperar;
  assert.equal(inicios, 1);
  assert.equal($('agenteObjetivo').textContent, nueva.objetivo);
  assert.match($('agenteEjecucion').textContent, /^#5/);
  assert.equal($('agentePausar').disabled, false);
})().catch(e => {console.error(e); process.exitCode = 1;});
"""
    salida = subprocess.run(
        [shutil.which("node"), "-e", js],
        cwd=Path(config.RAIZ),
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert salida.returncode == 0, salida.stderr


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js no instalado")
def test_ejecutor_no_actua_con_backend_de_otra_version():
    js = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
let aviso = '';
let soltada = false;
let abortada = false;
const evento = () => ({addListener() {}});
const contexto = {
  console, performance: {now: () => 0}, importScripts() {},
  pedir: async () => ({estado: 'en_curso', version_backend: '0.9.4'}),
  hacer: async () => {throw Error('No debe actuar');},
  chrome: {
    storage: {local: {
      get: async () => ({}),
      remove: async () => {abortada = true;},
      set: async dato => {aviso = dato.aviso;},
    }},
    runtime: {getManifest: () => ({version: '0.9.5'}), onMessage: evento(), onStartup: evento()},
    power: {releaseKeepAwake() {soltada = true;}},
    sidePanel: {setPanelBehavior() {}}, action: {onClicked: evento()},
    permissions: {onAdded: evento()}, alarms: {onAlarm: evento(), clear: async () => {}},
  },
};
vm.createContext(contexto);
vm.runInContext(fs.readFileSync('extension/fondo.js', 'utf8'), contexto);
(async () => {
  assert.equal(await contexto.turno({id: 4, tabId: 8}), false);
  assert.equal(soltada, true);
  assert.equal(abortada, true);
  assert.match(aviso, /backend y la extensión no coinciden/);
})().catch(e => {console.error(e); process.exitCode = 1;});
"""
    salida = subprocess.run(
        [shutil.which("node"), "-e", js],
        cwd=Path(config.RAIZ),
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert salida.returncode == 0, salida.stderr
