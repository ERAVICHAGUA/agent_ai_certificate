"""Lista lo ya guardado que conviene revisar segun la politica de cada sitio. NO borra nada."""

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.core import politicas  # noqa: E402

CONTENIDO = ("leccion", "concepto", "documento", "captura")


def revisar(raiz: Path) -> list[str]:
    lineas = []

    def dudoso(url: str) -> bool:
        return url.startswith("http") and not politicas.permite(url, "guardar_contenido")

    base = raiz / "data" / "certiagent.db"
    if base.is_file():
        con = sqlite3.connect(f"{base.resolve().as_uri()}?mode=ro", uri=True)
        consultas = {
            "Contenido en la memoria del agente": (
                "SELECT curso, COUNT(*), SUM(length(contenido)) FROM memory_records "
                f"WHERE tipo IN {CONTENIDO} GROUP BY curso"
            ),
            "Analisis de lecciones (knowledge_items)": (
                "SELECT curso, COUNT(*), SUM(length(datos)) FROM knowledge_items GROUP BY curso"
            ),
            "Respuestas de la conversacion (pueden citar la leccion)": (
                "SELECT curso, COUNT(*), SUM(length(texto)) FROM chat_messages "
                "WHERE rol = 'agente' GROUP BY curso"
            ),
        }
        for titulo, consulta in consultas.items():
            try:
                filas = [f for f in con.execute(consulta) if dudoso(f[0])]
            except sqlite3.OperationalError:
                continue
            lineas += [titulo] if filas else []
            lineas += [f"  {curso}: {n} registros, {largo} caracteres" for curso, n, largo in filas]
        con.close()
    for copia in sorted((raiz / "logs" / "capturas").glob("*.html")):
        cabecera = copia.read_text("utf-8", errors="replace")[:600].split("\n")[0]
        url = cabecera.removeprefix("<!--").removesuffix("-->").strip()
        if dudoso(url):
            lineas.append(f"Copia de pagina logs/capturas/{copia.name}: {url}")
    for foto in sorted((raiz / "data" / "capturas").glob("*.jpg")):
        lineas.append(f"Captura de pantalla data/capturas/{foto.name}: revisar a mano")
    return lineas


if __name__ == "__main__":
    raiz = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    encontrado = revisar(raiz)
    print("\n".join(encontrado) or "No hay contenido guardado que revisar.")
    print("No se borro ni se cambio nada.")
