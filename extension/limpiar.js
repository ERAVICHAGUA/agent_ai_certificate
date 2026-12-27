// Copia de la pagina sin scripts, valores escritos, respuestas, parametros ni correos.
// La usan la extension y la orden "c" de leer-curso.bat.
function limpiar() {
  // Documento inerte: copiar no descarga nada
  const doc = document.implementation.createHTMLDocument();
  // Incluye los componentes (shadow DOM abierto) y los marcos del mismo sitio
  const copiar = (nodo) => {
    if (nodo.nodeType === 1 && nodo.tagName === 'IFRAME') {
      const caja = doc.createElement('div');
      let cuerpo = null;
      try { cuerpo = nodo.contentDocument && nodo.contentDocument.body; } catch { cuerpo = null; }
      caja.setAttribute('data-certiagent', cuerpo ? 'marco' : 'marco-externo');
      if (cuerpo) cuerpo.childNodes.forEach(h => caja.appendChild(copiar(h)));
      else caja.setAttribute('data-origen', (nodo.getAttribute('src') || '').split(/[?#]/)[0]);
      return caja;
    }
    const copia = doc.importNode(nodo, false);
    if (nodo.shadowRoot) nodo.shadowRoot.childNodes.forEach(h => copia.appendChild(copiar(h)));
    nodo.childNodes.forEach(h => copia.appendChild(copiar(h)));
    return copia;
  };
  const d = copiar(document.documentElement);
  d.querySelectorAll('script:not([type="application/ld+json"]),style,noscript,svg,'
    + 'meta[name*=csrf],meta[http-equiv],input[type=hidden],fieldset,[role=radiogroup]')
    .forEach(e => e.remove());
  d.querySelectorAll('input,textarea').forEach(e => {
    e.removeAttribute('value'); e.textContent = ''; });
  [d, ...d.querySelectorAll('*')].forEach(e => {
    for (const a of [...e.attributes]) {
      if (/token|session|auth|email|user/i.test(a.name)) e.removeAttribute(a.name);
      else if (['href','src','action','srcset'].includes(a.name))
        e.setAttribute(a.name, a.value.split(/[?#]/)[0]);
    }
  });
  return d.outerHTML.replace(/[\w.+-]+@[\w-]+\.[\w.-]+/g, '[correo]');
}

// Espera a que una aplicacion dinamica deje de cambiar (como mucho 5 segundos)
function esperar() {
  return new Promise((listo) => {
    let calma;
    const fin = () => { vigia.disconnect(); clearTimeout(tope); clearTimeout(calma); listo(); };
    const vigia = new MutationObserver(() => { clearTimeout(calma); calma = setTimeout(fin, 600); });
    vigia.observe(document.body, { childList: true, subtree: true, characterData: true });
    calma = setTimeout(fin, 600);
    const tope = setTimeout(fin, 5000);
  });
}
