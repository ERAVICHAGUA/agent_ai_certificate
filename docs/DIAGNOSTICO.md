# Diagnóstico del equipo (2026-12-24)

Leído en la Configuración de Windows.

| Elemento | Resultado |
|---|---|
| Equipo | Lenovo LOQ 15IAX9 |
| Sistema | Windows de 64 bits |
| Procesador | Intel Core i5-12450HX |
| RAM | 8 GB (7,71 utilizables); 88 % en uso durante la revisión |
| GPU | NVIDIA GeForce RTX 3050 Laptop, 6 GB de VRAM |
| Disco | 477 GB, unos 51 GB libres |
| Python | 3.11.9 y 3.13 |
| Git | 2.50.1 |
| Node.js | 24.16.0 |
| Ollama | No aparece en las aplicaciones instaladas |

## Qué implica
- El proyecto usará Python 3.11.9.
- La RAM es el límite. Conviene cerrar Chrome y otras aplicaciones antes de usar un modelo.
- Modelo candidato para la Fase 4: `qwen3.5:4b`, con `qwen3.5:2b` de respaldo. Falta probarlo en el equipo.
- Con 51 GB libres, instalar solo un modelo de lenguaje y uno de embeddings.
