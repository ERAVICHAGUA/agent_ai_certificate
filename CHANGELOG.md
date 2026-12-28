# Cambios

## 0.10.1: comprobación del acceso en el aula real

En el navegador conectado a la nube, se consultó en vivo la página pública de
LFS101: el selector `article` de su adaptador sigue identificando 19 entradas
(Welcome y capítulos 1–18, incluidos 12 y 13). Se abrió también la URL de
`user-environment/introduction?page=1` del portal real. El desplegable Menu pasó
de cerrado a abierto sin cambiar la URL, pero el índice de subtemas no está
disponible: la página exige iniciar sesión. El encabezado observado fue
«Sign In/Register To Access» y el texto confirma que se requiere la sesión LF.
No hay acceso a Chrome, Ollama ni SQLite del usuario desde este entorno.

Con ese aviso exacto (sin credenciales ni material privado), el detector anterior
respondía `listo` y el motor de la extensión enviaba una acción de menú.
Se corrigen ambos: pausa en la misma ejecución antes de comprobar una orden
anterior o de invocar el modelo; no se crea evidencia de una lectura y se permite
reanudar al recuperar la sesión. No cambian políticas ni límites de recorrido
(la revisión de recorrido sigue siendo 0.10.0). No se supone que esto explique
los fallos antiguos del aula con sesión. Dos regresiones inicialmente fallaron;
después pasaron 76 pruebas dirigidas (4 pruebas de navegador no ejecutadas,
3 avisos de dependencias). No se creó otra demo ni se ejecutó Qwen3 real.
No se probaron actividades del aula autenticada ni se enviaron respuestas.

## 0.10.0 - 2026-12-28 (práctica abierta)

- Modo independiente en el mismo núcleo, API, pestaña y ejecutor: no recorre
  capítulos ni abre evaluaciones. Botón y resultados por pregunta en el panel.
- Identidad del documento, formulario, opción, botón y resultado; confirma
  una actualización nueva antes de acreditar un acierto. Reserva cada intento
  antes de pulsar y recupera la evidencia de una orden interrumpida sin reenviarla.
- Máximo dos intentos por pregunta; solo un error inequívoco permite reintentar.
  La UI separa resultados previos, verificados y no verificables.
- Recupera material relacionado por SQLite FTS5, con fallback de coincidencias,
  y consulta el modelo local. No expone claves de corrección ocultas.
- Mantiene la autorización de resolución únicamente para prácticas locales
  compatibles, sin cambiar sitios.json ni permisos académicos. No incorpora
  ejecución de comandos de laboratorio ni un modelo de audio o visión.
- Validación final dirigida: 139 pruebas aprobadas, con Chromium headless
  y modelo simulado; sin validación en Windows ni portales reales.
- Sin dependencia nueva, sin cambios de esquema ni reinicio del historial.


## 0.9.12 - 2026-12-28 (recorrido acotado)

- La ejecución #11 mostró 48/247 subpáginas inspeccionadas, 7/74 actividades,
  4 bloqueos y una segunda pasada automática. Elimina esa replanificación
  masiva en repaso, con migración de la cola antigua no iniciada.
- Dos aperturas por actividad y revisión explícita, sin restablecer el
  presupuesto al reaparecer un enlace. El menú tiene un límite de dos
  fallos por padre en vez de por página; si cambia la URL, no se pulsa
  de nuevo automáticamente en esa tarea. Solo se reabre el padre sin
  botón estructural conocido una vez.
- Una página con video identificado, encabezado correcto y sin texto
  verificable queda pendiente personal; no se acredita como leída.
  Una etiqueta de transcripción detectada no prueba que se haya leído.
- El panel separa subpáginas con marca pendiente, sin marca y permisos
  técnicos. No cambia el avance oficial ni las políticas de evaluación.
- Validación: las siete regresiones iniciales fallaban en 0.9.11 y
  pasan en 0.9.12. Nueve pruebas nuevas en total; 102 pruebas dirigidas
  aprobadas, incluidas dos DOM con Chromium headless y rutas interceptadas.
  Una prueba de extensión completa excluida; no se ejecutó la suite total.
  Falta validar en Windows y en el aula real. Sin dependencias ni esquema nuevo.


## 0.9.11 - 2026-12-27 (menús de lección plegados)

- El diagnóstico de #9 confirmó que los enlaces 13.1.1 y 13.2.1 desaparecen
  cuando su padre está plegado. Ahora se asocia el botón estructural
  `syllabus__lesson--expander` con la ruta de su propio título, no con el rótulo.
- Se registran las subpáginas de un padre incompleto sin abrirlo. El actuador
  comprueba el contenedor, padre y control; el motor verifica misma página y
  aparición de hijos. Solo se navega a subpáginas oficialmente completadas,
  con marca fresca. Se mantienen las protecciones de evaluaciones.
- Un menú fallido no genera una nueva exploración de inventario en cada página;
  la recuperación de enlaces concretos está acotada por padre y página.
  Los índices sin confirmar cuentan como pendientes. La revisión conserva
  la ejecución y la evidencia previa no afectada.
- 7 pruebas nuevas y 9 regresiones anteriores aprobadas en Linux, incluidas
  dos con Chromium headless y rutas interceptadas. En 0.9.10 fallaron cuatro
  de las cinco pruebas iniciales nuevas. Suite amplia intermedia: 351
  aprobadas y dos errores de arranque por falta de Chromium de escritorio;
  se excluyeron las suites de demo y academia. Las dos últimas pruebas y el
  presupuesto de inventario se verificaron después en las 16 dirigidas.
- Sin cambios de esquema, dependencias, modelos ni políticas. Falta validar
  Windows y el aula real; los bloqueos de portada 1.1.1 y 14.1.1 requieren
  diagnóstico aparte. No se afirma que se haya completado LFS101.


## 0.9.10 - 2026-12-27 (recuperación del índice)

- Regresiones derivadas del informe real de #7. Se conserva un enlace del índice
  con URL válida aunque tenga aria-expanded; se priorizan los controles del índice
  frente al límite de 600 controles y se declara si el índice quedó truncado.
- Una marca explícita de completada no se sustituye por falso al encontrar un
  indicador accesible vacío. Las marcas ausentes, contradictorias o desactualizadas
  no autorizan navegación; se revalidan antes del clic.
- Los temas sin ruta se atribuyen al contenedor de lección observado, no a otro
  capítulo abierto. Los controles sin padre inequívoco quedan pendientes de
  diagnóstico. No se inventan rutas ni se presentan como verificados.
- Un enlace reaparecido se recupera una vez en la misma tarea; el agotamiento de
  intentos tiene una causa distinta de un enlace ausente. Se conservan historial,
  esquema de SQLite, dependencias y políticas académicas.
- Validación del código con fragmentos sintéticos del índice y Chromium real
  (solicitudes interceptadas); falta comprobar el marcado DOM del capítulo 13 en
  Windows con el aula real. No se considera 1.0 estable.
- Nueve regresiones: 9 fallan sobre 0.9.9, 9 pasan tras el cambio. 346 pruebas
  aprobadas de la suite amplia, 2 errores de inicio del navegador de escritorio;
  otras 8 pruebas DOM aprobadas y 20 pruebas de extensión completa no ejecutadas.


## 0.9.9 - 2026-12-27 (auditoría #7 y panel compacto)

- Auditoría real facilitada por el usuario: 151 → 188 pasos, 74 → 85 entradas,
  10 → 2 revisables; ninguna lectura de contenido nuevo ni práctica resuelta.
- Se exige el rótulo completo de inicio del reproductor. «Startup applications»
  no es una portada. El clic aún debe demostrar su efecto en el marco objetivo;
  si falla, registra presencia del marco, cambio de huella/texto y control visible.
- El título explícito de lección y la ruta prevalecen sobre el ancestro topics.
  Se corrigen referencias históricas a padres incorrectos por ruta, incluida una
  proyección de solo lectura al consultar tareas. Las lecturas agregadas no se
  cuentan dos veces. No se cambia el esquema SQLite ni el progreso académico.
- En la última revisión se separan lecturas con evidencia nueva, relecturas y
  pasos desde la reanudación. El panel colapsa los informes y registros.
- Pruebas dirigidas: 102 aprobadas, 2 de navegador excluidas. Se recrean las
  cifras de la auditoría en datos sintéticos (74 raíces, 11 subpáginas,
  16 lecturas distintas y 8 raíces verificadas). Falta prueba en Windows real;
  el clic sin efecto de «Video Transcript» permanece como bloqueo sin resolver.
- No se habilitaron evaluaciones personales, terminal ni nuevos portales.


## 0.9.8 - 2026-12-27 (historial de ejecuciones)

- Selector «Ejecuciones del curso» con identificador, fecha, estado y pendientes
  revisables. La última ejecución ya no impide consultar una anterior del mismo curso.
- Consulta ligera `/agente/ejecuciones` y selección sin iniciar tareas ni escribir
  la referencia del ejecutor. Cambiar de pestaña no reemplaza una selección manual
  inactiva con la última ejecución. El selector se bloquea durante la ejecución.
- «Revisar pendientes» y «Reanudar» actúan sobre el ID seleccionado; si existe
  otra ejecución activa, el panel avisa antes de continuar. Conserva datos e historial.
- Pruebas dirigidas: 97 aprobadas, 2 de navegador excluidas. Ruff y sintaxis JS
  correctos. No se ejecutó la suite completa, ni Windows/Chrome real.

## 0.9.7 - 2026-12-27 (páginas individuales y cobertura)

- Ejecución real #6 aportada: 505 acciones, 12/74 inspeccionadas, 35 pendientes
  académicas y 8 bloqueadas. El observador eliminaba el parámetro de paginación
  del aula. Se conserva únicamente page numérico en rutas conocidas, sin otros
  parámetros, y se identifica la página por su URL y título observado.
- Los subtemas con enlace distinto se ordenan por posición y se vinculan al padre.
  Una lección con subpáginas detectadas no se da por verificada hasta comprobarlas;
  temas sin enlace o índice sin confirmar quedan registrados. No se inventan URLs.
- Se sustituye el tope de 80 bloques por detección de estado repetido y un máximo
  de seguridad de 500 acciones por reproductor. Se recuerdan las rutas internas
  legibles tras agotar sus controles; no se vuelven a abrir por el mero hecho de
  estar en el menú. El tope global, la parada y la verificación se mantienen.
- La carga del aula tiene hasta cinco observaciones. Segunda ronda técnica
  acotada para fallos recuperables; no repite un clic sin efecto ni consulta al
  modelo para saltar una próxima actividad determinista.
- El botón «Revisar pendientes» permite reanudar una tarea parcial y verificar
  lecturas bloqueadas o antiguas sin identidad de página, conservando ID e historial.
  Solo reabre lecturas oficialmente completadas; no modifica progreso académico.
- El panel diferencia cobertura de actividades y subpáginas, índices sin confirmar
  y cuestionarios personales. Las prácticas autorizadas conservan la resolución y
  verificación con IA local. No se habilitan evaluaciones personales ni nuevas
  plataformas, permisos, dependencias o modelos.
- Pruebas dirigidas en Linux; falta validación de Chrome, Windows, Qwen3 y el
  reproductor activo. Las pruebas no acreditan cobertura de componentes ocultos.


## 0.9.6 - 2026-12-27 (fluidez del recorrido)

- En la ejecución real #6 de 0.9.5, tras unos 26 minutos el panel mostraba una de
  74 actividades inspeccionadas; el registro contenía controles de diccionario,
  acciones repetidas y capítulos numerados según el orden de descubrimiento.
- Sustituye la pausa fija posterior al clic en un marco por una espera adaptativa:
  observa cambios y exige un periodo de estabilidad. Si la lectura rápida aún no
  confirma el cambio, observa de nuevo antes de decidir (sin repetir el clic).
- Identifica controles por identidad del nodo y verifica la firma del texto observado
  y la ruta interna. Ignora controles vacíos y ajenos al curso; evita reabrir anclas
  verificadas y conserva las posiciones explícitas del índice.
- Reduce el sondeo del panel y usa una respuesta ligera en el ejecutor. Muestra
  tiempos medios de acción, lectura, decisión y consulta; las medidas empiezan
  con los primeros pasos medidos de esta versión.
- No consulta el modelo para decisiones deterministas sin error ni objetivo parcial.
  Las evaluaciones personales y laboratorios que requieren participación siguen
  pendientes. Los permisos y las políticas de plataforma no cambian.
- No cambia el esquema de SQLite ni las dependencias. Falta medir la mejora real
  en Windows, con Qwen3 y el reproductor activo. No se garantiza un porcentaje
  de aceleración ni de cobertura del contenido no observado.


## 0.9.5 - 2026-12-27 (identidad de la ejecución)

- Informe real aportado: objetivo antiguo, 11.660 s desde el inicio, 14 marcas de lectura
  y 0 inspecciones verificadas. Compatible con recuperación de una tarea histórica;
  no demuestra una prueba nueva de la 0.9.4.
- El panel muestra ID, fecha de inicio y versión registrada. Las ejecuciones anteriores
  al esquema de evidencia se etiquetan como históricas, y sus marcas no aparecen verificadas.
- El inicio evita órdenes duplicadas y respuestas tardías del sondeo que podrían mostrar
  una tarea distinta. Mientras espera permiso o inicia, no presenta los botones de
  ejecución anterior como activos. Se conserva objetivo y pestaña del clic.
- La extensión comprueba la versión del backend antes de iniciar o reanudar. Si no
  coincide, informa de ambas versiones y no inicia la operación. El ejecutor en segundo
  plano también detiene sus acciones cuando detecta una versión de backend distinta.
- La memoria del curso se identifica como acumulada, no como resultado de una sola
  ejecución. No se modifica el esquema ni las políticas académicas.
- 59 pruebas dirigidas aprobadas en Linux; falta prueba en el navegador real y Windows.

## 0.9.4 - 2026-12-27 (estabilización previa a 1.0)

- Las acciones sobre un reproductor solo cuentan después de comprobar el efecto en el marco
  objetivo. Un clic fallido, un marco desaparecido o una modificación de otro marco dejan
  evidencia del fallo, no de éxito. Las instrucciones de portada no cuentan como lectura.
- Se conservan las marcas históricas, pero ninguna marca de una ejecución anterior omite una
  lección de una tarea nueva. Las tareas antiguas que se reanuden revalidan las marcas antiguas.
- Los temas visibles se ordenan por su padre; una página inspeccionada con hijos pendientes
  no figura como una lección íntegramente resuelta en el panel. Al final se revisan los menús
  conocidos que siguen cerrados, también en repaso.
- El informe distingue final y provisional; las actividades pendientes, ejercicios sin veredicto
  y documentos pendientes no se presentan como finalización. Avance interno separado del oficial.
- Una planificación tardía no reactiva una tarea pausada o detenida. Se conserva la pestaña
  inicial del aula HTTPS para evitar duplicar una sesión SCORM; trabaja en esa pestaña sin
  traerla al frente. En el ensayo se conserva la pestaña aparte.
- Sin cambios de las políticas por plataforma, de dependencias ni del esquema SQLite.
  La evidencia se refiere solo a componentes y descendientes observados, no a todo el curso.
- Las pruebas dirigidas pasan en Linux. La suite de navegador queda pendiente: no hay
  Chromium ejecutable compatible en el entorno y su descarga devuelve HTTP 403.
  No se ha probado en Windows, con Qwen3 real ni en un portal activo.


## 0.9.3 - 2026-12-27

Causas encontradas en la ejecucion real (agent_run 5 de `data/certiagent.db`):

- Solo se recorrio 1 reproductor. En las demas lecciones se leyo la portada: el agente solo aceptaba
  botones y descartaba los enlaces internos (`#...`). Que «Begin Lesson» sea uno de esos enlaces es
  una inferencia (es lo habitual en Rise); la etiqueta no se pudo leer en el aula real.
- El replanteo final repetia la misma estrategia en todas las lecciones atascadas.
- Una portada de 306 caracteres se dio por leida porque el modelo la tomo por contenido.
- 13 lecciones sin completar se abrieron a mano; el agente no las recorre, asi que quedaban bloqueadas.

Cambios:

- Controles del reproductor: botones, desplegables, enlaces internos y rotulos pulsables de portada.
- Subtemas (`#/...`) recorridos una vez cada uno.
- Un clic que no cambia el reproductor cuenta como fallo y no se repite.
- No se lee una leccion si el titulo de la pagina muestra otra.
- Con menos de 800 caracteres en un reproductor sin recorrer, no se da por leida.
- Causas repetidas: menos relecturas, sin reintento masivo, recordadas entre ejecuciones.
- Los quizzes formativos, laboratorios y practicas ya no bloquean la lectura: no se responden y
  quedan listados. Las evaluaciones calificadas y los examenes detienen la leccion como antes.
- El boton «Abrir» dice que es para que estudies tu y es opcional.

Restricciones que se mantienen: no se completan lecciones pendientes, no se responden preguntas en
portales reales (solo paginas de ensayo), no se guarda contenido de la LF, sin CAPTCHA ni MFA.
La unica restriccion retirada es el bloqueo de toda la leccion por contener preguntas.

Sin probar en Windows ni con Qwen3 real. 318 pruebas en Linux.

## 0.9.2 (2026-12-27): permisos sin bucle y ejecucion desatendida

Causa del bucle en la ejecucion real de la 0.9.1:

- Los videos del reproductor de Linux Foundation van en marcos de `embed.articulateusercontent.com`,
  que no se pedian al iniciar.
- El backend daba por "sin permiso" cualquier marco que no lograba leer, aunque el permiso
  existiera. Por eso salia el mensaje sin boton.
- Una sola leccion sin permiso detenia toda la tarea, y cada "Reanudar" repetia el recorrido.
- Tras conceder, a veces se leia la portada antes de que cargara el reproductor y se daba por vista.

Cambios:

- La extension comprueba cada marco: leido, sin permiso o sin respuesta. Solo se pide el que trae
  la leccion. Videos y marcos internos no piden permiso.
- Sin permiso, la leccion queda en cola y se sigue con las demas. Se avisa una vez, el boton dice
  de que sitio es y al concederlo la tarea continua sola. Si se niega, no se vuelve a pedir.
- Marco ilegible: hasta dos relecturas, consulta a la memoria y causa exacta. Una sola vuelta de
  replanificacion al final.
- Qwen3 verifica cada lectura, diagnostica bloqueos y decide la replanificacion. Las reglas siguen
  mandando en el orden.
- Los controles del video ya no se abren como menus y el indice se puede reabrir.
- Videos: se anota si hay transcripcion o subtitulos. Nunca se reproducen.
- Panel: secciones abiertas, recupera la tarea del agente aunque estes en otra pagina.
- Las marcas "inspeccionada" anteriores no cuentan: algunas eran solo la portada.

## 0.9.1

Causas halladas en los registros de la ejecucion real en LFS101 (2026-12-26):

- El contenido de cada leccion esta en un reproductor SCORM de otro dominio. Se leia la portada (~300 caracteres), se daba por recorrida y la siguiente tarea la omitia.
- El modelo podia reordenar capitulos y elegir actividades fuera de orden.
- El nombre del curso salia del encabezado de la leccion abierta.
- Una leccion pendiente detenia la tarea pidiendo confirmacion.

Cambios:

- Recorrido del reproductor en lecciones completadas: Begin Lesson, secciones desplegables y Continue. Nunca reproduce videos ni toca preguntas.
- Orden estricto del indice, temas bajo su leccion y numeracion capitulo.leccion.tema.
- Si falta el permiso del reproductor, se detiene de inmediato; al concederlo, sigue solo. Se pide al iniciar en Linux Foundation.
- Memoria nueva "inspeccionada"; las marcas "recorrida" de la 0.9.0 se conservan pero ya no omiten nada.
- Pestana propia en segundo plano, notificaciones y equipo despierto mientras trabaja (permisos nuevos: notifications, power).
- La tarea ya no se detiene a pedir confirmacion: termina con pendientes y ofrece abrir la primera.
- Sin cambios de esquema en la base de datos.

## 0.9.0 (2026-12-26)

CertiAgent Core.

- Una puerta de politicas (`backend/core/politicas.py`, reglas en `sitios.json`). Coursera y
  CertiProf pasan a importacion manual.
- Guardar texto, analisis, capturas y copias de paginas queda suspendido en sitios reales salvo
  autorizacion por curso en `data/autorizaciones.json`. El motor de captura se conserva.
- La tarea se ejecuta en el service worker y decide en un hilo del backend: sigue con el panel
  cerrado, se recupera tras interrupciones sin repetir ordenes, corta bucles y ajusta el tope de
  acciones al tamaño del curso.
- Qwen3 elige herramientas (abrir, desplegar, observar, buscar en memoria, saltar, pedir ayuda,
  terminar) con JSON validado.
- Memoria con SQLite FTS5, consultada antes de planificar y de reintentar. Antes de crear el indice
  se copia la base a `data/certiagent.antes-0.9.db`.
- Corregido: temas propuestos otra vez tras autorizar una leccion, y temas sin recorrer en la
  segunda ejecucion.
- Ejecutor de Playwright (solo paginas de prueba), interfaz reservada para uno visual,
  `verificar.bat` y `scripts/revisar_almacenado.py`.

No verificado: Qwen3 real como agente, Windows y el portal real de Linux Foundation.
La conversacion y la importacion usan todavia sus propios planificadores; si la misma puerta.

## 0.8.0 (2026-12-26)

Agente sobre plataformas reales.

- Portal de Linux Foundation: modo repaso. Abre solo lecciones (y temas) que la plataforma ya marca
  como completadas. Una pendiente se abre con un clic de la persona por cada una. Knowledge Check,
  examen final y encuestas no se abren.
- El modelo local ordena los capítulos, elige la siguiente lección entre las válidas y decide ante
  un fallo. Las reglas arman las opciones y validan. El panel muestra quién decidió cada cosa.
- Capturas de la pestaña del curso con `activeTab` (abrir el panel desde el icono). Se guardan en
  `data/capturas`.
- No vuelve a leer lecciones ya guardadas.

Condiciones revisadas el 2026-12-26: las de LF Education, el sitio de Linux Foundation y Thought
Industries no mencionan la automatización. Que no la mencionen no equivale a un permiso escrito.
La ayuda de IA está prohibida en los exámenes.

Probado: 275 pruebas en Linux con modelo simulado; observador y motor sobre una copia guardada del
reproductor real de LFS101. Sin probar: el portal real en vivo, Windows y Qwen3 en las decisiones.

## 0.7.0: agente autónomo de cursos (2026-12-26)
- Una sola orden (botón "Iniciar agente"): identifica el curso, hace un plan, abre el índice, recorre las actividades, verifica cada acción, guarda lo leído y entrega un informe.
- Se recupera de clics que no navegan y de enlaces rotos; límites de 120 acciones y 5 fallos seguidos; parada con `detener.bat`.
- Pausar, reanudar y detener; el estado queda en la tabla `agent_runs` y sobrevive al cierre del panel.
- Memoria local `memory_records` con plataforma, curso, actividad y fecha, sin duplicados y ocultando correos, claves y tokens. Documentos en `data/materiales`.
- Ejercicios de práctica solo en páginas de ensayo, con Qwen3, máximo dos intentos. Las evaluaciones no se tocan.
- En plataformas reales: reconoce la plataforma, abre menús y guarda la estructura visible. No abre lecciones, no responde y no guarda su texto.
- Panel con dos pestañas: Agente y Conversación.
- Plataforma de ensayo nueva en `demo/academia/`.

## 0.6.2: el estudio de lecciones cortas e instrucciones compuestas (2026-12-26)
- Causa de «Esta página casi no tiene texto»: se exigían 300 caracteres y las lecciones 2 a 5 de la demo tienen entre 157 y 175. Ahora bastan 60 caracteres y 10 palabras (300 para el texto de un marco).
- En la lección 1 el texto está en un marco de otro origen: sin el permiso, el panel lo explica y ofrece el botón.
- "Explica su contenido" y "esta lección con ejemplos" ya no se toman como un tema que buscar.
- Una orden compuesta ejecuta las etapas en orden y muestra lo que hizo antes del estudio. Si no llega a la lección pedida, no estudia otra.
- "Hazme cinco preguntas" devuelve cinco (tope de 8); "con ejemplos" añade ejemplos marcados como inventados por el modelo.
- Pedir que abra un menú ya abierto dice que ya estaba abierto y la tarea termina bien.
- La extracción deja fuera menús, pestañas, avisos de estado y enlaces sueltos de navegación.
- La conversación de las páginas de prueba se conserva al cambiar de lección.
- Cada petición de estudio deja una línea en `logs/estudio.jsonl`: caracteres, origen y si se envió al modelo (sin el texto).
- `probar-estudio.bat`: resume, explica y pregunta sobre la demo con el Qwen3 del equipo.

## 0.6.1: correcciones de la demo (2026-12-26)
- `demo/guia.pdf` era un archivo de 15 bytes sin páginas. Ahora lo genera `scripts/generar_guia.py`: 3 páginas.
- Demo rehecha: menú desplegable visible con 4 capítulos y 5 lecciones, enlaces anterior y siguiente, y respuesta en pantalla al pulsar `Mark complete` y `Submit` (antes no hacían nada visible).
- `scripts/servidor_demo.py` sustituye a `http.server` en `demo.bat`: tipos MIME fijos, sin caché y sin el error 404 del icono.
- El panel identifica capítulos de un índice con desplegables numerados, y entiende "de que trata X" y "qué trae X". Si el nombre no existe, lo dice en vez de contestar con otro capítulo.
- "Expande el capítulo X" abre antes el índice si está cerrado.
- "Siguiente lección" usa el enlace que la página llama así, aunque el menú esté cerrado.
- `tests/test_demo_extremo.py`: pruebas de extremo a extremo con la demo servida por HTTP y la extensión cargada en Chromium.
- Evaluación: las dos frases de reserva falladas pasan a ajuste y hay dos nuevas, escritas antes de cambiar las reglas.

## 0.6.0: observar, actuar y estudiar (2026-12-26)
- `extension/observador.js`: elementos, menús, documentos, marcos, progreso y evaluaciones a partir del DOM visible y atributos ARIA.
- `extension/actuador.js` y `backend/agent/ciclo.py`: desplazar, abrir y cerrar menús, abrir documentos y, solo en páginas de prueba, lecciones. Cada acción se verifica; tope de 12 y alto tras dos fallos.
- Estudio con Ollama (`backend/ia/contenido.py`, `backend/services/estudio.py`): resumen, explicación, conceptos y preguntas; resumen de capítulo y curso con lo estudiado.
- Tablas nuevas `knowledge_items` y `agent_actions`.
- Panel: tarea actual, resultados parciales, historial de acciones, resúmenes, errores en lenguaje claro y permiso para marcos.
- Corregidas las tres frases falladas en la reserva; reserva nueva de 20 frases.
- Ollama libera el modelo a los 2 minutos sin uso.

## Panel lateral 0.5.0 (2026-12-26)
- Panel de conversación en Chrome (`extension/panel.*`, `fondo.js`) y API `/panel`; sustituye a la ventana emergente.
- Lectura del índice real de Thought Industries (`backend/adapters/silabo.py`): lecciones, temas, marcas de completada y lección activa. En la copia real: 19 capítulos y 74 lecciones (antes se contaba un tema como lección).
- Respuestas separadas para pendientes, progreso, lecciones de un capítulo y estructura (`backend/agent/consultas.py`), varias consultas por mensaje, seguimiento ("¿y del 12?") y memoria del índice.
- Las reglas corrigen al modelo entre herramientas parecidas; ejemplos en el prompt.
- Evaluación con grupo de ajuste y de reserva (`backend/ia/evaluacion.py`).
- Tabla nueva `chat_messages`. Las tablas anteriores no cambian.
- Una instrucción no entendida ya no queda como tarea completada.

## IA local y correcciones (2026-12-26)
- Interfaz de proveedores de IA y Ollama (`qwen3:1.7b`) por API local, con JSON validado, límites, tiempo máximo y modo sin IA.
- El modelo entiende instrucciones y solo puede pedir herramientas de lectura. Propone tipos y capítulos sin guardarlos.
- `/ia/estado`, `/ia/interpretar`, `probar-ia.bat` y caja de instrucciones en la extensión 0.4.0.
- Los rótulos como "Lesson complete" ya no se toman como nombres de lección.
- Un reproductor de video en la página clasifica la actividad actual. "Feedback" es administrativa.
- La copia de diagnóstico viene marcada en la extensión.

## Menú de capítulos (2026-12-25)
- El índice se reconoce en listas, árboles o bloques `div`; se guardan lecciones e indicadores tal como los muestra la página.
- Porcentaje escrito ("40% complete") cuando no hay barra.
- Pistas en el informe si no se encuentra el índice. Extensión 0.3.0 recuerda la casilla de diagnóstico.

## Páginas internas de aprendizaje (2026-12-25)
- Corregido: la página interna no se reconocía porque se exigía un título `h1`.
- Reconocimiento por dirección, encabezados y menú lateral (`backend/adapters/aula.py`).
- Capítulo y actividad actual (tabla nueva y `/cursos/{id}/actividad`).
- Una lectura parcial ya no borra capítulos ni descripción. Estados `parcial` y `fallida`.
- Extensión 0.2.0: espera contenido dinámico, incluye componentes y marcos del mismo sitio, copia de diagnóstico opcional.

## Autenticación (2026-12-25)
- Gestor `backend/auth`: estados de acceso, pausa de tareas, elección de navegador.
- Extensión de Chrome y ruta `/importar` para cuentas que entran con Google.
- 17 pruebas nuevas.

## Agente multiplataforma (2026-12-25)
- Adaptador generico, politica por sitio, registro de herramientas, motor con tareas y API `/tareas`.
- `leer-curso.bat` acepta instrucciones escritas y la orden `vigilar`.

## 2026-12-25
- Adaptadores (`backend/adapters`), tabla `course_modules` y ruta `/cursos/{id}/modulos`.
- `leer-curso.bat` y `probar.bat`. Repositorio Git inicializado, sin commits.
- Motor de navegación (`backend/browser`) y reglas de seguridad (`backend/security`).
- `sesion.bat`, `detener.bat`, `reanudar.bat`; `iniciar.bat` instala Chromium.

## 2026-12-24
- Se creó la carpeta del proyecto con la especificación y la documentación base.
- Se añadió `scripts/diagnostico.ps1` (todavía sin probar en Windows).
- Diagnóstico del equipo en `docs/DIAGNOSTICO.md`.
- El proyecto pasó al Escritorio.
- API base (FastAPI y SQLite), pruebas e `iniciar.bat`.

