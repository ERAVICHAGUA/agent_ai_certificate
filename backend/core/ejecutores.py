"""Quien mira y toca la pagina. El nucleo decide; el ejecutor solo cumple una orden autorizada.

extension   extension/fondo.js, sobre la sesion abierta de Chrome. Es el principal.
playwright  este modulo, para un navegador controlado y solo donde la politica lo permite.
visual      interfaz reservada para Computer Use; todavia no hay ninguno.
"""

from typing import Protocol

from backend import config
from backend.core import politicas

EXTENSION = config.RAIZ / "extension"


class Ejecutor(Protocol):
    def observar(self) -> dict:
        """{url, observacion, marcos}, lo que consume la API del agente."""

    def ejecutar(self, accion: dict) -> dict:
        """{hecho, motivo} de una accion que el nucleo ya autorizo."""


class EjecutorPlaywright:
    """Usa el mismo observador y actuador que la extension."""

    def __init__(self, pagina):
        self.pagina = pagina
        self._observar = (EXTENSION / "observador.js").read_text("utf-8")
        self._actuar = (EXTENSION / "actuador.js").read_text("utf-8")

    def _permitido(self) -> None:
        if not politicas.permite(self.pagina.url, "playwright"):
            raise PermissionError(
                f"No uso un navegador controlado aqui: {politicas.motivo(self.pagina.url)}"
            )

    def observar(self) -> dict:
        self._permitido()
        self.pagina.wait_for_load_state()
        vistas = []
        for marco in self.pagina.frames:
            marco.add_script_tag(content=self._observar)
            vistas.append(marco.evaluate("() => observar()"))
        principal = vistas[0]
        return {
            "url": self.pagina.url.split("?")[0].split("#")[0],
            "observacion": principal,
            "marcos": [
                {"origen": v["origen"], "texto": v["texto"]} for v in vistas[1:] if v.get("texto")
            ][:20],
        }

    def ejecutar(self, accion: dict) -> dict:
        self._permitido()
        if accion["tipo"] == "observar":
            self.pagina.wait_for_timeout(1500)
            return {"hecho": True, "motivo": ""}
        self.pagina.add_script_tag(content=self._actuar)
        antes = self.pagina.url
        resultado = self.pagina.evaluate("a => actuar(a)", accion)
        if accion["tipo"] in ("navegar", "volver") and resultado["hecho"]:
            try:
                self.pagina.wait_for_url(lambda u: u != antes, timeout=3000)
            except Exception:  # noqa: BLE001  (el nucleo comprueba que no cambio)
                pass
            self.pagina.wait_for_load_state()
        return resultado


class EjecutorVisual:
    """Hueco para Computer Use: recibira capturas y devolvera coordenadas. No implementado."""

    disponible = False

    def observar(self) -> dict:
        raise NotImplementedError("Todavia no hay ejecutor visual")

    def ejecutar(self, accion: dict) -> dict:
        raise NotImplementedError("Todavia no hay ejecutor visual")


def recorrer(api, ejecutor: Ejecutor, objetivo: str, limite: int = 300) -> dict:
    """Conduce una tarea de principio a fin contra la API del agente (como hace fondo.js)."""

    def pedir(metodo: str, ruta: str, **opciones) -> dict:
        r = api.request(metodo, ruta, **opciones)
        r.raise_for_status()
        return r.json()

    tarea = pedir("POST", "/agente/iniciar", json=ejecutor.observar() | {"objetivo": objetivo})
    for _ in range(limite):
        if tarea["pensando"]:
            tarea = pedir("GET", f"/agente/tareas/{tarea['id']}")
            continue
        if tarea["estado"] != "en_curso":
            break
        resultado = {"hecho": True, "motivo": ""}
        if tarea["accion"]:
            resultado = ejecutor.ejecutar(tarea["accion"])
        cuerpo = ejecutor.observar() | resultado | {"orden": tarea["orden"]}
        tarea = pedir("POST", f"/agente/{tarea['id']}/paso", json=cuerpo)
    return tarea
