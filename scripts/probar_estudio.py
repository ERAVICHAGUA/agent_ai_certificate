"""Pide resumen, explicacion y preguntas al Qwen3 REAL de este equipo sobre la demo.

No usa la base de datos de la persona. El resultado se lee y se juzga a mano: este programa solo
comprueba que el modelo responde con el formato pedido.
"""

import sys
import tempfile
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from playwright.sync_api import sync_playwright  # noqa: E402

from backend import config  # noqa: E402
from backend.agent.intenciones import estudios  # noqa: E402
from backend.agent.observacion import Observacion, TextoMarco  # noqa: E402
from backend.database.conexion import Base, crear_motor  # noqa: E402
from backend.ia.ollama import ProveedorOllama  # noqa: E402
from backend.services.estudio import estudiar  # noqa: E402
from scripts.servidor_demo import crear_servidor  # noqa: E402

ORDENES = (
    "Resume esta leccion",
    "Explicame esta leccion con ejemplos",
    "Hazme cinco preguntas de practica sobre esta leccion",
)
LECCIONES = ("curso", "leccion2", "leccion4")


def observar(pagina) -> tuple[Observacion, list[TextoMarco]]:
    codigo = (config.RAIZ / "extension" / "observador.js").read_text("utf-8")
    vistas = [
        marco.evaluate("() => {" + codigo + "; return observar(); }") for marco in pagina.frames
    ]
    marcos = [TextoMarco(origen=v["origen"], texto=v["texto"]) for v in vistas[1:] if v["texto"]]
    return Observacion.model_validate(vistas[0]), marcos


def main() -> int:
    ia = ProveedorOllama(config.url_ollama(), config.modelo_ia())
    estado = ia.estado()
    if not estado.disponible:
        print(f"Qwen no esta disponible: {estado.detalle}")
        return 1
    servidor = crear_servidor(0)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{servidor.server_address[1]}/"
    fallos = 0
    with (
        tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as carpeta,
        sync_playwright() as pw,
    ):
        motor = crear_motor(f"sqlite:///{Path(carpeta).as_posix()}/estudio.db")
        Base.metadata.create_all(motor)
        navegador = pw.chromium.launch()
        pagina = navegador.new_page()
        for nombre in LECCIONES:
            pagina.goto(f"{base}{nombre}.html")
            pagina.wait_for_load_state("networkidle")
            o, marcos = observar(pagina)
            for orden in ORDENES:
                registro: dict = {}
                antes = time.perf_counter()
                respuesta = estudiar(
                    motor,
                    ia,
                    estudios(orden)[0],
                    orden,
                    "demo",
                    None,
                    o,
                    marcos,
                    lambda _: None,
                    registro,
                )
                bien = registro["enviado_al_modelo"] and "(Generado por" in respuesta
                fallos += not bien
                print(
                    f"\n=== {nombre} | {orden} | {time.perf_counter() - antes:.1f} s | "
                    f"{'respondio' if bien else 'FALLO'}"
                )
                print(respuesta)
        navegador.close()
        motor.dispose()
    servidor.shutdown()
    print(f"\nPeticiones sin respuesta valida: {fallos} de {len(LECCIONES) * len(ORDENES)}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
