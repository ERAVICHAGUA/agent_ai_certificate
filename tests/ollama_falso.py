"""Servidor que imita la API de Ollama. Es un modelo SIMULADO: no mide ni prueba a Qwen3.

Sirve para recorrer el camino real (HTTP, esquema JSON, texto enviado) sin descargar nada.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Falso(ThreadingHTTPServer):
    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Peticion)
        self.pedidos: list[dict] = []
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"


# "Sabe" las respuestas de la academia: prueba el circuito, no la capacidad de un modelo
SABE = ("Router", "La direccion IP")


def _respuesta(formato: dict, pedido: str = "") -> dict:
    campos = formato.get("properties", {})
    if "herramienta" in campos:
        return {"herramienta": "abrir", "numero": 1, "consulta": "", "motivo": "SIMULADO"}
    if "eleccion" in campos:
        return {"eleccion": 1, "motivo": "SIMULADO"}
    if "capitulos" in campos:
        return {"capitulos": [1], "motivo": "SIMULADO"}
    if "opcion" in campos:
        for linea in pedido.splitlines():
            numero, _, texto = linea.partition(". ")
            if numero.isdigit() and texto in SABE:
                return {"opcion": int(numero)}
        return {"opcion": 1}
    if "conceptos" in campos:
        return {"resumen": "SIMULADO resumen.", "conceptos": [], "preguntas": []}
    if "preguntas" in campos:
        n = campos["preguntas"]["minItems"]
        return {
            "preguntas": [
                {"pregunta": f"SIMULADA pregunta {i}?", "respuesta": f"respuesta {i}"}
                for i in range(1, n + 1)
            ]
        }
    if "ejemplos" in campos:
        return {"explicacion": "SIMULADO explicacion.", "ejemplos": ["caso uno", "caso dos"]}
    if "explicacion" in campos:
        return {"explicacion": "SIMULADO explicacion."}
    if "resumen" in campos:
        return {"resumen": "SIMULADO union."}
    return {"herramientas": []}


class _Peticion(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def _enviar(self, datos: dict):
        cuerpo = json.dumps(datos).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        self._enviar({"models": [{"name": "qwen3:1.7b"}]})

    def do_POST(self):
        pedido = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.pedidos.append(pedido)
        self._enviar(
            {
                "message": {
                    "content": json.dumps(
                        _respuesta(pedido["format"], pedido["messages"][-1]["content"])
                    )
                }
            }
        )
