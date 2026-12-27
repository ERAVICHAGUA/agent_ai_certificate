Gracias por el avance. Sin embargo, quiero aclarar la dirección principal del proyecto antes de continuar.

No quiero que CertiAgent AI se convierta únicamente en una plataforma de estudio, un generador de cuestionarios o un gestor manual de cursos.

El objetivo principal es desarrollar un agente inteligente de navegación, análisis y ejecución web multiplataforma, con capacidades adicionales de aprendizaje y gestión de certificaciones.

Quiero una arquitectura similar, conceptualmente, a un agente de inteligencia artificial que utiliza un navegador, interpreta las páginas y ejecuta acciones mediante instrucciones en lenguaje natural.

# 1. OBJETIVO PRINCIPAL

Quiero poder abrir una plataforma educativa en el navegador dedicado de CertiAgent AI y proporcionar una instrucción en lenguaje natural.

El sistema deberá interpretar el contexto de la página, identificar el curso, analizar su contenido, determinar las acciones disponibles y ejecutar las operaciones autorizadas de manera autónoma.

No quiero depender exclusivamente de botones programados manualmente para cada plataforma.

# 2. MOTOR CENTRAL DEL AGENTE

Desarrolla un motor central basado en el siguiente ciclo:

OBSERVAR → ANALIZAR → PLANIFICAR → VALIDAR → EJECUTAR → VERIFICAR → CONTINUAR.

El agente deberá:

- Observar el estado actual del navegador.
- Interpretar el DOM.
- Identificar elementos interactivos.
- Comprender la instrucción del usuario.
- Determinar las siguientes acciones.
- Validar los permisos y condiciones.
- Ejecutar acciones mediante Playwright.
- Comprobar los resultados.
- Actualizar su memoria.
- Continuar hasta completar las operaciones autorizadas.

El sistema deberá poder detenerse, pausarse y reanudarse.

# 3. ADAPTADOR GENÉRICO MULTIPLATAFORMA

Prioriza el desarrollo de GenericPlatformAdapter antes del modo estudio.

El adaptador deberá permitir interpretar plataformas desconocidas utilizando:

- DOM.
- HTML semántico.
- Árbol de accesibilidad.
- Encabezados.
- Textos.
- Botones.
- Enlaces.
- Formularios.
- Indicadores de progreso.
- Estructura de módulos.
- Metadatos.

No dependas exclusivamente de selectores específicos de Linux Foundation.

Los adaptadores especializados deberán mejorar la precisión, pero no ser un requisito obligatorio para todas las plataformas.

Cuando una plataforma no permita automatización, utiliza mecanismos de importación manual, APIs oficiales u otras alternativas autorizadas.

# 4. INSTRUCCIONES EN LENGUAJE NATURAL

Implementa una interfaz de instrucciones que permita solicitudes como:

- Analiza el curso abierto.
- Identifica los módulos pendientes.
- Revisa mi progreso.
- Continúa con las actividades autorizadas.
- Organiza los materiales disponibles.
- Explícame el contenido del curso.
- Busca mi certificado.
- Descarga mi certificado disponible.
- Identifica si este curso ofrece una insignia en Credly.
- Busca certificaciones gratuitas de inteligencia artificial.
- Revisa qué requisitos me faltan para obtener esta credencial.

El agente deberá interpretar estas instrucciones sin requerir parámetros técnicos adicionales cuando pueda obtenerlos del contexto.

# 5. INTELIGENCIA ARTIFICIAL LOCAL

Integra progresivamente Ollama.

Mi computadora dispone de un Intel Core i5-12450HX, 8 GB de RAM y una RTX 3050 de 6 GB.

Evalúa inicialmente un modelo pequeño como Qwen3 1.7B o Qwen3 4B cuantizado.

No descargues múltiples modelos innecesariamente.

Implementa una interfaz de proveedor de inteligencia artificial que permita cambiar de modelo sin modificar el motor central.

El modelo deberá generar propuestas de acciones estructuradas, que serán verificadas por el motor antes de ejecutarse.

Mantén el modo determinista como alternativa cuando la IA local no esté disponible.

# 6. HERRAMIENTAS DEL AGENTE

Diseña un registro central de herramientas reutilizables.

Incluye operaciones equivalentes a:

- observe_page
- read_page
- get_current_url
- get_page_elements
- navigate
- click_element
- scroll_page
- extract_course_information
- extract_learning_materials
- detect_progress
- classify_activity
- check_permissions
- download_certificate
- save_progress
- generate_summary
- pause_task
- resume_task
- stop_task

Reutiliza las herramientas Playwright existentes.

No elimines los controles de seguridad ya implementados.

# 7. PLATAFORMAS

La aplicación debe diseñarse para admitir progresivamente:

- Linux Foundation.
- Cisco Networking Academy.
- Udemy.
- Platzi.
- CertiProf.
- IBM SkillsBuild.
- Microsoft Learn.
- Google Cloud Skills Boost.
- AWS Skill Builder.
- Coursera.
- edX.
- Oracle University.
- Fortinet.
- Otras plataformas educativas.

Verifica individualmente las condiciones de acceso y automatización.

No asumas que todas permiten las mismas operaciones.

# 8. EJECUCIÓN AUTÓNOMA

Evita que el usuario tenga que pulsar Enter para cada lectura cuando exista una sesión autorizada y sea posible observar automáticamente la página.

Implementa un ciclo de observación y ejecución con límites de tiempo, acciones y reintentos.

Solicita intervención humana únicamente cuando sea necesaria.

Distingue entre actividades administrativas, materiales educativos, ejercicios con asistencia permitida y evaluaciones que exijan participación personal.

No simules aprendizaje, asistencia, calificaciones ni finalización.

No conviertas una actividad bloqueada en una interrupción innecesaria de todas las demás tareas autorizadas.

# 9. REPORTE DE APRENDIZAJE

Después de analizar los materiales disponibles, el sistema deberá poder generar un reporte que incluya:

- Nombre del curso.
- Institución.
- Temas principales.
- Conceptos importantes.
- Resumen por módulo.
- Herramientas y tecnologías mencionadas.
- Ejemplos prácticos.
- Conocimientos relevantes.
- Recursos para profundizar.
- Progreso real.
- Requisitos pendientes.
- Estado del certificado.

Diferencia claramente el contenido analizado por la IA del aprendizaje y las actividades realizadas personalmente por el usuario.

# 10. CREDLY

Mantén la integración con Credly como objetivo del proyecto.

El agente deberá identificar oportunidades de insignias, registrar credenciales legítimamente obtenidas, consultar enlaces oficiales y gestionar un inventario centralizado.

# 11. PRIORIDAD DE DESARROLLO

No desarrolles primero el modo estudio.

Sigue este orden:

1. Validación del proyecto en Windows.
2. Revisión de las 48 pruebas existentes.
3. Validación del adaptador Linux Foundation.
4. Implementación del adaptador genérico.
5. Motor central de herramientas.
6. Sistema de tareas y estados.
7. Integración con Ollama.
8. Interpretación de instrucciones en lenguaje natural.
9. Ciclo de observación, análisis, validación y ejecución.
10. Generación de resúmenes.
11. Dashboard.
12. Buscador de certificaciones.
13. Integración con Credly.

# 12. RESTRICCIÓN ECONÓMICA

El proyecto debe continuar funcionando sin APIs de pago, suscripciones adicionales ni servidores externos.

Mantén el presupuesto adicional de software en cero.

# 13. INSTRUCCIÓN FINAL

Revisa la arquitectura existente y adapta el ROADMAP a esta dirección.

Conserva las funcionalidades y pruebas implementadas.

No comiences nuevamente desde cero.

Primero valida el entorno Windows y después desarrolla el adaptador genérico y el motor central del agente.

El modo estudio será una funcionalidad complementaria, no el propósito exclusivo de CertiAgent AI.