// Observa la pagina viva: DOM visible y nombres accesibles (ARIA, etiquetas, texto).
// No depende de ninguna plataforma. Se inyecta en la pestana y en los marcos permitidos.
function observar() {
  const limpio = (t) => (t || '').replace(/\s+/g, ' ').trim();
  // No guardar tokens ni parámetros de sesión. Las páginas del aula sí tienen
  // una identidad propia, diferente de la raíz de la lección.
  const urlPagina = (valor, conservar = true) => {
    const u = new URL(valor, location.href);
    const paginas = u.searchParams.getAll('page');
    const pagina = conservar && u.protocol === 'https:'
      && ['trainingportal.linuxfoundation.org', 'linux.thoughtindustries.com'].includes(u.hostname)
      && u.pathname.startsWith('/learn/course/') && paginas.length === 1
      && /^[1-9][0-9]{0,4}$/.test(paginas[0]) ? paginas[0] : null;
    u.search = pagina ? '?page=' + pagina : '';
    u.hash = '';
    u.username = ''; u.password = '';
    return u.href;
  };
  const visibilidad = new WeakMap();
  const visible = (e) => {
    if (visibilidad.has(e)) return visibilidad.get(e);
    let seVe = false;
    if (e.getClientRects().length) {
      const s = getComputedStyle(e);
      seVe = s.visibility !== 'hidden' && s.display !== 'none';
    }
    visibilidad.set(e, seVe);
    return seVe;
  };
  // Los componentes (shadow DOM abierto) tambien se recorren
  const todos = (raiz, salida = []) => {
    for (const e of raiz.querySelectorAll('*')) {
      salida.push(e);
      if (e.shadowRoot) todos(e.shadowRoot, salida);
    }
    return salida;
  };
  const nombre = (e) => {
    const ids = e.getAttribute('aria-labelledby');
    const rotulo = ids && ids.split(/\s+/).map((i) => e.getRootNode().getElementById?.(i)?.innerText).join(' ');
    return limpio(e.getAttribute('aria-label') || rotulo || e.innerText
      || e.getAttribute('title') || e.querySelector('img[alt]')?.alt).slice(0, 120);
  };
  const tipoDe = (e) => {
    const rol = e.getAttribute('role');
    const etiqueta = e.tagName;
    // Algunos enlaces del índice también llevan aria-expanded. Su destino real
    // debe conservarse como enlace; el estado expandido se registra por separado.
    const enlaceIndice = etiqueta === 'A' && e.hasAttribute('href')
      && !/^(#|javascript:)/i.test(e.getAttribute('href') || '')
      && /^https?:/i.test(e.href)
      && (e.closest('.syllabus__topics') || e.querySelector('.syllabus__lesson--title-text'));
    if (!enlaceIndice && (etiqueta === 'SUMMARY' || e.hasAttribute('aria-expanded'))) return 'desplegable';
    if (etiqueta === 'VIDEO' || etiqueta === 'AUDIO') return 'multimedia';
    if (etiqueta === 'IFRAME' && /youtube|vimeo|wistia|player|video/i.test(e.src)) return 'multimedia';
    if (etiqueta === 'A' && e.closest('.syllabus__topics') && !e.hasAttribute('href')) return 'enlace';
    if (etiqueta === 'A' && e.hasAttribute('href')) {
      return /\.(pdf|docx?|pptx?|xlsx?|zip|epub)($|[?#])/i.test(e.href) ? 'documento' : 'enlace';
    }
    if (etiqueta === 'BUTTON' || rol === 'button') return 'boton';
    if (etiqueta === 'PROGRESS' || rol === 'progressbar') return 'progreso';
    if (rol === 'link') return 'enlace';
    // el boton de una portada puede ser cualquier etiqueta: se reconoce por su rotulo
    if (!e.children.length && /^(DIV|SPAN)$/.test(etiqueta) && !e.closest('a, button, [role=button]')
        && /^((begin|start) (lesson|course)|continue|comenzar( la)? lecci[oó]n|continuar)$/i
          .test(limpio(e.textContent)) && getComputedStyle(e).cursor === 'pointer') return 'boton';
    return null;
  };
  // Los índices cambian al expandir contenido. Un identificador por nodo evita confundir
  // dos botones homónimos o pulsar una referencia que otra observación haya reemplazado.
  const ids = globalThis.certiagentControlIds ||= new WeakMap();
  globalThis.certiagentControlCounter ||= 0;
  const identidad = (e) => {
    if (!ids.has(e)) ids.set(e, String(++globalThis.certiagentControlCounter));
    return ids.get(e);
  };
  const ajeno = (e) => e.closest('[role=tooltip], [role=listbox], [role=combobox], '
      + '[id^=gtx-], [class*=goog-te-], [class*=google-dictionary i]');
  // Relacionar un tema con la lección que lo contiene, aunque otra lección
  // esté abierta. Nunca se deduce por el nombre (Introduction se repite).
  const padresTemas = new WeakMap();
  const padreTema = (e) => {
    const lista = e.closest('.syllabus__topics');
    if (!lista) return null;
    if (padresTemas.has(lista)) return padresTemas.get(lista);
    let padre = null;
    for (let p = lista.parentElement; p; p = p.parentElement) {
      const raices = [...p.querySelectorAll('a[href]')].filter((a) =>
        a.querySelector('.syllabus__lesson--title-text') && !lista.contains(a)
        && /^https?:/i.test(a.href) && new URL(a.href).origin === new URL(location.href).origin);
      const destinos = [...new Set(raices.map(a => urlPagina(a.href, false)))];
      if (destinos.length === 1) { padre = destinos[0]; break; }
      if (destinos.length > 1 || p.classList.contains('learner__sidebar-inner-list')) break;
    }
    padresTemas.set(lista, padre);
    return padre;
  };
  // Un expandidor de lección es un botón del índice, no el enlace de título
  // (que puede apuntar a page=1 y modificar el progreso). Identidad por ruta.
  const padreExpansor = (e) => {
    if (e.tagName !== 'BUTTON' || !e.matches('.syllabus__lesson--expander')
        || !['true', 'false'].includes(e.getAttribute('aria-expanded'))
        || e.closest('form, a[href]')) return null;
    const contenedor = e.closest('.syllabus__lesson');
    if (!contenedor || !contenedor.closest('.learner__sidebar-inner-list')) return null;
    const titulos = [...contenedor.querySelectorAll('a.syllabus__lesson--title[href]')]
      .filter(a => a.closest('.syllabus__lesson') === contenedor
        && a.querySelector('.syllabus__lesson--title-text'));
    if (titulos.length !== 1 || new URL(titulos[0].href).origin !== new URL(location.href).origin) return null;
    return urlPagina(titulos[0].href, false);
  };
  const refs = [];
  const elementos = [];
  let evaluacion = false;
  const nodos = todos(document.documentElement);
  // No perder el índice entre cientos de controles del reproductor. Se conserva
  // el orden original dentro de cada grupo y se declara un eventual truncamiento.
  const enIndice = (e) => Boolean(e.closest('.learner__sidebar-inner-list, .syllabus__topics'));
  const ordenados = [...nodos.filter(enIndice), ...nodos.filter(e => !enIndice(e))];
  let indiceTruncado = false;
  for (const e of ordenados) {
    if (e.matches('form input[type=radio], form input[type=checkbox], [role=radiogroup]') && visible(e)
        && !e.closest('nav, header, footer')) evaluacion = true;
    const tipo = tipoDe(e);
    if (!tipo || !visible(e) || ajeno(e)) continue;
    if (elementos.length >= 600) {
      if (enIndice(e)) indiceTruncado = true;
      continue;
    }
    const enlace = e.tagName === 'A' ? e.getAttribute('href') : null;
    // Marca de completada tal como la declara la plataforma; se quita del nombre
    const marca = e.querySelector('.completed__indicator');
    let completada = null;
    if (marca && /^lesson complete$/i.test(limpio(marca.textContent))) completada = true;
    else if (marca && !limpio(marca.textContent) && !marca.querySelector('i')) completada = false;
    // Temas dentro de la leccion abierta (portales de Thought Industries)
    // El título explícito de lección prevalece aunque su contenedor también tenga topics.
    const tituloLeccion = e.querySelector('.syllabus__lesson--title-text');
    const tema = !tituloLeccion && ['enlace', 'boton'].includes(tipo)
      && Boolean(e.closest('.syllabus__topics'));
    if (tema) {
      const indicador = limpio(e.querySelector('.sr-only')?.textContent);
      if (/^lesson complete$/i.test(indicador)) completada = true;
      // Un indicador accesible vacío no contradice una marca explícita de completada.
      // No convertir un icono desconocido en permiso para navegar.
      else if (/incomplete|not complete|not started/i.test(indicador)) completada = false;
    }
    const titulo = e.querySelector('.syllabus__lesson--title-text, [class*=topic][class*=title-text]');
    const expansor = padreExpansor(e);
    const dato = {
      ref: refs.length,
      identidad: identidad(e),
      tipo,
      completada,
      tema,
      ...(tema ? {padre_href: padreTema(e), padre_observado: true} : {}),
      ...(expansor ? {expansor_leccion: true, padre_href: expansor} : {}),
      es_leccion: Boolean(tituloLeccion),
      nombre: titulo ? limpio(titulo.textContent).slice(0, 120) : nombre(e),
      href: enlace && /^https?:/i.test(e.href) && !/^(#|javascript:)/i.test(enlace)
        ? urlPagina(e.href, tema || !tituloLeccion) : null,
      // enlace que solo cambia de vista dentro del reproductor (portada, subtemas)
      ancla: enlace && /^#./.test(enlace) ? enlace.slice(0, 200) : null,
      expandido: e.tagName === 'SUMMARY' ? e.parentElement.open
        : e.hasAttribute('aria-expanded') ? e.getAttribute('aria-expanded') === 'true' : null,
      controla: e.getAttribute('aria-controls'),
      // un <button> fuera de un formulario no envia nada aunque su tipo sea submit
      formulario: Boolean(e.closest('form')),
      deshabilitado: Boolean(e.disabled) || e.getAttribute('aria-disabled') === 'true',
      navegacion: Boolean(e.closest('nav, aside, [role=navigation]')),
      actual: e.hasAttribute('aria-current') || e.classList.contains('active'),
    };
    if (tipo === 'progreso') dato.valor = e.getAttribute('aria-valuenow') || e.getAttribute('value');
    refs.push(e);
    elementos.push(dato);
  }
  // De que desplegable cuelga cada elemento (el capitulo de una leccion)
  const rotulos = {};
  elementos.forEach((d) => { if (d.controla) rotulos[d.controla] = d.nombre; });
  elementos.forEach((d) => {
    for (let p = refs[d.ref].parentElement; p; p = p.parentElement) {
      if (p.id && rotulos[p.id]) { d.grupo = rotulos[p.id]; break; }
    }
  });

  // Titulo del capitulo en los indices que no usan aria-controls
  elementos.forEach((d) => {
    const seccion = refs[d.ref].closest('.learner__sidebar-inner-list');
    const cabecera = seccion?.querySelector('.syllabus__section-title');
    if (!cabecera) return;
    const numero = cabecera.querySelector('.syllabus__section-title-index');
    d.grupo = limpio(cabecera.textContent).replace(limpio(numero?.textContent), '').trim().slice(0, 200);
    const cap = Number.parseInt(limpio(numero?.textContent).match(/\d+/)?.[0], 10);
    if (Number.isInteger(cap) && cap > 0) d.capitulo_pos = cap;
    const enlace = refs[d.ref];
    if (enlace.tagName !== 'A' || d.tema) return;
    const lecciones = [...seccion.querySelectorAll('a[href]')]
      .filter((a) => a.querySelector('.syllabus__lesson--title-text'));
    const indice = lecciones.indexOf(enlace);
    if (indice >= 0) d.leccion_pos = indice + 1;
  });

  // Identidad del documento + formulario: no reutilizar referencias tras recargas.
  const documento = globalThis.certiagentDocumento ||= (globalThis.crypto?.randomUUID?.() || String(Math.random()));
  const revisiones = globalThis.certiagentResultados ||= new WeakMap();
  const encabezado = limpio(`${document.title} ${document.querySelector('h1')?.innerText || ''}`);
  const DE_PRACTICA = /pr[aá]ctica|practice|ejercicio/i;
  const DE_EVALUACION = /evaluaci|examen|\bexam\b|assessment|knowledge check|certificaci|final quiz|\bgraded\b|calificad/i;
  const esLocal = location.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(location.hostname)
    && location.port && location.port !== '8000' && window === window.top;
  const formularios = [...document.querySelectorAll('form')];
  const ejercicios = formularios.map((f, posicion) => {
    if (!visible(f)) return null;
    const radios = [...f.querySelectorAll('input[type=radio]')];
    if (radios.length < 2 || radios.length > 8) return null;
    const botones = [...f.querySelectorAll('button, input[type=submit]')].filter(visible);
    const boton = botones.length === 1 ? botones[0] : null;
    const rotulo = limpio(boton?.innerText || boton?.value || boton?.getAttribute('aria-label'));
    const estado = f.querySelector('[role=status], [role=alert]');
    const dentro = limpio(f.innerText);
    const enunciado = limpio((f.querySelector('legend, p, h2, h3') || f).innerText);
    const opciones = radios.map(r => ({ ref: refs.push(r) - 1,
      texto: limpio(r.labels?.[0]?.innerText || r.value).slice(0, 300), identidad: identidad(r) }));
    const simple = radios.every(r => r.name && r.name === radios[0].name && visible(r)
      && !r.disabled && r.form === f)
      && [...f.elements].every(e => radios.includes(e) || e === boton)
      && new Set(opciones.map(o => o.texto)).size === radios.length
      && opciones.every(o => o.texto) && enunciado && enunciado.length <= 600
      && boton && !boton.disabled && boton.type === 'submit' && boton.form === f
      && !boton.hasAttribute('formaction') && !boton.hasAttribute('formtarget')
      && !f.target && new URL(f.action).href === location.href.split('#')[0]
      && /^(comprobar|check(?: answer)?|verificar|verify)$/i.test(rotulo)
      && estado;
    // Solo una señal nueva de ese mismo resultado prueba que se evaluó la respuesta.
    let registro = revisiones.get(f);
    if (estado && (!registro || registro.nodo !== estado)) {
      registro?.vigia.disconnect();
      registro = { nodo: estado, version: registro ? registro.version + 1 : 0 };
      const actual = registro;
      actual.vigia = new MutationObserver(() => { actual.version++; });
      actual.vigia.observe(estado, { childList: true, subtree: true, characterData: true });
      revisiones.set(f, registro);
    }
    return {
      enunciado: enunciado.slice(0, 600), opciones,
      identidad: identidad(f), posicion, boton: boton ? refs.push(boton) - 1 : null,
      boton_identidad: boton ? identidad(boton) : null,
      seleccionada: radios.find(r => r.checked) ? identidad(radios.find(r => r.checked)) : null,
      practica: esLocal && Boolean(simple) && DE_PRACTICA.test(encabezado)
        && !DE_EVALUACION.test(`${encabezado} ${dentro}`),
      resultado: estado && visible(estado) ? limpio(estado.innerText).slice(0, 300) : '',
      revision_resultado: registro?.version || 0, resultado_identidad: estado ? identidad(estado) : null,
    };
  }).filter(Boolean);
  const ejerciciosIncompletos = ejercicios.length > 20 || formularios.some((f, posicion) =>
    visible(f) && f.querySelector('input[type=radio], input[type=checkbox], textarea, select')
      && !ejercicios.some(x => x.posicion === posicion && x.practica));
  globalThis.certiagentRefs = refs;

  // Texto principal: sin navegacion, cabecera, pie ni formularios
  const principal = document.querySelector('main, [role=main], article') || document.body;
  const partes = [];
  const recorrer = (nodo) => {
    if (partes.length > 4000) return;
    if (nodo.nodeType === 3) { const t = limpio(nodo.textContent); if (t) partes.push(t); return; }
    if (nodo.nodeType !== 1) return;
    if (nodo.matches('script, style, noscript, nav, header, footer, aside, form, button, svg, '
        + '[role=navigation], [role=menu], [role=tablist], [role=status], [aria-hidden=true]')) return;
    // un enlace solo en su parrafo o vineta es navegacion, no contenido
    if (nodo.matches('a[href]') && limpio(nodo.parentElement?.innerText) === limpio(nodo.innerText)) return;
    if (!visible(nodo) || ajeno(nodo)) return;
    nodo.childNodes.forEach(recorrer);
    if (nodo.shadowRoot) nodo.shadowRoot.childNodes.forEach(recorrer);
    if (/^(P|LI|H[1-6]|DIV|TR|PRE)$/.test(nodo.tagName)) partes.push('\n');
  };
  if (principal) recorrer(principal);
  const textoCompleto = partes.join(' ').replace(/ ?\n[ \n]*/g, '\n').trim();
  const texto = textoCompleto.slice(0, 30000);
  // Huella liviana de la lectura observada, incluso si el texto enviado se truncó.
  let firma = 2166136261;
  for (let i = 0; i < textoCompleto.length; i++) {
    firma = Math.imul(firma ^ textoCompleto.charCodeAt(i), 16777619);
  }
  const firmaTexto = textoCompleto.length + ':' + (firma >>> 0).toString(16);

  const marcos = [...document.querySelectorAll('iframe[src]')]
    .filter((m) => visible(m) && /^https?:/.test(m.src) && m.getBoundingClientRect().width > 200
      && m.getBoundingClientRect().height > 150)
    .map((m) => new URL(m.src).origin);
  // Reproductores de video y audio: no hacen falta para leer la leccion ni se pide permiso por ellos
  const DE_VIDEO = /youtube|youtu\.be|vimeo|wistia|brightcove|vidyard|kaltura|jwplayer|loom|video|media|articulateusercontent/i;
  const enmarcados = [...document.querySelectorAll('iframe[src]')]
    .filter((m) => visible(m) && /^https?:/.test(m.src));
  const medios = enmarcados.filter((m) => DE_VIDEO.test(`${new URL(m.src).host} ${m.title}`))
    .map((m) => new URL(m.src).origin);
  const videos = medios.length + [...document.querySelectorAll('video')].filter(visible).length;
  const progreso = (document.body?.innerText.match(/[^\n]{0,30}\b\d{1,3}\s?%[^\n]{0,20}/g) || [])
    .filter((t) => /complet|progress|avance|progreso/i.test(t)).slice(0, 5).map(limpio);
  return {
    url: urlPagina(location.href),
    origen: location.origin,
    firmaTexto,
    rutaInterna: location.hash.startsWith('#/') ? location.hash.split('?')[0].slice(0, 200) : null,
    titulo: limpio(document.title).slice(0, 200),
    encabezados: [...document.querySelectorAll('h1, h2, h3')].filter(visible).slice(0, 30)
      .map((h) => limpio(h.innerText).slice(0, 150)),
    elementos,
    indice_truncado: indiceTruncado,
    texto: texto.replace(/[\w.+-]+@[\w-]+\.[\w.-]+/g, '[correo]'),
    marcos: [...new Set(marcos)],
    medios: [...new Set(medios)],
    videos,
    progreso,
    evaluacion,
    secreto: Boolean(document.querySelector('input[type=password]')),
    documento, ejercicios: ejercicios.slice(0, 20), ejercicios_incompletos: ejerciciosIncompletos,
  };
}

