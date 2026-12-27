"""Mide Ollama en este equipo: disponibilidad, GPU, memoria, velocidad y aciertos."""

import ctypes
import shutil
import subprocess
import sys
import time

from backend import config
from backend.agent.planificador import PlanificadorDeterminista
from backend.ia.evaluacion import AJUSTE, RESERVA, acierta, propias
from backend.ia.ollama import ProveedorOllama
from backend.ia.planificador import SISTEMA, Interpretacion, PlanificadorIA
from backend.ia.proveedor import ErrorIA

REPETICIONES = 1  # con temperatura 0 la segunda vuelta repite la primera


def memoria_libre_gb() -> float | None:
    if sys.platform != "win32":
        return None

    class Estado(ctypes.Structure):
        _fields_ = [("tam", ctypes.c_ulong), ("carga", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ("total", "libre", "tp", "lp", "tv", "lv", "extra")
        ]

    e = Estado(tam=ctypes.sizeof(Estado))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(e))
    return round(e.libre / 2**30, 1)


def gpu() -> str:
    if not shutil.which("nvidia-smi"):
        return "nvidia-smi no encontrado"
    orden = ["nvidia-smi", "--query-gpu=name,driver_version,memory.used,memory.total"]
    salida = subprocess.run(
        [*orden, "--format=csv,noheader"], capture_output=True, text=True, timeout=20
    )
    return salida.stdout.strip() or "sin datos"


def medir(ia, nombre: str, casos) -> None:
    """Compara reglas solas, modelo solo y la combinacion que usa el agente."""
    reglas, agente = PlanificadorDeterminista(), PlanificadorIA(ia)
    cuenta = {"reglas": 0, "modelo": 0, "combinado": 0}
    errores = 0
    for frase, esperadas in casos:
        con_reglas = [a.herramienta for a in reglas.planear(frase).acciones]
        inicio = time.monotonic()
        try:
            modelo = ia.generar(SISTEMA, frase, Interpretacion).herramientas
        except ErrorIA as error:
            errores += 1
            print(f"ERROR | {frase} | {error}")
            continue
        m = ia.metricas
        velocidad = (
            f"{m['eval_count'] / m['eval_duration'] * 1e9:.0f} tokens/s"
            if m.get("eval_count") and m.get("eval_duration")
            else "sin dato"
        )
        segundos = time.monotonic() - inicio
        combinado = [a.herramienta for a in agente.planear(frase).acciones]
        cuenta["reglas"] += acierta(con_reglas, esperadas)
        cuenta["modelo"] += acierta(modelo, esperadas)
        bien = acierta(combinado, esperadas)
        cuenta["combinado"] += bien
        print(
            f"{'BIEN' if bien else 'MAL '} | {segundos:.1f} s | {velocidad} | {frase} -> "
            f"{', '.join(combinado) or 'nada'} (modelo solo: {', '.join(modelo) or 'nada'})"
        )
    total = len(casos)
    partes = ", ".join(f"{k} {v}/{total} ({100 * v / total:.0f} %)" for k, v in cuenta.items())
    print(f"Aciertos en {nombre}: {partes}. Errores: {errores}.\n")


def main() -> int:
    ia = ProveedorOllama(config.url_ollama(), config.modelo_ia())
    estado = ia.estado()
    print(f"Modelo: {estado.modelo}. Estado: {estado.detalle}")
    print(f"RAM libre antes: {memoria_libre_gb()} GB. GPU antes: {gpu()}")
    if not estado.disponible:
        return 1
    for nombre, casos in (("ajuste", AJUSTE), ("reserva", RESERVA), ("tuyas", propias())):
        if casos:
            medir(ia, nombre, casos * REPETICIONES)
    for m in ia.en_memoria():
        tam, vram = m.get("size") or 0, m.get("size_vram") or 0
        parte = f"{100 * vram / tam:.0f} % en GPU" if tam else "sin dato"
        print(f"Cargado: {m.get('name')}, {tam / 2**30:.1f} GB, {parte}")
    print(f"RAM libre despues: {memoria_libre_gb()} GB. GPU despues: {gpu()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
