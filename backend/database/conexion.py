"""Motor y sesiones de SQLite."""

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def crear_motor(url: str) -> Engine:
    archivo = make_url(url).database
    if archivo and archivo != ":memory:":
        from pathlib import Path

        Path(archivo).parent.mkdir(parents=True, exist_ok=True)

    motor = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(motor, "connect")
    def activar_claves_foraneas(conexion, _registro):
        conexion.execute("PRAGMA foreign_keys=ON")

    return motor
