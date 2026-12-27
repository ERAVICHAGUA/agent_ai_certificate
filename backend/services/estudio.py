"""Responde pedidos de estudio y guarda lo aprendido en la base local."""

import hashlib
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.agent import consultas
from backend.agent.intenciones import Estudio
from backend.agent.observacion import Observacion, TextoMarco, describir
from backend.agent.planificador import normalizar
from backend.core import politicas
from backend.ia import contenido
from backend.ia.proveedor import ErrorIA
from backend.models.tablas import Conocimiento

EVALUACION = r"\b(knowledge check|quiz|exam|assessment|evaluacion|examen|cuestionario)\b"
# Para descartar pantallas sin contenido, no lecciones cortas
MINIMO = 60  # caracteres sin contar titulos ni barras de avance
PALABRAS = 10
MARCO = 300  # un marco con esto o mas es la leccion, aunque alrededor haya texto
AVANCE = r"(?im)^.{0,40}\b(progreso|progress|avance)\b.{0,40}\d{1,3}\s?%.*$"
ARMAZON = 1500  # menos que esto junto a un marco sin leer suele ser solo la interfaz


def origen_del_texto(o: Observacion, marcos: list[TextoMarco]) -> tuple[str, str]:
    """(texto de la leccion, de donde salio): un marco permitido o la propia pagina.

    Con un marco sin leer, el poco texto de alrededor no es la leccion.
    """
    por_origen: dict[str, str] = {}
    for m in marcos:
        por_origen[m.origen] = f"{por_origen.get(m.origen, '')}\n{m.texto}".strip()
    # Un solo origen, el que mas texto trae: asi no se mezclan otros recuadros
    origen, dentro = max(por_origen.items(), key=lambda x: len(x[1]), default=("", ""))
    propio = re.sub(AVANCE, "", o.texto).strip()
    if len(dentro) >= MARCO:
        return dentro, f"marco {origen}"
    # un video o un marco interno sin leer no quita valor a lo que si se leyo
    ajenos = {a.origen for a in o.accesos if not a.esencial}
    if set(o.marcos) - set(por_origen) - ajenos and len(propio) < ARMAZON:
        return "", "ninguno"
    if len(dentro) > len(propio):
        return dentro, f"marco {origen}"
    return propio, "pagina"


def texto_de_leccion(o: Observacion, marcos: list[TextoMarco]) -> str:
    return origen_del_texto(o, marcos)[0]


def hay_leccion(texto: str, titulos: list[str]) -> bool:
    cuerpo = " ".join(x for x in texto.split("\n") if x.strip() and x.strip() not in titulos)
    return len(cuerpo) >= MINIMO and len(cuerpo.split()) >= PALABRAS


def sin_texto(o: Observacion, marcos: list[TextoMarco]) -> str:
    leidos = {m.origen for m in marcos if m.texto.strip()}
    faltan = [m for m in o.marcos if m not in leidos]
    if faltan:
        return (
            "No pude leer el texto de la leccion: esta dentro de un marco de otro sitio "
            f"({', '.join(faltan)}). Pulsa «Permitir leer el marco» y vuelve a pedirlo."
        )
    if leidos:
        return "El marco de la leccion no tiene texto legible (puede ser video o imagen)."
    return "Esta pagina casi no tiene texto que estudiar."


class _Cuenta:
    """El proveedor de IA, anotando cuanto texto se le envia."""

    def __init__(self, ia, registro: dict):
        self.ia, self.registro, self.modelo = ia, registro, ia.modelo

    def generar(self, sistema, usuario, formato, limite=600):
        self.registro["enviado_al_modelo"] = True
        self.registro["caracteres_enviados"] += len(usuario)
        return self.ia.generar(sistema, usuario, formato, limite=limite)


def estudiar(
    motor, ia, pedido: Estudio, instruccion, curso, info, o, marcos, avisar, registro=None
) -> str:
    registro = {} if registro is None else registro
    texto, origen = origen_del_texto(o, marcos)
    registro.update(
        caracteres_pagina=len(o.texto),
        caracteres_marcos=sum(len(m.texto) for m in marcos),
        caracteres_usados=len(texto),
        origen=origen,
        enviado_al_modelo=False,
        caracteres_enviados=0,
    )
    if ia is not None:
        ia = _Cuenta(ia, registro)
    if pedido.tipo == "observar":
        return "\n".join(describir(o, [m.origen for m in marcos if m.texto.strip()]))
    capitulo, leccion = o.titulo, o.titulo
    total_capitulos = []
    if info is not None:
        total_capitulos = info.modulos
        buscado = consultas.buscar_capitulo(info, instruccion) if info.modulos else None
        capitulo = (buscado.titulo if buscado else info.capitulo) or o.titulo
        if info.actividad:
            leccion = info.actividad.titulo
    if pedido.alcance in ("capitulo", "curso"):
        return _de_varias(motor, ia, pedido, curso, capitulo, total_capitulos)

    if o.evaluacion or re.search(EVALUACION, normalizar(f"{leccion} {o.titulo}")):
        return "Esta pagina es una evaluacion: la respondes tu. No la resumo ni genero respuestas."
    if not hay_leccion(texto, [o.titulo, *o.encabezados]):
        return sin_texto(o, marcos)
    pie = f"Texto usado: {len(texto)} caracteres ({origen})."
    if pedido.tipo == "explicar" and not pedido.tema:
        if ia is None:
            return "\n".join(
                ["Explicar necesita la IA local: abre Ollama.", *_sin_ia(leccion, texto), pie]
            )
        return "\n".join([*_explicar_leccion(ia, leccion, texto, pedido.ejemplos), pie])
    if pedido.tipo == "preguntas" and pedido.cantidad and ia is not None:
        return "\n".join([*_preguntar(ia, leccion, texto, pedido.cantidad), pie])
    if pedido.tipo == "explicar":
        if ia is None:
            return "Explicar necesita la IA local: abre Ollama."
        try:
            e = contenido.explicar(ia, pedido.tema, texto)
        except ErrorIA as error:
            return f"No pude explicarlo: {error}."
        if not e.aparece_en_el_texto:
            return f"Esta leccion no trata «{pedido.tema}»."
        extra = []
        if pedido.ejemplos:
            extra = _explicar_leccion(ia, pedido.tema, texto, True)[1:]
        nota = f"(Generado por {ia.modelo}; contrastalo con la leccion.)"
        return "\n".join([e.explicacion, *extra, nota, pie])

    huella = hashlib.sha256(texto.encode()).hexdigest()[:16]
    with Session(motor) as s:
        fila = s.scalar(
            select(Conocimiento).where(
                Conocimiento.curso == curso,
                Conocimiento.capitulo == capitulo[:250],
                Conocimiento.leccion == leccion[:250],
            )
        )
        datos = fila.datos if fila and fila.huella == huella and fila.datos["motor"] else None
    aviso = ""
    if datos is None:
        if ia is None:
            datos = contenido.extractivo(texto)
        else:
            try:
                datos = contenido.analizar(ia, texto, avisar)
            except ErrorIA as error:
                datos, aviso = contenido.extractivo(texto), f"La IA fallo ({error})."
        if not politicas.permite(o.url, "guardar_contenido"):
            aviso = " ".join(filter(None, [aviso, "(No guardo este analisis: sin autorizacion.)"]))
            return "\n".join([aviso, *presentar(pedido.tipo, leccion, datos), pie])
        with Session(motor) as s:
            fila = s.get(Conocimiento, fila.id) if fila else Conocimiento(curso=curso)
            fila.capitulo, fila.leccion = capitulo[:250], leccion[:250]
            fila.huella, fila.datos = huella, datos
            s.add(fila)
            s.commit()
    return "\n".join(filter(None, [aviso, *presentar(pedido.tipo, leccion, datos), pie]))


def _sin_ia(titulo: str, texto: str) -> list[str]:
    return [f"Primeras frases de «{titulo}», sin traducir.", contenido.extractivo(texto)["resumen"]]


def _explicar_leccion(ia, titulo: str, texto: str, ejemplos: bool) -> list[str]:
    try:
        e = contenido.explicar_leccion(ia, texto, ejemplos)
    except ErrorIA as error:
        return [f"La IA fallo ({error}).", *_sin_ia(titulo, texto)]
    lineas = [f"«{titulo}»", e.explicacion]
    if ejemplos:
        lineas += ["Ejemplos (los inventa el modelo para ilustrar, no salen de la leccion):"]
        lineas += [f"  - {x}" for x in e.ejemplos]
    if len(texto) > contenido.TROZO:
        lineas.append("La leccion es larga: solo explique el principio.")
    return [*lineas, f"(Generado por {ia.modelo}; puede tener errores.)"]


def _preguntar(ia, titulo: str, texto: str, cantidad: int) -> list[str]:
    try:
        preguntas = contenido.preguntar(ia, texto, cantidad)
    except ErrorIA as error:
        return [f"No pude generar las preguntas ({error})."]
    lineas = [f"«{titulo}»", *[f"{i}. {p.pregunta}" for i, p in enumerate(preguntas, 1)]]
    lineas += ["", "Respuestas (intenta primero):"]
    lineas += [f"{i}. {p.respuesta}" for i, p in enumerate(preguntas, 1)]
    if len(preguntas) < cantidad:
        lineas.append(f"Pediste {cantidad}; el modelo solo dio {len(preguntas)} distintas.")
    return [*lineas, f"(Generado por {ia.modelo}; puede tener errores.)"]


def presentar(tipo: str, titulo: str, datos: dict) -> list[str]:
    if datos["motor"] is None:
        cabecera = [f"Sin IA: primeras frases de «{titulo}», sin traducir.", datos["resumen"]]
        if tipo in ("conceptos", "preguntas"):
            return ["Conceptos y preguntas necesitan Ollama.", *cabecera]
        return cabecera
    lineas = [f"«{titulo}»"]
    if tipo in ("resumir", "explicar"):
        lineas.append(datos["resumen"])
    if tipo in ("resumir", "explicar", "conceptos"):
        lineas += ["Conceptos:"] if datos["conceptos"] else []
        lineas += [f"  - {c['nombre']}: {c['explicacion']}" for c in datos["conceptos"]]
    if tipo == "preguntas":
        for i, p in enumerate(datos["preguntas"], 1):
            lineas.append(f"{i}. {p['pregunta']}")
        lineas += ["", "Respuestas (intenta primero):"]
        lineas += [f"{i}. {p['respuesta']}" for i, p in enumerate(datos["preguntas"], 1)]
    if datos["parcial"]:
        lineas.append("La leccion es larga: solo analice el principio.")
    lineas.append(f"(Generado por {datos['motor']}; puede tener errores.)")
    return lineas


def _de_varias(motor, ia, pedido, curso, capitulo, modulos) -> str:
    """Capitulo o curso: solo con lo que ya se estudio, y diciendo cuanto es."""
    consulta = select(Conocimiento).where(Conocimiento.curso == curso).order_by(Conocimiento.id)
    if pedido.alcance == "capitulo":
        consulta = consulta.where(Conocimiento.capitulo == capitulo[:250])
    with Session(motor) as s:
        filas = [(f.leccion, f.datos) for f in s.scalars(consulta)]
    nombre = f"el capitulo «{capitulo}»" if pedido.alcance == "capitulo" else "el curso"
    total = sum(
        len(m.lecciones) for m in modulos if pedido.alcance == "curso" or m.titulo == capitulo
    )
    if not filas:
        return (
            f"Todavia no he estudiado lecciones de {nombre}. Abre una leccion y pide "
            "«resume esta leccion»; con eso armo el resumen."
        )
    lineas = [
        f"Resumen de {nombre}, basado en {len(filas)} de {total or 'un numero desconocido de'} "
        "lecciones (las que has estudiado conmigo)."
    ]
    if pedido.tipo == "preguntas":
        preguntas = [p for _, d in filas for p in d["preguntas"]][:10]
        lineas += [f"{i}. {p['pregunta']}" for i, p in enumerate(preguntas, 1)]
        lineas += ["", "Respuestas:"]
        lineas += [f"{i}. {p['respuesta']}" for i, p in enumerate(preguntas, 1)]
        return "\n".join(lineas)
    if pedido.tipo == "conceptos":
        conceptos = {c["nombre"]: c["explicacion"] for _, d in filas for c in d["conceptos"]}
        return "\n".join(lineas + [f"  - {n}: {e}" for n, e in list(conceptos.items())[:20]])
    if ia is not None and len(filas) > 1:
        try:
            lineas.append(contenido.unir(ia, [d["resumen"] for _, d in filas]))
            return "\n".join(lineas)
        except ErrorIA as error:
            lineas.append(f"No pude unirlos con la IA ({error}).")
    lineas += [f"  - {titulo}: {d['resumen'][:300]}" for titulo, d in filas[:20]]
    return "\n".join(lineas)
