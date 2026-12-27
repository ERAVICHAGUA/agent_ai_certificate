// Centro de control del agente. El backend decide y fondo.js ejecuta; el panel pide permisos,
// da las ordenes y muestra. Cerrarlo no detiene nada.
let tarea = null;
let ocupadoAgente = false; // enviando una orden
let pestanaAgente = null;
let sondeo = null;
const ESTADOS = {
  en_curso: 'en curso', pausada: 'en pausa', detenida: 'detenido', bloqueada: 'bloqueado',
  terminada: 'terminado', terminada_con_pendientes: 'terminado, con pendientes para ti',
  esperando_persona: 'te toca a ti', esperando_permiso: 'falta un permiso',
};
const PASOS = {
  pendiente: 'pendiente', hecha: 'hecho', bloqueada: 'bloqueado', requiere_persona: 'te toca a ti',
  falta_permiso: 'falta permiso', omitida: 'fuera del objetivo',
};
const corriendo = () => ocupadoAgente || tarea?.estado === 'en_curso';

function filas(id, textos) {
  $(id).replaceChildren();
  const lineas = textos.filter((t) => typeof t === 'string' && t.trim());
  (lineas.length ? lineas : ['Todavía no hay registros']).forEach((t) => crear($(id), 'li', t));
}

function botones() {
  const estado = tarea?.estado;
  const sigue = corriendo();
  $('iniciar').disabled = sigue;
  $('agentePausar').disabled = !sigue;
  $('agenteDetener').disabled = !sigue && !['pausada', 'esperando_permiso'].includes(estado);
  $('agenteReanudar').disabled = sigue
    || !['pausada', 'detenida', 'bloqueada', 'esperando_permiso'].includes(estado);
  $('enviar').disabled = sigue;
}

function pintar() {
  if (!tarea) return;
  $('agenteObjetivo').textContent = tarea.objetivo;
  $('agentePlataforma').textContent = tarea.plataforma;
  $('agenteCurso').textContent = tarea.curso;
  $('agenteEstado').textContent = ESTADOS[tarea.estado] || tarea.estado;
  $('agenteAccion').textContent = tarea.pensando ? 'Planificando' : tarea.accion?.texto || 'Ninguna';
  $('agenteActividad').textContent = tarea.actividad_actual || 'Sin identificar';
  const avance = tarea.avance_agente;
  $('agenteAvance').textContent = avance
    ? avance.inspeccionadas + ' de ' + avance.detectadas + ' detectadas (no es progreso oficial)'
    : 'Sin evidencia de inspección';
  $('agentePlan').replaceChildren();
  tarea.plan.forEach((p) => crear($('agentePlan'), 'li',
    p.texto + ': ' + PASOS[p.estado] + (p.nota ? ' (' + p.nota + ')' : ''), p.estado));
  filas('agenteHistorial', tarea.historial);
  filas('agenteErrores', [...tarea.errores, ...(tarea.bloqueo ? [tarea.bloqueo] : [])]);
  filas('agenteGuardado', Object.entries(tarea.guardado).map(([tipo, n]) => tipo + ': ' + n));
  $('agenteCapturas').textContent = tarea.capturar ? 'permitidas en este sitio' : 'no en este sitio';
  $('agenteInformeCaja').hidden = !tarea.informe;
  $('agenteInforme').textContent = tarea.informe || '';
  $('agenteInformeTitulo').textContent = tarea.informe_final ? 'Informe final' : 'Informe provisional';
  $('agenteProponer').hidden = corriendo() || !tarea.propuesta;
  $('agenteProponer').textContent = tarea.propuesta
    ? 'Abrir «' + tarea.propuesta.nombre + '» para estudiarla yo (opcional)' : '';
  filas('agenteDecisiones', tarea.decisiones || []);
}

async function mostrar(nueva) {
  tarea = nueva;
  const { aviso = '' } = await chrome.storage.local.get('aviso');
  $('agenteAviso').textContent = tarea.bloqueo || aviso;
  // El boton sale siempre que falte un permiso, y dice de quien es
  const faltan = tarea.permisos || [];
  $('agentePermitir').hidden = !faltan.length;
  $('agentePermitir').textContent = 'Permitir leer ' + faltan.map((o) => new URL(o).host).join(', ');
  pintar();
  botones();
}

// Mientras la tarea siga en curso, se consulta su estado
function vigilarTarea() {
  clearTimeout(sondeo);
  sondeo = setTimeout(async () => {
    const id = tarea?.id;
    try {
      const nueva = await pedir('/agente/tareas/' + id);
      if (tarea?.id !== id || ocupadoAgente) return;
      await mostrar(nueva);
    } catch (error) {
      $('agenteAviso').textContent = comprensible(error);
    }
    // esperando un permiso tambien se consulta: al concederlo, el ejecutor retoma solo
    if (['en_curso', 'esperando_permiso'].includes(tarea?.estado)) vigilarTarea();
  }, 700);
}

async function conducir(id, tabId) {
  await chrome.runtime.sendMessage({ conducir: { id, tabId } });
}

// Los marcos conocidos del sitio se consultan antes: el permiso se pide dentro del clic
let marcosConocidos = [];
let marcosPara = '';
async function consultarMarcos() {
  if (!LEIBLE.test(pestana?.url || '')) return;
  const url = pestana.url.split(/[?#]/)[0];
  try {
    const { marcos } = await pedir('/agente/permisos?url=' + encodeURIComponent(url));
    if (pestana?.url?.split(/[?#]/)[0] === url) {
      marcosConocidos = marcos;
      marcosPara = url;
    }
  } catch {
    if (pestana?.url?.split(/[?#]/)[0] === url) marcosConocidos = [];
  }
}

// Chrome exige que el permiso se pida desde el clic. En el ensayo hay dos nombres del mismo equipo.
function permisosDelCurso() {
  const actual = new URL(pestana.url);
  const conocidos = marcosPara === pestana.url.split(/[?#]/)[0] ? marcosConocidos : [];
  const origins = [actual.origin + '/*', ...conocidos.map((o) => o + '/*')];
  if (['localhost', '127.0.0.1'].includes(actual.hostname)) {
    origins.push('http://localhost/*', 'http://127.0.0.1/*');
  }
  return chrome.permissions.request({ origins });
}

// El agente trabaja en su propia pestana, en segundo plano: la tuya queda libre
async function pestanaPropia(idTarea) {
  const { propia } = await chrome.storage.local.get('propia');
  if (idTarea && propia?.id === idTarea) {
    try {
      await chrome.tabs.get(propia.tabId);
      return propia.tabId;
    } catch { /* se cerro: se abre otra */ }
  }
  // En un aula real no duplicar el mismo reproductor ni crear otra sesion SCORM.
  // Esta pestaña pasa a ser la dedicada; el usuario puede trabajar en cualquier otra.
  if (pestana.url.startsWith('https://')) {
    await chrome.tabs.update(pestana.id, { autoDiscardable: false });
    return pestana.id;
  }
  const nueva = await chrome.tabs.create({ url: pestana.url, active: false });
  await chrome.tabs.update(nueva.id, { autoDiscardable: false });
  await cargada(nueva.id);
  await asentada(nueva.id);
  return nueva.id;
}

async function arrancar(reanudar, leccion) {
  if (ocupadoAgente) return;
  $('agenteProponer').hidden = true;
  if (trabajo) { $('agenteAviso').textContent = 'Espera a que termine la conversación en curso.'; return; }
  if (!LEIBLE.test(pestana?.url || '')) { $('agenteAviso').textContent = 'Abre primero un curso en esta ventana.'; return; }
  try {
    if (!(await permisosDelCurso())) throw new Error('No diste permiso para leer este sitio.');
    ocupadoAgente = true;
    clearTimeout(sondeo);
    $('agenteAviso').textContent = '';
    botones();
    pestanaAgente = await pestanaPropia(reanudar ? tarea?.id : null);
    const pagina = await leerPestana(pestanaAgente);
    const { pendientes = [] } = await chrome.storage.local.get('pendientes');
    pagina.observacion.concedidos = await concedidosDe(reanudar ? pendientes : []);
    await chrome.storage.local.set({ aviso: '' });
    let respuesta;
    if (leccion) {
      respuesta = await enviar('/agente/' + tarea.id + '/autorizar', { ...pagina, leccion });
    } else if (reanudar) {
      respuesta = await enviar('/agente/' + tarea.id + '/reanudar', pagina);
    } else {
      respuesta = await enviar('/agente/iniciar', { ...pagina, objetivo: $('objetivo').value.trim() });
    }
    await chrome.storage.local.set({
      propia: { id: respuesta.id, tabId: pestanaAgente }, pendientes: respuesta.permisos,
    });
    if (respuesta.estado === 'en_curso') await conducir(respuesta.id, pestanaAgente);
    ocupadoAgente = false;
    await mostrar(respuesta);
    if (['en_curso', 'esperando_permiso'].includes(respuesta.estado)) vigilarTarea();
  } catch (error) {
    ocupadoAgente = false;
    $('agenteAviso').textContent = 'No se pudo continuar. ' + comprensible(error);
    botones();
  }
}

async function detenerOPausar(orden) {
  if (!tarea) return;
  clearTimeout(sondeo);
  // primero el ejecutor deja de actuar, aunque el backend no responda
  await chrome.storage.local.remove(['tarea', 'orden']);
  await chrome.alarms.clear('certiagent');
  try {
    await mostrar(await enviar('/agente/' + tarea.id + '/' + orden));
  } catch (error) {
    $('agenteAviso').textContent = comprensible(error);
  }
}

async function recuperarTarea() {
  if (ocupadoAgente || corriendo()) return;
  try {
    // Primero la tarea del agente, este donde este la persona; si no hay, la del curso abierto
    const { propia } = await chrome.storage.local.get('propia');
    let ultima = null;
    if (propia) ultima = await pedir('/agente/tareas/' + propia.id).catch(() => null);
    if (!ultima && LEIBLE.test(pestana?.url || '')) {
      ultima = await pedir('/agente/actual?url=' + encodeURIComponent(pestana.url.split(/[?#]/)[0]));
    }
    if (!ultima) return;
    await mostrar(ultima);
    if (ultima.estado === 'esperando_permiso') vigilarTarea();
    if (ultima.estado !== 'en_curso') return;
    // quedo en curso sin ejecutor (Chrome o el equipo se reiniciaron)
    const { tarea: activa } = await chrome.storage.local.get('tarea');
    if (!activa) await conducir(ultima.id, propia?.id === ultima.id ? propia.tabId : pestana.id);
    vigilarTarea();
  } catch { /* el indicador de estado ya avisa */ }
}

function elegir(chat) {
  $('chat').hidden = !chat;
  $('agente').hidden = chat;
  $('tabChat').classList.toggle('activa', chat);
  $('tabAgente').classList.toggle('activa', !chat);
}

$('tabChat').addEventListener('click', () => elegir(true));
$('tabAgente').addEventListener('click', () => elegir(false));
$('iniciar').addEventListener('click', () => arrancar(false));
$('agenteReanudar').addEventListener('click', () => arrancar(true));
$('agenteProponer').addEventListener('click', () => arrancar(true, tarea?.propuesta?.url));
$('agentePausar').addEventListener('click', () => detenerOPausar('pausar'));
$('agenteDetener').addEventListener('click', () => detenerOPausar('detener'));
$('agentePermitir').addEventListener('click', async () => {
  const faltan = tarea?.permisos || [];
  if (!faltan.length) return;
  // La peticion va directa desde el clic, como exige Chrome
  const dado = await chrome.permissions.request({ origins: faltan.map((o) => o + '/*') });
  $('agentePermitir').hidden = true;
  if (!dado) {
    await mostrar(await enviar('/agente/' + tarea.id + '/denegado', { origenes: faltan }));
    return;
  }
  if (!(await chrome.runtime.sendMessage({ retomar: true }))) await arrancar(true);
  else vigilarTarea();
});
// el panel.js detecta la pagina al abrir; aqui se recupera la ultima tarea del curso
setTimeout(() => { consultarMarcos(); recuperarTarea(); }, 1000);
chrome.tabs.onActivated.addListener(() => setTimeout(() => { consultarMarcos(); recuperarTarea(); }, 500));
chrome.tabs.onUpdated.addListener((id, cambio) => { if (cambio.url) setTimeout(consultarMarcos, 500); });
