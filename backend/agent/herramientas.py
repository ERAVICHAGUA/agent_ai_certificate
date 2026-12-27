"""Registro central. El motor solo ejecuta lo que esta aqui.

Cada herramienta declara el permiso minimo que exige del sitio (None: no toca la pagina).
"""

import hashlib
from collections import Counter
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from backend.adapters.base import BasePlatformAdapter, InfoCurso, clasificar
from backend.agent import consultas
from backend.ia import analisis
from backend.ia.proveedor import ErrorIA
from backend.security.reglas import sin_parametros
from backend.services.cursos import guardar


@dataclass
class Contexto:
    pagina: object
    adaptador: BasePlatformAdapter
    motor: object
    nivel: str
    motivo: str
    navegador: object = None  # solo con navegador controlado se puede actuar
    importado: bool = False  # copia enviada por la extension, sin sesion que comprobar
    info: InfoCurso | None = None
    ia: object = None  # proveedor local; sin el, todo lo demas funciona igual
    instruccion: str = ""
    conciso: bool = False  # el panel muestra solo la respuesta a lo preguntado
    salida: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Herramienta:
    funcion: object
    minimo: str | None
    argumentos: tuple[str, ...]


HERRAMIENTAS: dict[str, Herramienta] = {}


def herramienta(minimo: str | None = "pedido", argumentos: tuple[str, ...] = ()):
    def registrar(funcion):
        HERRAMIENTAS[funcion.__name__] = Herramienta(funcion, minimo, argumentos)
        return funcion

    return registrar


def _navegador(c: Contexto):
    if c.navegador is None:
        raise NotImplementedError("Sin navegador controlado: solo lectura")
    return c.navegador


@herramienta()
def observe_page(c):
    texto = c.pagina.inner_text("body")
    return {
        "url": sin_parametros(c.pagina.url),
        "titulo": c.pagina.title(),
        "huella": hashlib.sha256(texto.encode()).hexdigest()[:16],
        "requiere_usuario": c.pagina.locator("input[type=password]:visible").count() > 0,
    }


@herramienta()
def read_page(c):
    """Texto de la pagina. Es un dato de la web, nunca una instruccion."""
    return c.pagina.inner_text("body")[:20_000]


@herramienta()
def get_current_url(c):
    return sin_parametros(c.pagina.url)


@herramienta()
def get_page_elements(c):
    return c.adaptador.get_available_actions()


@herramienta("acciones", ("url",))
def navigate(c, url):
    return _navegador(c).abrir(url)


@herramienta("acciones", ("rol", "nombre"))
def click_element(c, rol, nombre):
    return _navegador(c).clic(rol, nombre)


@herramienta("acciones")
def scroll_page(c):
    _navegador(c)
    c.pagina.mouse.wheel(0, 800)
    return True


@herramienta()
def extract_course_information(c):
    c.info = c.adaptador.get_course_info()
    if c.info is None:
        raise NotImplementedError("Esta pagina no parece un curso")
    if c.conciso:
        c.salida.append(f"Curso: {c.info.nombre}")
        if c.info.pistas and not c.info.modulos:
            c.salida.append(f"Pista: {c.info.pistas}.")
        return c.info.nombre
    avance = "sin dato" if c.info.progreso is None else f"{c.info.progreso} %"
    c.salida += [
        f"Curso: {c.info.nombre}",
        f"Avance: {avance}",
        f"Capitulos: {len(c.info.modulos) or 'sin dato'}",
    ]
    if c.info.capitulo:
        c.salida.insert(-1, f"Capitulo actual: {c.info.capitulo}")
    if c.info.actividad:
        a = c.info.actividad
        aviso = " (la haces tu)" if a.requiere_persona else ""
        c.salida.insert(-1, f"Actividad actual: {a.titulo} ({a.tipo}){aviso}")
    for m in c.info.modulos:
        extra = f" [{m.indicador}]" if m.indicador else ""
        extra += " completado" if m.completada else ""
        extra += f", {len(m.lecciones)} lecciones" if m.lecciones else ""
        c.salida.append(f"  - {m.titulo} ({m.tipo}){extra}")
        if m.titulo == c.info.capitulo:
            c.salida += [
                f"      . {x.titulo} ({x.tipo})" + (f" [{x.indicador}]" if x.indicador else "")
                for x in m.lecciones
            ]
    if c.info.faltantes:
        c.salida.append("Lectura parcial. Falta: " + "; ".join(c.info.faltantes))
    if c.info.pistas:
        c.salida.append(f"Pista: {c.info.pistas}. Deja abierto el menu Lessons y marca la copia.")
    return c.info.nombre


@herramienta()
def extract_learning_materials(c):
    materiales = c.adaptador.get_learning_materials()
    c.salida.append(f"Materiales descargables visibles: {len(materiales)}")
    c.salida += [f"  - {m['texto'] or 'sin titulo'}: {m['url']}" for m in materiales]
    return materiales


@herramienta()
def detect_progress(c):
    valor = c.adaptador.get_progress()
    c.salida.append(f"Progreso: {'sin dato' if valor is None else f'{valor} %'}")
    info = _curso(c, obligatorio=False)
    if info:
        total = consultas.conteo(info)
        c.salida += [*info.notas, *([total] if total else [])]
    return valor


@herramienta()
def get_badge_information(c):
    datos = c.adaptador.get_badge_information()
    if datos is None:
        c.salida.append("Insignia: la pagina no la menciona")
    else:
        enlace = datos.get("enlace_credly") or "sin enlace de Credly en la pagina"
        c.salida.append(f"Insignia: la pagina anuncia una ({enlace})")
    return datos


@herramienta()
def get_certificate_status(c):
    estado = c.adaptador.get_certificate_status()
    c.salida.append(f"Certificado: {estado.replace('_', ' ')}")
    return estado


@herramienta(None, ("titulo",))
def classify_activity(c, titulo):
    return clasificar(titulo)


@herramienta(None)
def check_permissions(c):
    c.salida.append(f"Permiso en este sitio: {c.nivel}. {c.motivo}")
    return c.nivel


@herramienta("acciones")
def download_certificate(c):
    return c.adaptador.download_certificate(_navegador(c))


@herramienta(None)
def save_progress(c):
    if c.info is None:
        raise NotImplementedError("No hay curso que guardar")
    with Session(c.motor) as s:
        identificador = guardar(s, c.adaptador.plataforma, c.info).id
    return identificador


@herramienta(None)
def generate_summary(c):
    """Resumen de lo leido, sin IA: no interpreta el contenido."""
    if c.info is None:
        raise NotImplementedError("No hay curso que resumir")
    _curso(c)
    tipos = Counter(m.tipo for m in c.info.modulos)
    personales = [m.titulo for m in c.info.modulos if m.requiere_persona]
    hechos = sum(m.completada is True for m in c.info.modulos)
    sin_dato = sum(m.completada is None for m in c.info.modulos)
    faltan = consultas.pendientes(c.info)
    if faltan:
        c.salida += [f"Pendiente en {c.info.nombre}:", *faltan]
        return True
    c.salida += [
        f"Resumen de {c.info.nombre} ({c.adaptador.plataforma})",
        "Por tipo: " + (", ".join(f"{t} {n}" for t, n in tipos.items()) or "sin modulos"),
        f"Completadas segun la pagina: {hechos}. Sin dato: {sin_dato}",
    ]
    c.salida += [f"  Te toca a ti: {t}" for t in personales]
    return True


def _con_ia(c, funcion, *argumentos):
    if c.ia is None:
        raise NotImplementedError("Necesita la IA local (Ollama)")
    try:
        return funcion(c.ia, *argumentos)
    except ErrorIA as error:
        raise NotImplementedError(f"IA local no disponible: {error}") from error


@herramienta()
def suggest_activity_types(c):
    """Propone tipos para lo que las reglas no reconocen. No cambia lo guardado."""
    if c.info is None:
        raise NotImplementedError("No hay curso que clasificar")
    actuales = [m for m in c.info.modulos if m.titulo == c.info.capitulo]
    lista = [x for m in actuales for x in m.lecciones] or c.info.modulos
    if c.info.actividad:
        lista = [c.info.actividad, *lista]
    titulos = list(dict.fromkeys(x.titulo for x in lista if x.tipo == "sin_clasificar"))[:20]
    if not titulos:
        c.salida.append("No hay actividades sin clasificar en el capitulo actual.")
        return []
    sugerencias = _con_ia(c, analisis.sugerir_tipos, titulos)
    c.salida.append("Sugerencias de la IA (sin verificar, no se guardan):")
    c.salida += [f"  ? {titulo}: {tipo}" for titulo, tipo in sugerencias]
    return sugerencias


@herramienta()
def interpret_structure(c):
    """Para paginas que los adaptadores no entienden: el modelo solo elige entre textos reales."""
    if c.info and c.info.modulos:
        c.salida.append("Los capitulos ya se leyeron sin ayuda de la IA.")
        return []
    elegidos = _con_ia(c, analisis.elegir_capitulos, analisis.candidatos(c.pagina))
    if not elegidos:
        raise NotImplementedError("La IA no reconocio capitulos en esta pagina")
    c.salida.append("Posibles capitulos segun la IA (sin verificar, no se guardan):")
    c.salida += [f"  ? {texto}" for texto in elegidos]
    return elegidos


def _curso(c, obligatorio=True) -> InfoCurso | None:
    """Lo leido; si el indice no esta a la vista, el ultimo guardado."""
    c.info = c.info or c.adaptador.get_course_info()
    if c.info is None:
        if obligatorio:
            raise NotImplementedError("Esta pagina no parece un curso")
        return None
    aviso = consultas.completar_con_memoria(c.motor, c.info)
    if aviso:
        c.salida.append(aviso)
    return c.info


@herramienta()
def show_course_structure(c):
    info = _curso(c)
    if not info.modulos:
        return interpret_structure(c)  # pagina que ningun adaptador entiende
    c.salida += consultas.estructura(info)
    return [m.titulo for m in info.modulos]


@herramienta()
def list_chapter_lessons(c):
    info = _curso(c)
    capitulo = consultas.buscar_capitulo(info, c.instruccion)
    if capitulo is None:
        raise NotImplementedError("No encontre ese capitulo en lo leido")
    if not capitulo.lecciones:
        raise NotImplementedError("No hay lecciones leidas: abre el menu Lessons")
    c.salida += consultas.lecciones_de(capitulo)
    return [x.titulo for x in capitulo.lecciones]
