"""Busqueda con SQLite FTS5 sobre la memoria del agente, sin tocar las tablas existentes."""

import re
import shutil
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

# Como se clasifica lo guardado (el estado de cada tarea vive aparte, en agent_runs)
CATEGORIAS = {
    "experiencia": ("accion", "resultado"),
    "conocimiento": ("leccion", "concepto", "documento", "captura"),
    "estado": ("estructura", "recorrida", "revisada", "inspeccion_verificada"),
    "error": ("error",),
    "estrategia": ("estrategia",),
}

ESQUEMA = (
    "CREATE VIRTUAL TABLE memory_fts USING fts5(contenido, actividad, "
    "content='memory_records', content_rowid='id', tokenize='unicode61 remove_diacritics 2')",
    "CREATE TRIGGER memory_fts_ai AFTER INSERT ON memory_records BEGIN "
    "INSERT INTO memory_fts(rowid, contenido, actividad) "
    "VALUES (new.id, new.contenido, new.actividad); END",
    "CREATE TRIGGER memory_fts_ad AFTER DELETE ON memory_records BEGIN "
    "INSERT INTO memory_fts(memory_fts, rowid, contenido, actividad) "
    "VALUES ('delete', old.id, old.contenido, old.actividad); END",
    "CREATE TRIGGER memory_fts_au AFTER UPDATE ON memory_records BEGIN "
    "INSERT INTO memory_fts(memory_fts, rowid, contenido, actividad) "
    "VALUES ('delete', old.id, old.contenido, old.actividad); "
    "INSERT INTO memory_fts(rowid, contenido, actividad) "
    "VALUES (new.id, new.contenido, new.actividad); END",
    "INSERT INTO memory_fts(memory_fts) VALUES ('rebuild')",
)


def preparar(motor: Engine) -> None:
    """Crea el indice la primera vez. Antes copia la base, si ya existia."""
    with motor.connect() as c:
        if c.execute(text("SELECT 1 FROM sqlite_master WHERE name = 'memory_fts'")).first():
            return
    archivo = motor.url.database
    if archivo and archivo != ":memory:" and Path(archivo).is_file():
        copia = Path(archivo).with_suffix(".antes-0.9.db")
        if not copia.exists():
            shutil.copy2(archivo, copia)
    try:
        with motor.begin() as c:
            for orden in ESQUEMA:
                c.execute(text(orden))
    except OperationalError:
        pass  # este SQLite no trae FTS5: buscar() usa coincidencia simple


def buscar(
    s: Session,
    consulta: str,
    plataforma: str | None = None,
    curso: str | None = None,
    categorias: tuple[str, ...] = ("error", "estrategia", "experiencia"),
    cuantos: int = 3,
) -> list[str]:
    """Recuerdos mas parecidos a la consulta, cada uno como «categoria: texto»."""
    palabras = list(dict.fromkeys(re.findall(r"\w{4,}", consulta.lower())))[:12]
    tipos = {t: c for c in categorias for t in CATEGORIAS[c]}
    if not palabras or not tipos:
        return []
    donde = [f"m.tipo IN ({', '.join(f':t{i}' for i in range(len(tipos)))})"]
    datos: dict = {f"t{i}": t for i, t in enumerate(tipos)} | {"n": cuantos}
    for campo, valor in (("plataforma", plataforma), ("curso", curso)):
        if valor:
            donde.append(f"m.{campo} = :{campo}")
            datos[campo] = valor
    filtro = " AND ".join(donde)
    try:
        filas = s.execute(
            text(
                "SELECT m.tipo, m.contenido FROM memory_fts f "
                "JOIN memory_records m ON m.id = f.rowid "
                f"WHERE memory_fts MATCH :q AND {filtro} ORDER BY bm25(memory_fts) LIMIT :n"
            ),
            datos | {"q": " OR ".join(f'"{p}"' for p in palabras)},
        ).all()
    except OperationalError:
        parecidos = " OR ".join(f"lower(m.contenido) LIKE :p{i}" for i in range(len(palabras)))
        filas = s.execute(
            text(
                f"SELECT m.tipo, m.contenido FROM memory_records m WHERE {filtro} "
                f"AND ({parecidos}) ORDER BY m.id DESC LIMIT :n"
            ),
            datos | {f"p{i}": f"%{p}%" for i, p in enumerate(palabras)},
        ).all()
    return [f"{tipos[tipo]}: {contenido[:200]}" for tipo, contenido in filas]
