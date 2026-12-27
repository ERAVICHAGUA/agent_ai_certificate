# Modelos multimodales locales para un futuro ejecutor visual

Equipo: RTX 3050 de 6 GB, 8 GB de RAM. Revisado el 2026-12-26. **No se descargo ni se midio
ninguno**: los tamaños son los de descarga que publica la biblioteca de Ollama, no la memoria en uso.

| Modelo | Descarga | Valoracion para este equipo |
|---|---|---|
| qwen3-vl:2b-instruct | 1.9 GB | Primer candidato. Misma familia que el agente; declara reconocer interfaces |
| qwen3-vl:4b | 3.3 GB | Segundo: mas preciso, con menos margen para contexto e imagen |
| gemma3:4b | 3.3 GB | Describe imagenes; sin orientacion a manejar interfaces |
| minicpm-v4.6:1b | 1.6 GB | El mas ligero; en una comparativa de etiquetado respondio rapido y con mas errores de forma |
| qwen3-vl:8b o mayores | 6.1 GB o mas | Descartados: no caben con holgura |

Condiciones:

- qwen3-vl requiere Ollama 0.12.7 o posterior.
- Con 8 GB de RAM conviene no tener cargados a la vez el modelo de texto y el de vision.
- Antes de adoptar uno hay que medir en este equipo: localizar un boton en una captura, acierto y
  segundos por imagen.

Fuentes: https://ollama.com/library/qwen3-vl , https://ollama.com/library/qwen3-vl:2b-instruct ,
https://ollama.com/library/gemma3 , https://docs.photoprism.app/developer-guide/vision/model-comparison/

Para descargar el primer candidato, solo si lo autorizas: `ollama pull qwen3-vl:2b-instruct`.

## Revision 0.9.3 (2026-12-27): ¿hace falta vision?

No para los fallos observados. Fueron de programa (enlaces descartados, reintentos repetidos,
portada aceptada como lectura) y la informacion esta en el DOM.

- El agente trabaja en una pestaña en segundo plano. `captureVisibleTab` solo captura la pestaña
  activa, asi que la vision obligaria a ponerla delante o a usar otra via (por ejemplo `chrome.debugger`).
- Con 8 GB de RAM habria que alternar el modelo de texto (qwen3:1.7b) y el de vision (1,9 GB de
  descarga en qwen3-vl:2b), con esperas de carga en cada cambio. No se ha medido.
- Se revisara si, con 0.9.3, quedan controles sin reconocer: el informe de decisiones lista los
  controles vistos en cada portada.
