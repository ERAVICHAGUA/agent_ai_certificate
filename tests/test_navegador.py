"""Pruebas con paginas locales. No salen a internet."""

import shutil
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from backend.browser.motor import Navegador
from backend.security.reglas import AccionBloqueada, validar_url

PAGINAS = Path(__file__).parent / "paginas"


class Silencioso(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path == "/redirige":
            self.send_response(302)
            puerto = self.server.server_address[1]
            self.send_header("Location", f"http://localhost:{puerto}/modulo.html")
            self.end_headers()
            return
        super().do_GET()


@pytest.fixture(scope="module")
def sitio(tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("sitio")
    shutil.copytree(PAGINAS, carpeta, dirs_exist_ok=True)
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), partial(Silencioso, directory=carpeta))
    puerto = servidor.server_address[1]
    curso = carpeta / "curso.html"
    curso.write_text(curso.read_text("utf-8").replace("PUERTO", str(puerto)), "utf-8")
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{puerto}"
    servidor.shutdown()


@pytest.fixture
def nav(tmp_path):
    with Navegador({"127.0.0.1"}, perfil=tmp_path / "perfil", carpeta=tmp_path, visible=False) as n:
        yield n


@pytest.mark.parametrize(
    "url",
    [
        "file:///C:/secreto",
        "https://otro.com",
        "https://ejemplo.com.atacante.net",
        "https://usuario:clave@ejemplo.com",
    ],
)
def test_url_rechazada(url):
    with pytest.raises(AccionBloqueada):
        validar_url(url, {"ejemplo.com"})


def test_lee_la_pagina(nav, sitio):
    assert nav.abrir(f"{sitio}/curso.html")["titulo"] == "Curso de ejemplo"
    assert "Introducción a Linux" in nav.texto()
    assert "Ver temario" in nav.controles()["botones"]
    assert nav.progreso() == ["40"]


def test_navega_con_clic(nav, sitio):
    nav.abrir(f"{sitio}/curso.html")
    assert nav.clic("link", "Módulo 1")["titulo"] == "Módulo 1"


def test_pide_confirmacion_y_no_rinde_examenes(nav, sitio):
    nav.abrir(f"{sitio}/curso.html")
    with pytest.raises(AccionBloqueada, match="confirmacion"):
        nav.clic("button", "Comprar ahora")
    with pytest.raises(AccionBloqueada, match="evaluacion"):
        nav.clic("button", "Iniciar examen", confirmado=True)


def test_no_sale_a_otro_dominio(nav, sitio):
    nav.abrir(f"{sitio}/curso.html")
    try:
        nav.clic("link", "Sitio externo")
    except AccionBloqueada:
        pass
    assert "localhost" not in nav.pagina.url


def test_redireccion_a_otro_dominio(nav, sitio):
    with pytest.raises(AccionBloqueada):
        nav.abrir(f"{sitio}/redirige")
    assert "localhost" not in nav.pagina.url


def test_detecta_inicio_de_sesion(nav, sitio):
    assert nav.abrir(f"{sitio}/login.html")["requiere_usuario"] is True


def test_descarga_y_captura(nav, sitio):
    nav.abrir(f"{sitio}/curso.html")
    assert nav.descargar("link", "Descargar certificado").read_bytes().startswith(b"%PDF")
    assert nav.capturar("curso").stat().st_size > 0


def test_parada_de_emergencia(nav, sitio):
    nav.freno.touch()
    with pytest.raises(AccionBloqueada, match="Parada"):
        nav.abrir(f"{sitio}/curso.html")


def test_limite_de_acciones(nav, sitio):
    nav.restantes = 1
    nav.abrir(f"{sitio}/curso.html")
    with pytest.raises(AccionBloqueada, match="limite"):
        nav.texto()


def test_la_sesion_se_conserva(tmp_path):
    def abrir():
        return Navegador(set(), perfil=tmp_path / "perfil", carpeta=tmp_path, visible=False)

    galleta = {"name": "s", "value": "1", "url": "https://example.com", "expires": 2_000_000_000}
    with abrir() as n:
        n._contexto.add_cookies([galleta])
    with abrir() as n:
        assert [c["name"] for c in n._contexto.cookies()] == ["s"]
