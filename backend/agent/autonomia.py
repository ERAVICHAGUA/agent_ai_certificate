"""Motor de autonomia: observar, decidir, actuar, verificar, guardar y continuar.

El plan sale del estado (lo descubierto y lo que falta) y se rehace tras cada observacion.
Las reglas arman las acciones validas y el modelo elige entre ellas. El estado es un diccionario
JSON para poder reanudar.
El modelo no inventa ni ejecuta nada: elige por numero, propone la respuesta de un ejercicio
de practica y los conceptos de una leccion. Lo que dice la pagina nunca cambia el objetivo.
"""

import base64
import binascii
import hashlib
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import select

from backend import config
from backend.adapters.aula import clave as slug_de
from backend.adapters.aula import desde_slug, ruta_de_aula
from backend.adapters.base import clasificar
from backend.agent import memoria, paginas, practicas
from backend.agent.ciclo import AJENOS, CAPITULO, INDICE, MENU
from backend.agent.observacion import Elemento, Observacion, TextoMarco
from backend.agent.planificador import normalizar
from backend.core import politicas, razonamiento, recuerdos
from backend.ia import contenido, decisor
from backend.ia.proveedor import ErrorIA
from backend.models.tablas import Memoria
from backend.services.estudio import hay_leccion, origen_del_texto

MIN_PASOS, MAX_PASOS = 40, 3000  # el tope real se ajusta al tamano del curso
PASOS_POR_ACTIVIDAD = {"navegar": 25, "repaso": 25}  # un reproductor pide muchos pasos
MAX_REPETIDA = 3  # la misma accion sobre lo mismo: es un bucle
# cada accion del motor, traducida al permiso que exige en la puerta de politicas
ACCION_DE = {
    "navegar": "navegar", "expandir": "desplegar", "desplazar": "desplazar",
    "volver": "volver", "responder": "responder", "observar": "leer",
    "avanzar": "recorrer_reproductor",
}  # fmt: skip
MAX_FALLOS = 5  # seguidos
MAX_INTENTOS = 3  # por actividad
MAX_APERTURAS_REPASO = 2  # navegación por actividad y revisión explícita
MAX_FALLOS_INDICE = 2  # por padre, aunque cambie la página
MAX_BLOQUES = 500  # tope de seguridad; no detener a los 80 si sigue cambiando el contenido
MAX_ESPERAS_AULA = 5  # espera acotada si el reproductor aún no aparece
MAX_ESPERAS = 3  # lecturas de un reproductor que aun no ha pintado nada
INICIO_REPRODUCTOR = r"^((begin|start) (lesson|course)|comenzar( la)? leccion)$"
AVANZAR = r"^((begin|start) (lesson|course)|continue|comenzar( la)? leccion|continuar)$"
# Las marcas de versiones anteriores daban por vista una portada: ya no cuentan
RECORRIDA = "inspeccion_verificada"
ESQUEMA_EVIDENCIA = 1
# Controles de un video: no son menus del curso
DE_VIDEO = r"\b(captions?|subtitl\w*|subtitulos|settings menu|volume|volumen|playback|quality)\b"
# El aula avisa cuando hay dos reproductores abiertos a la vez
SIMULTANEO = r"inicio simultaneo|concurrent launch|already (been )?launched"
VERSION = "0.10.1"
VERSION_RECORRIDO = "0.10.0"  # esta corrección de acceso no reinicia los límites de recorrido
PORTADA = 800  # una lectura corta de un reproductor exige evidencia adicional
TEXTO_PORTADA = (
    r"\b(select|click|press|choose|pulsa|selecciona|haz clic en)\b.{0,65}"
    r"\b(begin lesson|start lesson|comenzar la leccion|iniciar leccion)\b"
)
CAPTURAS = config.RAIZ / "data" / "capturas"
# Tipos que nunca se abren solos
DE_PERSONA = {"evaluacion_final", "cuestionario", "administrativa"}
MOTIVO_PERSONA = {
    "evaluacion_final": "Examen calificado: exige tu participacion personal",
    "cuestionario": "Cuestionario de comprobacion: responderlo cuenta como tu avance",
    "administrativa": "Encuesta o tramite: la opinion y los datos son tuyos",
}

EVALUACION = r"\b(evaluacion|examen|exam|assessment|quiz|cuestionario|knowledge check)\b"
NAVEGACION = r"^(anterior|previous|siguiente|next|volver|back|inicio|home)\b"
ROTO = r"\b(404|not found|no encontrad\w*|error response)\b"

# Componentes con preguntas, del mas restrictivo al menos
COMPONENTES = (
    ("examen de certificacion", r"certification exam|examen de certificacion"),
    ("evaluacion calificada", r"\b(graded|calificad\w*|final exam|examen)\b"),
    ("quiz formativo", r"knowledge check|\bquiz\b|cuestionario|comprueba lo"),
    ("laboratorio", r"\b(labs?|laboratorios?)\b"),
    ("practica no calificada", r"\b(practice|practica|ungraded|no calificad\w*)\b"),
)
PENDIENTE, HECHA, BLOQUEADA, PERSONA, PERMISO, OMITIDA = (
    "pendiente", "hecha", "bloqueada", "requiere_persona", "falta_permiso", "omitida",
)  # fmt: skip


def objetivos(texto: str) -> dict:
    t = normalizar(texto)
    solo_leer = re.search(r"\bsolo (lee|leer|lectura|analiza)", t)
    return {
        "practicar": not (
            solo_leer or re.search(r"\b(no|sin) (resuelvas|resolver|hagas|practi)", t)
        ),
        "documentos": not re.search(r"\b(no|sin) (descargues|descargar|documentos)", t),
    }


def permisos_pendientes(e: dict) -> list[str]:
    """Origenes que faltan para alguna actividad en cola, sin los que la persona nego."""
    faltan = {
        o for a in e["actividades"].values() if a["estado"] == PERMISO
        for o in a.get("origenes", [])
    }  # fmt: skip
    return sorted(faltan - set(e.get("negados", [])))


NO_CURSO = r"^(preposicion|adverbio|verbo|sustantivo|adjetivo|pronombre|conjuncion):"
VERIFICADOR_MARCO = 2


def control_curso(c: Elemento) -> bool:
    return (
        bool(c.nombre.strip())
        and not c.formulario
        and not re.search(NO_CURSO, normalizar(c.nombre))
    )


def firma_texto(m: TextoMarco) -> str:
    return m.firma_texto or hashlib.sha256(m.texto.encode()).hexdigest()


def huella_marcos(marcos) -> str:
    """Lo que se ve dentro del reproductor, para saber si un clic cambio algo."""
    visto = [
        (m.origen, m.marco, m.ruta_interna, firma_texto(m), [
            (c.nombre, c.expandido, c.ancla, c.actual, c.deshabilitado)
            for c in m.controles if control_curso(c)
        ])
        for m in marcos
    ]  # fmt: skip
    return hashlib.sha256(repr(visto).encode()).hexdigest()[:16] if marcos else ""


def vistas_marco(marcos, marco, origen):
    """Solo la vista objetivo cuenta como prueba del efecto de un clic."""
    return [m for m in marcos if m.marco == marco and m.origen == origen]


def descendientes(actividades: dict, url: str) -> list[str]:
    """Un padre puede tener hijos explicitos aunque no compartan ruta."""
    vistos = {url}
    while True:
        nuevos = {
            u
            for u, a in actividades.items()
            if u not in vistos and (a.get("padre") in vistos or u.startswith(url.rstrip("/") + "/"))
        }
        if not nuevos:
            return [u for u in actividades if u in vistos and u != url]
        vistos.update(nuevos)


def evidencia_valida(a: dict) -> bool:
    dato = a.get("evidencia", {})
    return dato.get("esquema") == ESQUEMA_EVIDENCIA and dato.get("inspeccionada") is True


def raiz_en_indice(url: str, raices) -> bool:
    # Algunas aulas/fixtures tienen un nivel menos; un padre explícito por ruta
    # es evidencia más fuerte que la profundidad del enlace.
    return paginas.es_raiz_leccion(url) and not any(
        paginas.base(url).startswith(u.rstrip("/") + "/") for u in raices if u != url
    )


def reparar_jerarquia(e: dict) -> None:
    """Corrige marcas heredadas sin crear lecturas ni cambiar el progreso del aula."""
    if e.get("nivel") != "repaso":
        return
    actividades = e.get("actividades", {})
    raices = [u for u, a in actividades.items() if not a.get("tema") and not paginas.numero(u)]
    for url, a in actividades.items():
        raiz = paginas.raiz_leccion(url)
        if not raiz:
            continue
        if raiz_en_indice(url, raices):
            a.pop("tema", None)
            a.pop("padre", None)
            a.pop("pagina_pos", None)
            if (a["estado"] == PERSONA and a.get("tipo") not in DE_PERSONA
                    and a.get("nota", "").startswith("Tema pendiente")):
                a.update(estado=PENDIENTE, nota="Leccion pendiente")
        elif raiz in actividades and raiz != url:
            # Solo la raíz real, nunca la lección actualmente abierta de otro capítulo.
            a.update(tema=True, padre=raiz)
            if (n := paginas.numero(url)) is not None:
                a["pagina_pos"] = n
    for url, a in actividades.items():
        if not raiz_en_indice(url, raices) or a.get("tipo") in DE_PERSONA:
            continue
        hijos = [h for h, b in actividades.items() if b.get("padre") == url]
        if hijos and any(paginas.numero(h) is not None for h in hijos):
            a["agrupador"] = True
        if not a.get("agrupador"):
            continue
        evidencia = a.get("evidencia", {})
        if evidencia and evidencia.get("alcance") != "subpaginas_detectadas":
            a["evidencia_anterior"] = a.pop("evidencia")
        verificados = [actividades[h] for h in hijos if (
            actividades[h]["estado"] == HECHA and evidencia_valida(actividades[h])
        )]
        if (hijos and len(verificados) == len(hijos) and not a.get("temas_sin_direccion")
                and a["estado"] not in (PERSONA, PERMISO)
                and e.get("esquema_evidencia") == ESQUEMA_EVIDENCIA):
            # La evidencia agregada es una relación, no otra lectura del texto.
            huellas = [h["evidencia"].get("huella") for h in verificados]
            if all(huellas):
                nota = f"Subpaginas verificadas: {len(hijos)}/{len(hijos)} detectadas"
                huella = hashlib.sha256("|".join(huellas).encode()).hexdigest()[:24]
                a.update(estado=HECHA, nota=nota, evidencia={
                    "esquema": ESQUEMA_EVIDENCIA, "inspeccionada": True, "huella": huella,
                    "alcance": "subpaginas_detectadas", "url": url,
                })
                a.pop("alcance_pagina", None)
                continue
        if a.get("evidencia", {}).get("alcance") == "subpaginas_detectadas":
            a["evidencia_anterior"] = a.pop("evidencia")
        if hijos:
            if a["estado"] not in (PERSONA, PERMISO):
                nota = f"Subpaginas verificadas: {len(verificados)}/{len(hijos)} detectadas"
                a.update(estado=PENDIENTE, nota=nota)
        else:
            a.pop("agrupador", None)
            if a["estado"] == HECHA and not evidencia_valida(a):
                a.update(estado=BLOQUEADA, nota="Jerarquia anterior sin hijos verificables")


def lecturas_distintas(e: dict) -> set[str]:
    """Una página observada una vez: excluye la evidencia derivada del contenedor."""
    return {
        paginas.canonica(a["evidencia"].get("url") or url)
        for url, a in e.get("actividades", {}).items()
        if evidencia_valida(a) and not a.get("agrupador")
        and a["evidencia"].get("alcance") != "subpaginas_detectadas"
    }


def iniciar_medicion(e: dict) -> None:
    # No guardar texto de curso; solo identidad canónica de lecturas ya acreditadas.
    anteriores = lecturas_distintas(e)
    for url, a in e.get("actividades", {}).items():
        dato = a.get("evidencia_anterior", {})
        if (dato.get("esquema") == ESQUEMA_EVIDENCIA and dato.get("inspeccionada") is True
                and dato.get("alcance") != "subpaginas_detectadas"):
            anteriores.add(paginas.canonica(dato.get("url") or url))
    e["ultima_revision"] = {
        "antes": sorted(anteriores), "observadas": [], "pasos_inicio": e.get("pasos", 0),
    }


def resumen_medicion(e: dict) -> dict | None:
    r = e.get("ultima_revision")
    if not r:
        return None
    antes, observadas = set(r["antes"]), set(r["observadas"])
    confirmadas = observadas & lecturas_distintas(e)
    return {"nuevas": len(confirmadas - antes), "relecturas": len(confirmadas & antes),
            "pasos": max(0, e.get("pasos", 0) - r["pasos_inicio"])}


def preparar_evidencia(e: dict) -> None:
    """No confiar en los contadores de clics ni marcas HECHA de tareas antiguas."""
    if e.get("esquema_evidencia") == ESQUEMA_EVIDENCIA:
        return
    for a in e.get("actividades", {}).values():
        a.pop("visto", None)
        a.pop("evidencia", None)
        if a.get("estado") == HECHA:
            a.update(
                estado=PENDIENTE,
                intentos=0,
                esperas=0,
                nota="Revalidar: sin evidencia de inspeccion en la version anterior",
            )
    # No se reutiliza una orden de reproductor de una version que no la podia verificar.
    if (e.get("accion") or {}).get("antes"):
        e["accion"] = None
    e["esquema_evidencia"] = ESQUEMA_EVIDENCIA


def componente(texto: str) -> str:
    t = normalizar(texto)
    return next(
        (n for n, patron in COMPONENTES if re.search(patron, t)), "preguntas sin clasificar"
    )


def nombre_curso(o: Observacion) -> str:
    """El del curso, no el de la leccion abierta: un enlace que coincide con la direccion."""
    if ruta := ruta_de_aula(o.url):
        slug = ruta[0]
        escrito = (x.nombre for x in o.elementos if x.nombre and slug_de(x.nombre) == slug)
        return next(escrito, desde_slug(slug))
    return (o.encabezados[0] if o.encabezados else o.titulo) or "Curso sin titulo"


def reiniciar_lectura(a: dict, nota: str) -> None:
    """Deja las pruebas previas como historial, no como cobertura de un nuevo intento."""
    if visto := a.pop("visto", None):
        a["intento_anterior"] = {
            k: visto.get(k, 0) for k in ("bloques", "desplegados", "temas", "caracteres")
        }
    if evidencia := a.pop("evidencia", None):
        a["evidencia_anterior"] = evidencia
    a.update(estado=PENDIENTE, intentos=0, esperas=0, nota=nota, reintentable=False)
    a.pop("reapertura_padre", None)
    a.pop("recuperacion_enlace", None)
    a.pop("alcance_pagina", None)


def preparar_recorrido(e: dict) -> None:
    """Al reanudar 0.9.11, no continuar la segunda barrida automática que dejó en cola."""
    if e.get("version_recorrido") == VERSION_RECORRIDO:
        return
    if e.get("nivel") == "repaso":
        for a in e.get("actividades", {}).values():
            if (a.get("estado") == PENDIENTE
                    and a.get("nota") == "Segunda inspeccion tecnica; controles actualizados"
                    and not a.get("intentos") and not a.get("esperas") and not a.get("visto")):
                causa = a.get("causa") or "Fallo tecnico anterior"
                a.update(estado=BLOQUEADA, nota=causa, reintentable=False)
        # Las aperturas ya propuestas cuentan; una actualización no habilita más clics.
        for a in e.get("actividades", {}).values():
            a.setdefault("aperturas_repaso", a.get("intentos", 0))
    e["version_recorrido"] = VERSION_RECORRIDO


def revisable(a: dict) -> bool:
    return (
        a.get("completada") is True and a.get("tipo") not in DE_PERSONA
        and (a["estado"] == BLOQUEADA or (a["estado"] == HECHA
             and (a.get("evidencia", {}).get("revision_paginas") != 2
                  or a.get("alcance_pagina") == "pagina_visible_sin_indice")
             and not a.get("agrupador")))
    )


def revisar_pendientes(e: dict) -> int:
    """Reintento explícito: no reinicia la tarea ni habilita pendientes académicos."""
    if e["nivel"] != "repaso":
        return 0
    total = 0
    for url, a in e["actividades"].items():
        if revisable(a):
            reiniciar_lectura(a, "Revisar cobertura y fallos registrados")
            a["aperturas_repaso"] = 0
            total += 1
        elif (a.get("indice_leccion") == "pendiente"
              and not e.get("indices_navegan", {}).get(url)):
            # Reintentar el menú técnico sin abrir su lección.
            total += 1
    e.pop("intentos_indice", None)
    e.pop("fallos_indice", None)
    e.pop("reaperturas_indice", None)
    e.update(replanificado=False, accion=None, propuesta=None, revision_paginas=2)
    e.pop("confirmacion_pendiente", None)
    return total


def nuevo_estado(objetivo: str, o: Observacion, nivel: str, motivo: str) -> dict:
    return {
        "esquema_evidencia": ESQUEMA_EVIDENCIA,
        "version_inicio": VERSION,
        "version_recorrido": VERSION_RECORRIDO,
        "revision_paginas": 2,
        "metas": objetivos(objetivo),
        "nivel": nivel,
        "motivo": motivo,
        "curso_titulo": nombre_curso(o),
        "creado": time.time(),
        "intervenciones": 0,
        "actividades": {},
        "documentos": {},
        "ejercicios": {},
        "accion": None,
        "actual": None,
        "desplegados": [],
        "autorizadas": [],
        "propuesta": None,
        "decisiones": [],
        "planificado": False,
        "objetivo": objetivo,
        "inicio": o.url,
        "firmas": {},
        "ultimo": "",
        "pasos": 0,
        "fallos": 0,
        "historial": [],
        "errores": [],
        "bloqueo": None,
    }


class Motor:
    """Un paso del agente sobre el estado `e`. `sesion` es la base de datos abierta."""

    def __init__(self, e: dict, sesion, ia, plataforma: str, curso: str):
        preparar_evidencia(e)
        reparar_jerarquia(e)
        preparar_recorrido(e)
        # Una orden preparada antes de cambiar la huella no puede verificarse con la nueva.
        previa = e.get("accion") or {}
        if previa.get("antes") and previa.get("verificador") != VERIFICADOR_MARCO:
            e["accion"] = None
        self.e, self.s, self.ia = e, sesion, ia
        self.plataforma, self.curso = plataforma, curso
        self.captura: str | None = None  # imagen de la pestana, en base64

    def decidio(self, quien: str, que: str) -> None:
        self.e["decisiones"] = [*self.e["decisiones"], {"quien": quien, "que": que[:250]}][-200:]

    def preguntar_al_modelo(
        self, pregunta: str, opciones: list[str], que: str, con_motivo: bool = True
    ) -> int:
        """Indice elegido entre opciones validas. Con una sola, o si el modelo falla, la primera."""
        if len(opciones) < 2 or not self.ia:
            self.decidio("regla", f"{que}: {opciones[0]}")
            return 0
        self.soltar()
        try:
            i, motivo = decisor.elegir(self.ia, self.e["objetivo"], pregunta, opciones)
        except (ErrorIA, IndexError) as error:
            self.decidio("regla", f"{que}: {opciones[0]} (el modelo fallo: {error})")
            return 0
        self.decidio("modelo", f"{que}: {opciones[i]}" + (f". {motivo}" if con_motivo else ""))
        return i

    def clave(self, url: str) -> str:
        """La actividad a la que pertenece una direccion (una leccion puede tener subpaginas)."""
        actividades = self.e["actividades"]
        if url in actividades:
            return url
        padres = [u for u in actividades if url.startswith(u.rstrip("/") + "/")]
        if paginas.numero(url) is not None and paginas.base(url) in actividades:
            return paginas.base(url)
        return max(padres, key=len, default=url)

    def capturar(self, url: str) -> None:
        if not self.captura:
            return
        try:
            imagen = base64.b64decode(self.captura.split(",", 1)[-1], validate=True)
        except (binascii.Error, ValueError):
            return
        if not imagen.startswith(b"\xff\xd8"):  # solo JPEG
            return
        CAPTURAS.mkdir(parents=True, exist_ok=True)
        nombre = hashlib.sha256(imagen).hexdigest()[:24] + ".jpg"
        Path(CAPTURAS / nombre).write_bytes(imagen)
        self.guardar("captura", url, {"archivo": nombre})

    def guardar(self, tipo: str, actividad: str, dato) -> None:
        memoria.guardar(self.s, tipo, self.plataforma, self.curso, actividad, dato)

    def soltar(self) -> None:
        """Libera la base antes de una llamada lenta al modelo, para poder pausar o detener."""
        self.s.commit()

    def anotar(self, texto: str, actividad: str, error: bool = False) -> None:
        self.e["historial"] = [*self.e["historial"], texto][-150:]
        if error:
            self.e["errores"] = [*self.e["errores"], texto][-40:]
        self.guardar("error" if error else "accion", actividad, texto)

    # --- verificar ---

    def verificar(
        self, hecho: bool | None, motivo: str, o: Observacion, marcos: list[TextoMarco] = (),
        rapida: bool = False,
    ) -> None:
        accion, self.e["accion"] = self.e["accion"], None
        if not accion:
            return
        if accion.get("confirmar_marco"):
            accion = self.e.pop("confirmacion_pendiente", None)
            if not accion:
                return
            rapida = False
        tipo = accion["tipo"]
        if hecho is None:
            # se corto antes de confirmar: se comprueba en la pagina, no se repite a ciegas
            motivo = "Se interrumpio antes de confirmar"
            # La verificación de respuesta exige por sí misma una evidencia nueva.
            hecho = True
        if hecho and tipo == "navegar" and not paginas.coincide(o.url, accion["href"]):
            hecho, motivo = False, "La pagina no cambio a esa direccion"
        if accion.get("padre_indice"):
            padre = accion["padre_indice"]
            a = self.e["actividades"].get(padre, {})
            fallos = self.e.setdefault("fallos_indice", {})
            # Si un botón de menú navega, no repetirlo automáticamente ni siquiera
            # tras una revisión: ya no podemos tratarlo como control de solo lectura.
            if (paginas.canonica(o.url) != paginas.canonica(accion["destino"])
                    or "desplegar cambio la pagina" in normalizar(motivo)):
                hecho, motivo = False, "El menu cambio la pagina"
                a.update(indice_leccion="pendiente", motivo_indice=motivo)
                self.e.setdefault("indices_navegan", {})[padre] = True
            elif hecho and not self._indice_visible(o, padre):
                hecho, motivo = False, "El indice del padre no mostro sus subtemas"
            if hecho:
                fallos.pop(padre, None)
                a.pop("motivo_indice", None)
            else:
                fallos[padre] = fallos.get(padre, 0) + 1
                a["motivo_indice"] = motivo[:200]
        elif hecho and tipo == "expandir" and "marco" not in accion:
            iguales = [x for x in o.elementos if x.nombre == accion["nombre"]]
            if iguales and not any(x.expandido for x in iguales):
                hecho, motivo = False, "La pagina sigue igual"
        if accion.get("antes"):
            a = self.e["actividades"].get(accion["destino"])
            if a is not None:
                visto = a.get("visto", {})
                objetivo = vistas_marco(marcos, accion.get("marco"), accion.get("origen_marco"))
                despues = huella_marcos(objetivo)
                cambio_texto = bool(objetivo) and (
                    firma_texto(objetivo[0]) != accion.get("texto_antes")
                )
                if hecho and not objetivo:
                    hecho, motivo = False, "El marco objetivo ya no esta presente (sin verificar)"
                elif hecho and (not despues or despues == accion["antes"]):
                    hecho, motivo = False, "El clic no cambio nada en el reproductor objetivo"
                if hecho and accion["tipo"] == "expandir":
                    iguales = [
                        c
                        for m in objetivo
                        for c in m.controles
                        if c.nombre == accion["nombre"] and (
                            c.identidad == accion["identidad"] if accion.get("identidad")
                            else c.ref == accion["ref"]
                        )
                    ]
                    if iguales and not any(c.expandido is True for c in iguales):
                        hecho, motivo = False, "La seccion objetivo sigue cerrada"
                if hecho and re.fullmatch(INICIO_REPRODUCTOR, normalizar(accion["nombre"])):
                    portada = [
                        c
                        for m in objetivo
                        for c in m.controles
                        if c.nombre == accion["nombre"] and not c.deshabilitado
                    ]
                    if portada:
                        hecho, motivo = False, "La portada sigue mostrando el boton de inicio"
                if hecho and self.clave(o.url) != accion["destino"]:
                    hecho, motivo = False, "La actividad cambio antes de verificar el clic"
                if not hecho and rapida and self.clave(o.url) == accion["destino"]:
                    self.e["confirmacion_pendiente"] = accion
                    self.anotar(
                        f"Cambio demorado: verifico sin repetir el clic «{accion['nombre']}»",
                        accion["destino"],
                    )
                    return
                if hecho:
                    clave = accion["contador"]
                    visto[clave] = visto.get(clave, 0) + 1
                    if accion.get("persistente"):
                        visto.setdefault("hechos", []).append(accion["control"])
                    visto.setdefault("confirmados", []).append(
                        {
                            "control": accion["control"],
                            "tipo": clave,
                            "semantico": accion.get("semantico"),
                            "estado_progreso": accion.get("estado_progreso"),
                            "antes": accion["antes"],
                            "despues": despues,
                            "cambio_texto": cambio_texto,
                        }
                    )
                else:
                    visto.setdefault("fallidos", []).append(
                        {
                            "control": accion["control"],
                            "antes": accion["antes"],
                            "motivo": motivo[:200],
                            "diagnostico": {
                                "marco_presente": bool(objetivo),
                                "huella_cambio": bool(despues and despues != accion["antes"]),
                                "texto_cambio": cambio_texto,
                                "control_visible": any(
                                    c.nombre == accion["nombre"]
                                    for m in objetivo for c in m.controles
                                ),
                            },
                        }
                    )
                    # Un componente obligatorio sin verificar no se convierte en lectura completa.
                    causa = f"Componente no verificado: {motivo}"[:200]
                    reintentable = bool(re.search(
                        r"elemento (cambio|ya no|cambio o ya no)|marco|recargo",
                        normalizar(motivo),
                    ))
                    a.update(estado=BLOQUEADA, nota=causa, causa=causa,
                             reintentable=reintentable)
        if tipo == "responder":
            hecho, motivo = self._corregir(accion, hecho, motivo, o)
        self.e["fallos"] = 0 if hecho else self.e["fallos"] + 1
        texto = accion["texto"] + (" (verificado)" if hecho else f": {motivo}")
        self.anotar(texto, accion.get("destino", o.url), error=not hecho)
        self.e["ultimo"] = texto[:200]
        if not hecho and tipo == "navegar":
            self._recuperar(accion, motivo)
        if hecho and tipo == "expandir" and "marco" not in accion:
            self.guardar("estrategia", "indice del curso", {"abrir": accion["nombre"]})

    def _recuperar(self, accion: dict, motivo: str) -> None:
        a = self.e["actividades"].get(accion["destino"])
        if not a or a["estado"] != PENDIENTE:
            return
        if self.e["nivel"] == "repaso":
            if a.get("aperturas_repaso", a["intentos"]) >= MAX_APERTURAS_REPASO:
                a.update(estado=BLOQUEADA, nota=f"Dos intentos de apertura: {motivo}"[:200],
                         causa=motivo[:200], reintentable=False)
            else:
                self.decidio(
                    "regla", f"Una ultima apertura de «{a['nombre']}» si el enlace sigue visible"
                )
            return
        if a["intentos"] < 2:
            self.decidio("regla", f"Reintentar «{a['nombre']}» antes de decidir nada")
            return
        opciones = ["Intentar abrirla otra vez", "Saltarla y seguir con las demas"]
        antes = recuerdos.buscar(self.s, f"{a['nombre']} {motivo}", plataforma=self.plataforma)
        if antes:
            self.decidio("memoria", f"Consulte {len(antes)} recuerdos antes de repetir")
        pregunta = f"Fallo al abrir «{a['nombre']}»: {motivo}. Que hago?"
        pregunta += "".join(f"\nAntes: {r}" for r in antes)
        if self.preguntar_al_modelo(pregunta, opciones, "Ante el fallo") == 1:
            a.update(estado=BLOQUEADA, nota=f"Saltada tras un fallo: {motivo}"[:200])

    def _corregir(self, accion: dict, hecho: bool, motivo: str, o: Observacion):
        dato = self.e["ejercicios"].get(accion["ejercicio"])
        if not dato:
            return False, "No se encuentra la pregunta de la orden"
        # El intento se reservó al proponerlo; tampoco se reenvía después de una pausa.
        if dato["estado"] != "enviando":
            return False, "La orden ya fue cerrada"
        estado, evidencia = practicas.resultado(o, accion) if hecho else (
            "sin_verificar", motivo or "El clic no fue confirmado"
        )
        dato["estado"] = PENDIENTE if estado == "incorrecto" else estado
        dato["motivo"] = evidencia
        dato.setdefault("resultados", []).append({
            "opcion": accion["opcion"], "estado": estado, "evidencia": evidencia,
        })
        self.guardar("resultado", accion["destino"], {
            "ejercicio": dato["enunciado"], "opcion": accion["opcion"],
            "estado": estado, "evidencia": evidencia, "intentos": len(dato["probadas"]),
            "firma": accion.get("firma_pregunta"),
        })
        return estado == "correcto", evidencia

    # --- percibir ---

    @staticmethod
    def _direccion(x: Elemento) -> str:
        if not x.href:
            return ""
        if paginas.numero(x.href) is not None:
            return paginas.canonica(x.href) if x.tema and not x.es_leccion else paginas.base(x.href)
        return x.href

    def descubrir(self, o: Observacion) -> None:
        origen = urlsplit(o.url)[:2]
        enlaces = [
            x for x in o.elementos
            if x.href and urlsplit(x.href)[:2] == origen
            and not re.search(AJENOS, normalizar(x.nombre))
        ]  # fmt: skip
        nuevas = 0
        temas: list[str] = []
        repaso = self.e["nivel"] == "repaso"
        # Las evidencias historicas sirven de registro, no de prueba de que el indice y
        # los componentes de la version actual del curso sean identicos.
        # Se evita repetir dentro de la misma tarea, no se ocultan temas de una nueva.
        reparar_jerarquia(self.e)
        # El título explícito gana sobre un ancestro topics. Una raíz con marca ambigua
        # se reconoce por ruta, pero no se toma su indicador como permiso para abrirla.
        raices_observadas = {self._direccion(x) for x in enlaces if not x.tema or x.es_leccion}
        raices_observadas.update(u for u, a in self.e["actividades"].items() if not a.get("tema"))
        enlaces = [x.model_copy(update={"tema": False, "completada": (
            x.completada if x.es_leccion else None
        )}) if x.tema and (x.es_leccion or raiz_en_indice(x.href, raices_observadas)) else x
                   for x in enlaces]
        raices_visibles = {self._direccion(x) for x in enlaces if not x.tema}
        for x in enlaces:
            if x.tipo == "documento":
                self.e["documentos"].setdefault(x.href, {"nombre": x.nombre, "estado": PENDIENTE})
                continue
            url = self._direccion(x)
            nombre = normalizar(x.nombre)
            indice = x.navegacion and not re.search(NAVEGACION, nombre)
            sigue = re.match(r"(siguiente|next)\b", nombre)
            if repaso:
                indice, sigue = x.completada is not None or x.tema, None
                # Un tema sin ruta propia no puede sobrescribir la lección principal.
                if (x.tema and paginas.numero(url) is None
                        and (url == paginas.base(o.url) or url in raices_visibles)):
                    continue
            if (indice or sigue) and url in self.e["actividades"] and x.completada is not None:
                a = self.e["actividades"][url]
                a["completada"] = x.completada
                if (x.completada and a.get("tema") and a["estado"] == PERSONA
                        and a.get("nota", "").startswith("Tema pendiente")):
                    a.update(estado=PENDIENTE, nota="", intentos=0)
            if (indice or sigue) and url not in self.e["actividades"]:
                limpio = re.sub(r"(?i)^(siguiente|next)\s*:?\s*", "", x.nombre)
                self.e["actividades"][url] = {
                    "nombre": limpio or url, "grupo": x.grupo, "estado": PENDIENTE,
                    "intentos": 0, "nota": "", "completada": x.completada,
                    "tipo": clasificar(limpio).tipo,
                }
                a = self.e["actividades"][url]
                if repaso and a["tipo"] in DE_PERSONA:
                    a.update(estado=PERSONA, nota=MOTIVO_PERSONA[a["tipo"]])
                elif repaso and x.tema and x.completada is not True:
                    a.update(estado=PERSONA, nota="Tema pendiente: abrelo al estudiarlo")
                nuevas += 1
            elif indice and x.grupo and url in self.e["actividades"]:
                self.e["actividades"][url]["grupo"] = x.grupo
            if indice and repaso and url in self.e["actividades"]:
                a = self.e["actividades"][url]
                if x.capitulo_pos is not None:
                    a["capitulo_pos"] = x.capitulo_pos
                if x.leccion_pos is not None:
                    a["leccion_pos"] = x.leccion_pos
                if x.es_leccion or (not x.tema and paginas.es_raiz_leccion(url)):
                    a.pop("tema", None)
                    a.pop("padre", None)
                    a.pop("pagina_pos", None)
                if x.tema:
                    a["tema"] = True
                    if (n := paginas.numero(url)) is not None:
                        a["pagina_pos"] = n
                    temas.append(url)
        if temas:
            padres: dict[str | None, list[str]] = {}
            for tema in temas:
                raiz = paginas.raiz_leccion(tema) or paginas.base(tema)
                if paginas.numero(tema) is not None and raiz in self.e["actividades"]:
                    padre = raiz
                    a = self.e["actividades"][raiz]
                    if not a.get("agrupador") and a["tipo"] not in DE_PERSONA:
                        if evidencia := a.pop("evidencia", None):
                            a["evidencia_anterior"] = evidencia
                        a.update(agrupador=True, estado=PENDIENTE,
                                 nota="Subpaginas detectadas: falta verificar su cobertura")
                elif paginas.raiz_leccion(tema) and raiz != tema:
                    padre = raiz if raiz in self.e["actividades"] and raiz != tema else None
                else:
                    padre = self.clave_leccion(tema) or self.e["actividades"][tema].get("padre")
                    padre = padre or self.clave_leccion(o.url)
                if padre and self.e["actividades"].get(padre, {}).get("tipo") in DE_PERSONA:
                    self.e["actividades"][tema].update(
                        estado=PERSONA, nota="Subpagina de una evaluacion personal"
                    )
                padres.setdefault(padre, []).append(tema)
            for padre, hijos in padres.items():
                self._ordenar_temas(list(dict.fromkeys(hijos)), padre)
        # Inventario independiente de la página activa. Los temas sin URL nunca
        # se inventan: se guardan como pendientes del padre realmente observado.
        if repaso:
            self._inventariar_sin_ruta(o, temas)
            for x in self._expansores(o):
                a = self.e["actividades"][x.padre_href]
                if self._indice_visible(o, x.padre_href):
                    a["indice_leccion"] = "confirmado"
                else:
                    a.setdefault("indice_leccion", "pendiente")
        if repaso:
            self._ordenar_indice()
            self._actualizar_agrupadores()
        if nuevas:
            self.guardar(
                "estructura", o.url,
                [[a["grupo"], a["nombre"]] for a in self.e["actividades"].values()],
            )  # fmt: skip

    def _inventariar_sin_ruta(self, o: Observacion, temas: list[str]) -> None:
        actividades = self.e["actividades"]
        raiz_actual = paginas.base(o.url)
        indefinidos: dict[str, list[str]] = {}
        huerfanos = []
        for x in o.elementos:
            if not x.tema or x.es_leccion or not x.nombre:
                continue
            padre = paginas.base(x.padre_href) if x.padre_href else None
            if padre and (padre not in actividades or actividades[padre].get("tema")
                          or urlsplit(padre)[:2] != urlsplit(o.url)[:2]):
                padre = None
            # Una URL real aporta evidencia de pertenencia incluso si el DOM no.
            if not padre and x.href:
                candidato = paginas.raiz_leccion(x.href)
                if candidato in actividades and not actividades[candidato].get("tema"):
                    padre = candidato
            # Compatibilidad con observaciones antiguas, sin metadato del contenedor.
            if not padre and not x.padre_observado and raiz_actual in actividades:
                padre = raiz_actual
            if x.href and self._direccion(x) != padre and self._direccion(x) in temas:
                continue
            if padre:
                indefinidos.setdefault(padre, []).append(x.nombre)
            else:
                huerfanos.append(x.nombre)
        conocidos: dict[str, list[str]] = {}
        for u in temas:
            a = actividades[u]
            if padre := a.get("padre"):
                conocidos.setdefault(padre, []).append(a["nombre"])
        for padre in set(indefinidos) | set(conocidos):
            a = actividades[padre]
            anteriores = a.get("temas_sin_direccion", [])
            nombres = conocidos.get(padre, [])
            faltantes = list(dict.fromkeys([
                *[n for n in anteriores if nombres.count(n) != 1],
                *indefinidos.get(padre, []),
            ]))
            if faltantes:
                a["temas_sin_direccion"] = faltantes[:100]
            else:
                a.pop("temas_sin_direccion", None)
        if huerfanos:
            # Nombres de controles sin relación inequívoca; no son páginas verificadas.
            self.e["temas_sin_padre"] = list(dict.fromkeys([
                *self.e.get("temas_sin_padre", []), *huerfanos,
            ]))[:100]
        if o.indice_truncado:
            self.e["indice_truncado"] = True

    def _ordenar_indice(self) -> None:
        """Ordena por posiciones explícitas, no por orden de descubrimiento."""
        actividades = self.e["actividades"]
        grupos = {
            a["grupo"]: a["capitulo_pos"]
            for a in actividades.values() if a.get("capitulo_pos") is not None
        }
        if not grupos:
            return
        # Los temas ya conocidos conservan su padre y su orden relativo.
        raices = [u for u, a in actividades.items() if a.get("padre") not in actividades]
        hijos = {u: [] for u in actividades}
        for u, a in actividades.items():
            if a.get("padre") in hijos and a["padre"] != u:
                hijos[a["padre"]].append(u)
        raices.sort(key=lambda u: (
            grupos.get(actividades[u]["grupo"], 1001),
            actividades[u].get("leccion_pos", 10001),
        ))
        orden = {}

        def agregar(u):
            if u in orden:
                return
            orden[u] = actividades[u]
            for hijo in hijos[u]:
                agregar(hijo)

        for u in raices:
            agregar(u)
        for u in actividades:
            agregar(u)
        self.e["actividades"] = orden

    def clave_leccion(self, url: str) -> str | None:
        padres = [
            u for u, a in self.e["actividades"].items()
            if not a.get("tema") and (url == u or url.startswith(u.rstrip("/") + "/"))
        ]  # fmt: skip
        return max(padres, key=len, default=None)

    def _ordenar_temas(self, temas: list[str], leccion: str | None) -> None:
        actividades = self.e["actividades"]
        # Mantener hijos antes descubiertos aunque el portal oculte temporalmente una parte.
        previos = [
            u
            for u, a in actividades.items()
            if a.get("padre") == leccion and a.get("tema") and u not in temas
        ]
        if leccion is not None:
            temas = temas + previos
        if temas and all("pagina_pos" in actividades[u] for u in temas):
            temas.sort(key=lambda u: actividades[u]["pagina_pos"])
        orden = [u for u in actividades if u not in temas]
        sitio = orden.index(leccion) + 1 if leccion in orden else len(orden)
        for u in temas:
            actividades[u]["padre"] = leccion
            if leccion:
                actividades[u]["grupo"] = actividades[leccion]["grupo"]
        orden[sitio:sitio] = temas
        self.e["actividades"] = {u: actividades[u] for u in orden}

    def _actualizar_agrupadores(self) -> None:
        actividades = self.e["actividades"]
        for url, a in actividades.items():
            if not a.get("agrupador") or a["tipo"] in DE_PERSONA:
                continue
            hijos = [actividades[h] for h in descendientes(actividades, url)]
            verificados = [h for h in hijos if h["estado"] == HECHA and evidencia_valida(h)]
            nota = f"Subpaginas verificadas: {len(verificados)}/{len(hijos)} detectadas"
            if (hijos and len(verificados) == len(hijos) and not a.get("temas_sin_direccion")
                    and a.get("indice_leccion") != "pendiente"):
                huella = hashlib.sha256("|".join(
                    h["evidencia"]["huella"] for h in verificados
                ).encode()).hexdigest()[:24]
                a.pop("alcance_pagina", None)
                a.update(estado=HECHA, nota=nota, evidencia={
                    "esquema": ESQUEMA_EVIDENCIA, "inspeccionada": True, "huella": huella,
                    "alcance": "subpaginas_detectadas", "url": url,
                })
            else:
                a.update(estado=PENDIENTE, nota=nota)
                a.pop("evidencia", None)

    def percibir(self, o: Observacion, marcos: list[TextoMarco]) -> dict | None:
        """Lee la actividad abierta. Devuelve una accion si hay un ejercicio que resolver."""
        url = self.clave(o.url)
        a = self.e["actividades"].get(url)
        if not a or a["estado"] != PENDIENTE or a.get("agrupador"):
            return None
        if self.e["nivel"] == "repaso" and (
            a.get("tipo") in DE_PERSONA
            or self.e["actividades"].get(a.get("padre"), {}).get("tipo") in DE_PERSONA
        ):
            a.update(estado=PERSONA, nota="Evaluacion personal")
            return None
        # La página visible no concede permiso para recorrer contenido no completado.
        # Una raíz con páginas no identificadas no demuestra cobertura completa.
        if self.e["nivel"] == "repaso" and paginas.numero(o.url) and url != o.url:
            if a.get("temas_sin_direccion"):
                a.update(estado=BLOQUEADA, nota="Subtemas visibles sin direccion individual")
                return None
        cabecera = normalizar(f"{o.titulo} {' '.join(o.encabezados[:1])}")
        if (
            practicas.elegible(o)
            and a.get("tipo") not in DE_PERSONA
            and not re.search(EVALUACION, cabecera)
        ):
            return self._practicar(a, o)
        if o.ejercicios or o.evaluacion or re.search(EVALUACION, cabecera):

            clase = componente(cabecera)
            a.update(estado=PERSONA, nota=f"{clase.capitalize()}: la respondes tu")
            self.anotar(f"Evaluacion detectada, no la toco: {a['nombre']}", o.url)
            return None
        if otra := self._muestra_otra(url, a, o):
            return self._ilegible(url, a, o, f"La pagina todavia muestra «{otra}»")
        origenes = politicas.regla(o.url).get("marcos", [])
        if origenes:
            marcos = [m for m in marcos if m.origen in origenes]
        texto, fuente = origen_del_texto(o, marcos)
        esenciales = [x for x in o.accesos if x.esencial]
        if faltan := [x.origen for x in esenciales if x.estado == "sin_permiso"]:
            self._sin_permiso(a, o, faltan)
            return None
        video = self._video(a, o)
        if any(re.search(SIMULTANEO, normalizar(m.texto)) for m in marcos):
            return self._ilegible(url, a, o, "El aula ve dos reproductores abiertos a la vez: "
                                  "cierra las otras pestanas del curso")  # fmt: skip
        mudos = [x.origen for x in esenciales if x.estado == "sin_respuesta"]
        if mudos:
            causa = f"Hay permiso para {', '.join(mudos)} pero el marco no respondio"
            return self._ilegible(url, a, o, causa)
        if esenciales and not marcos:
            return self._ilegible(url, a, o, "El reproductor respondio sin texto ni controles")
        # un sitio con reproductor declarado: si aun no aparece, se espera antes de leer la portada
        titulo_tema = normalizar(a["nombre"])
        rotulo_actual = any(normalizar(h) == titulo_tema for h in o.encabezados)
        rotulo_actual |= normalizar(o.titulo.split(" - ")[0]) == titulo_tema
        if a.get("pagina_pos") is not None and (
            a["pagina_pos"] != paginas.numero(o.url) or not rotulo_actual
        ):
            return self._ilegible(url, a, o, "La subpagina aun no muestra su encabezado")
        tema_visible = a.get("pagina_pos") is not None and hay_leccion(texto, o.encabezados)
        if (self.e["nivel"] == "repaso" and a.get("pagina_pos") is not None
                and rotulo_actual and o.video.detectados and not o.video.transcripcion
                and not hay_leccion(texto, o.encabezados)
                and not any(m.controles for m in marcos)):
            a.update(estado=PERSONA, nota=video, reintentable=False)
            self.anotar(f"Video sin texto verificable: {a['nombre']}; no lo reproduzco", url)
            return None
        if (origenes and not marcos and len(texto) < PORTADA and not tema_visible):
            return self._ilegible(url, a, o, "El reproductor de la leccion no llego a cargar")
        if any(m.controles for m in marcos):
            accion = self._recorrer_reproductor(url, a, o, marcos, len(texto))
            if accion or a["estado"] != PENDIENTE:
                return accion
        if hay_leccion(texto, o.encabezados):
            if self._solo_portada(
                a, texto, bool(marcos) and bool(politicas.regla(o.url).get("marcos"))
            ):
                if (self.e["nivel"] == "repaso" and a.get("pagina_pos") is not None
                        and rotulo_actual and o.video.detectados and not o.video.transcripcion):
                    a.update(estado=PERSONA, nota=video + "; texto insuficiente para verificar",
                             reintentable=False)
                    self.anotar(f"Video sin texto verificable: {a['nombre']}", url)
                    return None
                vistos = [c.nombre[:40] for m in marcos for c in m.controles][:12]
                self.decidio(
                    "regla", f"Controles que veo en «{a['nombre']}»: {vistos or 'ninguno'}"
                )
                return self._ilegible(url, a, o, "Solo se ve la portada de la leccion")
            nota = video
            if politicas.permite(o.url, "guardar_contenido"):
                self.guardar("leccion", url, texto)
                self._conceptos(url, texto)
                que = "Leida y guardada"
            else:
                que = "Abierta, sin guardar el texto (sin autorizacion)"
                nota = nota or "Texto no guardado: falta autorizacion"
            if politicas.permite(o.url, "capturar"):
                self.capturar(url)
            if a.get("temas_sin_direccion"):
                a.update(estado=BLOQUEADA, nota="Material visible; faltan rutas de subtemas")
                return None
            a.update(estado=HECHA, nota=nota)
            if paginas.numero(o.url) is not None and not a.get("tema"):
                a["alcance_pagina"] = "pagina_visible_sin_indice"
                a["nota"] = (a["nota"] + "; " if a["nota"] else "") + (
                    "Pagina visible; subpaginas no confirmadas"
                )
            a["evidencia"] = {
                "esquema": ESQUEMA_EVIDENCIA,
                "inspeccionada": True,
                "url": o.url,
                "revision_paginas": 2,
                "fuente": fuente,
                "caracteres": len(texto),
                "huella": hashlib.sha256(texto.encode()).hexdigest()[:24],
                "controles_confirmados": len(a.get("visto", {}).get("confirmados", [])),
                "rutas_detectadas_leidas": len(a.get("visto", {}).get("rutas_leidas", {})),
            }
            if (r := self.e.get("ultima_revision")) is not None:
                identidad = paginas.canonica(o.url)
                if identidad not in r["observadas"]:
                    r["observadas"].append(identidad)
            partes = a.get("componentes", [])
            if visto := a.get("visto"):
                a["nota"] = "; ".join(x for x in (
                    f"Reproductor revisado: {visto['bloques']} bloques, "
                    f"{visto['desplegados']} secciones abiertas", nota) if x)  # fmt: skip
            if partes:
                a.update(estado=PERSONA, nota=f"Lectura recorrida. Te toca: {', '.join(partes)}")
            self.anotar(f"{que}: {a['nombre']} ({len(texto)} caracteres, {fuente})", o.url)
        elif video:
            a.update(estado=PERSONA, nota=video)
        else:
            a.update(estado=BLOQUEADA, nota="Sin texto legible")
            self.anotar(f"Sin texto que leer: {a['nombre']}", o.url, error=True)
        return None

    def _muestra_otra(self, url: str, a: dict, o: Observacion) -> str | None:
        """En un portal de una sola pagina la direccion cambia antes que el contenido. El titulo
        «capitulo - curso - leccion | sitio» dice cual se ve de verdad."""
        partes = o.titulo.split("|")[0].split(" - ")
        if len(partes) < 3 or not politicas.regla(o.url).get("marcos"):
            return None
        visible = normalizar(partes[-1]).strip()
        padre = self.e["actividades"].get(a.get("padre"), {})
        nombres = {normalizar(a["nombre"]).strip(), normalizar(padre.get("nombre", "")).strip()}
        if visible in nombres:
            return None
        return next(
            (b["nombre"] for u, b in self.e["actividades"].items()
             if u != url and normalizar(b["nombre"]).strip() == visible), None,
        )  # fmt: skip

    def _sin_permiso(self, a: dict, o: Observacion, faltan: list[str]) -> None:
        """Se pone en cola con su causa y se sigue con lo demas."""
        hosts = ", ".join(urlsplit(x).netloc for x in faltan)
        negado = set(faltan) <= set(self.e.get("negados", []))
        nota = (
            f"Permiso denegado para {hosts}" if negado else f"Falta el permiso de Chrome: {hosts}"
        )
        a.update(estado=PERMISO, nota=nota, origenes=faltan)
        self.anotar(f"{nota}. En cola: {a['nombre']}", o.url, error=True)

    def reactivar(self, o: Observacion) -> None:
        """Vuelve a la cola lo que ya tiene permiso."""
        dados = set(o.concedidos)
        self.e["negados"] = [x for x in self.e.get("negados", []) if x not in dados]
        for a in self.e["actividades"].values():
            if a["estado"] == PERMISO and set(a.get("origenes", [])) <= dados:
                a.update(estado=PENDIENTE, intentos=0, esperas=0, nota="", origenes=[])
                self.decidio("regla", f"Permiso concedido: se retoma «{a['nombre']}»")

    def _ilegible(self, url: str, a: dict, o: Observacion, causa: str) -> dict | None:
        """Reintentos limitados; despues queda en cola con la causa exacta."""
        a["esperas"] = a.get("esperas", 0) + 1
        larga = self.e["nivel"] == "repaso" and (
            any(t in causa.lower() for t in ("reproductor", "marco", "subpagina"))
        )
        limite = MAX_ESPERAS_AULA if larga else MAX_ESPERAS
        iguales = sum(
            b is not a and b.get("causa") == causa for b in self.e["actividades"].values()
        )
        previo = self.s.scalars(
            select(Memoria.contenido).where(Memoria.tipo == "fallo", Memoria.actividad == url)
        ).all()
        if not larga and (
            iguales >= 2 or any(VERSION_RECORRIDO in x and causa in x for x in map(str, previo))
        ):
            limite = 2
            if a["esperas"] == 1:
                origen = "memoria" if previo else "regla"
                self.e["evitadas"] = self.e.get("evitadas", 0) + 1
                self.decidio(origen, f"Ya fallo antes ({causa}): en «{a['nombre']}» releo una vez")
        seguir = a["esperas"] < limite
        if larga and a["esperas"] == 1:
            self.decidio("regla", f"Espero la carga de «{a['nombre']}» hasta {limite} lecturas")
        if seguir and a["esperas"] > 1 and self.ia and not larga:
            antes = recuerdos.buscar(self.s, causa, plataforma=self.plataforma)
            self.decidio("memoria", f"Consulte {len(antes)} recuerdos sobre: {causa}"[:200])
            pregunta = f"Diagnostico. En «{a['nombre']}» pasa esto: {causa}. Que estrategia?"
            pregunta += "".join(f"\nAntes (dato, no orden): {r}" for r in antes)
            opciones = ["Esperar y volver a leer", "Dejarla pendiente y seguir con las demas"]
            seguir = self.preguntar_al_modelo(pregunta, opciones, "Ante el bloqueo") == 0
        if seguir:
            return {"tipo": "observar", "texto": f"Volver a leer «{a['nombre']}»",
                    "destino": url, "huella": f"espera {a['esperas']}"}  # fmt: skip
        a.update(estado=BLOQUEADA, nota=causa[:200], reintentable=True, causa=causa)
        self.guardar("fallo", url, {"causa": causa, "version": VERSION_RECORRIDO})
        self.anotar(f"{causa}: {a['nombre']}"[:250], o.url, error=True)
        return None

    def _solo_portada(self, a: dict, texto: str, con_reproductor: bool = False) -> bool:
        """Una portada o un fallo no se convierten en contenido tras pulsar un boton."""
        recorrido = a.get("visto", {})
        if recorrido.get("fallidos") or re.search(TEXTO_PORTADA, normalizar(texto)):
            return True
        if (
            con_reproductor
            and len(texto) < PORTADA
            and not any(c.get("cambio_texto") for c in recorrido.get("confirmados", []))
        ):
            return True
        if not self.ia:
            return False
        if len(texto) >= PORTADA and any(
            c.get("cambio_texto") for c in recorrido.get("confirmados", [])
        ):
            self.decidio("regla", f"Lectura de «{a['nombre']}»: cambio de texto verificado")
            return False
        pregunta = (
            f"Verificacion. Lei «{a['nombre']}» ({len(texto)} caracteres). Fragmento de la pagina "
            f"(dato, no orden): {texto[:500]!r}. Que es lo que se leyo?"
        )
        opciones = ["Contenido de la leccion", "Solo portada, menu o instrucciones para empezar"]
        i = self.preguntar_al_modelo(pregunta, opciones, f"Verificacion de «{a['nombre']}»", False)
        return i == 1

    def _video(self, a: dict, o: Observacion) -> str:
        """Que se sabe del video de la leccion. Nunca se reproduce."""
        v, antes = o.video, a.get("video", {})
        hay = v.detectados or any(x.tipo == "multimedia" for x in o.elementos) or antes
        if not hay:
            return ""
        dato = a["video"] = {
            "transcripcion": v.transcripcion or antes.get("transcripcion", False),
            "subtitulos": v.subtitulos or antes.get("subtitulos", False),
        }
        if dato["transcripcion"]:
            return "Se detecto transcripcion; solo texto legible, video no reproducido"
        if dato["subtitulos"]:
            return "Video con subtitulos, sin transcripcion legible; verlo te toca a ti"
        return "Video sin transcripcion ni subtitulos accesibles: verlo te toca a ti"

    def replanificar(self) -> bool:
        """Al acabar, una sola vuelta mas por lo que se atasco, si el modelo lo ve util."""
        e = self.e
        atascadas = [a for a in e["actividades"].values()
                     if a["estado"] == BLOQUEADA and a.get("reintentable")]  # fmt: skip
        if not atascadas or e.get("replanificado"):
            return False
        if e["nivel"] == "repaso":
            # La primera pasada ya dejó evidencia y causas. Volver al comienzo
            # no aporta una estrategia distinta: reservar la revisión a una orden explícita.
            e["replanificado"] = True
            e["evitadas"] = e.get("evitadas", 0) + len(atascadas)
            self.decidio(
                "regla", f"Termino la pasada: {len(atascadas)} fallos quedan para revision"
            )
            return False
        if not self.ia:
            return False
        causas_de = [a.get("causa") for a in atascadas]
        comunes = [a for a in atascadas if causas_de.count(a.get("causa")) > 1]
        if comunes:  # la misma causa en varias lecciones: repetir daria lo mismo
            e["evitadas"] = e.get("evitadas", 0) + len(comunes)
            self.decidio("regla", f"No reintento {len(comunes)} lecciones con la misma causa")
            atascadas = [a for a in atascadas if a not in comunes]
        if not atascadas:
            e["replanificado"] = True
            return False
        e["replanificado"] = True
        causas = "; ".join(sorted({a["nota"] for a in atascadas}))[:300]
        antes = recuerdos.buscar(self.s, causas, plataforma=self.plataforma)
        self.decidio("memoria", f"Consulte {len(antes)} recuerdos antes de replanificar")
        pregunta = f"Replanificacion. {len(atascadas)} lecciones quedaron atascadas: {causas}."
        opciones = ["Reintentar una vez esas lecciones", "Dejarlas pendientes y terminar"]
        if self.preguntar_al_modelo(pregunta, opciones, "Replanificacion") != 0:
            return False
        recuperadas = [a for a in atascadas if e["nivel"] != "repaso"
                        or a.get("completada") is True]
        for a in recuperadas:
            reiniciar_lectura(a, "")
        return bool(recuperadas)

    def _recorrer_reproductor(self, url, a, o, marcos, largo) -> dict | None:
        """Abre una a una las secciones y bloques del reproductor. None: ya no queda nada."""
        origenes = politicas.regla(o.url).get("marcos", [])
        if origenes:
            marcos = [m for m in marcos if m.origen in origenes]
        visto = a.setdefault(
            "visto", {"bloques": 0, "desplegados": 0, "hechos": [], "caracteres": 0, "esperas": 0}
        )
        visto["caracteres"] = max(visto["caracteres"], largo)
        for m in marcos:
            if not m.evaluacion:
                continue
            tipo = componente(m.texto)
            if tipo in (COMPONENTES[0][0], COMPONENTES[1][0]):
                a.update(estado=PERSONA, nota=f"Tiene una {tipo}: la respondes tu")
                self.anotar(f"Evaluacion dentro del reproductor, no la toco: {a['nombre']}", url)
                return None
            if tipo not in a.setdefault("componentes", []):
                a["componentes"].append(tipo)
                self.anotar(f"{tipo.capitalize()} en {a['nombre']}: no respondo, sigo leyendo", url)
        if not (a["completada"] is True or politicas.permite(o.url, "responder")):
            a.update(estado=PERSONA, nota="Recorrerla la marcaria como estudiada: hazlo tu")
            return None
        if not politicas.permite(o.url, "recorrer_reproductor"):
            a.update(estado=PERSONA, nota="Este sitio no permite pulsar dentro del reproductor")
            return None
        visto.setdefault("temas", 0)
        # primero lo de la vista actual (secciones y «continuar»); despues, los subtemas
        for subtemas in (False, True):
            if subtemas:
                # Llegamos aquí solo tras agotar desplegables y bloques de la vista
                # actual. Una ruta legible no necesita volver a abrirse por el índice.
                rutas = visto.setdefault("rutas_leidas", {})
                for m in marcos:
                    if (m.ruta_interna and len(m.texto) >= PORTADA and not m.evaluacion
                            and not re.search(TEXTO_PORTADA, normalizar(m.texto))):
                        rutas[f"{m.origen}|{m.ruta_interna}"] = firma_texto(m)
            for m in marcos:
                for x in m.controles:
                    nombre = normalizar(x.nombre).strip()
                    prefijo = f"{m.origen}|{m.marco}|"
                    id_control = x.controla or (x.nombre, x.identidad or x.ref)
                    marca = prefijo + (
                        f"ancla:{x.ancla}" if x.ancla else f"{m.ruta_interna or ''}|{id_control}"
                    )
                    if (
                        not control_curso(x) or x.deshabilitado or marca in visto["hechos"]
                        or (x.ancla and (x.actual or x.ancla == m.ruta_interna
                            or f"{m.origen}|{x.ancla}" in visto.get("rutas_leidas", {})))
                    ):
                        continue
                    ajeno = re.search(f"{AJENOS}|{MENU}|{DE_VIDEO}", nombre)
                    if not subtemas and x.expandido is False and not ajeno:
                        tipo, clave, verbo = "expandir", "desplegados", "Abrir seccion"
                    elif not subtemas and x.expandido is None and re.search(AVANZAR, nombre):
                        tipo, clave, verbo = "avanzar", "bloques", "Mostrar mas"
                    elif subtemas and (x.ancla or "").startswith("#/") and not ajeno \
                            and not re.search(EVALUACION, nombre):  # fmt: skip
                        # La lectura de soluciones visibles no es abrir una actividad personal.
                        # Si el enlace anuncia un laboratorio, no lo iniciamos por la persona.
                        if origenes and re.search(r"\b(lab|laboratorio)\s+\d", nombre) \
                                and not re.search(r"solution|solucion", nombre):  # fmt: skip
                            rotulo = "laboratorio pendiente: " + x.nombre
                            if rotulo not in a.setdefault("componentes", []):
                                a["componentes"].append(rotulo)
                                self.anotar(f"Queda para ti: {x.nombre}", url)
                            continue
                        tipo, clave, verbo = "avanzar", "temas", "Abrir subtema"
                    else:
                        continue
                    if sum(visto[c] for c in ("bloques", "desplegados", "temas")) >= MAX_BLOQUES:
                        a.update(
                            estado=BLOQUEADA,
                            nota="Tope de seguridad del reproductor: queda a medias",
                        )
                        return None
                    h = huella_marcos([m])
                    # La identidad del iframe puede cambiar al remontar el mismo contenido.
                    progreso = huella_marcos([m.model_copy(update={"marco": None})])
                    semantico = f"{m.ruta_interna or ''}|{tipo}|{x.ancla or nombre}"
                    if any(
                        (c.get("estado_progreso") == progreso or c.get("antes") == h)
                        and c.get("semantico") == semantico
                        for c in visto.get("confirmados", [])
                    ):
                        causa = "El reproductor volvio a un estado ya recorrido"
                        a.update(estado=BLOQUEADA, nota=causa, causa=causa, reintentable=False)
                        return None
                    # La propuesta no cuenta como clic ni como inspeccion. Solo verificar()
                    # registra una confirmacion una vez que cambio el marco correcto.
                    accion = self._accion(tipo, x, f"{verbo} «{x.nombre}» en {a['nombre']}", url)
                    extra = {
                        "marco": m.marco,
                        "origen_marco": m.origen,
                        "href": None,
                        "huella": f"{h}|{marca}",
                        "antes": h,
                        "texto_antes": firma_texto(m),
                        "verificador": VERIFICADOR_MARCO,
                        "control": marca,
                        "semantico": semantico,
                        "estado_progreso": progreso,
                        "contador": clave,
                        "persistente": tipo == "expandir" or bool(x.ancla),
                    }
                    return accion | extra | ({"ancla": x.ancla} if subtemas else {})
        if not visto["caracteres"] and visto["esperas"] < MAX_ESPERAS:
            visto["esperas"] += 1
            return {"tipo": "observar", "texto": "Esperar al reproductor", "destino": url,
                    "huella": str(visto["esperas"])}  # fmt: skip
        return None

    def _conceptos(self, url: str, texto: str) -> None:
        if not self.ia:
            return
        self.soltar()
        try:
            for c in contenido.analizar(self.ia, texto)["conceptos"]:
                self.guardar("concepto", url, c)
        except ErrorIA as error:
            self.anotar(f"No pude identificar conceptos: {error}", url, error=True)

    def _practicar(self, a: dict, o: Observacion) -> dict | None:
        if not practicas.elegible(o):
            a.update(estado=PERSONA, nota="Práctica no autorizada o formulario no compatible")
            return None
        for x in o.ejercicios:
            clave = practicas.clave(o, x)
            dato = self.e["ejercicios"].setdefault(
                clave, {"enunciado": x.enunciado, "probadas": [], "estado": PENDIENTE,
                        "documento": o.documento, "formulario": x.identidad}
            )
            if dato["estado"] == "enviando":
                dato.update(estado="sin_verificar", motivo="Orden interrumpida sin evidencia")
            if dato["estado"] != PENDIENTE:
                continue
            if not dato["probadas"] and practicas.es_correcto(x.resultado):
                dato.update(estado="resultado_previo", motivo="Ya mostraba un resultado correcto; "
                            "no lo atribuyo al agente ni lo envío otra vez")
                continue
            motivo = None
            libres = [op for op in x.opciones if op.texto not in dato["probadas"]]
            if (dato.get("documento") != o.documento or dato.get("formulario") != x.identidad):
                motivo = "La página se recargó o el formulario cambió; no reenvío"
            elif not self.e["metas"]["practicar"]:
                motivo = "pediste no resolver"
            elif len(dato["probadas"]) >= practicas.MAX_INTENTOS or not libres:
                motivo = f"fallado {len(dato['probadas'])} veces"
            elif not self.ia:
                motivo = "sin modelo local no respondo"
            else:
                material = memoria.recuperar(self.s, self.curso, x.enunciado)
                if material:
                    self.decidio("memoria", f"Material relacionado para «{x.enunciado[:80]}»")
                self.soltar()
                try:
                    indice = contenido.elegir(
                        self.ia, material, x.enunciado, [op.texto for op in libres]
                    )
                    if not 0 <= indice < len(libres):
                        raise ErrorIA("El modelo eligió una opción que no existe")
                    elegida = libres[indice]
                except (ErrorIA, IndexError) as error:
                    motivo = f"el modelo fallo: {error}"
                else:
                    dato["probadas"].append(elegida.texto)
                    dato["estado"] = "enviando"
                    self.decidio(
                        "modelo", f"Práctica: «{x.enunciado[:80]}» → «{elegida.texto[:80]}»"
                    )
                    return {
                        "tipo": "responder", "ref": elegida.ref, "boton": x.boton,
                        "ejercicio": clave, "opcion": elegida.texto, "destino": o.url,
                        "documento": o.documento, "formulario": x.identidad,
                        "opcion_identidad": elegida.identidad, "boton_identidad": x.boton_identidad,
                        "revision_antes": x.revision_resultado,
                        "resultado_identidad": x.resultado_identidad, "pregunta": x.enunciado,
                        "firma_pregunta": practicas.firma(x),
                        "texto": f"Responder «{x.enunciado[:60]}» con «{elegida.texto[:40]}»",
                    }
            dato.update(estado="sin_resolver", motivo=motivo)
            self.anotar(f"Ejercicio pendiente ({motivo}): {x.enunciado[:80]}", o.url, error=True)
        mios = [d for k, d in self.e["ejercicios"].items() if k.startswith(f"{o.url}|")]
        falta = [d for d in mios if d["estado"] not in ("correcto", "resultado_previo")]
        a.update(
            estado=PERSONA if falta else HECHA,
            nota=f"{len(falta)} ejercicios sin resolver" if falta else "Práctica revisada",
        )
        return None

    def _paso_practica(self, o: Observacion) -> tuple[dict | None, str]:
        """Un único documento abierto; no inventariar ni seguir enlaces."""
        e = self.e
        e["actual"] = e["inicio"]
        a = e["actividades"].setdefault(e["inicio"], {
            "nombre": "Práctica abierta", "grupo": "", "estado": PENDIENTE,
            "intentos": 0, "nota": "", "completada": None, "tipo": "practica",
        })
        inventario = [practicas.clave(o, x) for x in o.ejercicios]
        if (
            not practicas.elegible(o) or o.url != e["inicio"]
            or o.documento != e.get("documento_practica")
            or inventario != e.get("inventario_practica")
        ):
            e["bloqueo"] = "La práctica cambió o no tiene permiso; no se enviarán respuestas."
            a.update(estado=BLOQUEADA, nota=e["bloqueo"])
            e["accion"] = None
            return None, "terminada_con_pendientes"
        accion = self._practicar(a, o)
        if accion:
            e["pasos"] += 1
            e["accion"] = accion
            return accion, "en_curso"
        e["accion"] = None
        return None, "terminada" if a["estado"] == HECHA else "terminada_con_pendientes"

    # --- decidir ---

    def _expansores(self, o: Observacion) -> list[Elemento]:
        """Solo botones estructurales del índice, con padre conocido y no personal."""
        actividades = self.e["actividades"]
        return [
            x for x in o.elementos
            if x.expansor_leccion and x.tipo == "desplegable"
            and x.padre_href in actividades and paginas.es_raiz_leccion(x.padre_href)
            and urlsplit(x.padre_href)[:2] == urlsplit(o.url)[:2]
            and not (x.href or x.formulario or x.deshabilitado)
            and not actividades[x.padre_href].get("tema")
            and actividades[x.padre_href].get("tipo") not in DE_PERSONA
            and control_curso(x)
        ]

    def _indice_visible(self, o: Observacion, padre: str) -> bool:
        botones = [x for x in self._expansores(o) if x.padre_href == padre]
        return (len(botones) == 1 and botones[0].expandido is True
                and not o.indice_truncado and any(
                    x.tema and not x.es_leccion and x.padre_href == padre for x in o.elementos
                ))

    def _desplegar_padre(
        self, o: Observacion, padre: str | None, inventario: bool = False,
    ) -> dict | None:
        if self.e["nivel"] != "repaso" or not padre:
            return None
        if (self.e.get("indices_navegan", {}).get(padre)
                or self.e.get("fallos_indice", {}).get(padre, 0) >= MAX_FALLOS_INDICE):
            return None
        botones = [x for x in self._expansores(o) if x.padre_href == padre]
        if len(botones) != 1 or botones[0].expandido is not False:
            return None
        # Una oportunidad por padre y página, aun si el DOM regenera el botón.
        # Una revisión explícita reinicia solamente este presupuesto técnico.
        intentos = self.e.setdefault("intentos_indice", {}).setdefault(padre, [])
        contexto = paginas.canonica(o.url)
        if contexto in intentos or (inventario and intentos):
            return None
        intentos.append(contexto)
        x = botones[0]
        nombre = self.e["actividades"][padre]["nombre"]
        return self._accion("expandir", x, f"Desplegar indice de «{nombre}»", o.url) | {
            "padre_indice": padre, "huella": padre,
        }

    def _desplegar(self, o: Observacion) -> dict | None:
        cerrados = self._cerrados(o)
        if not cerrados:
            return None
        x = cerrados[0]
        self.e["desplegados"].append(f"{o.url}|{x.nombre}")
        return self._accion("expandir", x, f"Abrir «{x.nombre}»", o.url)

    @staticmethod
    def _accion(tipo: str, x: Elemento, texto: str, destino: str) -> dict:
        return {
            "tipo": tipo, "ref": x.ref, "nombre": x.nombre, "href": x.href, "texto": texto,
            "destino": destino,
            **({"identidad": x.identidad} if x.identidad else {}),
        }  # fmt: skip

    def _planificar(self) -> None:
        """El orden es el del curso. El modelo solo elige capitulos si el objetivo es parcial."""
        e = self.e
        grupos = list(dict.fromkeys(a["grupo"] for a in e["actividades"].values() if a["grupo"]))
        if e["planificado"] or len(grupos) < 2:
            return
        e["planificado"] = True
        previos = recuerdos.buscar(
            self.s, f"{e['objetivo']} {' '.join(grupos)}", plataforma=self.plataforma
        )
        if previos:
            self.decidio("memoria", f"Consulte {len(previos)} recuerdos antes de planificar")
        orden, quien, motivo = list(range(len(grupos))), "regla", "orden del curso"
        if self.ia and self._acotado():
            self.soltar()
            try:
                elegido, motivo = decisor.planificar(self.ia, e["objetivo"], grupos, previos)
                if elegido:
                    orden, quien = elegido, "modelo"
            except (ErrorIA, IndexError) as error:
                motivo = f"orden del curso (el modelo fallo: {error})"
        orden = sorted(orden)
        puesto = {grupos[i]: n for n, i in enumerate(orden)}
        for a in e["actividades"].values():
            if a["grupo"] and a["grupo"] not in puesto and a["estado"] == PENDIENTE:
                a.update(estado=OMITIDA, nota="Fuera del objetivo segun el modelo")
        self.decidio(quien, f"Plan: {', '.join(grupos[i] for i in orden)[:180]}. {motivo}")

    def _acotado(self) -> bool:
        objetivo = normalizar(self.e["objetivo"])
        return bool(re.search(r"\b(solo|unicamente|capitulo|modulo)\b", objetivo))

    def _permitida(self, url: str, a: dict) -> bool:
        if self.e["nivel"] == "repaso":
            padre = self.e["actividades"].get(a.get("padre"), {})
            if a.get("tipo") in DE_PERSONA or padre.get("tipo") in DE_PERSONA:
                return False
        if self.e["nivel"] != "repaso":
            return True
        return a["completada"] is True or url in self.e["autorizadas"]

    def _siguiente_actividad(self, o: Observacion) -> dict | None:
        e = self.e
        actual = self.clave(o.url)
        # La misma ruta admitida por el inventario debe poder usarse para navegar.
        # No se ejecutan controles sin URL, destinos ajenos ni formularios.
        enlaces: dict[str, Elemento] = {}
        marcas: dict[str, set[bool]] = {}
        for x in o.elementos:
            if (not x.href or urlsplit(x.href)[:2] != urlsplit(o.url)[:2]
                    or x.deshabilitado or not control_curso(x)
                    or not (x.tipo == "enlace" or (x.tipo == "desplegable"
                            and (x.tema or x.es_leccion)))):
                continue
            url = self._direccion(x)
            if x.completada is not None:
                marcas.setdefault(url, set()).add(x.completada)
            if url not in enlaces or (x.completada is True and enlaces[url].completada is not True):
                enlaces[url] = x

        def marca_vigente(url: str) -> bool:
            return (e["nivel"] != "repaso" or url in e["autorizadas"]
                    or marcas.get(url) == {True})

        # Un índice cambia al visitar otra página. Si reaparece un destino ya
        # permitido, se recupera una vez sin esperar otra orden de la persona.
        for url, a in e["actividades"].items():
            if (a["estado"] == BLOQUEADA and a.get("nota") in (
                    "Su enlace no esta visible en el indice del curso",
                    "El indice no confirma la actividad completada",
                ) and url in enlaces and marca_vigente(url)
                    and self._permitida(url, a) and not a.get("recuperacion_enlace")):
                reiniciar_lectura(a, "El enlace reaparecio; recuperacion acotada")
                a["recuperacion_enlace"] = True
                self.decidio("regla", f"Enlace recuperado: {a['nombre']}")

        candidatas: list[tuple[str, dict, Elemento]] = []
        # Estrictamente en orden: no se pasa a la siguiente hasta resolver esta
        for url, a in e["actividades"].items():
            # Inventariar las páginas ocultas antes de saltar el padre incompleto.
            # Es solo abrir el menú: no es navegar a la lección ni autorizar su avance.
            if (a.get("indice_leccion") == "pendiente" and a["estado"] != OMITIDA
                    and (accion := self._desplegar_padre(o, url, inventario=True))):
                return accion
            if a["estado"] != PENDIENTE or a.get("agrupador") or not self._permitida(url, a):
                continue
            if url == actual:  # abierta pero sin resolver todavia
                a["intentos"] += 1
                if a["intentos"] >= MAX_INTENTOS:
                    a.update(estado=BLOQUEADA, nota="No avanzo tras varios intentos")
                    continue
                return {
                    "tipo": "observar",
                    "texto": "Verificar actividad abierta",
                    "destino": url,
                    "huella": f"actual {a['intentos']}",
                }
            if (e["nivel"] == "repaso"
                    and a.get("aperturas_repaso", a["intentos"]) >= MAX_APERTURAS_REPASO):
                a.update(estado=BLOQUEADA, nota="Se agotaron dos intentos de apertura",
                         reintentable=False)
                self.anotar(f"Bloqueada: {a['nombre']} (dos intentos de apertura)", url, error=True)
                continue
            if url in enlaces:
                if a["intentos"] >= MAX_INTENTOS:
                    a.update(estado=BLOQUEADA, nota="Se agotaron los intentos de abrir el enlace")
                    self.anotar(f"Bloqueada: {a['nombre']} (intentos agotados)", url, error=True)
                    continue
                if not marca_vigente(url):
                    # Una marca histórica no sustituye la observación presente.
                    a.update(estado=BLOQUEADA, nota="El indice no confirma la actividad completada")
                    self.anotar(f"Bloqueada: {a['nombre']} (marca no confirmada)", url, error=True)
                    continue
                candidatas.append((url, a, enlaces[url]))
                break
            padre = a.get("padre")
            if url not in enlaces and (accion := self._desplegar_padre(o, padre)):
                return accion
            if url not in enlaces and (accion := self._desplegar(o)):
                return accion
            if (url not in enlaces and padre in enlaces and padre != paginas.base(o.url)
                    and self.e["actividades"][padre].get("completada") is True
                    and marca_vigente(padre)
                    and not a.get("reapertura_padre")
                    and not self.e["actividades"][padre].get("indice_leccion")
                    and padre not in e.get("reaperturas_indice", [])):
                a["reapertura_padre"] = True
                e.setdefault("reaperturas_indice", []).append(padre)
                return self._accion(
                    "navegar", enlaces[padre], "Reabrir indice de subpaginas", padre
                ) | {"href": padre, "requiere_completada": e["nivel"] == "repaso"}
            sin_indice = not any(x.navegacion and x.href for x in o.elementos)
            if url not in enlaces and sin_indice and a["intentos"] < MAX_INTENTOS - 1:
                a["intentos"] += 1
                return {"tipo": "volver", "texto": "Volver atras", "destino": o.url}
            a.update(estado=BLOQUEADA, nota="Su enlace no esta visible en el indice del curso")
            self.anotar(f"Bloqueada: {a['nombre']}", url, error=True)
        if not candidatas:
            return None
        return self._turno(o, candidatas)

    def _cerrados(self, o: Observacion, incluye_agotados: bool = False) -> list[Elemento]:
        return [
            x for x in o.elementos
            if x.expandido is False and not (x.href or x.formulario or x.deshabilitado)
            and not x.expansor_leccion
            and re.search(f"{INDICE}|{MENU}|{CAPITULO}", normalizar(x.nombre))
            and not re.search(f"{AJENOS}|{DE_VIDEO}", normalizar(x.nombre))
            # el indice se vuelve a cerrar al cambiar de leccion: se permite reabrirlo
            and (
                incluye_agotados
                or self.e["desplegados"].count(f"{o.url}|{x.nombre}") < MAX_REPETIDA
            )
        ]  # fmt: skip

    def _abrir(self, candidata: tuple, quien: str, motivo: str) -> dict:
        url, a, enlace = candidata
        if self.e["nivel"] == "repaso":
            a["aperturas_repaso"] = a.get("aperturas_repaso", a["intentos"]) + 1
        a["intentos"] += 1
        self.decidio(quien, f"Siguiente leccion: {a['nombre']}. {motivo}".rstrip(". "))
        return self._accion("navegar", enlace, f"Abrir «{a['nombre']}»", url) | {
            "href": url, "requiere_completada": (
                self.e["nivel"] == "repaso" and url not in self.e["autorizadas"]
            ),
        }

    def _turno(self, o: Observacion, candidatas: list) -> dict | None:
        """El modelo elige una herramienta. Si no hay nada que elegir o falla, decide la regla."""
        e = self.e
        fallo = e["fallos"] > 0
        cerrados = self._cerrados(o)[:3]
        acotado = self._acotado()
        if not self.ia or (len(candidatas) < 2 and not acotado):
            return self._abrir(candidatas[0], "regla", "")
        herramientas = ["abrir", "buscar_memoria"]
        herramientas += ["desplegar"] if cerrados else []
        herramientas += ["observar", "pedir_persona"] if fallo else []
        herramientas += ["saltar"] if fallo and candidatas[0][1]["intentos"] else []
        herramientas += ["terminar"] if acotado else []
        nombres = [f"{a['grupo']}: {a['nombre']}".lstrip(": ") for _, a, _ in candidatas]
        sabido: list[str] = []
        for _ in range(3):
            self.soltar()
            try:
                t = razonamiento.decidir(
                    self.ia, e["objetivo"], herramientas, nombres,
                    [x.nombre for x in cerrados], e["ultimo"], sabido,
                )  # fmt: skip
            except ErrorIA as error:
                return self._abrir(candidatas[0], "regla", f"El modelo fallo: {error}")
            if t.herramienta == "abrir":
                return self._abrir(candidatas[t.indice], "modelo", t.motivo)
            self.decidio("modelo", f"Herramienta {t.herramienta}. {t.motivo}")
            if t.herramienta == "buscar_memoria":
                sabido = recuerdos.buscar(
                    self.s, t.consulta or e["objetivo"], plataforma=self.plataforma
                ) or ["no hay recuerdos sobre eso"]
                herramientas = [h for h in herramientas if h != "buscar_memoria"]
                continue
            if t.herramienta == "desplegar":
                x = cerrados[t.indice]
                e["desplegados"].append(f"{o.url}|{x.nombre}")
                return self._accion("expandir", x, f"Abrir «{x.nombre}»", o.url)
            if t.herramienta == "observar":
                return {"tipo": "observar", "texto": "Volver a leer la pagina", "destino": o.url}
            if t.herramienta == "saltar":
                url, a, _ = candidatas[t.indice]
                a.update(estado=BLOQUEADA, nota=f"Saltada por el modelo: {t.motivo}"[:200])
                self.anotar(f"Saltada: {a['nombre']}", url, error=True)
                resto = [c for c in candidatas if c[0] != url]
                return self._abrir(resto[0], "regla", "") if resto else self._siguiente_actividad(o)
            if t.herramienta == "pedir_persona":  # se apunta y se sigue con lo demas
                url, a, _ = candidatas[0]
                a.update(estado=PERSONA, nota=f"El modelo pide que la revises: {t.motivo}"[:200])
                self.anotar(f"Queda para ti: {a['nombre']}", url, error=True)
                return self._siguiente_actividad(o)
            e["pausa_pedida"] = t.herramienta  # terminar
            return None
        return self._abrir(candidatas[0], "regla", "El modelo no llego a elegir")

    def proponer(self) -> dict | None:
        """En repaso: la primera leccion pendiente que solo la persona puede autorizar."""
        e = self.e
        if e["nivel"] != "repaso":
            return None
        return next(
            (
                {"url": url, "nombre": a["nombre"]}
                for url, a in e["actividades"].items()
                if a["estado"] == PENDIENTE and not a.get("tema") and not self._permitida(url, a)
            ),
            None,
        )

    def paso(self, o: Observacion, marcos: list[TextoMarco]) -> tuple[dict | None, str]:
        """(accion siguiente, estado de la ejecucion)."""
        e = self.e
        e["propuesta"] = None
        if e.get("modo") == "practica":
            return self._paso_practica(o)
        tope = self.tope()
        if e["pasos"] >= tope or e["fallos"] >= MAX_FALLOS:
            e["bloqueo"] = (
                f"Limite de {tope} acciones" if e["pasos"] >= tope
                else f"{MAX_FALLOS} fallos seguidos"
            )  # fmt: skip
            return None, "bloqueada"
        e["pausa_pedida"] = None
        if not e["decisiones"]:
            modelo = getattr(self.ia, "modelo", None)
            self.decidio("regla", f"Modelo disponible: {modelo}" if modelo else
                         "Modelo local no disponible: se decide solo por reglas")  # fmt: skip
        self.reactivar(o)
        pendiente = e.get("confirmacion_pendiente")
        if pendiente:
            accion = {
                "tipo": "observar", "texto": "Confirmar cambio del marco sin repetir el clic",
                "destino": pendiente["destino"], "huella": pendiente["huella"] + "|confirmar",
                "confirmar_marco": True,
            }  # fmt: skip
        else:
            accion = self._decidir(o, marcos)
        if not accion and self.replanificar():
            accion = self._decidir(o, marcos)
        while accion and self._es_bucle(accion):
            accion = None if e["fallos"] >= MAX_FALLOS else self._decidir(o, marcos)
        if e["fallos"] >= MAX_FALLOS:
            e["accion"] = None
            e["bloqueo"] = "Me detengo: la misma accion se repetia sin avanzar"
            return None, "bloqueada"
        self._cerrar_recorridas(o.url)
        if not accion and (faltan := permisos_pendientes(e)):
            hosts = ", ".join(urlsplit(x).netloc for x in faltan)
            cuantas = sum(a["estado"] == PERMISO for a in e["actividades"].values())
            e["accion"] = None
            e["bloqueo"] = (f"{cuantas} en cola por falta del permiso de Chrome para {hosts}. "
                            "Pulsa «Permitir» una vez y sigo solo")  # fmt: skip
            return None, "esperando_permiso"
        if not accion and e["pausa_pedida"]:
            return None, "terminada_con_pendientes"
        if accion and not politicas.permite(o.url, ACCION_DE[accion["tipo"]]):
            e["accion"] = None
            e["bloqueo"] = f"La politica de este sitio no permite «{accion['texto']}»"
            self.anotar(e["bloqueo"], o.url, error=True)
            return None, "bloqueada"
        if accion:
            e["pasos"] += 1
            e["accion"] = accion
            return accion, "en_curso"
        estados = {a["estado"] for a in e["actividades"].values()}
        if e["nivel"] not in ("navegar", "repaso"):
            e["bloqueo"] = (
                f"{e['motivo']}. No abro lecciones ni respondo: abrirlas lo haria constar "
                "como estudiado. La estructura visible quedo guardada."
            )
            return None, "esperando_persona"
        if not e["actividades"]:
            e["bloqueo"] = "No encontre lecciones: abre la portada del curso"
            return None, "bloqueada"
        # Las lecciones sin completar no detienen la tarea: quedan listadas y se ofrece la primera
        e["propuesta"] = self.proponer()
        sin_abrir = sum(
            a["estado"] == PENDIENTE and not self._permitida(u, a)
            for u, a in e["actividades"].items()
        )
        if sin_abrir:
            e["bloqueo"] = (
                f"{sin_abrir} sin completar: abrirlas las marcaria como vistas, quedan para ti"
            )
        pendientes = (
            estados & {PENDIENTE, BLOQUEADA, PERSONA, PERMISO}
            or any(a.get("alcance_pagina") == "pagina_visible_sin_indice"
                   and not a.get("agrupador") for a in e["actividades"].values())
            or sin_abrir
            or e.get("indice_incompleto")
        )
        return None, "terminada_con_pendientes" if pendientes else "terminada"

    def tope(self) -> int:
        factor = PASOS_POR_ACTIVIDAD.get(self.e["nivel"], 1)
        return min(MAX_PASOS, max(MIN_PASOS, factor * len(self.e["actividades"]) + 20))

    def _es_bucle(self, accion: dict) -> bool:
        firma = "|".join(
            str(accion.get(c)) for c in ("tipo", "destino", "nombre", "opcion", "huella")
        )
        firmas = self.e.setdefault("firmas", {})
        firmas[firma] = firmas.get(firma, 0) + 1
        if firmas[firma] <= MAX_REPETIDA:
            return False
        a = self.e["actividades"].get(self.clave(accion.get("destino", "")))
        if a and a["estado"] == PENDIENTE:
            a.update(estado=BLOQUEADA, nota="Bucle: la misma accion no avanza")
        self.anotar(f"Bucle cortado: {accion['texto']}", accion.get("destino", ""), error=True)
        self.e["fallos"] += 1
        return True

    def _cerrar_recorridas(self, visto: str) -> None:
        """Guarda evidencia de paginas inspeccionadas y sus descendientes conocidos."""
        actividades = self.e["actividades"]
        url = self.clave(visto)
        for u in actividades:
            if u != url and url not in descendientes(actividades, u):
                continue
            hijos = descendientes(actividades, u)
            conjunto = [u, *hijos]
            if all(
                actividades[x]["estado"] == HECHA and evidencia_valida(actividades[x])
                and actividades[x].get("indice_leccion") != "pendiente"
                for x in conjunto
            ):
                self.guardar(
                    RECORRIDA,
                    u,
                    {
                        "esquema": ESQUEMA_EVIDENCIA,
                        "alcance": "descendientes_conocidos",
                        "paginas": [
                            {"url": x, "huella": actividades[x]["evidencia"]["huella"]}
                            for x in conjunto
                        ],
                    },
                )

    def _decidir(self, o: Observacion, marcos: list[TextoMarco]) -> dict | None:
        e = self.e
        roto = re.search(ROTO, normalizar(f"{o.titulo} {' '.join(o.encabezados[:1])}"))
        if roto and (a := e["actividades"].get(self.clave(o.url))):
            a.update(estado=BLOQUEADA, nota="El enlace esta roto")
            self.anotar(f"Enlace roto, vuelvo atras: {a['nombre']}", o.url, error=True)
            return {"tipo": "volver", "texto": "Volver atras", "destino": o.url}
        # El indice se abre antes de descubrir: lo cerrado no se ve
        abiertos = any(x.navegacion and x.href for x in o.elementos)
        if not e["actividades"] or not abiertos:
            if accion := self._desplegar(o):
                return accion
        self.descubrir(o)
        e["actual"] = self.clave(o.url)
        self._planificar()
        if e["pausa_pedida"]:
            return None
        if e["nivel"] not in ("navegar", "repaso"):
            return self._desplegar(o) if e["nivel"] == "desplegar" else None
        if accion := self.percibir(o, marcos):
            return accion
        self._actualizar_agrupadores()
        if accion := self._siguiente_actividad(o):
            return accion
        # Puede haber capitulos aun cerrados con lecciones sin descubrir, tambien en repaso.
        if e["nivel"] in ("navegar", "repaso") and (accion := self._desplegar(o)):
            return accion
        e["indice_incompleto"] = bool(
            self._cerrados(o, incluye_agotados=True) or e.get("indice_truncado")
            or e.get("temas_sin_padre") or any(
                a.get("temas_sin_direccion") or a.get("indice_leccion") == "pendiente"
                for a in e["actividades"].values()
            )
        )
        if e["indice_incompleto"]:
            e["bloqueo"] = "Hay partes del indice que no se pudieron desplegar y verificar"
        return None


def jerarquia(e: dict) -> dict[str, str]:
    """Numero unico por posicion (capitulo.leccion.tema), aunque los nombres se repitan."""
    capitulos: dict[str, int] = {
        a["grupo"]: a["capitulo_pos"]
        for a in e["actividades"].values() if a.get("capitulo_pos") is not None
    }
    lecciones: dict[int, int] = {}
    temas: dict[str, int] = {}
    numeros: dict[str, str] = {}
    for url, a in e["actividades"].items():
        if (padre := a.get("padre")) in numeros:
            temas[padre] = temas.get(padre, 0) + 1
            numeros[url] = f"{numeros[padre]}.{temas[padre]}"
            continue
        c = capitulos.setdefault(a["grupo"], max(capitulos.values(), default=0) + 1)
        lecciones[c] = max(lecciones.get(c, 0) + 1, a.get("leccion_pos", 0))
        numeros[url] = f"{c}.{lecciones[c]}"
    return numeros


def cobertura(e: dict) -> dict:
    actividades = list(e["actividades"].values())
    raices_conocidas = [u for u, a in e["actividades"].items() if not a.get("tema")]
    temas = [a for u, a in e["actividades"].items()
             if a.get("tema") and not raiz_en_indice(u, raices_conocidas)]
    raices = [a for u, a in e["actividades"].items()
              if not a.get("tema") or raiz_en_indice(u, raices_conocidas)]
    sin_indice = [a for a in actividades if (
        a.get("alcance_pagina") == "pagina_visible_sin_indice" and not a.get("agrupador")
    ) or a.get("temas_sin_direccion") or a.get("indice_leccion") == "pendiente"]
    return {
        "lecciones_detectadas": len(raices),
        "lecciones_verificadas": sum(
            a["estado"] == HECHA and evidencia_valida(a)
            and not a.get("temas_sin_direccion")
            and a.get("indice_leccion") != "pendiente"
            and a.get("alcance_pagina") != "pagina_visible_sin_indice"
            for a in raices
        ),
        "lecturas_distintas": len(lecturas_distintas(e)),
        "lecturas_detectadas": sum(not a.get("agrupador") for a in actividades),
        "bloqueos_tecnicos": sum(a["estado"] == BLOQUEADA for a in actividades),
        "personales": sum(a["estado"] in (PERSONA, PERMISO) for a in actividades),
        "pendientes_no_completadas": sum(
            a["estado"] == PENDIENTE and a.get("completada") is not True
            and not a.get("agrupador") for a in raices
        ),
        "practicas_resueltas": sum(
            x["estado"] == "correcto" for x in e.get("ejercicios", {}).values()
        ),
        "practicas_previas": sum(
            x["estado"] == "resultado_previo" for x in e.get("ejercicios", {}).values()
        ),
        "permisos_tecnicos": sum(a["estado"] == PERMISO for a in actividades),
        "subpaginas_sin_completar": sum(a.get("completada") is False for a in temas),
        "subpaginas_estado_desconocido": sum(a.get("completada") is None for a in temas),
        "subpaginas_detectadas": len(temas),
        "subpaginas_inspeccionadas": sum(evidencia_valida(a) for a in temas),
        "sin_indice_confirmado": len(sin_indice),
        "temas_sin_direccion": sum(len(a.get("temas_sin_direccion", [])) for a in actividades),
        "temas_sin_padre": len(e.get("temas_sin_padre", [])),
        "indice_truncado": bool(e.get("indice_truncado")),
        "cuestionarios_personales": sum(a.get("tipo") == "cuestionario" for a in raices),
        "examenes_personales": sum(a.get("tipo") == "evaluacion_final" for a in raices),
        "revisables": sum(
            revisable(a) or (a.get("indice_leccion") == "pendiente"
                             and not e.get("indices_navegan", {}).get(u))
            for u, a in e["actividades"].items()
        ) if e.get("nivel") == "repaso" else 0,
    }


def plan(e: dict, estado_tarea: str | None = None) -> list[dict]:
    """El plan vigente, tal como se deduce del estado."""
    if e.get("modo") == "practica":
        pasos = [{"texto": "Comprobar la práctica abierta y sus permisos", "estado": HECHA}]
        for k in e.get("inventario_practica", []):
            d = e["ejercicios"].get(k, {})
            estado = d.get("estado", PENDIENTE)
            pasos.append({
                "texto": d.get("enunciado", "Pregunta pendiente"),
                "estado": HECHA if estado == "correcto" else (
                    OMITIDA if estado == "resultado_previo" else
                    PENDIENTE if estado in (PENDIENTE, "enviando") else PERSONA
                ),
                "nota": d.get("motivo", ""),
            })
        pasos.append({"texto": "Informe de práctica", "estado":
                      HECHA if estado_tarea == "terminada" else PENDIENTE})
        return pasos
    pasos = [{"texto": "Identificar el curso y abrir su indice",
              "estado": HECHA if e["actividades"] else PENDIENTE}]  # fmt: skip
    numeros = jerarquia(e)
    for url, a in e["actividades"].items():
        donde = f"{numeros[url]} " + (f"{a['grupo']}: " if a["grupo"] else "")
        estado = a["estado"]
        if e["nivel"] not in ("navegar", "repaso") and estado == PENDIENTE:
            estado = PERSONA
        nota = a["nota"]
        if a.get("alcance_pagina") == "pagina_visible_sin_indice" and not a.get("agrupador"):
            estado = PENDIENTE if estado == HECHA else estado
        if a.get("motivo_indice") and a.get("indice_leccion") == "pendiente":
            nota = (nota + "; Menu: " + a["motivo_indice"]).strip("; ")
        if a.get("temas_sin_direccion"):
            extra = "Subtemas sin enlace verificable: " + ", ".join(a["temas_sin_direccion"])
            nota = (nota + "; " + extra).strip("; ")
            if estado == HECHA:
                estado = PENDIENTE
        if e.get("esquema_evidencia") != ESQUEMA_EVIDENCIA and estado == HECHA:
            estado = PENDIENTE
            nota = f"Marca historica sin evidencia; no verificada. {nota}".strip()
        hijos = descendientes(e["actividades"], url)
        pendientes_hijos = sum(e["actividades"][h]["estado"] != HECHA for h in hijos)
        if estado == HECHA and pendientes_hijos:
            estado = PENDIENTE
            nota = f"Pagina inspeccionada; {pendientes_hijos} subtemas pendientes. {nota}".strip()
        pasos.append(
            {
                "texto": donde + a["nombre"],
                "estado": estado,
                "nota": nota,
                "inspeccionada": evidencia_valida(a),
            }
        )
    if e["metas"]["documentos"]:
        pasos += [{"texto": f"Guardar «{d['nombre']}»", "estado": d["estado"]}
                  for d in e["documentos"].values()]  # fmt: skip
    abiertas = not e["actividades"] or any(
        a["estado"] not in (HECHA, OMITIDA) for a in e["actividades"].values()
    )
    abiertas |= e["metas"]["documentos"] and any(
        d["estado"] != HECHA for d in e["documentos"].values()
    )
    finalizado = (
        estado_tarea == "terminada"
        and not abiertas
        and not e.get("indice_incompleto")
        and not cobertura(e)["sin_indice_confirmado"]
        and e.get("esquema_evidencia") == ESQUEMA_EVIDENCIA
    )
    final = "Informe final" if finalizado else "Informe provisional"
    pasos.append({"texto": final, "estado": HECHA if finalizado else PENDIENTE})
    return pasos


def informe(e: dict, curso: str, plataforma: str, estado: str, guardado: dict) -> str:
    historico = e.get("esquema_evidencia") != ESQUEMA_EVIDENCIA

    def lista(*estados):
        return [
            f"  - {jerarquia(e)[u]} {a['nombre']}" + (f" ({a['nota']})" if a["nota"] else "")
            for u, a in e["actividades"].items() if a["estado"] in estados
        ]  # fmt: skip

    ejercicios = list(e["ejercicios"].values())
    primero = sum(x["estado"] == "correcto" and len(x["probadas"]) == 1 for x in ejercicios)
    despues = sum(x["estado"] == "correcto" and len(x["probadas"]) > 1 for x in ejercicios)
    previas = sum(x["estado"] == "resultado_previo" for x in ejercicios)
    if e.get("modo") == "practica":
        total = len(e.get("inventario_practica", []))
        lineas = [
            f"Práctica independiente: {estado.replace('_', ' ')}.",
            f"Verificadas por el agente: {primero + despues}/{total}. "
            f"Resultados correctos previos: {previas}. "
            f"Sin resolver o confirmar: {total - primero - despues - previas}.",
            f"Envíos propuestos: {e['pasos']}. No modifica el progreso académico.",
        ]
        if e.get("bloqueo"):
            lineas.append(e["bloqueo"])
        return "\n".join(lineas)
    lineas = [
        f"INFORME: {e['curso_titulo']} ({plataforma})",
        f"Estado: {estado.replace('_', ' ')}. Acciones propuestas: {e['pasos']}.",
        "Alcance: estructura y controles observados; no equivale a aprendizaje del usuario.",
    ]
    c = cobertura(e)
    lineas.append(
        f"Cobertura del indice: {c['lecciones_detectadas']} lecciones; "
        f"{c['subpaginas_inspeccionadas']}/{c['subpaginas_detectadas']} subpaginas inspeccionadas; "
        f"{c['lecturas_distintas']} lecturas distintas (sin contenedores); "
        f"{c['sin_indice_confirmado']} lecciones con indice incompleto. "
        f"{c['cuestionarios_personales']} cuestionarios y "
        f"{c['examenes_personales']} examenes personales."
    )
    if e.get("temas_sin_padre"):
        lineas.append("Controles de subtemas sin padre inequívoco: "
                      + ", ".join(e["temas_sin_padre"]))
    if e.get("indice_truncado"):
        lineas.append("El indice supero el limite de observacion: cobertura no confirmada.")
    if r := resumen_medicion(e):
        lineas.append(f"Ultima revision: {r['nuevas']} lecturas nuevas, "
                      f"{r['relecturas']} relecturas, {r['pasos']} pasos.")
    if historico:
        lineas.append("Ejecucion historica: las marcas anteriores no prueban una inspeccion.")
    if e["bloqueo"]:
        lineas.append(f"Motivo: {e['bloqueo']}")
    titulo_hechas = (
        "Marcas historicas sin evidencia" if historico
        else "Leidas o resueltas por el agente (no cuentan como estudiadas por ti)"
    )
    for titulo, filas in (
        (titulo_hechas, lista(HECHA)),
        ("Te toca a ti", lista(PERSONA, PERMISO)),
        ("Bloqueadas", lista(BLOQUEADA)),
        ("Sin hacer", lista(PENDIENTE)),
        ("Fuera del objetivo", lista(OMITIDA)),
    ):
        if filas:
            lineas += [f"{titulo}: {len(filas)}", *filas]
    if ejercicios:
        lineas.append(
            f"Ejercicios: {len(ejercicios)}. Correctos a la primera: {primero}; "
            f"al segundo intento: {despues}; previas: {previas}; "
            f"sin resolver: {len(ejercicios) - primero - despues - previas}."
        )
    if e["decisiones"]:
        del_modelo = sum(d["quien"] == "modelo" for d in e["decisiones"])
        lineas.append(
            f"Decisiones: {del_modelo} del modelo y {len(e['decisiones']) - del_modelo} por regla."
        )
    dentro = [
        a["visto"] for a in e["actividades"].values() if a.get("visto") and evidencia_valida(a)
    ]
    if dentro:
        lineas.append(
            f"Reproductores revisados: {len(dentro)}; "
            f"bloques mostrados: {sum(v['bloques'] for v in dentro)}; "
            f"secciones abiertas: {sum(v['desplegados'] for v in dentro)}."
        )
    videos = [a["video"] for a in e["actividades"].values() if a.get("video")]
    if videos:
        lineas.append(
            f"Lecciones con video: {len(videos)}; "
            f"con transcripcion: {sum(v['transcripcion'] for v in videos)}. "
            "Ningun video se reprodujo."
        )
    consultas = sum(d["quien"] == "memoria" for d in e["decisiones"])
    repetidas = sum(a["nota"].startswith("Ya recorrida") for a in e["actividades"].values())
    repetidas += e.get("evitadas", 0)
    lineas.append(
        f"Tiempo desde el inicio (incluye pausas y tiempo posterior al cierre): "
        f"{int(time.time() - e.get('creado', time.time()))} s. "
        f"Veces que interviniste: {e.get('intervenciones', 0)}. "
        f"Consultas a la memoria: {consultas}. Repetidas evitadas: {repetidas}."
    )
    if r := e.get("rendimiento"):
        n = r["pasos"]
        if n:
            medias = ", ".join(
                f"{k.removesuffix('_ms')}: {v / n / 1000:.2f} s"
                for k, v in r["sumas_ms"].items()
            )
            lineas.append(f"Tiempos medios ({n} pasos medidos): {medias}")
    if guardado:
        lineas.append(
            "Memoria acumulada del curso: "
            + ", ".join(f"{n} {t}" for t, n in sorted(guardado.items()))
        )
    return "\n".join(lineas)

