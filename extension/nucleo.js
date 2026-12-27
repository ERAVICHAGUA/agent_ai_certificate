// Lo que comparten el panel y el ejecutor en segundo plano: hablar con el backend y
// observar o actuar en UNA pestana. No decide nada.
const API = 'http://127.0.0.1:8000';
const CABECERA = { 'X-CertiAgent': 'extension' };
const dormir = (ms) => new Promise((r) => setTimeout(r, ms));

async function pedir(ruta, opciones = {}) {
  const respuesta = await fetch(API + ruta, {
    ...opciones,
    headers: { ...CABECERA, ...(opciones.body ? { 'Content-Type': 'application/json' } : {}) },
  });
  const datos = await respuesta.json();
  if (!respuesta.ok) throw new Error(datos.detail ? String(datos.detail) : 'Error ' + respuesta.status);
  return datos;
}

async function enviar(ruta, cuerpo) {
  return pedir(ruta, { method: 'POST', body: cuerpo ? JSON.stringify(cuerpo) : undefined });
}

async function cargada(id) {
  for (let i = 0; i < 50; i += 1) {
    await dormir(300);
    if ((await chrome.tabs.get(id)).status === 'complete') return;
  }
}

// Lo unico que se puede pulsar dentro de un reproductor
const esControl = (e) => Boolean(e.nombre?.trim()) && !e.href && !e.formulario
  && !/^(preposici[oó]n|adverbio|verbo|sustantivo|adjetivo|pronombre|conjunci[oó]n):/i.test(e.nombre)
  && (e.tipo === 'boton' || e.tipo === 'desplegable' || (e.tipo === 'enlace' && Boolean(e.ancla)))
  && (e.expandido != null || Boolean(e.ancla)
    || /^((begin|start) (lesson|course)|continue|comenzar( la)? lecci[oó]n|continuar)$/i
      .test(e.nombre.trim()));

async function observarMarcos(id) {
  const todos = await chrome.scripting.executeScript({
    target: { tabId: id, allFrames: true }, func: observar,
  });
  return {
    cima: todos.find((r) => r.frameId === 0).result,
    dentro: todos.filter((r) => r.frameId !== 0 && r.result),
  };
}

const conContenido = (r) => Boolean(r.result.texto) || r.result.elementos.some(esControl);

// Gestor de permisos: para cada marco dice si hay permiso y si respondio. Solo es esencial el
// que trae la leccion; un video o un marco dentro de un reproductor ya leido no lo es.
async function revisarAccesos(cima, dentro) {
  const necesarios = new Map(cima.marcos.map((o) => [o, !cima.medios.includes(o)]));
  const hayContenido = dentro.some(conContenido);
  for (const r of dentro) {
    for (const o of r.result.marcos) {
      if (!necesarios.has(o)) necesarios.set(o, !hayContenido && !r.result.medios.includes(o));
    }
  }
  const accesos = [];
  for (const [origen, esencial] of [...necesarios].slice(0, 30)) {
    let estado = 'leido';
    if (!(await chrome.permissions.contains({ origins: [origen + '/*'] }))) estado = 'sin_permiso';
    else if (!dentro.some((r) => r.result.origen === origen)) estado = 'sin_respuesta';
    accesos.push({ origen, estado, esencial });
  }
  return accesos;
}

async function marcosSinPermiso(origenes) {
  const si = await concedidosDe(origenes);
  return origenes.filter((o) => !si.includes(o));
}

async function concedidosDe(origenes = []) {
  const si = [];
  for (const origen of origenes) {
    if (await chrome.permissions.contains({ origins: [origen + '/*'] })) si.push(origen);
  }
  return si;
}

// La pestana y los marcos para los que ya hay permiso
async function leerPestana(id, rapida = false) {
  if (!rapida) await chrome.scripting.executeScript({ target: { tabId: id }, func: esperar });
  let cima;
  let dentro;
  let accesos;
  // Un reproductor tarda en pintar, sobre todo en segundo plano: se le dan unos intentos
  for (let intento = 0; intento < 4; intento += 1) {
    if (intento) await dormir(1500);
    ({ cima, dentro } = await observarMarcos(id));
    accesos = await revisarAccesos(cima, dentro);
    const listos = accesos.filter((a) => a.esencial && a.estado !== 'sin_permiso');
    if (!listos.length || (listos.every((a) => a.estado === 'leido') && dentro.some(conContenido))) break;
  }
  const { medios, videos, firmaTexto, rutaInterna, ...observacion } = cima;
  observacion.marcos = [...new Set([cima.marcos, ...dentro.map((r) => r.result.marcos)].flat())]
    .slice(0, 20);
  observacion.accesos = accesos;
  const rotulos = dentro.flatMap((r) => r.result.elementos.map((e) => e.nombre));
  observacion.video = {
    detectados: videos + dentro.reduce((n, r) => n + r.result.videos, 0),
    transcripcion: rotulos.some((t) => /transcri/i.test(t)),
    subtitulos: rotulos.some((t) => /captions|subt[ií]tul/i.test(t)),
  };
  const marcos = dentro.filter(conContenido).slice(0, 20).map((r) => ({
    origen: r.result.origen, texto: r.result.texto, marco: r.frameId,
    firma_texto: r.result.firmaTexto || null, ruta_interna: r.result.rutaInterna || null,
    evaluacion: r.result.evaluacion,
    controles: r.result.elementos.filter(esControl).slice(0, 80),
  }));
  return { url: observacion.url, observacion, marcos };
}

// Solo si el backend lo permite en este sitio, y solo la pestana del curso cuando esta a la vista
async function capturar(id) {
  try {
    const tab = await chrome.tabs.get(id);
    if (!tab.active) return null;
    const imagen = await chrome.tabs.captureVisibleTab(tab.windowId, { format: 'jpeg', quality: 60 });
    return imagen.length < 3000000 ? imagen : null;
  } catch {
    return null; // sin activeTab se sigue sin capturas
  }
}

async function hacer(id, accion) {
  if (accion.tipo === 'observar') { await dormir(1500); return { hecho: true, motivo: '' }; }
  const destino = Number.isInteger(accion.marco)
    ? { tabId: id, frameIds: [accion.marco] } : { tabId: id };
  const [{ result }] = await chrome.scripting.executeScript({
    target: destino, func: actuar, args: [accion],
  });
  // El actuador ya esperó en el marco. No acumular otra espera fija detrás de esa.
  const resultado = result || { hecho: false, motivo: 'La página se recargó' };
  if (Number.isInteger(accion.marco) && resultado.hecho && !resultado.asentada) await dormir(1200);
  if (['navegar', 'volver'].includes(accion.tipo) && resultado.hecho) {
    await dormir(400);
    await cargada(id);
    await asentada(id, accion.href);
  }
  return resultado;
}

// Los portales de una sola pagina cambian la direccion antes de pintar el contenido
async function asentada(id, destino) {
  let previo = '';
  for (let i = 0; i < 25; i += 1) {
    await dormir(400);
    const tab = await chrome.tabs.get(id);
    if (destino) {
      const actual = new URL(tab.url), esperado = new URL(destino);
      if (actual.origin !== esperado.origin || actual.pathname !== esperado.pathname
          || (esperado.searchParams.has('page')
            && actual.searchParams.get('page') !== esperado.searchParams.get('page'))) continue;
    }
    const [{ result }] = await chrome.scripting.executeScript({
      target: { tabId: id }, func: () => `${document.title}|${document.body?.innerText.length}`,
    });
    if (result === previo) return;
    previo = result;
  }
}
