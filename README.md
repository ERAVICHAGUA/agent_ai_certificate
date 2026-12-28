# CertiAgent AI

**0.10.1:** ante el aviso real de inicio de sesión de Linux Foundation, el agente
pausa la misma tarea antes de hacer clic o procesar una lectura. No hace falta
reiniciar el recorrido ni abrir otra demo. Consulta `docs/DEVELOPMENT_STATUS.md`.

Aplicación local para buscar cursos y certificaciones tecnológicas, seguir el progreso real y guardar certificados e insignias. Presupuesto de software: cero.

## Versión actual: 0.10.0 (resolver una práctica abierta)

El panel tiene «Resolver práctica abierta»: selecciona y comprueba opciones
de una práctica independiente local sin recorrer el índice, abrir otra
página ni registrar progreso académico. Trabaja sobre la pestaña actual.
El modelo Ollama consulta la memoria FTS5 del curso (si hay texto relevante).
La señal de corrección debe ser nueva, pertenecer al mismo formulario y a la
opción realmente seleccionada. No se vuelven a enviar resultados correctos
previos; ante una respuesta incorrecta explícita, hay un segundo y último
intento. Una recarga o pérdida de confirmación deja la pregunta pendiente.

**Prueba breve en Windows:** con backend y extensión 0.10.0, Ollama y
`demo.bat` activos, abrir http://127.0.0.1:8010/academia/practica.html en Chrome
y pulsar «Resolver práctica abierta». Ver las dos preguntas y sus resultados,
así como el contador y «Resultados de prácticas» del panel. No hace falta
recorrer la academia ni LFS101. Se usa la página de ensayo ya existente,
sin una nueva plataforma. Puede trabajar en formularios propios compatibles
de práctica local. No está habilitado para responder actividades de los
portales externos, ni para reproducir videos como asistencia o rendir exámenes.

Prueba automatizada focalizada: `python -m pytest tests/test_practicas_010.py -q`.
Las pruebas usan modelo simulado; comprueba Qwen3 real en Windows con el paso anterior.

### 0.9.12 (una pasada sin barrido automático)

En modo repaso el agente no vuelve al comienzo para releer en bloque los
fallos. Permite dos intentos de apertura por actividad y revisión explícita.
Los fallos del índice tienen un límite por padre; si un menú cambia la URL,
no vuelve a pulsarse automáticamente en la tarea. Una ejecución 0.9.11
pausada conserva las lecturas válidas y cancela la cola de segunda pasada
que aún no empezó. Los videos sin texto verificable quedan para la persona;
el panel cuenta subpáginas sin completar y permisos por separado.

Prueba focalizada: `python -m pytest tests/test_recorrido_102.py -q`.
Para validar en Windows, reanudar la #11 que ya está pausada, no crear otra
tarea. Comparar las 48 lecturas distintas y las 247 subpáginas detectadas,
y comprobar que no se reprogramen todos los fallos al llegar al final.

### Índice plegado de LFS101 (0.9.11)

Reconoce los botones de menú de cada lección mediante su contenedor y la ruta
del padre, incluso cuando varias lecciones se llaman Introduction. Puede
inventariar subpáginas ocultas sin visitar la lección padre ni alterar su progreso.
La navegación exige una marca de completada actual en el enlace exacto.
El índice se confirma solo si se observan los hijos del padre correcto; los menús
sin verificar quedan pendientes. El inventario fallido no se repite en cada página.

Prueba focalizada: `python -m pytest tests/test_indice_101.py tests/test_indice_100.py -q`.
Incluye Chromium con solicitudes interceptadas y una reconstrucción mínima del
DOM descrito en el diagnóstico del capítulo 13; no accede a cuentas reales.
Esta prueba no equivale a completar el curso ni a validar el portal en vivo.

### Evidencia y panel compacto (0.9.9)

La vista principal presenta lecturas distintas, cobertura, bloqueos, prácticas
verificadas, evaluaciones personales y el resultado desde la última reanudación.
El informe y los registros se consultan en «Detalles avanzados». Una lectura
con evidencia nueva no significa aprendizaje ni progreso oficial. Reutiliza la
#7 y revisa solo sus pendientes; los contadores corregidos ya aparecen al abrirla.

### Historial de ejecuciones (0.9.8)

En el panel, «Ejecuciones del curso» permite seleccionar una tarea anterior.
Si está terminada parcialmente y tiene lecturas revisables, pulsa «Revisar
pendientes»; si está detenida o pausada, usa «Reanudar». Consultarla no inicia
ninguna tarea ni modifica su historial. No hace falta iniciar una nueva tarea.

### Funcionalidades de la 0.9.7 que se conservan

El agente conserva el identificador de página del aula, diferencia subtemas de
lecciones, evita reabrir rutas internas ya inspeccionadas y registra los temas
sin enlace. Mantiene un máximo de seguridad de acciones: avanza mientras haya
cambios verificables, no simula participación académica.

Si una tarea quedó «terminada parcialmente», actualiza backend y extensión y
pulsa «Revisar pendientes». Este botón reutiliza la tarea y el historial, con una
revisión de lecturas bloqueadas y evidencia antigua de páginas oficialmente
completadas. Las evaluaciones, actividades personales y contenido sin autorización
no se habilitan. Comprueba «Cobertura jerárquica», no el progreso oficial.
Si aparecen subtemas sin enlace, se requiere diagnosticar su estructura real;
no se inventa la navegación.

### 0.9.6: fluidez y medición

La navegación del reproductor verifica cambios con esperas adaptativas, filtra
controles ajenos al contenido y evita reconstruir el informe en cada acción.
El panel muestra «Tiempo medio por paso» para separar acción, lectura, decisión
del backend y consulta. No necesita otro modelo ni cambios de permisos.
Para comparar sin perder el recorrido, pausa tu tarea antes de actualizar,
reinicia el backend, recarga la extensión y reanuda la tarea. Las actividades
bloqueadas previamente no se presentan como verificadas. Revisa unos cuantos
pasos medidos; la mejora en el portal activo todavía no está cuantificada.

### Identificación de ejecución y arranque

El panel muestra el ID y la fecha de cada tarea. Si recupera un informe histórico,
sus marcas no cuentan como inspección de la versión actual. Para medir una tarea
nueva, pulsa «Iniciar nueva tarea» y comprueba que cambie el ID y se muestre el objetivo
escrito. Si backend y extensión no coinciden, reinicia el servidor y recarga la extensión.


El agente distingue entre una acción propuesta y un resultado comprobado en el navegador.
En un aula HTTPS utiliza la pestaña que abres al iniciar (no la duplica) y permite que trabajes
en otras pestañas o aplicaciones. Guarda evidencia de lo que observó, no de lo que no pudo ver.
Las tareas antiguas conservan sus datos, pero sus marcas de lectura sin evidencia se revalidan.
Para una comparación desde cero, puedes iniciar una tarea nueva; no es necesario para reanudar.

Esta revisión **no** cambia las autorizaciones de las plataformas ni el progreso oficial.
Las evaluaciones personales quedan pendientes. No necesita nuevos modelos ni APIs de pago.
La validación en Windows y en un curso activo sigue pendiente. Consulta el CHANGELOG.

## 0.9.0: CertiAgent Core (referencia histórica)

El panel da la orden y puede cerrarse: `extension/fondo.js` ejecuta y el backend decide. Recarga la
extension en `chrome://extensions` despues de actualizar (pide dos permisos nuevos, sin avisos:
`storage` y `alarms`).

- Comprobar Qwen3 real: `verificar.bat` (con Ollama abierto). Informe en `logs/verificacion-qwen.json`.
- Revisar lo ya guardado: `.venv\Scripts\python scripts\revisar_almacenado.py`. No borra nada.
- Autorizar el guardado del contenido de un curso (solo si tienes ese permiso), en
  `data/autorizaciones.json`:

```json
[{"curso": "https://sitio/ruta-del-curso", "autorizado_por": "quien lo autorizo", "fecha": "2026-12-26"}]
```

Las reglas por sitio estan en `backend/core/sitios.json`. Lo que sigue de este documento describe
versiones anteriores; donde difiera, manda lo de arriba.

## Estado

Agente local para cursos con panel de control en Chrome (0.7.0): observa la página, abre menús, resume lecciones con Ollama y lleva el control de lo pendiente. La 0.7.0 todavía no se ha probado en Windows. Ver `ROADMAP.md`.

## Cómo arrancar

Haz doble clic en `iniciar.bat`. La primera vez crea el entorno `.venv` e instala las dependencias y Chromium (necesita internet). Luego abre http://127.0.0.1:8000/docs.

Pruebas: `.venv\Scripts\python -m pytest`

## Navegador

- `sesion.bat`: abre el navegador del proyecto para que inicies sesión a mano. La sesión queda en `browser-profile/`, que contiene tus cookies: no la compartas.
- `detener.bat` y `reanudar.bat`: parada de emergencia de la automatización.
- Las acciones quedan en `logs/acciones.jsonl`.

## Iniciar sesión
Escribes tú tus datos en la ventana. CertiAgent no los guarda ni los lee.

- Con usuario y clave de la plataforma: `leer-curso.bat` o `sesion.bat`. La sesión queda en `browser-profile/`.
- Con Google: no funciona en ese navegador. Usa la extensión en tu Chrome.
- Para probar Chrome o Edge instalados: `set CERTIAGENT_NAVEGADOR=chrome` antes de ejecutar. Google los rechaza igual porque siguen automatizados.

## Agente autónomo (0.7.0)
Prueba con la plataforma de ensayo:

1. Abre `iniciar.bat` y `demo.bat`, y recarga la extensión en `chrome://extensions`.
2. Entra a http://127.0.0.1:8010/academia/index.html y abre el panel.
3. Pestaña "Agente", botón "Iniciar agente". Acepta el permiso de Chrome una vez.
4. No escribas nada más. Al final aparece el informe.

Qué esperar: 6 actividades leídas o resueltas, la evaluación final pendiente para ti y "Anexo retirado" bloqueado porque su enlace está roto a propósito. El primer clic en "TCP y UDP" también falla a propósito. Sin Ollama los ejercicios quedan sin resolver.

"Leída" significa que el agente la leyó y guardó su texto. No cuenta como estudiada por ti ni marca progreso.

En plataformas reales (Linux Foundation, Cisco, Platzi, CertiProf, Coursera, Microsoft Learn, edX, Google Skillshop y otras) el agente solo reconoce la plataforma, abre menús y guarda la estructura que se ve. Sus condiciones no están revisadas y abrir una lección puede registrarla como vista. Udemy no se lee.

Parada de emergencia: `detener.bat` (se quita con `reanudar.bat`).

## Panel lateral en tu Chrome (extensión 0.7.0)
1. Abre `chrome://extensions`, activa el modo de desarrollador y carga la carpeta `extension` (si ya la tenías, pulsa recargar). Requiere Chrome 116 o posterior.
2. Deja abierta la ventana de `iniciar.bat`.
3. Entra a tu curso, pulsa el icono de CertiAgent y se abre el panel. La primera vez en cada sitio, Chrome pide permiso para leerlo.
4. Recarga la página del curso (F5) y escribe.

| Para | Escribe, por ejemplo |
|---|---|
| Saber qué hay | "¿Qué hay en esta página?" |
| Pendientes y avance | "¿Qué me falta?", "¿Cuánto llevo?", "Lecciones de este capítulo" |
| Actuar | "Abre el menú", "Expande todos los capítulos", "Baja", "Abre el pdf" |
| Estudiar | "Resume esta lección", "Explica qué es un router", "Conceptos importantes", "Hazme cinco preguntas de práctica", "Explícame esta lección con ejemplos", "Abre la lección X y resume su contenido" |
| Capítulo o curso | "Resume el capítulo", "Resumen general del curso" (usa lo que ya estudiaste) |

Una lección necesita al menos 60 caracteres y 10 palabras de texto propio. Cada respuesta termina diciendo cuántos caracteres usó y de dónde salieron, y `logs/estudio.jsonl` guarda ese dato (sin el texto). Los ejemplos los inventa el modelo.

Si el texto de la lección está en un marco de otro sitio, aparece el botón "Permitir leer el marco". Chrome pide tu permiso y puedes retirarlo en los ajustes de la extensión.

Lo que no hace: completar o marcar lecciones, responder evaluaciones, enviar formularios ni abrir lecciones en plataformas reales (abrirlas puede registrarlas como vistas). En Udemy no lee ni actúa.

No lee cookies ni valores de formularios. La página puede contener tu nombre; se queda en tu equipo. De las lecciones se guarda el resumen, los conceptos y las preguntas, no el texto. Con la casilla de diagnóstico marcada se guarda una copia de la página en `logs/capturas`.

## Probar sin usar tu curso
Con `iniciar.bat` abierto, ejecuta `demo.bat` y entra a http://127.0.0.1:8010/curso.html. Es un curso inventado con un menú de 4 capítulos y 5 lecciones, un marco de otro origen, un PDF de 3 páginas, una evaluación (`evaluacion.html`) y un botón (`Mark complete`) que el agente no debe pulsar. Solo ahí puede abrir lecciones.

Órdenes para probar: "abre el menu", "expande todos los capitulos", "expande el capitulo graphical interface", "abre la leccion sesiones graficas", "abre la siguiente leccion", "muestra los capitulos", "de que trata user environment", "abre el pdf". Para "resume esta leccion" en la primera lección, pulsa antes "Permitir leer el marco".

Para ver las respuestas del Qwen3 de tu equipo sobre la demo, ejecuta `probar-estudio.bat` (no necesita `demo.bat` y no usa tu base de datos) y lee `logs/estudio-qwen.txt`. El programa solo comprueba el formato; si el contenido es correcto lo juzgas tú.

## Usar el agente
1. Doble clic en `leer-curso.bat`.
2. Abre tu curso en el navegador que aparece.
3. Escribe lo que quieres: `analiza el curso`, `qué módulos me faltan`, `revisa mi progreso`, `tiene insignia en Credly`.
4. `vigilar` lee solo cada curso que abras (por ahora, Linux Foundation). `reanudar` sigue una tarea pausada, `c` captura la página, `s` sale.

No hace clics, no responde evaluaciones y no lee Udemy. Tareas: http://127.0.0.1:8000/docs (`/tareas`).

## IA local (opcional, gratis)
1. Instala Ollama desde https://ollama.com/download/windows (`OllamaSetup.exe`; pide Windows 10 22H2 o posterior y, con NVIDIA, controlador 551.61 o posterior).
2. En PowerShell: `ollama pull qwen3:1.7b` (descarga de 1,4 GB).
3. Ejecuta `probar-ia.bat`. El resultado queda en `logs/ia.txt`.

Sin Ollama todo sigue funcionando con reglas fijas. Para apagar la IA: `set CERTIAGENT_IA=off`. Otro modelo: `CERTIAGENT_MODELO`.
El modelo solo elige herramientas de lectura; sus propuestas no se guardan. En preguntas sobre pendientes, progreso, lecciones de un capítulo o estructura, las reglas fijas corrigen al modelo si discrepan.

`probar-ia.bat` mide por separado reglas, modelo y combinado. Para medir con tus propias frases, añádelas en `evaluacion/mis_frases.txt`.

## Diagnóstico del equipo

Está en `docs/DIAGNOSTICO.md`. `scripts/diagnostico.ps1` permite repetirlo (opcional).

## Documentos

- `PROJECT_SPEC.md`: especificación completa.
- `AGENTS.md`: reglas para quien programe en el repositorio.
- `ROADMAP.md`: pasos y estado.
- `docs/DIRECCION.md`: dirección actual del proyecto.
- `CHANGELOG.md`: historial.
- `docs/ARCHITECTURE.md`: diseño previsto.
- `docs/DEVELOPMENT_STATUS.md`: dónde quedó el trabajo.

## Agente en el portal de Linux Foundation (0.8.0)

1. Arranca `iniciar.bat` y recarga la extensión en `chrome://extensions`.
2. Abre una lección de tu curso y abre CertiAgent desde su icono (así funcionan las capturas).
3. Pulsa «Iniciar agente». Recorre las lecciones que ya tienes completadas y las guarda.
4. Al terminar propone la primera pendiente. Ábrela con su botón solo si la vas a estudiar.

