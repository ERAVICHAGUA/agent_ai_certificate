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
