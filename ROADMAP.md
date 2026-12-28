# Hoja de ruta

## Camino a 1.0

1. 0.9.4: primera estabilización de evidencia, jerarquía descubierta y estados de ejecución
   (implementada, pruebas dirigidas en Linux; validación real pendiente).
2. 0.9.7: separar subpáginas detectadas, recuperación de lecturas autorizadas y
   evidencia de cobertura (implementada). Validar con Windows y Qwen3 real usando
   «Revisar pendientes», sin recrear la tarea ni repetir pruebas extensas.
3. 0.9.9: validar el conteo corregido y la recuperación de los dos bloqueos
   de #7 con la medición de última revisión. No declarar aceptación con pruebas
   simuladas; pendientes prácticas reales autorizadas, certificado y otros portales.
4. 0.9.10: corregir identificación de enlaces con estado expandido, marcas
   accesibles, atribución de subtemas sin ruta y recuperación del índice.
   Validar el caso acotado con el aula real antes de declarar la 1.0.
5. 0.9.11: recuperar menús plegados del índice sin abrir lecciones pendientes.
   Verificar #9, capítulos 12 y 13, y distinguir los bloqueos de portada.
6. 0.9.12: limitar reintentos y finalizar la pasada sin volver al inicio.
   Reanudar #11 con la cola restante; diagnosticar los fallos individuales.
7. 0.10.0: resolver práctica abierta con confirmación nueva por pregunta, memoria
   local, dos intentos y sin navegación curricular. Validar Qwen3 en Windows
   con dos preguntas. Extender a actividades externas únicamente tras revisión
   de autorización y adaptación verificable.
8. 0.10.1: comprobación en vivo de acceso a LFS101; corregida la pausa ante aviso
   de sesión no iniciada. Falta prueba real con la extensión instalada y sesión local;
   no repetir demos ni recorridos completos como requisito para esa comprobación.
9. Unificar los motores y completar la jerarquía persistente de páginas y componentes,
   medir 30 minutos y consumo de recursos; no marcar lo no observado como verificado.
10. Ampliar las integraciones autorizadas y mejorar la recuperación de materiales autorizados.
11. Gestión de credenciales obtenidas legítimamente y catálogo de oportunidades gratuitas.

No se considera 1.0 liberada hasta que las verificaciones reales sean satisfactorias.

Dirección (2026-12-25, ver `docs/DIRECCION.md`): agente web multiplataforma. El estudio es un complemento.

| Paso | Estado |
|---|---|
| 1. Validar el proyecto en Windows | Entorno, 76 pruebas, extensión y acceso con Google en Chrome correctos (2026-12-25) |
| 2. Revisar las 48 pruebas | Hecho: incluidas en las 76 que pasaron en Windows |
| 3. Validar el adaptador Linux Foundation | Presentación y página interna reconocidas en Windows. Menú de capítulos corregido, falta probarlo |
| 4. Adaptador genérico | Primera versión, probada con páginas simuladas |
| 5. Motor central de herramientas | Primera versión |
| 6. Tareas y estados | Primera versión (historial, pausar, detener, reanudar) |
| 7. Ollama | Funciona en Windows con GPU (qwen3:1.7b, 87 a 116 tok/s) |
| 8. Instrucciones en lenguaje natural | 12/16 en Windows con la versión anterior. Falta medir la nueva; meta 95 % |
| 9. Ciclo autónomo | 0.6.0: actúa, vuelve a observar y verifica. Solo desplegar en plataformas reales; navegar solo en páginas de prueba |
| 10. Resúmenes | 0.6.0: lección, capítulo y curso con Ollama. 0.6.2: lecciones cortas, ejemplos y órdenes compuestas. Calidad sin medir |
| 11. Interfaz | Panel lateral 0.5.0 validado en Windows; 0.6.0 probado en Windows con fallos en la demo, corregidos en 0.6.1 (por probar). Dashboard pendiente |
| 12. Buscador de certificaciones | Pendiente |
| 13. Credly | Solo detecta si la página anuncia insignia |

## Antes de habilitar clics en un sitio
1. Leer sus condiciones y anotar fecha y motivo en `backend/security/plataformas.py`.
2. Capturar sus páginas reales y probar contra esa estructura.
3. Mantener las confirmaciones y el bloqueo de evaluaciones.

## Condiciones por plataforma
- Linux Foundation: páginas públicas revisadas; faltan los términos del portal.
- Udemy: prohibe el acceso automatizado. Solo registro manual.
- Cisco NetAcad, Platzi, CertiProf, IBM SkillsBuild, Microsoft Learn, Google Cloud Skills Boost, AWS Skill Builder, Coursera, edX, Oracle University, Fortinet: sin revisar. Solo lectura cuando tú la pides.

## Autonomía (0.7.0)
- Hecho: ciclo completo en la plataforma de ensayo, reanudable y con informe.
- Siguiente: medir Qwen3 en ejercicios en Windows.
- Pendiente: revisar condiciones de cada plataforma antes de habilitar acciones; adaptadores; RAG; capturas y varias pestañas.

