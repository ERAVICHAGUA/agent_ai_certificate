"""Memoria local del agente, con procedencia y sin duplicados.

La recuperacion es por palabras compartidas. Es el punto donde despues entra la busqueda
semantica (RAG): basta con cambiar `recuperar`.
"""

import hashlib
import json
import re
from collections import Counter

from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.agent.planificador import normalizar
from backend.models.tablas import Memoria

SENSIBLE = (
    (r"[\w.+-]+@[\w-]+\.[\w.-]+", "[correo]"),
    (
        r"(?i)\b(password|passwd|contrase\w+|clave|token|api[_ -]?key|secret|cookie)\b"
        r"\s*[:=]\s*\S+",
        r"\1: [oculto]",
    ),
    (r"\beyJ[\w-]+\.[\w-]+\.[\w-]+", "[token]"),
    (r"\b(?=[A-Za-z_-]*\d)[A-Za-z0-9_-]{32,}\b", "[token]"),
    (r"\b(?:\d[ -]?){13,19}\b", "[numero]"),
)


def depurar(texto: str) -> str:
    for patron, cambio in SENSIBLE:
        texto = re.sub(patron, cambio, texto)
    return texto


def guardar(s: Session, tipo: str, plataforma: str, curso: str, actividad: str, contenido) -> bool:
    """True si era nuevo."""
    if not isinstance(contenido, str):
        contenido = json.dumps(contenido, ensure_ascii=False)
    contenido = depurar(contenido)[:30000]
    clave = "\x1f".join((tipo, curso, actividad, contenido))
    huella = hashlib.sha256(clave.encode()).hexdigest()
    if s.scalar(select(Memoria.id).where(Memoria.huella == huella)):
        return False
    s.add(
        Memoria(
            huella=huella, tipo=tipo, plataforma=plataforma, curso=curso,
            actividad=actividad[:500], contenido=contenido,
        )
    )  # fmt: skip
    s.flush()
    return True


def resumen(s: Session, curso: str) -> dict[str, int]:
    filas = s.execute(
        select(Memoria.tipo, func.count()).where(Memoria.curso == curso).group_by(Memoria.tipo)
    )
    return {tipo: n for tipo, n in filas}


def recuperar(s: Session, curso: str, consulta: str, cuantas: int = 3) -> str:
    """Las lecciones guardadas del curso que mas palabras comparten con la consulta."""
    palabras = list(dict.fromkeys(re.findall(r"\w{4,}", normalizar(consulta))))[:12]
    if not palabras:
        return ""
    # El índice local ya existente permite recuperar texto sin recorrer toda la memoria.
    try:
        filas = s.execute(text(
            "SELECT m.contenido FROM memory_fts f JOIN memory_records m ON m.id = f.rowid "
            "WHERE memory_fts MATCH :q AND m.curso = :curso AND m.tipo = 'leccion' "
            "ORDER BY bm25(memory_fts) LIMIT :n"
        ), {"q": " OR ".join(f'"{p}"' for p in palabras), "curso": curso, "n": cuantas}).all()
        return "\n\n".join(f[0] for f in filas)
    except OperationalError:
        pass  # SQLite sin FTS5, o una base antigua: sólo coincidencias, no texto irrelevante.
    puntos: Counter = Counter()
    textos = {}
    consulta_bd = select(Memoria).where(Memoria.curso == curso, Memoria.tipo == "leccion")
    for m in s.scalars(consulta_bd):
        textos[m.id] = m.contenido
        puntos[m.id] = len(set(palabras) & set(re.findall(r"\w{4,}", normalizar(m.contenido))))
    return "\n\n".join(textos[i] for i, n in puntos.most_common(cuantas) if n > 0)
