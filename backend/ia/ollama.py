"""Ollama por su API local. El contenido de las paginas no sale del equipo."""

from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from backend.ia.proveedor import ErrorIA, EstadoIA, Respuesta

LOCALES = {"127.0.0.1", "localhost", "::1"}
CONTEXTO = 4096  # tokens; con 8 GB de RAM no conviene mas
MAX_CARACTERES = 8000  # deja sitio para las instrucciones y la respuesta
ESPERA = httpx.Timeout(120, connect=2)  # la primera llamada carga el modelo


class ProveedorOllama:
    def __init__(self, url: str, modelo: str, transporte: httpx.BaseTransport | None = None):
        self.url, self.modelo, self.transporte = url, modelo, transporte
        self.metricas: dict = {}

    def _pedir(self, metodo: str, ruta: str, **opciones) -> dict:
        if urlsplit(self.url).hostname not in LOCALES:
            raise ErrorIA("OLLAMA_URL debe apuntar a este equipo")
        if "cloud" in self.modelo.lower():
            raise ErrorIA("Los modelos en la nube no estan permitidos")
        try:
            # trust_env=False: ningun proxy del sistema ve las peticiones
            with httpx.Client(
                base_url=self.url, transport=self.transporte, trust_env=False, timeout=ESPERA
            ) as cliente:
                respuesta = cliente.request(metodo, ruta, **opciones)
                respuesta.raise_for_status()
                datos = respuesta.json()
        except httpx.TimeoutException as error:
            raise ErrorIA("Ollama no respondio a tiempo") from error
        except httpx.ConnectError as error:
            raise ErrorIA("Ollama no esta abierto o no esta instalado") from error
        except (httpx.HTTPError, ValueError) as error:
            raise ErrorIA(f"Ollama devolvio un error: {error}"[:200]) from error
        if not isinstance(datos, dict):
            raise ErrorIA("Respuesta inesperada de Ollama")
        return datos

    def estado(self) -> EstadoIA:
        try:
            nombres = {m.get("name") for m in self._pedir("GET", "/api/tags").get("models", [])}
        except ErrorIA as error:
            return EstadoIA(False, self.modelo, str(error))
        if self.modelo not in nombres:
            return EstadoIA(False, self.modelo, f"Falta el modelo: ollama pull {self.modelo}")
        return EstadoIA(True, self.modelo, "listo")

    def en_memoria(self) -> list[dict]:
        return self._pedir("GET", "/api/ps").get("models", [])

    def generar(
        self, sistema: str, usuario: str, formato: type[Respuesta], limite: int = 600
    ) -> Respuesta:
        datos = self._pedir(
            "POST",
            "/api/chat",
            json={
                "model": self.modelo,
                "messages": [
                    {"role": "system", "content": sistema},
                    {"role": "user", "content": usuario[:MAX_CARACTERES]},
                ],
                "format": formato.model_json_schema(),
                "think": False,
                "stream": False,
                "keep_alive": "2m",  # libera memoria pronto: el equipo tiene 8 GB
                "options": {"temperature": 0, "num_ctx": CONTEXTO, "num_predict": limite},
            },
        )
        claves = ("total_duration", "load_duration", "eval_count", "eval_duration")
        self.metricas = {k: datos.get(k) for k in claves}
        if datos.get("done_reason") == "length":
            raise ErrorIA("La respuesta del modelo quedo cortada")
        try:
            return formato.model_validate_json(datos["message"]["content"])
        except (KeyError, TypeError, ValidationError) as error:
            raise ErrorIA("El modelo no respondio con el formato pedido") from error
