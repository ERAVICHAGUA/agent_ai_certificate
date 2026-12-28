# Estado del desarrollo (2026-12-28)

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

## 0.10.0: resolución de práctica abierta

El resolvedor preexistente dependía del recorrido del índice y podía atribuir
una señal antigua de «Correcto» a una respuesta nueva. Ahora hay modalidad
independiente con identidad del documento, formulario y opción, y evidencia
de nueva actualización del resultado del mismo formulario. El actuador y el
motor exigen los permisos existentes y controles de práctica local. Ante
pausa, recarga o feedback ambiguo no se repite el envío; dos intentos como
máximo, solo si el primero fue explícitamente incorrecto. La consulta de
material usa FTS5 por curso con fallback. No se agrega una academia nueva.

Validación integrada: Chromium headless sobre la página local de práctica
ya existente, API, SQLite y proveedor de IA simulado. La prueba elige Switch
(error real del formulario), Router (correcto) y dirección IP (correcto);
dos resultados confirmados, tres acciones, sin navegación. Verifica también
que no se acepte una orden atrasada y que el resultado previo no se atribuya
al agente. La suite amplia intermedia obtuvo 373 aprobadas y dos errores de arranque
por falta de Chromium de escritorio; se excluyeron las suites de extensión
completa. Tras los ajustes finales de memoria y panel, 139 pruebas dirigidas
aprobadas, incluidas las de navegador. Ruff y la sintaxis JS pasan.
El modelo real, el panel de extensión instalado y Windows faltan.
No se amplían reglas para Linux Foundation u otros portales; no se automatizan
exámenes personales. No se implementan aún laboratorios ni análisis audiovisual.


## 0.9.12: una sola pasada, recuperación limitada

El informe #11 de 0.9.11 aporta evidencia del salto al inicio:
«Segunda inspeccion tecnica; controles actualizados» y «Bucle cortado»;
la pantalla pausada muestra 48 lecturas, 48/247 subpáginas, 7/74
actividades y cuatro bloqueos. No es la misma ejecución #9, por lo que
no se atribuye toda la diferencia de cobertura al cambio de versión.
La causa está en `replanificar`: reencolaba fallos completados oficialmente
y reiniciaba sus presupuestos. Además el contador de incompletas ignoraba
las subpáginas. Se acota el repaso, se conserva la evidencia ya válida,
se registran los menús que cambian la página como no automatizables en la
tarea y se separan las actividades personales de los permisos del navegador.
El caso de video sin texto no se acredita como lectura ni finalización.
Los cuatro bloqueos individuales de #11 no se consideran resueltos por
este límite: hace falta diagnóstico puntual de su DOM y marcos.

Validación: 102 pruebas dirigidas en Linux con Chromium headless,
incluidas nueve nuevas; una prueba de extensión completa excluida.
Las siete iniciales nuevas fallaban en 0.9.11. Sin Qwen real, sin ejecución
en Windows ni acceso al aula. Reanudar #11 sin iniciar otro recorrido;
si termina con fallos, no reintentar en bloque. Las prácticas autorizadas
mantienen su camino existente; no se automatizan evaluaciones personales.

## 0.9.11: recuperación de subtemas con menú plegado

Evidencia aportada para #9: el índice monta `ul.syllabus__topics` solo al abrir
cada lección. Con el padre incompleto, el enlace al hijo completado desaparece,
aunque el título del padre apunte a page=1. No es evidencia de falta de RAM
ni de permisos. El botón puede carecer de ID y aria-controls.

Se resuelve por asociación estructural del botón con el enlace del padre:
inventario al llegar a la raíz, recuperación dirigida cuando falta un enlace,
validación de la apertura por sus hijos y revalidación de la marca individual.
La apertura del menú no visita ni autoriza la lección. La identidad del
padre distingue títulos repetidos. Los índices sin confirmar impiden declarar
cobertura completa y quedan revisables. No se cambian las políticas.

Prueba mínima derivada del DOM: tres menús plegados, dos Introduction homónimos,
11 subpáginas (dos completadas y nueve no completadas). En Chromium se
abrieron exactamente las dos subpáginas completadas, con marca fresca; el
inventario no cambió la URL y no se visitaron las nueve pendientes. La base
de prueba es temporal y no hubo acceso al portal. 16 pruebas dirigidas
aprobadas (7 nuevas, 9 previas); la suite amplia intermedia obtuvo 351
aprobadas y dos errores de disponibilidad del navegador de escritorio,
excluyendo demo y academia. Se revalidaron las pruebas dirigidas tras el ajuste
final de inventario. Falta verificar en Windows usando la ejecución #9 y
comparar su cobertura por capítulo. Los dos bloqueos de portada son distintos.


## 0.9.10: diagnóstico del índice de los capítulos 13/14

El informe real del usuario muestra 8/74 actividades verificadas (sin aumento),
19 lecturas distintas (+3), 11/15 subpáginas y dos bloqueos técnicos. El capítulo
13 tenía subtemas visibles y no inventariados, pero la página activa era la del
capítulo 14. También consta que 35 raíces no estaban completadas oficialmente.
Revisar pendientes no incluye esas raíces ni las evaluaciones personales.

En 0.9.9 reproducimos una discrepancia: un enlace con aria-expanded se clasifica
como desplegable y se pierde para navegar; un indicador de completada explícito
se puede sustituir por falso al estar vacío el texto accesible. Los temas sin URL
se atribuían a la lección activa, no a su padre. Se corrigen los tres defectos y
se añade recuperación acotada de enlaces reaparecidos. Las causas concretas de
ambos bloqueos del aula no quedan demostradas hasta observar su DOM real; los
casos de prueba usan datos ficticios y ninguna sesión de estudiante.

El contrato sigue siendo navegar únicamente contenido permitido y verificar
observaciones, no acreditar progreso, evaluaciones ni certificados ajenos.
No hay cambios de dependencias, modelo, esquema ni políticas.

Validación Linux: 9 regresiones fallan en 0.9.9 y pasan en 0.9.10 (una usa
Chromium headless 158 alternativo, solicitudes interceptadas y DOM real). La
prueba abre exactamente dos subpáginas con marca explícita, verifica ambas,
rechaza un cambio de marca y no abre la tercera sin completar. Suite amplia:
346 aprobadas y 2 errores de arranque por ausencia de Chromium de escritorio.
Otras 8 pruebas de demo/DOM pasan; 20 de extensión completa no se ejecutaron.
La descarga del Chromium oficial de Playwright estaba bloqueada. No se ha
validado Qwen3 real, el aula activa ni Windows; no se afirma cobertura del curso.


## 0.9.9: auditoría real #7 y corrección de evidencia

Antes/después comunicado por el usuario: 151/188 pasos, 74/85 entradas, 10/2
revisables, mismos dos bloqueos. No se acreditaron nuevas lecturas ni prácticas.
Se corrige la clasificación de raíces y subpáginas por ruta y título explícito,
se deduplican lecturas y se descarta el falso reconocimiento de «Startup» como
botón de inicio. El botón de transcripción sin efecto no se da por verificado.
El panel minimiza los registros y mide nuevas evidencias frente a relecturas.
102 pruebas dirigidas aprobadas, dos de navegador excluidas; las cifras del
caso reproducido corresponden a datos sintéticos. Falta comprobar los dos
bloqueos con el portal real y volver a auditar. Sin cambios de esquema ni permisos.

## 0.9.8: selector de ejecuciones del curso

La tarea #8 detenida ocultaba la #7 terminada con pendientes revisables. La API
lista las ejecuciones del mismo curso y el panel permite seleccionar una anterior
sin cambiar propia ni arrancar el ejecutor. Las pruebas reproducen la selección
#8 → #7, el botón «Revisar pendientes», el reintento bajo el mismo identificador
y la protección frente a una ejecución activa. No se cambia el esquema SQLite,
las reglas de plataforma ni el recorrido del motor. 97 pruebas dirigidas pasan,
2 de navegador excluidas; no se ejecutó la suite completa ni Chrome en Windows.

## 0.9.7: identidad de páginas, recuperación y cobertura

El informe de la ejecución #6 con motor 0.9.6 mostró 12/74 inspecciones, 8
bloqueadas y 35 pendientes académicas. Se preserva page numérico en el aula,
se separa la evidencia de cada página y se registra cuando no se puede inventariar
el índice. El padre agrupa únicamente sus subpáginas detectadas, no supone
cobertura del material oculto. Para recuperar la tarea se añade «Revisar pendientes»,
que conserva ID, historial y datos. Revalidar lecturas anteriores sin identidad de
página no es repetir una evidencia actualmente verificable.

La prevención de ciclos usa el estado semántico del marco aun si cambia su ID.
Se amplía el máximo de seguridad a 500 bloques y la espera del aula a cinco
observaciones, con recuperación técnica acotada. La clasificación de cuestionarios
personales no se convierte en permiso para responderlos. La práctica autorizada
sigue usando el modelo local y verificando su respuesta; no se amplían las reglas
por sitio. No se cambia el esquema SQLite ni las dependencias.

95 pruebas dirigidas aprobadas (2 de navegador excluidas). Suite completa: 247
aprobadas, 7 fallidas y 106 errores; Chromium de Playwright no está disponible.
Ruff y la sintaxis JavaScript pasan. Las prácticas se probaron con modelo simulado.
Falta comprobar la estructura y marcas de completada de los subtemas reales en
Windows y medir el recorrido con Qwen3 real. No se garantiza la cobertura total.


## 0.9.6: recorrido más fluido y medible

La ejecución #6 de 0.9.5 avanzaba dentro del reproductor, pero mostraba 1/74
actividades inspeccionadas tras unos 26 minutos. Se corrigieron pausas fijas,
reobservaciones redundantes, controles de diccionario, identidad cambiante de
controles, orden de descubrimiento y coste de generar informes en cada paso.
Las decisiones deterministas no necesitan una consulta a Qwen3 en cada acción.
Se añadió medición de tiempos sin guardar contenido de lecciones. La comprobación
de cada acción permanece obligatoria; los permisos y políticas no cambian.
85 pruebas dirigidas pasaron en Linux (dos pruebas de navegador excluidas).
Suite completa: 237 aprobadas, 7 fallidas y 106 errores; los 113 casos no aprobados
fallan al intentar lanzar Chromium de Playwright, que no está disponible. Ruff y
la comprobación sintáctica de las extensiones JS pasan.
Falta probar con Chrome y Qwen3 reales en Windows y medir los tiempos del portal.


## 0.9.5: diferenciar tareas históricas y nuevas

El informe enviado tras instalar 0.9.4 muestra el objetivo de una tarea previa y marcas
sin evidencia actual. No permite identificar una nueva ejecución. Se añadió ID, hora y
versión de inicio al panel, etiqueta histórica, comprobación de versiones y protección
frente a respuestas tardías durante el arranque. 59 pruebas dirigidas aprobadas en Linux;
sigue pendiente la prueba en Windows y el reproductor SCORM real.

## 0.9.4: primera estabilización antes de 1.0

Se corregieron registros de clics no verificados, falsos estados finales, marcas heredadas que
ocultaban subtemas, orden de temas conocidos, reactivación tardía tras pausa y duplicación de
pestañas HTTPS. El panel separa páginas inspeccionadas de progreso académico.
No se modificó el esquema ni se instalaron nuevos modelos. El historial persistido se conserva.

Comprobación local: pruebas de regresión del motor, API y lógica JS; la suite dependiente de
Chromium no se pudo validar por falta de navegador compatible. Falta validar simultáneamente
Chrome real, Windows, Qwen3, el portal activo y 30 minutos de trabajo en segundo plano.
La evidencia solo prueba contenido observado y no inventaria partes ocultas/desconocidas.
Todavía faltan unificar los otros bucles de ejecución, persistir una jerarquía completa de
componentes y recuperar conocimiento autorizado mediante RAG. No se habilitaron nuevas
plataformas ni operaciones que simulen progreso o rindan evaluaciones personales.


## 0.9.0: probado solo en Linux, con modelo simulado

Extension real en Chromium (incluida la tarea con el panel cerrado) y ejecutor de Playwright sobre
la academia local. Falta: `verificar.bat` en Windows, el portal real de Linux Foundation, recuperar
tras cerrar Chrome del todo y unificar `ciclo.py` y `motor.py`.

## Confirmado en los registros de Windows (versión 0.6.2)
256 pruebas. `probar-estudio.bat` con Qwen3 1.7B: 9 de 9 peticiones con el formato pedido; en lecciones muy cortas las preguntas se repiten en parte.

## Probado solo en Linux (versión 0.7.0)
- 273 pruebas, con modelo simulado. Tres de extremo a extremo del agente con la extensión en Chromium.
- A mano en el panel lateral: una pulsación recorre la academia completa.
- Sin probar: Windows, Qwen3 respondiendo ejercicios y el agente en plataformas reales.
- No hecho: capturas de pantalla (Chrome exige permiso sobre todos los sitios), varias pestañas, adaptadores propios por plataforma, RAG.

## Confirmado por el usuario en Windows (versión 0.6.1)
226 pruebas. Con Qwen3 1.7B: ajuste 35/36 y reserva 19/20 con el motor combinado. El estudio de lecciones fallaba (corregido en 0.6.2).

## Probado solo en Linux (versión 0.6.2)
- 256 pruebas con un Ollama simulado.
- A mano en el panel lateral de Chromium: resumen, explicación con ejemplos, cinco preguntas, las dos órdenes compuestas y el menú ya abierto.
- Sin probar: Windows y la calidad de lo que genera Qwen3 (`probar-estudio.bat`).

## Confirmado por el usuario en Windows (versión 0.5.0)
165 pruebas. Ajuste 14/14 y reserva 17/20 con el motor híbrido. Qwen3 1.7B en GPU. Panel operativo y 19 capítulos, 74 lecciones en LFS101.

## Probado solo en Linux (versión 0.6.1)
- 226 pruebas. Reglas solas: ajuste 25/36, reserva 12/20. Falta medir con Qwen.
- A mano en el panel lateral de Chromium, con los dos permisos aceptados: menú, capítulos, lecciones, resumen (Ollama simulado) y PDF de 3 páginas.

## Probado solo en Linux (versión 0.6.0)
- 212 pruebas.
- Extensión en Chromium sobre `demo/` y sobre una copia estática de LFS101, con un Ollama simulado.
- Reglas solas: ajuste 23/34, reserva nueva 12/20. Qwen3 sin medir con las frases nuevas.
- No probado: panel lateral real, el diálogo de permiso de Chrome, marcos SCORM reales y la calidad de los resúmenes.

## Sin determinar
Si el marco SCORM del portal se deja leer (puede anidar marcos de otro origen). Términos de Thought Industries.

## Siguiente
1. En Windows: `probar.bat`, `probar-ia.bat`, `demo.bat` y después el curso real.
2. Revisar `logs/pruebas.txt` y `logs/ia.txt`.

## 0.8.0: plataformas reales

| Capacidad | Linux Foundation (portal) | Otras plataformas |
|---|---|---|
| Reconocer plataforma y curso | Probado sobre copia real | Solo nombre |
| Indice, completadas, evaluaciones | Probado sobre copia real | Sin adaptar |
| Abrir lecciones completadas y temas | Implementado, sin probar en vivo | No |
| Abrir pendientes | Con un clic por leccion | No |
| Guardar texto y capturas | Implementado, sin probar en vivo | No |
| Responder quizzes | No (no se abren) | No |
| Ver videos, marcar completado | No | No |

Sin probar: portal en vivo, Windows, Qwen3 como planificador.

