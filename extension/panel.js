// Panel de conversacion. Todo texto se escribe con textContent: nada de la pagina es HTML.
const $ = (id) => document.getElementById(id);
const LEIBLE = /^(https:\/\/|http:\/\/(localhost|127\.0\.0\.1):\d+\/)/;
const FASES = { interpretando: 'Entendiendo tu mensaje', ejecutando: 'Trabajando', accion: 'Actuando en la página',
  pausada: 'En pausa' };
const FIN = ['terminada', 'parcial', 'fallida', 'requiere_persona', 'detenida', 'error'];
const MOTORES = {
  reglas: 'Interpretado con reglas fijas',
  ollama: 'Interpretado con Ollama',
  'ollama+reglas': 'Interpretado con Ollama y reglas',
  memoria: 'Repite tu consulta anterior',
};
let pestana = null;
let trabajo = null;
let lectura = 0; // descarta historiales que llegan tarde
let pestanaTrabajo = null; // las acciones solo van a la pestana donde se pidieron

function crear(padre, etiqueta, texto, clase) {
  const e = document.createElement(etiqueta);
  e.textContent = texto;
  if (clase) e.className = clase;
  padre.appendChild(e);
  return e;
}

function mensaje(rol, texto, pie) {
  const e = crear($('conversacion'), 'div', texto, 'mensaje ' + rol);
  if (pie) crear(e, 'small', pie);
  e.scrollIntoView({ block: 'end' });
}

function registrar(texto) {
  crear($('registro'), 'li', new Date().toLocaleTimeString() + ' ' + texto);
  while ($('registro').children.length > 50) $('registro').firstChild.remove();
}

async function estado() {
  try {
    const datos = await pedir('/panel/estado');
    $('backend').classList.add('ok');
    $('ollama').classList.toggle('ok', datos.ollama.disponible);
    $('ollama').title = (datos.ollama.modelo || '') + ' ' + datos.ollama.detalle;
    $('herramientas').replaceChildren();
    datos.herramientas.forEach((h) => crear($('herramientas'), 'li', h.descripcion));
  } catch {
    $('backend').classList.remove('ok');
    $('ollama').classList.remove('ok');
    $('backend').title = 'Abre iniciar.bat';
  }
}

async function detectarPagina() {
  const [actual] = await chrome.tabs.query({ active: true, currentWindow: true });
  const cambio = !pestana || !actual || actual.url?.split('/').slice(0, 6).join('/')
    !== pestana.url?.split('/').slice(0, 6).join('/');
  pestana = actual;
  $('titulo').textContent = actual?.title || 'Sin página';
  $('direccion').textContent = actual?.url?.split(/[?#]/)[0] || '';
  if (actual?.url) {
    const u = new URL(actual.url), n = u.searchParams.get('page');
    if (u.protocol === 'https:' && ['trainingportal.linuxfoundation.org', 'linux.thoughtindustries.com'].includes(u.hostname)
        && u.pathname.startsWith('/learn/course/') && /^[1-9][0-9]{0,4}$/.test(n || '')) {
      $('direccion').textContent += '?page=' + n;
    }
  }
  if (cambio && !trabajo) {
    $('permitir').hidden = true;
    await historial();
  }
}

async function historial() {
  const esta = ++lectura;
  $('conversacion').replaceChildren();
  if (!LEIBLE.test(pestana?.url || '')) {
    mensaje('agente', 'Abre un curso en esta ventana para preguntar sobre él.');
    return;
  }
  try {
    const filas = await pedir('/panel/historial?url=' + encodeURIComponent(pestana.url.split(/[?#]/)[0]));
    if (esta !== lectura) return;
    filas.forEach((m) => mensaje(m.rol, m.texto));
    if (!filas.length) mensaje('agente', 'Abre el menú Lessons del curso y pregunta lo que necesites.');
  } catch {
    mensaje('agente', 'No hay conexión con el backend. Abre iniciar.bat.');
  }
}

// Para la conversacion: ademas de observar, envia el HTML sin scripts
async function copiarPagina(id) {
  const pagina = await leerPestana(id);
  const [{ result: html }] = await chrome.scripting.executeScript({ target: { tabId: id }, func: limpiar });
  await ofrecerMarcos(pagina.observacion.marcos);
  return { ...pagina, html, diagnostico: $('diagnostico').checked };
}

async function ofrecerMarcos(origenes) {
  const faltan = await marcosSinPermiso(origenes);
  $('permitir').hidden = !faltan.length;
  $('permitir').dataset.origenes = JSON.stringify(faltan);
  $('permitir').textContent = 'Permitir leer el marco de ' + faltan.map((o) => new URL(o).host).join(', ');
}

// Chrome pide permiso una vez por sitio; debe llamarse desde un clic
function permiso() {
  const origen = new URL(pestana.url).origin + '/*';
  return chrome.permissions.request({ origins: [origen] });
}

function ocupado(si) {
  $('enviar').disabled = si;
  $('sugerencias').querySelectorAll('button').forEach((b) => { b.disabled = si; });
}

// Ejecuta la accion que autorizo el backend y le cuenta que paso
async function ejecutarAccion(id, accion) {
  registrar(accion.texto);
  let resultado;
  if (accion.tipo === 'abrir_recurso') {
    await chrome.tabs.create({ url: accion.href, active: false });
    resultado = { hecho: true, motivo: '' };
  } else {
    const [{ result }] = await chrome.scripting.executeScript({
      target: { tabId: pestanaTrabajo }, func: actuar, args: [accion],
    });
    resultado = result || { hecho: false, motivo: 'La página se recargó' };
    if (accion.tipo === 'navegar' && resultado.hecho) { await dormir(300); await cargada(pestanaTrabajo); }
  }
  const pagina = await copiarPagina(pestanaTrabajo);
  await pedir('/panel/trabajos/' + id + '/resultado', {
    method: 'POST', body: JSON.stringify({ ...pagina, ...resultado }),
  });
}

async function seguir(id) {
  trabajo = id;
  $('tarea').hidden = false;
  for (;;) {
    const t = await pedir('/panel/trabajos/' + id);
    if (trabajo !== id) return;
    $('fase').textContent = t.accion && t.fase === 'accion' ? t.accion.texto : FASES[t.fase] || t.fase;
    $('pasos').replaceChildren();
    t.parcial.forEach((p) => crear($('pasos'), 'li', p));
    t.pasos.forEach((p) => crear($('pasos'), 'li', p.herramienta + ': ' + p.estado.replace('_', ' ')));
    const pausada = t.fase === 'pausada';
    $('reanudar').hidden = !pausada;
    $('pausar').hidden = pausada;
    if (pausada) { registrar('Tarea pausada'); return; }
    if (FIN.includes(t.fase)) {
      const pie = [MOTORES[t.motor], t.fase.replace('_', ' ')].filter(Boolean).join(' · ');
      mensaje('agente', t.respuesta || '', pie);
      registrar('Tarea ' + (t.tarea_id ?? '') + ' ' + t.fase);
      terminar();
      return;
    }
    if (t.fase === 'accion') await ejecutarAccion(id, t.accion);
    else await dormir(400);
  }
}

function terminar() {
  trabajo = null;
  $('tarea').hidden = true;
  ocupado(false);
  listas();
}

function comprensible(error) {
  const texto = String(error.message || error);
  if (/failed to fetch|networkerror/i.test(texto)) return 'No hay conexión con el backend. Abre iniciar.bat.';
  if (/cannot access|permission/i.test(texto)) return 'Falta el permiso para leer esta página.';
  if (/no tab with id|tab was closed/i.test(texto)) return 'La pestaña del curso se cerró.';
  if (/frame .*removed|navigat/i.test(texto)) return 'La página cambió mientras la leía. Vuelve a intentarlo.';
  return texto;
}

function fallo(error) {
  mensaje('agente', 'No se pudo completar. ' + comprensible(error));
  registrar('Error: ' + error.message);
  terminar();
}

async function preguntar(texto) {
  if (!texto || trabajo) return;
  if (!LEIBLE.test(pestana?.url || '')) {
    mensaje('agente', 'Abre primero un curso en esta ventana.');
    return;
  }
  try {
    if (!(await permiso())) throw new Error('No diste permiso para leer este sitio.');
    ocupado(true);
    trabajo = 'enviando'; // que un cambio de pagina no borre la conversacion
    lectura += 1;
    pestanaTrabajo = pestana.id;
    mensaje('persona', texto);
    $('instruccion').value = '';
    const pagina = await copiarPagina(pestanaTrabajo);
    const { trabajo: id } = await pedir('/panel/mensajes', {
      method: 'POST', body: JSON.stringify({ ...pagina, instruccion: texto }),
    });
    await seguir(id);
  } catch (error) {
    fallo(error);
  }
}

async function listas() {
  if (!LEIBLE.test(pestana?.url || '')) return;
  const consulta = '?url=' + encodeURIComponent(pestana.url.split(/[?#]/)[0]);
  try {
    const [acciones, saber] = await Promise.all([
      pedir('/panel/acciones' + consulta), pedir('/panel/conocimiento' + consulta),
    ]);
    $('acciones').replaceChildren();
    acciones.forEach((a) => crear($('acciones'), 'li', a.hora + ' ' + (a.hecho ? '' : 'Fallo: ') + a.detalle));
    $('resumenes').replaceChildren();
    saber.forEach((k) => {
      const item = crear($('resumenes'), 'li', '');
      crear(item, 'b', k.leccion + ' (' + k.capitulo + ')');
      crear(item, 'p', k.resumen);
    });
  } catch { /* el indicador de estado ya avisa */ }
}

async function ordenar(orden) {
  if (!trabajo) return;
  try {
    await pedir('/panel/trabajos/' + trabajo + '/' + orden, { method: 'POST' });
    registrar('Pedido: ' + orden);
    if (orden === 'detener' && !$('reanudar').hidden) {
      mensaje('agente', 'Tarea detenida.');
      terminar();
    }
  } catch (error) {
    registrar(error.message);
  }
}

$('formulario').addEventListener('submit', (e) => { e.preventDefault(); preguntar($('instruccion').value.trim()); });
$('instruccion').addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('formulario').requestSubmit(); }
});
$('sugerencias').addEventListener('click', (e) => { if (e.target.tagName === 'BUTTON') preguntar(e.target.textContent); });
$('pausar').addEventListener('click', () => ordenar('pausar'));
$('detener').addEventListener('click', () => ordenar('detener'));
$('reanudar').addEventListener('click', async () => {
  try {
    if (!(await permiso())) return;
    const pagina = await copiarPagina(pestanaTrabajo);
    const { trabajo: id } = await pedir('/panel/trabajos/' + trabajo + '/reanudar', {
      method: 'POST', body: JSON.stringify(pagina),
    });
    $('reanudar').hidden = true;
    $('pausar').hidden = false;
    await seguir(id);
  } catch (error) {
    fallo(error);
  }
});
$('permitir').addEventListener('click', async () => {
  const origins = JSON.parse($('permitir').dataset.origenes || '[]').map((o) => o + '/*');
  if (await chrome.permissions.request({ origins })) {
    $('permitir').hidden = true;
    mensaje('agente', 'Permiso concedido. Vuelve a pedir lo que querías de la lección.');
  }
});
$('borrarResumenes').addEventListener('click', async () => {
  if (!confirm('¿Borrar todos los resúmenes guardados?')) return;
  try { await pedir('/panel/conocimiento', { method: 'DELETE' }); await listas(); }
  catch (error) { registrar(error.message); }
});
$('borrar').addEventListener('click', async () => {
  if (!confirm('¿Borrar todo el historial de conversación?')) return;
  try { await pedir('/panel/historial', { method: 'DELETE' }); await historial(); }
  catch (error) { registrar(error.message); }
});

$('diagnostico').checked = localStorage.getItem('diagnostico') !== 'no';
$('diagnostico').addEventListener('change', () => localStorage.setItem('diagnostico', $('diagnostico').checked ? 'si' : 'no'));
$('version').textContent = 'Versión ' + chrome.runtime.getManifest().version;
chrome.tabs.onActivated.addListener(detectarPagina);
chrome.tabs.onUpdated.addListener((id, cambios) => { if (cambios.url || cambios.title) detectarPagina(); });
estado();
setInterval(estado, 10000);
detectarPagina().then(listas);
