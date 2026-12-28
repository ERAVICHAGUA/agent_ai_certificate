// Centro de control del agente. El backend decide y fondo.js ejecuta; el panel pide permisos,
// da las ordenes y muestra. Cerrarlo no detiene nada.
let tarea = null;
let ocupadoAgente = false; // enviando una orden
let pestanaAgente = null;
let sondeo = null;
let seleccionManual = null; // solo la vista; no cambia la tarea del ejecutor
let claveLista = '';
let generacionLista = 0;
let generacionVista = 0; // invalida respuestas que pertenecen a una orden anterior
const ESTADOS = {
  en_curso: 'en curso', pausada: 'en pausa', detenida: 'detenido', bloqueada: 'bloqueado',
  terminada: 'terminado', terminada_con_pendientes: 'terminado parcialmente',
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
  $('agentePractica').disabled = sigue;
  $('agenteEjecuciones').disabled = sigue || estado === 'esperando_permiso'
    || $('agenteEjecuciones').options.length < 2;
  $('agentePausar').disabled = ocupadoAgente || estado !== 'en_curso';
  $('agenteDetener').disabled = ocupadoAgente
    || !['en_curso', 'pausada', 'esperando_permiso'].includes(estado);
  const revision = estado === 'terminada_con_pendientes' && tarea?.cobertura?.revisables > 0;
  $('agenteReanudar').textContent = revision ? 'Revisar pendientes' : 'Reanudar';
  $('agenteReanudar').disabled = sigue
    || !(revision || ['pausada', 'detenida', 'bloqueada', 'esperando_permiso'].includes(estado));
  $('enviar').disabled = sigue;
}

function pintar() {
  if (!tarea) return;
  const fecha = tarea.creado ? new Date(tarea.creado).toLocaleString() : 'fecha desconocida';
  $('agenteEjecucion').textContent = '#' + tarea.id + ' · ' + fecha
    + (tarea.version_inicio ? ' · v' + tarea.version_inicio : ' · versión de inicio desconocida')
    + (tarea.version_backend && tarea.version_backend !== tarea.version_inicio
      ? ' · motor v' + tarea.version_backend : '')
    + (tarea.historica ? ' · HISTÓRICA (sin evidencia actual)' : '');
  $('agenteObjetivo').textContent = tarea.objetivo;
  $('agentePlataforma').textContent = tarea.plataforma;
  $('agenteCurso').textContent = tarea.curso;
  if ($('agenteResumen').dataset) $('agenteResumen').dataset.modo = tarea.modo || 'curso';
  $('agenteEstado').textContent = ESTADOS[tarea.estado] || tarea.estado;
  $('agenteAccion').textContent = tarea.pensando ? 'Planificando' : tarea.accion?.texto || 'Ninguna';
  $('agenteActividad').textContent = tarea.actividad_actual || 'Sin identificar';
  const avance = tarea.avance_agente;
  $('agenteAvance').textContent = avance
    ? avance.inspeccionadas + ' lecturas distintas (no es avance oficial)'
    : 'Sin evidencia de inspección';
  const c = tarea.cobertura;
  $('agenteCobertura').textContent = c
    ? c.lecciones_verificadas + '/' + c.lecciones_detectadas + ' actividades verificadas · '
      + c.subpaginas_inspeccionadas + '/'
      + c.subpaginas_detectadas + ' subpáginas inspeccionadas · '
      + c.sin_indice_confirmado + ' índices sin confirmar'
      + (c.temas_sin_padre ? ' · ' + c.temas_sin_padre + ' controles sin ubicar' : '')
      + (c.indice_truncado ? ' · índice truncado' : '')
    : 'Sin detalle de cobertura';
  $('agentePendientes').textContent = c && c.bloqueos_tecnicos != null
    ? c.bloqueos_tecnicos + ' bloqueos técnicos · ' + c.pendientes_no_completadas
      + ' lecciones pendientes sin desglose · ' + (c.subpaginas_sin_completar ?? 0)
      + ' subpáginas sin completar · ' + (c.permisos_tecnicos ?? 0) + ' permisos'
      + (c.subpaginas_estado_desconocido ? ' · ' + c.subpaginas_estado_desconocido + ' sin dato' : '')
    : 'Sin datos';
  $('agentePracticas').textContent = c && c.practicas_resueltas != null
    ? c.practicas_resueltas + (tarea.modo === 'practica'
      ? '/' + tarea.total_practicas + (c.practicas_previas ? ' · ' + c.practicas_previas + ' previas' : '')
      : '') : 'Sin datos';
  filas('agenteResultados', (tarea.ejercicios || []).map(e =>
    e.enunciado + ': ' + e.estado.replaceAll('_', ' ') + ' · ' + e.intentos + ' intento(s)'
      + (e.resultados?.length ? ' · ' + e.resultados.map(r => r.opcion + ' → ' + r.estado).join('; ') : '')
      + (e.motivo ? ' · ' + e.motivo : '')));
  $('agenteEvaluaciones').textContent = c
    ? c.cuestionarios_personales + ' cuestionarios · ' + c.examenes_personales + ' exámenes'
    : 'Sin datos';
  const revision = tarea.ultima_revision;
  $('agenteRevision').textContent = revision
    ? revision.nuevas + ' nuevas · ' + revision.relecturas + ' relecturas · ' + revision.pasos + ' pasos'
    : 'Sin medición de una revisión';
  $('agentePlan').replaceChildren();
  tarea.plan.forEach((p) => crear($('agentePlan'), 'li',
    p.texto + ': ' + PASOS[p.estado] + (p.nota ? ' (' + p.nota + ')' : ''), p.estado));
  filas('agenteHistorial', tarea.historial);
  filas('agenteErrores', [...tarea.errores, ...(tarea.bloqueo ? [tarea.bloqueo] : [])]);
  filas('agenteGuardado', Object.entries(tarea.guardado).map(([tipo, n]) => tipo + ': ' + n));
  const r = tarea.rendimiento;
  if (r?.pasos) {
    const segundos = (k) => ((r.sumas_ms[k] || 0) / r.pasos / 1000).toFixed(2) + ' s';
    $('agenteRendimiento').textContent = r.pasos + ' pasos medidos · Acción '
      + segundos('accion_ms') + ' · Lectura ' + segundos('observacion_ms')
      + ' · Backend ' + segundos('decision_ms') + ' · Consulta ' + segundos('consulta_ms');
  } else {
    $('agenteRendimiento').textContent = 'Todavía sin pasos medidos';
  }
  $('agenteCapturas').textContent = tarea.capturar ? 'permitidas en este sitio' : 'no en este sitio';
  $('agenteInformeCaja').hidden = !tarea.informe;
  $('agenteInforme').textContent = tarea.informe || '';
  $('agenteInformeTitulo').textContent = tarea.historica ? 'Informe histórico (sin validar)'
    : tarea.informe_final ? 'Informe final' : 'Informe provisional';
  $('agenteProponer').hidden = corriendo() || !tarea.propuesta;
  $('agenteProponer').textContent = tarea.propuesta
    ? 'Abrir «' + tarea.propuesta.nombre + '» para estudiarla yo (opcional)' : '';
  filas('agenteDecisiones', tarea.decisiones || []);
}

async function mostrar(nueva, generacion = generacionVista) {
  const { aviso = '' } = await chrome.storage.local.get('aviso');
  if (generacion !== generacionVista) return false;
  const cambio = tarea?.id !== nueva.id;
  tarea = nueva;
  if (cambio) $('agenteNueva').open = false;
  const coincide = tarea.version_backend === chrome.runtime.getManifest().version;
  $('agenteAviso').textContent = !coincide
    ? 'El backend y la extensión no coinciden. Reinicia iniciar.bat y recarga CertiAgent.'
    : tarea.historica
      ? 'Esta ejecución se creó antes de la verificación actual. Sus marcas no son lecturas verificadas.'
      : tarea.bloqueo || aviso;
  // El boton sale siempre que falte un permiso, y dice de quien es
  const faltan = tarea.permisos || [];
  $('agentePermitir').hidden = !faltan.length;
  $('agentePermitir').textContent = 'Permitir leer ' + faltan.map((o) => new URL(o).host).join(', ');
  pintar();
  botones();
  cargarEjecuciones();
  return true;
}

// Lista ligera del mismo curso. Leer/seleccionar nunca escribe propia, tarea ni orden.
async function cargarEjecuciones() {
  const curso = tarea?.curso_url;
  if (!curso) return;
  const clave = [curso, tarea.id, tarea.estado, tarea.cobertura?.revisables].join('|');
  if (clave === claveLista) return;
  const generacion = ++generacionLista;
  claveLista = clave;
  const id = tarea.id;
  try {
    const lista = await pedir('/agente/ejecuciones?url=' + encodeURIComponent(curso));
    if (generacion !== generacionLista || tarea?.id !== id) return;
    const selector = $('agenteEjecuciones');
    selector.replaceChildren();
    lista.forEach((e) => {
      const fecha = new Date(e.creado).toLocaleString();
      const opcion = crear(selector, 'option', '#' + e.id + ' · '
        + (ESTADOS[e.estado] || e.estado) + (e.revisables ? ' · ' + e.revisables + ' revisables' : '')
        + ' · ' + fecha);
      opcion.value = String(e.id);
      // Una tarea libre de ejecutor que quedó en curso se recupera por el flujo normal,
      // no por una selección histórica que podría iniciar acciones inesperadas.
      opcion.disabled = e.id !== id && ['en_curso', 'esperando_permiso'].includes(e.estado);
    });
    selector.value = String(id);
    botones();
  } catch {
    if (generacion === generacionLista) claveLista = '';
  }
}

async function seleccionarEjecucion() {
  const selector = $('agenteEjecuciones');
  const id = Number(selector.value);
  if (!tarea || !id || id === tarea.id || corriendo() || tarea.estado === 'esperando_permiso') {
    if (tarea) selector.value = String(tarea.id);
    return;
  }
  const generacion = ++generacionVista;
  ocupadoAgente = true;
  clearTimeout(sondeo);
  botones();
  try {
    const curso = tarea.curso_url;
    const nueva = await pedir('/agente/tareas/' + id);
    if (nueva.curso_url !== curso || ['en_curso', 'esperando_permiso'].includes(nueva.estado)) {
      throw new Error('La ejecución cambió de estado o no pertenece a este curso.');
    }
    if (await mostrar(nueva, generacion)) seleccionManual = id;
  } catch (error) {
    $('agenteAviso').textContent = comprensible(error);
  } finally {
    ocupadoAgente = false;
    selector.value = String(tarea.id);
    botones();
  }
}

// Mientras la tarea siga en curso, se consulta su estado
function vigilarTarea() {
  clearTimeout(sondeo);
  const generacion = generacionVista;
  sondeo = setTimeout(async () => {
    if (generacion !== generacionVista || ocupadoAgente) return;
    const id = tarea?.id;
    try {
      const nueva = await pedir('/agente/tareas/' + id);
      if (tarea?.id !== id || ocupadoAgente || generacion !== generacionVista) return;
      if (!(await mostrar(nueva, generacion))) return;
    } catch (error) {
      if (generacion !== generacionVista || ocupadoAgente) return;
      $('agenteAviso').textContent = comprensible(error);
    }
    // esperando un permiso tambien se consulta: al concederlo, el ejecutor retoma solo
    if (['en_curso', 'esperando_permiso'].includes(tarea?.estado)) vigilarTarea();
  }, 1800);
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
async function pestanaPropia(idTarea, origen = pestana) {
  const { propia } = await chrome.storage.local.get('propia');
  if (idTarea && propia?.id === idTarea) {
    try {
      await chrome.tabs.get(propia.tabId);
      return propia.tabId;
    } catch { /* se cerro: se abre otra */ }
  }
  // En un aula real no duplicar el mismo reproductor ni crear otra sesion SCORM.
  // Esta pestaña pasa a ser la dedicada; el usuario puede trabajar en cualquier otra.
  if (origen.url.startsWith('https://')) {
    await chrome.tabs.update(origen.id, { autoDiscardable: false });
    return origen.id;
  }
  const nueva = await chrome.tabs.create({ url: origen.url, active: false });
  await chrome.tabs.update(nueva.id, { autoDiscardable: false });
  await cargada(nueva.id);
  await asentada(nueva.id);
  return nueva.id;
}

async function comprobarVersion() {
  const actual = chrome.runtime.getManifest().version;
  const servidor = (await pedir('/openapi.json')).info?.version;
  if (actual !== servidor) {
    throw new Error('Versión del backend: ' + (servidor || 'desconocida')
      + '. Extensión: ' + actual + '. Reinicia iniciar.bat y recarga CertiAgent.');
  }
}

async function arrancar(reanudar, leccion, practica = false) {
  if (ocupadoAgente || tarea?.estado === 'en_curso') return;
  if (trabajo) { $('agenteAviso').textContent = 'Espera a que termine la conversación en curso.'; return; }
  if (!LEIBLE.test(pestana?.url || '')) { $('agenteAviso').textContent = 'Abre primero un curso en esta ventana.'; return; }
  const origen = pestana;
  if (practica && !/^http:\/\/(localhost|127\.0\.0\.1):\d+\//.test(origen.url)) {
    $('agenteAviso').textContent = 'Resolución disponible en prácticas locales autorizadas; '
      + 'este portal no está habilitado para responder.';
    return;
  }
  const anterior = tarea;
  const objetivo = practica ? 'Resolver práctica independiente abierta' : $('objetivo').value.trim();
  if (!reanudar && objetivo.length < 3) {
    $('agenteAviso').textContent = 'Escribe un objetivo antes de iniciar.';
    return;
  }
  const generacion = ++generacionVista;
  ocupadoAgente = true;
  $('agenteProponer').hidden = true;
  clearTimeout(sondeo);
  $('agenteAviso').textContent = reanudar ? 'Reanudando tarea…' : 'Iniciando nueva tarea…';
  botones(); // no presentar los botones de la tarea vieja como activos mientras se inicia
  try {
    // Chrome necesita que la solicitud nazca del clic, antes de otros awaits.
    if (!(await permisosDelCurso())) throw new Error('No diste permiso para leer este sitio.');
    await comprobarVersion();
    if (practica && !(await pedir('/agente/permisos?url=' + encodeURIComponent(origen.url))).practica) {
      throw new Error('Este sitio no permite resolución automática. No se envió ninguna respuesta.');
    }
    const { tarea: activa, propia } = await chrome.storage.local.get(['tarea', 'propia']);
    const otras = new Set([activa?.id, propia?.id]);
    for (const id of otras) {
      if (!id || id === anterior?.id) continue;
      const otra = await pedir('/agente/tareas/' + id);
      if (['en_curso', 'esperando_permiso'].includes(otra.estado)) {
        throw new Error('Hay otra ejecución activa (#' + otra.id + '). Detenla antes de continuar.');
      }
    }
    if (practica) {
      // Usa la pestaña que ya abrió la persona para que pueda comprobar la selección.
      // Nunca navega a otra página en esta modalidad.
      await chrome.tabs.update(origen.id, { autoDiscardable: false });
      pestanaAgente = origen.id;
    } else {
      pestanaAgente = await pestanaPropia(reanudar ? anterior?.id : null, origen);
    }
    const pagina = await leerPestana(pestanaAgente);
    pagina.observacion.concedidos = await concedidosDe(reanudar ? anterior?.permisos || [] : []);
    await chrome.storage.local.set({ aviso: '' });
    let respuesta;
    if (leccion) {
      respuesta = await enviar('/agente/' + anterior.id + '/autorizar', { ...pagina, leccion });
    } else if (reanudar) {
      respuesta = await enviar('/agente/' + anterior.id + '/reanudar', pagina);
    } else {
      respuesta = await enviar('/agente/iniciar', { ...pagina, objetivo, modo: practica ? 'practica' : 'curso' });
    }
    await chrome.storage.local.set({
      propia: { id: respuesta.id, tabId: pestanaAgente }, pendientes: respuesta.permisos,
    });
    seleccionManual = null;
    await mostrar(respuesta, generacion);
    if (respuesta.estado === 'en_curso') await conducir(respuesta.id, pestanaAgente);
  } catch (error) {
    $('agenteAviso').textContent = 'No se pudo continuar. ' + comprensible(error);
  } finally {
    ocupadoAgente = false;
    pintar();
    botones();
    if (['en_curso', 'esperando_permiso'].includes(tarea?.estado)) vigilarTarea();
  }
}

async function detenerOPausar(orden) {
  if (!tarea || ocupadoAgente) return;
  const generacion = ++generacionVista;
  ocupadoAgente = true;
  botones();
  clearTimeout(sondeo);
  // primero el ejecutor deja de actuar, aunque el backend no responda
  try {
    await chrome.storage.local.remove(['tarea', 'orden']);
    await chrome.alarms.clear('certiagent');
    await mostrar(await enviar('/agente/' + tarea.id + '/' + orden), generacion);
  } catch (error) {
    $('agenteAviso').textContent = comprensible(error);
  } finally {
    ocupadoAgente = false;
    pintar();
    botones();
  }
}

async function recuperarTarea() {
  if (ocupadoAgente || corriendo()) return;
  const generacion = generacionVista;
  try {
    // Primero la tarea del agente, este donde este la persona; si no hay, la del curso abierto
    const { propia, tarea: activa } = await chrome.storage.local.get(['propia', 'tarea']);
    let ultima = null;
    if (activa) ultima = await pedir('/agente/tareas/' + activa.id).catch(() => null);
    if (!ultima || !['en_curso', 'esperando_permiso'].includes(ultima.estado)) {
      ultima = propia ? await pedir('/agente/tareas/' + propia.id).catch(() => null) : null;
      if (seleccionManual && (!ultima || !['en_curso', 'esperando_permiso'].includes(ultima.estado))) return;
    }
    // Al regresar del ensayo al aula, una ejecución de práctica terminada no
    // debe ocultar el historial de ese curso (por ejemplo, la #11).
    if (ultima?.modo === 'practica' && !['en_curso', 'esperando_permiso'].includes(ultima.estado)
        && LEIBLE.test(pestana?.url || '') && !pestana.url.startsWith(ultima.curso_url)) {
      ultima = await pedir('/agente/actual?url=' + encodeURIComponent(pestana.url.split(/[?#]/)[0]))
        .catch(() => ultima);
    }
    if (!ultima && LEIBLE.test(pestana?.url || '')) {
      ultima = await pedir('/agente/actual?url=' + encodeURIComponent(pestana.url.split(/[?#]/)[0]));
    }
    if (!ultima || ocupadoAgente || generacion !== generacionVista) return;
    if (!(await mostrar(ultima, generacion))) return;
    if (ultima.version_backend !== chrome.runtime.getManifest().version) return;
    if (ultima.estado === 'esperando_permiso') vigilarTarea();
    if (ultima.estado !== 'en_curso') return;
    // quedo en curso sin ejecutor (Chrome o el equipo se reiniciaron)
    const { tarea: ejecutor } = await chrome.storage.local.get('tarea');
    if (generacion !== generacionVista || ocupadoAgente) return;
    if (!ejecutor) await conducir(ultima.id, propia?.id === ultima.id ? propia.tabId : pestana.id);
    vigilarTarea();
  } catch { /* el indicador de estado ya avisa */ }
}

function elegir(chat) {
  $('chat').hidden = !chat;
  $('agente').hidden = chat;
  $('tabChat').classList.toggle('activa', chat);
  $('tabAgente').classList.toggle('activa', !chat);
}

$('agenteEjecuciones').addEventListener('change', seleccionarEjecucion);
$('tabChat').addEventListener('click', () => elegir(true));
$('tabAgente').addEventListener('click', () => elegir(false));
$('iniciar').addEventListener('click', () => arrancar(false));
$('agentePractica').addEventListener('click', () => arrancar(false, null, true));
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

