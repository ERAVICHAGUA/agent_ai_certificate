// Ejecuta UNA accion ya autorizada por el backend y vuelve a comprobar que es segura.
function actuar(accion) {
  const PROHIBIDO = /\b(complet\w*|marcar|mark|submit|enviar|next|siguiente|continue|continuar|start|comenzar|iniciar|enroll|inscri\w*|buy|comprar|pay|pagar|delete|eliminar|borrar|accept|aceptar|confirm\w*|quiz|exam\w*|evaluaci\w*|finish|finalizar|log ?out|cerrar sesi\w*)\b/i;
  const fin = (hecho, motivo) => ({ hecho, motivo });
  const esperar = (ms) => new Promise((r) => setTimeout(r, ms));
  const coincide = (e) => e?.isConnected && (!accion.identidad
    || globalThis.certiagentControlIds?.get(e) === accion.identidad);
  // Espera adaptativa en el marco que acaba de cambiar. No certifica el resultado:
  // el backend todavía exige una observación posterior y la huella del marco objetivo.
  const trasCambio = (pulsar) => new Promise((resolver, rechazar) => {
    let calma, tope;
    const terminar = () => { vigia.disconnect(); clearTimeout(calma); clearTimeout(tope); };
    const fin = () => { terminar(); resolver(); };
    const vigia = new MutationObserver(() => {
      clearTimeout(calma);
      calma = setTimeout(fin, 200);
    });
    vigia.observe(document.documentElement, {
      childList: true, subtree: true, characterData: true, attributes: true,
      attributeFilter: ['aria-expanded', 'aria-current', 'aria-hidden', 'hidden', 'disabled', 'open', 'class'],
    });
    tope = setTimeout(fin, 2300);
    try { pulsar(); } catch (error) { terminar(); rechazar(error); }
  });
  return (async () => {
    if (accion.tipo === 'desplazar') {
      const antes = scrollY;
      scrollBy({ top: (accion.destino === 'arriba' ? -1 : 1) * innerHeight * 0.8 });
      await esperar(400);
      return fin(scrollY !== antes, scrollY !== antes ? '' : 'La página no se puede desplazar más');
    }
    if (accion.tipo === 'observar') return fin(true, '');
    if (accion.tipo === 'avanzar') {
      // Mostrar el siguiente bloque de una leccion YA completada, dentro de su reproductor
      const boton = globalThis.certiagentRefs?.[accion.ref];
      if (!coincide(boton)) return fin(false, 'El elemento cambió o ya no está en la página');
      const texto = (boton.getAttribute('aria-label') || boton.innerText || '').replace(/\s+/g, ' ').trim();
      const enMarco = window !== window.top || ['localhost', '127.0.0.1'].includes(location.hostname);
      const ancla = boton.closest('a[href]')?.getAttribute('href');
      const permitido = accion.ancla
        ? ancla === accion.ancla && !/\b(exam\w*|quiz|assessment|evaluaci\w*)\b/i.test(texto)
        : /^((begin|start) (lesson|course)|continue|comenzar( la)? lecci[oó]n|continuar)$/i.test(texto)
          && (!ancla || ancla.startsWith('#'));
      // los controles de un cuestionario no se tocan; los del resto de la leccion, si
      if (!enMarco || !permitido || boton.disabled
          || boton.closest('form, [role=radiogroup], [class*=quiz i], [class*=knowledge i]')) {
        return fin(false, 'Ese control lo pulsas tú: ' + texto);
      }
      boton.scrollIntoView({ block: 'center' });
      await trasCambio(() => boton.click());
      return { ...fin(true, ''), asentada: true };
    }
    if (accion.tipo === 'volver') {
      setTimeout(() => history.back(), 50);
      return fin(true, '');
    }
    if (accion.tipo === 'responder') {
      // Unica excepcion a no tocar formularios: ejercicios de practica en paginas de ensayo
      if (!['localhost', '127.0.0.1'].includes(location.hostname)) return fin(false, 'Solo respondo en páginas de ensayo');
      const radio = globalThis.certiagentRefs?.[accion.ref];
      const enviar = globalThis.certiagentRefs?.[accion.boton];
      const formulario = radio?.closest('form');
      if (!radio?.isConnected || radio.type !== 'radio' || !formulario || enviar?.closest('form') !== formulario) {
        return fin(false, 'El ejercicio cambió desde que se observó');
      }
      const cabecera = `${document.title} ${document.querySelector('h1')?.innerText || ''}`;
      if (!/pr[aá]ctica|practice|ejercicio/i.test(cabecera)
          || /evaluaci|examen|\bexam\b|assessment|calificad|graded|quiz|knowledge check|certificaci/i
            .test(`${cabecera} ${formulario.innerText}`)) {
        return fin(false, 'No es un ejercicio de práctica: lo respondes tú');
      }
      radio.click();
      enviar.click();
      await esperar(500);
      return fin(true, '');
    }
    const e = globalThis.certiagentRefs?.[accion.ref];
    if (!coincide(e)) return fin(false, 'El elemento cambió o ya no está en la página');
    const rotulo = (e.getAttribute('aria-label') || e.innerText || e.getAttribute('title') || '')
      .replace(/\s+/g, ' ').trim();
    if (accion.nombre && !rotulo.includes(accion.nombre.slice(0, 40))) {
      return fin(false, 'El elemento cambió desde que se observó');
    }
    if (e.closest('form') || e.disabled) return fin(false, 'Es parte de un formulario');
    if (PROHIBIDO.test(rotulo) && accion.tipo !== 'navegar') return fin(false, 'Ese control lo pulsas tú: ' + rotulo);
    if (accion.padre_indice) {
      // La ruta del padre identifica un menú, NO autoriza visitar esa ruta.
      if (accion.tipo !== 'expandir' || e.tagName !== 'BUTTON'
          || !e.matches('.syllabus__lesson--expander') || e.closest('a[href], form')
          || e.getAttribute('aria-disabled') === 'true'
          || e.getAttribute('aria-expanded') !== 'false') {
        return fin(false, 'No es el botón de índice cerrado observado');
      }
      const contenedor = e.closest('.syllabus__lesson');
      if (!contenedor?.closest('.learner__sidebar-inner-list')) return fin(false, 'Fuera del índice');
      const titulos = [...contenedor.querySelectorAll('a.syllabus__lesson--title[href]')]
        .filter(a => a.closest('.syllabus__lesson') === contenedor
          && a.querySelector('.syllabus__lesson--title-text'));
      if (titulos.length !== 1) return fin(false, 'Padre ambiguo en el índice');
      const actual = new URL(titulos[0].href);
      actual.search = ''; actual.hash = '';
      if (actual.origin !== location.origin || actual.href !== accion.padre_indice
          || /\b(quiz|exam|examen|knowledge check|assessment|evaluaci\w*|feedback)\b/i
            .test(titulos[0].innerText)) {
        return fin(false, 'El padre del índice cambió o es una evaluación');
      }
      const antes = location.href;
      await trasCambio(() => e.click());
      if (location.href !== antes) return fin(false, 'Desplegar cambió la página');
      // El backend exige además una observación fresca de los hijos reales.
      return { ...fin(true, ''), asentada: true };
    }
    const enlace = e.closest('a[href]');
    const real = enlace && !/^(#|javascript:)/i.test(enlace.getAttribute('href'));
    if (accion.tipo === 'navegar') {
      // En un portal real una evaluacion no se abre: abrirla puede iniciar un intento
      if (!['localhost', '127.0.0.1'].includes(location.hostname)
          && /\b(knowledge check|final exam|exam|examen|quiz|assessment|evaluaci\w*)\b/i.test(rotulo)) {
        return fin(false, 'Es una evaluación: la abres tú');
      }
      if (!real || new URL(enlace.href).origin !== location.origin) return fin(false, 'No es un enlace de este sitio');
      if (accion.href) {
        const esperado = new URL(accion.href), actual = new URL(enlace.href);
        if (esperado.origin !== actual.origin || esperado.pathname !== actual.pathname
            || (esperado.searchParams.has('page')
              && actual.searchParams.get('page') !== esperado.searchParams.get('page'))) {
          return fin(false, 'El enlace cambió de página desde que se observó');
        }
      }
      if (accion.requiere_completada) {
        // Revalidar la marca visible antes del clic: el DOM puede haber cambiado.
        const limpio = t => (t || '').replace(/\s+/g, ' ').trim();
        const marca = limpio(enlace.querySelector('.completed__indicator')?.textContent);
        const accesible = limpio(enlace.querySelector('.sr-only')?.textContent);
        if (/incomplete|not complete|not started/i.test(accesible)
            || ![marca, accesible].some(t => /^lesson complete$/i.test(t))) {
          return fin(false, 'El índice ya no confirma que esté completada');
        }
      }
      setTimeout(() => enlace.click(), 50);
      return fin(true, '');
    }
    if (real) return fin(false, 'Es un enlace, no un desplegable');
    const abierto = () => (e.tagName === 'SUMMARY' ? e.parentElement.open : e.getAttribute('aria-expanded') === 'true');
    if (e.tagName !== 'SUMMARY' && !e.hasAttribute('aria-expanded')) return fin(false, 'No es un desplegable');
    const quiero = accion.tipo === 'expandir';
    if (abierto() === quiero) return fin(true, '');
    e.scrollIntoView({ block: 'nearest' });
    if (Number.isInteger(accion.marco)) {
      await trasCambio(() => e.click());
      const listo = !e.isConnected || abierto() === quiero;
      return { ...fin(listo, listo ? '' : 'La página no cambió al pulsar'), asentada: true };
    }
    e.click();
    for (let i = 0; i < 20 && e.isConnected && abierto() !== quiero; i += 1) await esperar(100);
    await esperar(300);
    const listo = !e.isConnected || abierto() === quiero;
    return fin(listo, listo ? '' : 'La página no cambió al pulsar');
  })();
}

