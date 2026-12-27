// Menu, navegacion y avisos del curso de ensayo. No guarda nada salvo que menus estan abiertos.
const CAPITULOS = [
  ['Primeros pasos', [['curso.html', 'Que es una red'], ['leccion2.html', 'Direcciones IP']]],
  ['Protocolos', [['leccion3.html', 'TCP y UDP']]],
  ['Graphical Interface', [['leccion4.html', 'Sesiones graficas']]],
  ['User Environment', [['leccion5.html', 'Cuentas y variables']]],
];
const LECCIONES = CAPITULOS.flatMap(([, lecciones]) => lecciones);
const actual = location.pathname.split('/').pop() || 'curso.html';

function abiertos() {
  try { return JSON.parse(sessionStorage.getItem('abiertos')) || []; } catch { return []; }
}

function poner(boton, panel, abrir) {
  boton.setAttribute('aria-expanded', String(abrir));
  panel.hidden = !abrir;
}

function desplegable(padre, texto, id, clase) {
  const boton = document.createElement('button');
  boton.type = 'button';
  boton.textContent = texto;
  boton.setAttribute('aria-controls', id);
  if (clase) boton.className = clase;
  const panel = document.createElement('div');
  panel.id = id;
  panel.className = 'desplegable';
  padre.append(boton, panel);
  poner(boton, panel, abiertos().includes(id));
  boton.addEventListener('click', () => {
    const abrir = boton.getAttribute('aria-expanded') !== 'true';
    poner(boton, panel, abrir);
    const lista = abiertos().filter((i) => i !== id);
    if (abrir) lista.push(id);
    try { sessionStorage.setItem('abiertos', JSON.stringify(lista)); } catch { /* sin memoria */ }
  });
  return panel;
}

function enlace(padre, href, texto) {
  const a = document.createElement('a');
  a.href = href;
  a.textContent = texto;
  if (href === actual) a.setAttribute('aria-current', 'page');
  padre.appendChild(a);
  return a;
}

const indice = document.getElementById('indice');
if (indice) {
  const lecciones = desplegable(desplegable(indice, 'Menu', 'menu'), 'Lessons', 'lecciones');
  CAPITULOS.forEach(([titulo, hijas], i) => {
    const lista = desplegable(lecciones, `${i + 1}. ${titulo}`, `c${i + 1}`, 'capitulo')
      .appendChild(document.createElement('ul'));
    hijas.forEach(([href, nombre]) => enlace(lista.appendChild(document.createElement('li')), href, nombre));
  });
}

const pasos = document.getElementById('pasos');
const posicion = LECCIONES.findIndex(([href]) => href === actual);
if (pasos && posicion >= 0) {
  const antes = LECCIONES[posicion - 1];
  const despues = LECCIONES[posicion + 1];
  if (antes) enlace(pasos, antes[0], `Anterior: ${antes[1]}`);
  if (despues) enlace(pasos, despues[0], `Siguiente: ${despues[1]}`);
}

const avisar = (texto) => { document.getElementById('estado').textContent = texto; };
document.getElementById('completar')?.addEventListener('click', () => {
  avisar('Leccion marcada solo en esta vista de ensayo. No se guarda ningun progreso.');
});
document.getElementById('prueba')?.addEventListener('submit', (e) => {
  e.preventDefault();
  avisar('Respuesta recibida. Es un ensayo: no se califica ni se envia.');
});

// El texto de la primera leccion vive en un marco de otro origen, como en muchas plataformas
const marco = document.getElementById('marco');
if (marco) {
  const otro = location.hostname === 'localhost' ? '127.0.0.1' : 'localhost';
  marco.src = `http://${otro}:${location.port}/marco.html`;
}
