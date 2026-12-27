"""Regresiones de velocidad, identidad del control y orden real del índice."""

import shutil
import subprocess
from pathlib import Path

import pytest

from backend import config
from backend.agent import autonomia
from backend.agent.observacion import Elemento, Observacion, TextoMarco
from tests.test_autonomia import PORTAL, base, indice, motor_de  # noqa: F401
from tests.test_core import api, vista  # noqa: F401

SCORM = "https://scorm.thoughtindustries.com"


def marco(*controles, **mas):
    return TextoMarco(
        origen=SCORM, marco=3, texto="Material de estudio autorizado. " * 30,
        controles=list(controles), **mas,
    )  # fmt: skip


def test_no_abre_diccionario_control_sin_nombre_ni_marco_ajeno(base):  # noqa: F811
    o = indice()
    m = motor_de(base, o, nivel="repaso")
    extra = TextoMarco(
        origen="https://otro.example", marco=88, texto="Extensión de diccionario",
        controles=[Elemento(ref=0, tipo="boton", nombre="Continue")],
    )
    lectura = marco(
        Elemento(ref=0, tipo="desplegable", nombre="", expandido=False),
        Elemento(ref=1, tipo="desplegable", nombre="Verbo: publicar", expandido=False),
        Elemento(ref=2, tipo="boton", nombre="Continue", identidad="42"),
    )
    accion, _ = m.paso(o, [extra, lectura])
    assert accion["marco"] == 3
    assert accion["nombre"] == "Continue" and accion["identidad"] == "42"


def test_verifica_el_control_aunque_cambie_su_indice(base):  # noqa: F811
    o = indice()
    m = motor_de(base, o, nivel="repaso")
    c = Elemento(
        ref=3, tipo="desplegable", nombre="Video Transcript", expandido=False, identidad="12"
    )
    accion, _ = m.paso(o, [marco(c)])
    assert accion["tipo"] == "expandir"
    expandido = c.model_copy(update={"ref": 15, "expandido": True})
    m.verificar(True, "", o, [marco(expandido)])
    assert m.e["actividades"][PORTAL + "uno"]["visto"]["desplegados"] == 1


def test_verifica_cambio_de_texto_fuera_del_prefijo_truncado(base):  # noqa: F811
    o = indice()
    m = motor_de(base, o, nivel="repaso")
    c = Elemento(ref=1, tipo="boton", nombre="Continue")
    m.paso(o, [marco(c, firma_texto="30001:1234")])
    m.verificar(True, "", o, [marco(c, firma_texto="30500:5678")])
    confirmados = m.e["actividades"][PORTAL + "uno"]["visto"]["confirmados"]
    assert confirmados[0]["cambio_texto"] is True


def test_no_reabre_un_subtema_actual_o_ya_confirmado(base):  # noqa: F811
    o = indice()
    m = motor_de(base, o, nivel="repaso")
    a = Elemento(ref=0, tipo="enlace", nombre="Subtema A", ancla="#/a")
    b = Elemento(ref=1, tipo="enlace", nombre="Subtema B", ancla="#/b")
    accion, _ = m.paso(o, [marco(a, b, ruta_interna="#/a")])
    assert accion["ancla"] == "#/b"
    m.verificar(True, "", o, [marco(a, b, ruta_interna="#/b")])
    siguiente, _ = m.paso(o, [marco(a, b, ruta_interna="#/b")])
    assert siguiente["ancla"] == "#/a"
    m.verificar(True, "", o, [marco(a, b, ruta_interna="#/a")])
    siguiente, _ = m.paso(o, [marco(a, b, ruta_interna="#/a")])
    assert not siguiente or siguiente.get("ancla") not in ("#/a", "#/b")


def test_no_inicia_laboratorio_personal_del_portal(base):  # noqa: F811
    o = indice()
    m = motor_de(base, o, nivel="repaso")
    c = Elemento(ref=1, tipo="enlace", nombre="Lesson 6 - Lab 6.1", ancla="#/lab")
    m.paso(o, [marco(c)])
    a = m.e["actividades"][PORTAL + "uno"]
    assert a["estado"] == autonomia.PERSONA
    assert "laboratorio pendiente" in a["nota"]
    assert (m.e.get("accion") or {}).get("ancla") != "#/lab"


def test_capitulos_descubiertos_tarde_recuperan_posicion(base):  # noqa: F811
    def enlace(ref, cap, pos, nombre, sufijo):
        return Elemento(
            ref=ref, tipo="enlace", nombre=nombre, href=PORTAL + sufijo,
            navegacion=True, completada=True, grupo=f"Capitulo {cap}",
            capitulo_pos=cap, leccion_pos=pos,
        )  # fmt: skip

    o = Observacion(
        url=PORTAL + "tres",
        elementos=[enlace(0, 3, 2, "Knowledge Check", "tres-q")],
    )
    m = motor_de(base, o, nivel="repaso")
    m.descubrir(o)
    o.elementos += [
        enlace(1, 1, 1, "Uno", "uno"),
        enlace(2, 3, 1, "Tres", "tres"),
    ]
    m.descubrir(o)
    assert list(m.e["actividades"]) == [PORTAL + x for x in ("uno", "tres", "tres-q")]
    assert list(autonomia.jerarquia(m.e).values()) == ["1.1", "3.1", "3.2"]
    assert m.e["actividades"][PORTAL + "tres-q"]["estado"] == autonomia.PERSONA


def test_ejecutor_ligero_mide_y_no_reconstruye_el_plan(api, monkeypatch):  # noqa: F811
    r = api.post("/agente/iniciar", json=vista(objetivo="recorre el curso")).json()
    identificador = r["id"]

    def no_plan(*_):
        raise AssertionError("El ejecutor no necesita el plan completo")

    with monkeypatch.context() as mp:
        mp.setattr(autonomia, "plan", no_plan)
        lite = api.get(f"/agente/tareas/{identificador}?ligero=true").json()
        assert lite["orden"] == r["orden"] and "plan" not in lite
        sig = api.post(
            f"/agente/{identificador}/paso?ligero=true",
            json=vista(orden=r["orden"], duraciones=dict(
                accion_ms=300, observacion_ms=400, consulta_ms=50,
            )),
        ).json()
        assert "plan" not in sig and sig["id"] == identificador
    completo = api.get(f"/agente/tareas/{identificador}").json()
    assert completo["rendimiento"]["pasos"] == 1
    assert completo["rendimiento"]["sumas_ms"]["accion_ms"] == 300
    assert completo["rendimiento"]["sumas_ms"]["decision_ms"] >= 0


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js no instalado")
def test_espera_adaptativa_se_activa_y_no_acumula_otra_espera():
    js = r"""
const vm = require('node:vm');
const fs = require('node:fs');
const assert = require('node:assert/strict');
let observer;
let clicks = 0;
const espera = [];
const boton = {
  isConnected: true, disabled: false, innerText: 'Continue',
  getAttribute: () => null, closest: () => null, scrollIntoView() {},
  click() { clicks++; observer(); },
};
const contexto = {
  console, window: {top: {}}, location: {hostname: 'example.com'},
  document: {documentElement: {}},
  MutationObserver: class { constructor(cb) {observer = cb;} observe() {} disconnect() {} },
  setTimeout: (fn, ms) => {espera.push(ms); return setTimeout(fn, ms === 200 ? 1 : ms);},
  clearTimeout,
  certiagentRefs: [boton], certiagentControlIds: new WeakMap([[boton, '42']]),
};
vm.createContext(contexto);
vm.runInContext(fs.readFileSync('extension/actuador.js', 'utf8'), contexto);
(async () => {
  const accion = {tipo: 'avanzar', marco: 3, ref: 0, identidad: '42'};
  const r = await contexto.actuar(accion);
  assert.equal(r.hecho, true);
  assert.equal(r.asentada, true);
  assert.equal(clicks, 1);
  assert.deepEqual(espera, [2300, 200]); // canceló el máximo al estabilizarse
  assert.equal((await contexto.actuar({...accion, identidad: 'otra'})).hecho, false);
  assert.equal(clicks, 1);
  const ctx = {console, chrome: {scripting: {executeScript: async () => [{result: r}]}}};
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync('extension/nucleo.js', 'utf8'), ctx);
  ctx.actuar = () => {};
  // Si intenta dormir otra vez, falla la prueba.
  ctx.setTimeout = () => {throw Error('Espera redundante');};
  assert.equal((await ctx.hacer(9, accion)).asentada, true);
})().catch(e => { console.error(e); process.exitCode = 1; });
"""
    salida = subprocess.run(
        [shutil.which("node"), "-e", js],
        cwd=Path(config.RAIZ), capture_output=True, text=True, timeout=10,
    )
    assert salida.returncode == 0, salida.stderr


def test_cambio_tardio_se_confirma_sin_pulsar_dos_veces(base):  # noqa: F811
    o = indice()
    m = motor_de(base, o, nivel="repaso")
    c = Elemento(ref=1, tipo="boton", nombre="Continue")
    antes = marco(c)
    accion, _ = m.paso(o, [antes])
    assert accion["tipo"] == "avanzar"
    m.verificar(True, "", o, [antes], rapida=True)
    assert m.e["actividades"][PORTAL + "uno"]["visto"]["bloques"] == 0
    siguiente, _ = m.paso(o, [antes])
    assert siguiente["tipo"] == "observar" and siguiente["confirmar_marco"]
    despues = marco(c, firma_texto="3010:abc")
    m.verificar(True, "", o, [despues])
    assert m.e["actividades"][PORTAL + "uno"]["visto"]["bloques"] == 1
    assert "confirmacion_pendiente" not in m.e


def test_sin_efecto_tras_verificacion_no_se_repite(base):  # noqa: F811
    o = indice()
    m = motor_de(base, o, nivel="repaso")
    antes = marco(Elemento(ref=1, tipo="boton", nombre="Continue"))
    m.paso(o, [antes])
    m.verificar(True, "", o, [antes], rapida=True)
    assert m.paso(o, [antes])[0]["tipo"] == "observar"
    m.verificar(True, "", o, [antes])
    assert m.e["actividades"][PORTAL + "uno"]["estado"] == autonomia.BLOQUEADA
    assert "confirmacion_pendiente" not in m.e
