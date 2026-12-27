# Estado del desarrollo (2026-12-27)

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
