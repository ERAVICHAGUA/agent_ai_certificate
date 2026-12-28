"""Regresión del aviso observado en LFS101 en el navegador real, 2026-12-28."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.api import agente
from backend.auth import gestor
from backend.main import crear_app

URL = (
    "https://trainingportal.linuxfoundation.org/learn/course/"
    "introduction-to-linux-lfs101/user-environment/introduction?page=1"
)
TITULO = "Introduction to Linux (LFS101) - Introduction | The Linux Foundation"
AVISO = "Sign In/Register To Access"
TEXTO = (
    "In order to access the course content, you must be signed in to the "
    "Linux Foundation Learner Dashboard."
)


def test_aviso_real_sin_campo_de_clave():
    assert gestor.clasificar_estado(URL, f"{AVISO}\n{TEXTO}", False) == "requiere_login"
    assert gestor.clasificar_estado(URL, "Introduction\nLinux users", False) == "listo"
    assert (
        gestor.clasificar_estado("https://otro.example/curso", f"{AVISO}\n{TEXTO}", False)
        == "listo"
    )


def test_agente_pausa_ante_aviso_y_no_reintenta(monkeypatch, tmp_path):
    monkeypatch.setattr(agente, "PARADA", tmp_path / "DETENER")
    consultas = []

    def modelo():
        consultas.append(1)
        return None

    monkeypatch.setattr(agente, "_modelo", modelo)
    app = crear_app(f"sqlite:///{(tmp_path / 'acceso.db').as_posix()}")
    vista = {
        "url": URL,
        "observacion": {
            "url": URL,
            "titulo": TITULO,
            "encabezados": ["USER ENVIRONMENT Introduction", AVISO],
            "texto": TEXTO,
            "elementos": [{"ref": 1, "tipo": "desplegable", "nombre": "Menu", "expandido": False}],
        },
    }

    def comprobar(r):
        assert r.status_code == 200, r.text
        datos = r.json()
        assert datos["estado"] == "pausada"
        assert datos["accion"] is None
        assert "sesion" in datos["bloqueo"].lower()
        assert datos["avance_agente"]["inspeccionadas"] == 0
        return datos["id"]

    try:
        with TestClient(
            app,
            base_url="http://127.0.0.1",
            headers={"Origin": "chrome-extension://abc", "X-CertiAgent": "extension"},
        ) as api:
            identificador = comprobar(
                api.post(
                    "/agente/iniciar",
                    json=vista | {"objetivo": "Inspeccionar contenido autorizado"},
                )
            )
            comprobar(api.post(f"/agente/{identificador}/reanudar", json=vista))
            with Session(app.state.motor) as s:
                e = agente._fila(s, identificador).datos
                assert e["pasos"] == 0 and not e["actividades"]
                assert not e["ejercicios"]
                assert e["version_recorrido"] == "0.10.0"
            assert not consultas  # ni siquiera consulta Ollama con el aula bloqueada
            accesible = {
                **vista,
                "observacion": {
                    **vista["observacion"],
                    "encabezados": ["USER ENVIRONMENT Introduction"],
                    "texto": "Introduction",
                },
            }
            activa = api.post(f"/agente/{identificador}/reanudar", json=accesible).json()
            assert activa["id"] == identificador and activa["estado"] == "en_curso"
            assert activa["accion"] and len(consultas) == 1
            assert activa["avance_agente"]["inspeccionadas"] == 0
            previo = activa["orden"]
            comprobar(
                api.post(
                    f"/agente/{identificador}/paso",
                    json=vista | {"hecho": True, "orden": previo},
                )
            )
            assert len(consultas) == 1
            with Session(app.state.motor) as s:
                e = agente._fila(s, identificador).datos
                assert e["pasos"] == 1 and not e["actividades"]
    finally:
        app.state.motor.dispose()
