"""Tablas. Se agregan cuando una funcion las necesita."""

from datetime import date, datetime

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database.conexion import Base


class Plataforma(Base):
    __tablename__ = "platforms"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), unique=True)
    cursos: Mapped[list["Curso"]] = relationship(back_populates="plataforma")


class Curso(Base):
    __tablename__ = "courses"
    __table_args__ = (UniqueConstraint("plataforma_id", "codigo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plataforma_id: Mapped[int] = mapped_column(ForeignKey("platforms.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(250))
    url: Mapped[str] = mapped_column(String(500), unique=True)
    codigo: Mapped[str | None] = mapped_column(String(30))
    descripcion: Mapped[str | None] = mapped_column(String(2000))
    progreso: Mapped[float | None]
    categoria: Mapped[str | None] = mapped_column(String(80), index=True)
    # None significa "sin verificar", nunca "gratis"
    precio_curso: Mapped[float | None]
    precio_examen: Mapped[float | None]
    precio_certificado: Mapped[float | None]
    fecha_verificacion: Mapped[date | None]

    plataforma: Mapped[Plataforma] = relationship(back_populates="cursos")
    modulos: Mapped[list["Modulo"]] = relationship(
        cascade="all, delete-orphan", order_by="Modulo.posicion"
    )


class Modulo(Base):
    __tablename__ = "course_modules"

    id: Mapped[int] = mapped_column(primary_key=True)
    curso_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), index=True)
    posicion: Mapped[int]
    titulo: Mapped[str] = mapped_column(String(250))
    tipo: Mapped[str] = mapped_column(String(30))
    requiere_persona: Mapped[bool]
    # None: la plataforma no lo mostro
    completado: Mapped[bool | None]

    lecciones: Mapped[list["Leccion"]] = relationship(
        cascade="all, delete-orphan", order_by="Leccion.posicion"
    )
    marca: Mapped["IndicadorModulo | None"] = relationship(cascade="all, delete-orphan")

    @property
    def indicador(self) -> str | None:
        return self.marca.texto if self.marca else None


class Leccion(Base):
    """Submodulo. Tabla nueva: las bases ya creadas no cambian."""

    __tablename__ = "course_lessons"

    id: Mapped[int] = mapped_column(primary_key=True)
    modulo_id: Mapped[int] = mapped_column(ForeignKey("course_modules.id"), index=True)
    posicion: Mapped[int]
    titulo: Mapped[str] = mapped_column(String(250))
    tipo: Mapped[str] = mapped_column(String(30))
    requiere_persona: Mapped[bool]
    completado: Mapped[bool | None]
    indicador: Mapped[str | None] = mapped_column(String(40))


class IndicadorModulo(Base):
    __tablename__ = "course_module_indicators"

    modulo_id: Mapped[int] = mapped_column(ForeignKey("course_modules.id"), primary_key=True)
    texto: Mapped[str] = mapped_column(String(40))


class Tarea(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    instruccion: Mapped[str] = mapped_column(String(500))
    # en_curso, pausada, detenida, terminada, requiere_persona, error
    estado: Mapped[str] = mapped_column(String(20), default="en_curso", index=True)
    mensaje: Mapped[str | None] = mapped_column(String(500))
    # Pagina sobre la que se creo: solo se reanuda en ella
    url: Mapped[str | None] = mapped_column(String(500))
    creada: Mapped[datetime] = mapped_column(default=datetime.now)
    pasos: Mapped[list["Paso"]] = relationship(
        cascade="all, delete-orphan", order_by="Paso.posicion"
    )


class Paso(Base):
    __tablename__ = "task_steps"

    id: Mapped[int] = mapped_column(primary_key=True)
    tarea_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), index=True)
    posicion: Mapped[int]
    herramienta: Mapped[str] = mapped_column(String(40))
    argumentos: Mapped[dict] = mapped_column(JSON, default=dict)
    # pendiente, hecho, requiere_persona, no_disponible, omitido, error
    estado: Mapped[str] = mapped_column(String(20), default="pendiente")
    detalle: Mapped[str | None] = mapped_column(String(500))


class ActividadActual(Base):
    """Donde se quedo la persona en cada curso. Tabla aparte: no altera las existentes."""

    __tablename__ = "course_current_activity"

    curso_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), primary_key=True)
    capitulo: Mapped[str | None] = mapped_column(String(250))
    actividad: Mapped[str | None] = mapped_column(String(250))
    tipo: Mapped[str | None] = mapped_column(String(30))
    visto: Mapped[datetime | None]


class MensajeChat(Base):
    """Memoria de la conversacion del panel. Se puede borrar desde el panel."""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    curso: Mapped[str] = mapped_column(String(500), index=True)  # direccion del curso
    rol: Mapped[str] = mapped_column(String(10))  # persona o agente
    texto: Mapped[str] = mapped_column(String(6000))
    herramientas: Mapped[list] = mapped_column(JSON, default=list)
    creado: Mapped[datetime] = mapped_column(default=datetime.now)


class Conocimiento(Base):
    """Lo estudiado. Se guarda el resultado, no el texto de la leccion."""

    __tablename__ = "knowledge_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    curso: Mapped[str] = mapped_column(String(500), index=True)
    capitulo: Mapped[str] = mapped_column(String(250))
    leccion: Mapped[str] = mapped_column(String(250))
    huella: Mapped[str] = mapped_column(String(16))  # del texto estudiado
    datos: Mapped[dict] = mapped_column(JSON)
    creado: Mapped[datetime] = mapped_column(default=datetime.now)


class AccionRegistrada(Base):
    __tablename__ = "agent_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    curso: Mapped[str] = mapped_column(String(500), index=True)
    detalle: Mapped[str] = mapped_column(String(300))
    hecho: Mapped[bool]
    creado: Mapped[datetime] = mapped_column(default=datetime.now)


class EjecucionAgente(Base):
    """Una tarea autonoma. Todo su estado esta aqui para poder reanudarla."""

    __tablename__ = "agent_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    objetivo: Mapped[str] = mapped_column(String(500))
    curso: Mapped[str] = mapped_column(String(500), index=True)
    plataforma: Mapped[str] = mapped_column(String(120))
    estado: Mapped[str] = mapped_column(String(30), index=True)
    datos: Mapped[dict] = mapped_column(JSON)
    creado: Mapped[datetime] = mapped_column(default=datetime.now)


class Memoria(Base):
    """Aprendizaje pasivo: que se guardo, de donde y cuando. La huella evita duplicados."""

    __tablename__ = "memory_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    huella: Mapped[str] = mapped_column(String(64), unique=True)
    tipo: Mapped[str] = mapped_column(String(20), index=True)
    plataforma: Mapped[str] = mapped_column(String(120))
    curso: Mapped[str] = mapped_column(String(500), index=True)
    actividad: Mapped[str] = mapped_column(String(500))
    contenido: Mapped[str] = mapped_column(String(30000))
    creado: Mapped[datetime] = mapped_column(default=datetime.now)
