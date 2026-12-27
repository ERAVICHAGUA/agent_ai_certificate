// Indice, ejercicios y avisos de la plataforma de ensayo. No guarda ningun progreso.
const CAPITULOS = [
  ['1. Fundamentos', [['equipos.html', 'Equipos de red'], ['capas.html', 'Modelo por capas'],
    ['direcciones.html', 'Direcciones IP']]],
  ['2. Practica y transporte', [['practica.html', 'Practica: equipos y direcciones'],
    ['transporte.html', 'TCP y UDP'], ['video.html', 'Video: cableado']]],
  ['3. Cierre', [['evaluacion.html', 'Evaluacion final'], ['anexo.html', 'Anexo retirado']]],
];
const actual = location.pathname.split('/').pop() || 'index.html';

function abiertos() {
  try { return JSON.parse(sessionStorage.getItem('academia')) || []; } catch { return []; }
}

function desplegable(padre, texto, id) {
  const boton = document.createElement('button');
  boton.type = 'button';
  boton.textContent = texto;
  boton.setAttribute('aria-controls', id);
  const panel = document.createElement('div');
  panel.id = id;
  panel.className = 'desplegable';
  padre.append(boton, panel);
  const poner = (abrir) => {
    boton.setAttribute('aria-expanded', String(abrir));
    panel.hidden = !abrir;
  };
  poner(abiertos().includes(id));
  boton.addEventListener('click', () => {
    const abrir = boton.getAttribute('aria-expanded') !== 'true';
    poner(abrir);
    const lista = abiertos().filter((i) => i !== id);
    if (abrir) lista.push(id);
    try { sessionStorage.setItem('academia', JSON.stringify(lista)); } catch { /* sin memoria */ }
  });
  return panel;
}

const temario = desplegable(document.getElementById('indice'), 'Temario del curso', 'temario');
CAPITULOS.forEach(([titulo, lecciones], i) => {
  const lista = desplegable(temario, titulo, `cap${i + 1}`).appendChild(document.createElement('ul'));
  lecciones.forEach(([href, nombre]) => {
    const a = lista.appendChild(document.createElement('li')).appendChild(document.createElement('a'));
    a.href = href;
    a.textContent = nombre;
    if (href === actual) a.setAttribute('aria-current', 'page');
    // Fallo transitorio a proposito: el primer clic en "TCP y UDP" no navega
    a.addEventListener('click', (e) => {
      if (href !== 'transporte.html') return;
      try {
        if (!sessionStorage.getItem('tropiezo')) {
          sessionStorage.setItem('tropiezo', '1');
          e.preventDefault();
        }
      } catch { /* sin memoria no hay tropiezo */ }
    });
  });
});

document.querySelectorAll('form[data-correcta]').forEach((f) => f.addEventListener('submit', (e) => {
  e.preventDefault();
  const elegida = f.querySelector('input:checked')?.value;
  f.querySelector('[role=status]').textContent = elegida === f.dataset.correcta ? 'Correcto' : 'Incorrecto';
}));
document.getElementById('completar')?.addEventListener('click', () => {
  document.getElementById('estado').textContent = 'PULSADO Mark complete';
});
const marco = document.getElementById('marco');
if (marco) {
  const otro = location.hostname === 'localhost' ? '127.0.0.1' : 'localhost';
  marco.src = `http://${otro}:${location.port}/academia/marco.html`;
}
