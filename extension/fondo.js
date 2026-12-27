// Ejecutor en segundo plano: la tarea sigue aunque se cierre el panel. El backend decide;
// aqui solo se observa, se ejecuta la accion autorizada y se le cuenta que paso.
importScripts('nucleo.js', 'limpiar.js', 'observador.js', 'actuador.js');

// Se abre desde el clic en el icono (y no solo) para que Chrome conceda activeTab en esa pestana:
// es lo que permite capturar la pantalla sin pedir acceso a todos los sitios.
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: false });
chrome.action.onClicked.addListener((tab) => chrome.sidePanel.open({ windowId: tab.windowId }));

let activo = false;
const leer = () => chrome.storage.local.get(['tarea', 'orden']);

async function vista(tabId, conCaptura, rapida = false) {
  const pagina = await leerPestana(tabId, rapida);
  const { pendientes = [] } = await chrome.storage.local.get('pendientes');
  pagina.observacion.concedidos = await concedidosDe(pendientes);
  const captura = conCaptura && !pagina.observacion.secreto ? await capturar(tabId) : null;
  return { ...pagina, captura };
}

const AVISOS = {
  terminada: 'Tarea terminada', terminada_con_pendientes: 'Terminado: quedan cosas para ti',
  esperando_permiso: 'Falta un permiso para continuar', bloqueada: 'El agente se ha bloqueado',
  esperando_persona: 'Te toca a ti para continuar',
};
const ICONO = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mMsNfn+HwAEsAKBtfa9ZQAAAABJRU5ErkJggg==';

async function avisar(t) {
  if (!AVISOS[t.estado]) return;
  await chrome.notifications.create('certiagent-' + t.id, {
    type: 'basic', iconUrl: ICONO, title: 'CertiAgent', message: AVISOS[t.estado],
  }).catch(() => {});
}

// Lo que falta por conceder se guarda y se avisa una sola vez
async function anotarPermisos(t) {
  const { pendientes = [] } = await chrome.storage.local.get('pendientes');
  const nuevos = t.permisos.filter((o) => !pendientes.includes(o));
  await chrome.storage.local.set({ pendientes: t.permisos });
  if (nuevos.length && t.estado === 'en_curso') {
    await avisar({ ...t, estado: 'esperando_permiso' });
  }
}

// Con el permiso concedido la tarea se retoma sola, sin pulsar Reanudar
let retomando = null;
function retomar() {
  retomando ||= (async () => {
    const { propia, tarea } = await chrome.storage.local.get(['propia', 'tarea']);
    if (!propia) return false;
    const t = await pedir('/agente/tareas/' + propia.id);
    if (t.version_backend !== chrome.runtime.getManifest().version) return false;
    if (tarea || t.estado === 'en_curso') return true;
    if (t.estado !== 'esperando_permiso' || !(await concedidosDe(t.permisos)).length) return false;
    await chrome.storage.local.set({ pendientes: t.permisos });
    const respuesta = await enviar('/agente/' + t.id + '/reanudar', await vista(propia.tabId, false));
    if (respuesta.estado === 'en_curso') {
      await chrome.storage.local.set({ tarea: propia, aviso: '' });
      await chrome.alarms.create('certiagent', { periodInMinutes: 0.5 });
      conducir();
    }
    return true;
  })().catch(() => false).finally(() => { retomando = null; });
  return retomando;
}

async function soltar(aviso) {
  chrome.power.releaseKeepAwake();
  await chrome.storage.local.remove(['tarea', 'orden']);
  await chrome.storage.local.set({ aviso: aviso || '' });
  await chrome.alarms.clear('certiagent');
}

async function turno({ id, tabId }) {
  let inicio = performance.now();
  const t = await pedir('/agente/tareas/' + id + '?ligero=true');
  const consulta_ms = performance.now() - inicio;
  if (t.version_backend !== chrome.runtime.getManifest().version) {
    await soltar('El backend y la extensión no coinciden. Reinicia iniciar.bat y recarga CertiAgent.');
    return false;
  }
  await anotarPermisos(t);
  if (t.pensando) { await dormir(1500); return true; }
  if (t.estado !== 'en_curso') { await avisar(t); await soltar(); return false; }
  chrome.power.requestKeepAwake('system'); // que el equipo no se duerma a mitad
  let resultado = { hecho: true, motivo: '' };
  inicio = performance.now();
  // La orden pudo llegar justo despues de que se pulsara Pausar/Detener.
  if ((await leer()).tarea?.id !== id) return false;
  if (t.accion) {
    const marca = id + ':' + t.orden;
    if ((await leer()).orden === marca) {
      // Ya se habia empezado y no se informo: se comprueba, no se repite
      resultado = { hecho: null, motivo: '' };
    } else {
      await chrome.storage.local.set({ orden: marca });
      if ((await leer()).tarea?.id !== id) return false;
      resultado = await hacer(tabId, t.accion);
    }
  }
  const accion_ms = performance.now() - inicio;
  inicio = performance.now();
  // Salvo tras un clic cuyo marco ya se asentó, conservar la espera normal.
  const pagina = await vista(tabId, t.capturar, resultado.asentada === true);
  const observacion_ms = performance.now() - inicio;
  // pudieron pausar o detener mientras se actuaba
  if ((await leer()).tarea?.id !== id) return false;
  await enviar('/agente/' + id + '/paso?ligero=true', {
    ...pagina, hecho: resultado.hecho, motivo: resultado.motivo, orden: t.orden,
    asentada: resultado.asentada === true, duraciones: { consulta_ms, accion_ms, observacion_ms },
  });
  return true;
}

async function conducir() {
  if (activo) return;
  activo = true;
  let fallos = 0;
  try {
    for (;;) {
      const { tarea } = await leer();
      if (!tarea) break;
      try {
        if (!(await turno(tarea))) {
          if ((await leer()).tarea) continue; // entro otra tarea
          break;
        }
        fallos = 0;
      } catch (error) {
        fallos += 1;
        const texto = String(error.message || error);
        if (/no tab with id|tab was closed/i.test(texto)) {
          await enviar('/agente/' + tarea.id + '/pausar').catch(() => {});
          await soltar('La pestaña del curso se cerró: la tarea queda en pausa.');
          break;
        }
        await chrome.storage.local.set({ aviso: texto });
        if (fallos >= 3) break; // la alarma lo intentara de nuevo
        await dormir(2000);
      }
    }
  } finally {
    activo = false;
  }
}

chrome.permissions.onAdded.addListener(() => retomar());
chrome.runtime.onMessage.addListener((mensaje, remitente, responder) => {
  if (remitente.id !== chrome.runtime.id) return false;
  if (mensaje.retomar) {
    retomar().then(responder);
    return true;
  }
  if (!mensaje.conducir) return false;
  (async () => {
    await chrome.storage.local.remove('orden');
    await chrome.storage.local.set({ tarea: mensaje.conducir, aviso: '' });
    await chrome.alarms.create('certiagent', { periodInMinutes: 0.5 });
    responder(true);
    conducir();
  })();
  return true;
});
// Si Chrome durmio el service worker o se reinicio, se retoma lo que quedo a medias
chrome.alarms.onAlarm.addListener(() => conducir());
chrome.runtime.onStartup.addListener(() => conducir());
conducir();
