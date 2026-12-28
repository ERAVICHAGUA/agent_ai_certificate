# Arquitectura prevista

## CertiAgent Core (0.9.0)

| Pieza | Donde |
|---|---|
| Razonamiento (herramientas de Qwen3) | `backend/core/razonamiento.py` |
| Planificacion y ejecucion | `backend/agent/autonomia.py` |
| Politicas y permisos | `backend/core/politicas.py`, `sitios.json` |
| Verificacion | `autonomia.Motor.verificar` |
| Memoria persistente y busqueda | `backend/agent/memoria.py`, `backend/core/recuerdos.py` |
| Adaptadores de plataforma | `backend/adapters/` |
| Estado de tareas y hilos | `agent_runs`, `backend/api/agente.py` |
| Ejecutores | `extension/fondo.js`, `backend/core/ejecutores.py` |

Memoria: operativa (`agent_runs`), experiencias, conocimientos, estado, errores y estrategias
(columna `tipo` de `memory_records`, ver `recuerdos.CATEGORIAS`).

Pendiente de unificar: `agent/ciclo.py` (conversacion) y `agent/motor.py` (importacion) siguen con
su propio bucle. Ambos consultan la misma puerta de politicas.

Un solo proceso FastAPI con módulos separados, SQLite en un archivo y Playwright con Chromium. El frontend en React se comunica con la API en 127.0.0.1.

    Dashboard -> API FastAPI -> servicios -> adaptadores -> motor de navegación -> Chromium
                                    |-> SQLite
                                    |-> agente (Ollama, opcional)

## Agente

    instruccion -> Planificador -> Agente (valida) -> herramientas -> adaptador / navegador
                                        |-> tareas y pasos en SQLite

- El texto de las paginas nunca llega al planificador como instruccion.
- El motor solo ejecuta herramientas registradas, con sus argumentos exactos y el permiso del sitio.
- Un paso bloqueado queda como `requiere_persona` y los demas continuan.
- Las acciones (clic, navegar, descargar) no se reintentan.
- El futuro planificador con Ollama propone pasos; la validacion no cambia.

## Panel lateral (2026-12-26)

    panel.js -> limpiar.js (copia de la pestaña) -> POST /panel/mensajes -> trabajo en segundo plano
             <- GET /panel/trabajos/{id}  (fase, pasos, respuesta)

- `/panel` exige la cabecera `X-CertiAgent` y, para escribir, origen de extensión.
- La copia se abre sin JavaScript ni red. Los sitios con política `manual` se rechazan.
- Los trabajos viven en memoria; el historial, las tareas y el índice, en SQLite.
- El permiso de lectura se pide por sitio (`optional_host_permissions`).

## Motor de autonomía (0.7.0)
```
panel (agente.js): observa -> POST /agente -> ejecuta una acción -> observa -> POST /paso
backend: verificar -> percibir y guardar -> replanificar -> siguiente acción
```
- `agent/autonomia.py`: decide a partir del estado (actividades descubiertas, pendientes, fallos). El plan se deduce de ese estado en cada paso. Son reglas sobre lo observado; el modelo no elige acciones.
- Qwen3 se usa solo para responder ejercicios de práctica y extraer conceptos.
- `agent/memoria.py`: registros con procedencia. `recuperar` compara palabras; ahí se sustituirá por búsqueda semántica (RAG).
- `api/agente.py`: estado en `agent_runs`, documentos y parada de emergencia.
- `observador.js` aporta ejercicios y capítulos; `actuador.js` solo marca opciones en localhost y en páginas declaradas de práctica.
- Política: `interaccion(url)` decide; solo las páginas de ensayo permiten abrir lecciones.

## Estudio de una lección (0.6.2)
`intenciones.estudios` separa las peticiones de un mensaje; el ciclo navega primero y vuelve a observar; `services/estudio.py` toma el texto de la página o, si no basta (mínimo 60 caracteres y 10 palabras), del marco autorizado. El texto de la página se envía como dato, con una respuesta limitada a un esquema JSON, y el modelo no puede pedir acciones desde él. Diagnóstico en `logs/estudio.jsonl`.

## Demo y pruebas de extremo a extremo (0.6.1)

`scripts/servidor_demo.py` sirve `demo/` solo en 127.0.0.1. `demo/demo.js` arma el menú; qué desplegables están abiertos se recuerda en `sessionStorage`. El adaptador genérico reconoce como índice los desplegables numerados (`aria-expanded`, `aria-controls`) que contienen enlaces.

`tests/test_demo_extremo.py` carga la extensión en Chromium. Usa una copia con dos cambios: permiso de 127.0.0.1 y localhost concedido de antemano y el puerto del backend de prueba. El panel se abre como pestaña porque Playwright no controla el panel lateral ni los diálogos de permiso.

## Núcleo universal (0.6.0)

    observador.js -> /panel/mensajes -> intenciones (reglas) / planificador (reglas + Ollama)
                                          |-> Ciclo -> accion -> actuador.js -> observador.js -> verificar
                                          |-> estudio -> contenido (Ollama) -> knowledge_items
                                          |-> consultas -> adaptador -> curso guardado

- El núcleo no mira el dominio. Los adaptadores solo mejoran la lectura del índice.
- La política va aparte (`security/plataformas.interaccion`): ninguna, desplegar o navegar.
- El modelo nunca elige una acción: las acciones salen solo de la frase de la persona.
- El actuador vuelve a comprobar el elemento antes de pulsar.
- El texto de la lección entra al modelo delimitado como material; su respuesta solo se muestra.
- No se usa el árbol de accesibilidad de Chrome (exigiría el permiso `debugger`): se usan roles y atributos ARIA del DOM.

## Autenticación (2026-12-25)
Problema detectado en Windows: Google responde que el navegador o la aplicación no son seguros al entrar desde `leer-curso.bat`.

- Google no permite iniciar sesión desde navegadores con funciones de automatización: https://developers.googleblog.com/2020/08/guidance-for-our-effort-to-block-less-secure-browser-and-apps.html
- `channel="chrome"` usa el Chrome instalado, pero Playwright lo sigue controlando. No se ocultan las señales de automatización.
- Linux Foundation permite entrar con usuario y clave, con enlace para recuperarla: https://training.linuxfoundation.org/about-us/faqs/e-learning-training-faq/
- OAuth oficial de Google sirve para que una aplicación use APIs de Google con permiso; no abre sesión en la web de un curso. No se integró ninguna API de plataforma.
- Alternativas: usuario y clave, extensión en el navegador normal (`POST /importar`) o registro manual.
- `/importar` exige el origen de una extensión y la cabecera `X-CertiAgent`; abre la copia sin JavaScript ni red.
- El agente pausa la tarea si ve una pantalla de acceso, CAPTCHA o segundo paso, y la sigue con `reanudar`.

## Páginas internas de un curso
`aula.py` lee rutas con `learn` y `course`/`courses`. La dirección identifica curso, capítulo y actividad;
el texto de la página confirma los nombres. La lista de capítulos se acepta solo si contiene el capítulo
actual. No calcula porcentajes: usa el indicador de la página cuando hay uno solo.
No se leen marcos de otro dominio ni componentes cerrados.

## Límites conocidos del navegador
- La lista de dominios revisa las navegaciones. Una redirección del servidor se detecta al llegar, cuando la petición ya salió.
- Imágenes y scripts de otros dominios se cargan con normalidad.
- El bloqueo de acciones sensibles y evaluaciones se basa en el texto del control. Cada adaptador debe añadir sus propias comprobaciones.

## Términos de Linux Foundation (revisado el 2026-12-25)
- No se encontró una cláusula contra la automatización en los términos generales ni en la página de políticas de LF Education.
- La herramienta de verificación de certificaciones sí prohíbe scripts; el adaptador la excluye.
- El portal pide aceptar además los términos de Thought Industries, que no se pudieron leer. Hasta leerlos, el adaptador solo lee la página que la persona abre.

## Decisiones iniciales
- La primera versión funciona sin IA, con reglas deterministas. Ollama se integra en el paso 7 del ROADMAP.
- Modelo a probar primero: un Qwen3 pequeño cuantizado (uno solo), por decisión del usuario.
- LangGraph y ChromaDB se posponen hasta que haga falta orquestar varios pasos o consultar documentos.
- Cada plataforma implementa `BasePlatformAdapter`; las no soportadas usan `GenericPlatformAdapter`.
- Toda acción del navegador pasa por una capa que valida el dominio y el tipo de acción, registra lo hecho y respeta el botón de detención.

## Modelo local según el equipo
Orientación previa a medir el hardware. Se confirma con una prueba real en la Fase 4.

| Equipo | Candidato |
|---|---|
| Menos de 8 GB de RAM | Modo sin IA o `qwen3.5:0.8b` |
| 8 a 16 GB de RAM sin GPU útil | `qwen3.5:2b` o `qwen3.5:4b` |
| 16 GB o más, o 6 a 8 GB de VRAM | `qwen3.5:4b`; probar `9b` |
| 12 GB de VRAM o más | `qwen3.5:9b` |

La integración se diseñará para modelos cuantizados de 1B a 4B que usen la GPU. Para embeddings, el candidato es `nomic-embed-text`.


### Práctica independiente (0.10.0)

`Inicio.modo=practica` fija la URL, documento e inventario de preguntas.
`backend/agent/practicas.py` valida la política, forma una identidad
estable por posición y contenido, y comprueba la evidencia. El motor
usa `contenido.elegir` con recuperación local, reserva el intento y
devuelve una única orden de respuesta delimitada por identificadores.
El actuador revalida los nodos y la revisión del resultado antes del clic;
el observador registra las mutaciones del indicador visible. El backend
exige una revisión nueva y una opción coincidente, no una afirmación
del modelo. Un formulario desconocido, cambio de documento o respuesta
ambigua no se acredita. La ejecución usa las tablas y el proceso en segundo
plano existentes; no navega ni guarda calificaciones académicas.
