"""Sirve la carpeta demo en este equipo: tipos MIME fijos y sin cache del navegador.

Los tipos se declaran aqui para no depender del registro de Windows, y "no-store" evita que
Chrome siga mostrando una version vieja de una pagina o del PDF.
"""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DEMO = Path(__file__).resolve().parents[1] / "demo"


class Demo(SimpleHTTPRequestHandler):
    extensions_map = {
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".pdf": "application/pdf",
        "": "application/octet-stream",
    }

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_head(self):
        # sin esto el navegador puede recibir "304 sin cambios" de una copia vieja
        del self.headers["If-Modified-Since"]
        return super().send_head()


def crear_servidor(puerto: int = 8010) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", puerto), partial(Demo, directory=str(DEMO)))


if __name__ == "__main__":
    print("Curso de ensayo: http://127.0.0.1:8010/curso.html")
    try:
        crear_servidor().serve_forever()
    except KeyboardInterrupt:
        pass
    except OSError as error:
        print(f"No pude abrir el puerto 8010 ({error}). Cierra la otra ventana de la demo.")
        raise SystemExit(1) from None
