"""Ciclo observar, decidir, actuar y verificar sobre la pestana de la persona.

Decide una accion cada vez. El panel la ejecuta, vuelve a observar y aqui se comprueba.
Nunca repite una accion y tiene un tope, asi que no puede quedarse en bucle.
"""

import re
from urllib.parse import urlsplit

from backend.agent.intenciones import Meta
from backend.agent.observacion import Elemento, Observacion
from backend.agent.planificador import normalizar

MAX_ACCIONES = 12
MAX_FALLOS = 2
# Desplegables que abren el indice de un curso, y los que solo quiza lo contienen
INDICE = r"\b(lessons|lecciones|temario|syllabus|curriculum|contenido del curso|course content)\b"
MENU = r"\b(menu|indice|contenido|contents)\b"
CAPITULO = (
    r"^(expand |collapse )?\d{1,2}\b"
    r"|\b(capitulo|chapter|modulo|module|seccion|section|unidad|unit)\b"
)
AJENOS = (
    r"\b(account|cuenta|perfil|profile|bookmark|notificaci\w*|notification\w*|idioma|language"
    r"|share|compartir|hide|ocultar)\b"
)


class Ciclo:
    def __init__(self, metas: list[Meta], nivel: str, motivo: str):
        self.pendientes = list(metas)
        self.nivel, self.motivo = nivel, motivo
        self.hechas: set = set()
        self.total = self.fallos = 0
        self.actual: dict | None = None
        self.previo: tuple = ([], set())
        self.avisos: list[str] = []
        self.incompleta = False  # algo pedido no se pudo hacer
        self.sin_destino = False  # no se llego a la leccion pedida

    def siguiente(self, o: Observacion) -> dict | None:
        """La proxima accion, o None cuando no queda nada que hacer."""
        while self.pendientes:
            if self.total >= MAX_ACCIONES:
                self.avisos.append(f"Me detengo tras {MAX_ACCIONES} acciones.")
                self._abandonar()
                break
            if self.fallos >= MAX_FALLOS:
                self.avisos.append("Me detengo: dos acciones seguidas no tuvieron efecto.")
                self._abandonar()
                break
            meta = self.pendientes[0]
            if self.nivel == "ninguna" or (meta.tipo == "navegar" and self.nivel != "navegar"):
                self.avisos.append(f"No lo hago en este sitio: {self.motivo}.")
                self.incompleta = True
                self.sin_destino = self.sin_destino or meta.tipo == "navegar"
                self.pendientes.pop(0)
                continue
            self.previo = (list(self.pendientes), set(self.hechas))
            accion = self._elegir(meta, o)
            if accion is None:
                self.pendientes.pop(0)
                continue
            self.total += 1
            self.actual = accion
            return accion
        self.pendientes = []
        return None

    def _abandonar(self) -> None:
        self.incompleta = True
        self.sin_destino = self.sin_destino or any(m.tipo == "navegar" for m in self.pendientes)

    def devolver(self) -> None:
        """La accion pedida no llego a ejecutarse (pausa): se podra volver a pedir."""
        if self.actual:
            self.pendientes, self.hechas = self.previo
            self.total -= 1
            self.actual = None

    def _elegir(self, meta: Meta, o: Observacion) -> dict | None:
        if meta.tipo == "desplazar":
            self.pendientes[0] = Meta("fin")
            return {
                "tipo": "desplazar",
                "destino": meta.objetivo,
                "texto": f"Desplazar hacia {meta.objetivo}",
            }
        if meta.tipo in ("expandir", "contraer"):
            return self._desplegable(meta, o)
        if meta.tipo == "navegar":
            return self._enlace(meta, o)
        if meta.tipo == "abrir_recurso":
            return self._recurso(meta, o)
        return None

    def _nueva(self, tipo: str, e: Elemento, texto: str) -> dict | None:
        # La marca no usa ref: cambia en cada observacion
        marca = (tipo, e.nombre, e.controla, e.href)
        if marca in self.hechas:
            return None
        self.hechas.add(marca)
        return {"tipo": tipo, "ref": e.ref, "nombre": e.nombre, "texto": texto, "href": e.href}

    def _desplegable(self, meta: Meta, o: Observacion) -> dict | None:
        abrir = meta.tipo == "expandir"
        todos = [
            e
            for e in o.elementos
            if e.expandido is not None
            and e.nombre
            and not e.formulario
            and not e.deshabilitado
            and not e.href
            and not re.search(AJENOS, normalizar(e.nombre))
        ]
        verbo = "Abrir" if abrir else "Cerrar"
        cambiables = [e for e in todos if e.expandido is not abrir]
        objetivo = meta.objetivo
        if objetivo == "menu":
            indice = [e for e in todos if re.search(INDICE, normalizar(e.nombre))]
            # Si el indice ya esta a la vista no se toca ningun otro menu
            lista = [e for e in indice if e in cambiables] or (
                [] if indice else [e for e in cambiables if re.search(MENU, normalizar(e.nombre))]
            )
        elif objetivo == "todo":
            lista = cambiables
        elif objetivo == "capitulos":
            lista = [e for e in cambiables if re.search(CAPITULO, normalizar(e.nombre))]
        elif objetivo.isdigit():
            n = int(objetivo)
            patron = rf"^0?{n}\b|\b(capitulo|chapter|modulo|module|seccion|section) 0?{n}\b"
            lista = [e for e in cambiables if re.search(patron, normalizar(e.nombre))]
        else:
            lista = [e for e in cambiables if objetivo and objetivo in normalizar(e.nombre)]
        # Lo pedido puede estar dentro del indice todavia cerrado: primero se abre
        buscado = CAPITULO if objetivo == "capitulos" or objetivo.isdigit() else re.escape(objetivo)
        if (
            abrir
            and not lista
            and objetivo not in ("menu", "todo", "")
            and not any(re.search(buscado, normalizar(e.nombre)) for e in todos)
        ):
            lista = [e for e in cambiables if re.search(f"{INDICE}|{MENU}", normalizar(e.nombre))]
        for e in lista:
            if accion := self._nueva(meta.tipo, e, f"{verbo} «{e.nombre}»"):
                return accion
        if not any(m[0] == meta.tipo for m in self.hechas):
            estado = "abierto" if abrir else "cerrado"
            if objetivo == "menu":
                ya = [e for e in todos if re.search(f"{INDICE}|{MENU}", normalizar(e.nombre))]
            elif objetivo == "todo":
                ya = todos
            elif objetivo == "capitulos" or objetivo.isdigit():
                patron = CAPITULO if objetivo == "capitulos" else rf"^0?{int(objetivo)}\b"
                ya = [e for e in todos if re.search(patron, normalizar(e.nombre))]
            else:
                ya = [e for e in todos if objetivo and objetivo in normalizar(e.nombre)]
            if ya and all(e.expandido is abrir for e in ya):
                nombres = ", ".join(f"«{e.nombre}»" for e in ya[:4])
                self.avisos.append(f"Ya estaba {estado}: {nombres}.")
            else:
                self.avisos.append(f"No encontre nada que {verbo.lower()}.")
                self.incompleta = True
        return None

    def _enlace(self, meta: Meta, o: Observacion) -> dict | None:
        origen = urlsplit(o.url)[:2]
        enlaces = [
            e
            for e in o.elementos
            if e.tipo == "enlace" and e.href and urlsplit(e.href)[:2] == origen
        ]
        directos = [e for e in enlaces if re.match(r"(siguiente|next)\b", normalizar(e.nombre))]
        if meta.objetivo == "siguiente" and directos:
            # si el mismo destino esta en el indice, se usa ese nombre
            mismos = [e for e in enlaces if e.href == directos[0].href and e not in directos]
            elegidos = (mismos or directos)[:1]
        elif meta.objetivo == "siguiente":
            donde = next((i for i, e in enumerate(enlaces) if e.actual or e.href == o.url), None)
            elegidos = enlaces[donde + 1 : donde + 2] if donde is not None else []
        else:
            buscado = meta.objetivo
            elegidos = [e for e in enlaces if buscado and buscado in normalizar(e.nombre)]
        if not elegidos:
            if meta.objetivo != "siguiente" and (accion := self._abrir_indice(o)):
                return accion
            self.pendientes[0] = Meta("fin")
            self.avisos.append("No encontre ese enlace. Abre el indice del curso.")
            self.incompleta = self.sin_destino = True
            return None
        self.pendientes[0] = Meta("fin")
        return self._nueva("navegar", elegidos[0], f"Abrir «{elegidos[0].nombre}»")

    def _abrir_indice(self, o: Observacion) -> dict | None:
        """La leccion no esta a la vista: abre el indice y sus capitulos hasta encontrarla."""
        for e in o.elementos:
            nombre = normalizar(e.nombre)
            if (
                e.expandido is False
                and not (e.href or e.formulario or e.deshabilitado)
                and re.search(f"{INDICE}|{MENU}|{CAPITULO}", nombre)
                and not re.search(AJENOS, nombre)
                and (accion := self._nueva("expandir", e, f"Abrir «{e.nombre}»"))
            ):
                return accion
        return None

    def _recurso(self, meta: Meta, o: Observacion) -> dict | None:
        ajenos = urlsplit(o.url)[1]
        candidatos = [
            e
            for e in o.elementos
            if e.href
            and e.href.startswith(("https://", "http://127.0.0.1", "http://localhost"))
            and (e.tipo == "documento" or urlsplit(e.href)[1] != ajenos)
        ]
        lista = [e for e in candidatos if meta.objetivo in normalizar(e.nombre)]
        if not meta.objetivo:
            lista = [e for e in candidatos if e.tipo == "documento"]
        self.pendientes[0] = Meta("fin")
        if len(lista) != 1:
            nombres = ", ".join(e.nombre for e in candidatos[:8]) or "ninguno"
            self.avisos.append(f"Dime cual recurso abrir. Veo: {nombres}.")
            return None
        e = lista[0]
        servidor = urlsplit(e.href)[1]
        return self._nueva("abrir_recurso", e, f"Abrir «{e.nombre}» ({servidor})")

    def verificar(self, hecho: bool, motivo: str, o: Observacion) -> tuple[bool, str]:
        """Comprueba con la observacion nueva que la accion tuvo efecto."""
        accion, self.actual = self.actual, None
        if accion is None:
            return False, "No habia ninguna accion pendiente"
        if hecho and accion["tipo"] in ("expandir", "contraer"):
            quiero = accion["tipo"] == "expandir"
            iguales = [
                e for e in o.elementos if e.nombre == accion["nombre"] and e.expandido is not None
            ]
            if iguales and not any(e.expandido is quiero for e in iguales):
                hecho, motivo = False, "La pagina sigue igual"
        if hecho and accion["tipo"] == "navegar" and o.url != accion["href"]:
            hecho, motivo = False, "La pagina no cambio a esa direccion"
        self.fallos = 0 if hecho else self.fallos + 1
        if not hecho:
            self.incompleta = True
            self.sin_destino = self.sin_destino or accion["tipo"] == "navegar"
        texto = accion["texto"] + ("" if hecho else f": {motivo}")
        if not hecho:
            self.avisos.append(f"No se pudo: {texto}.")
        return hecho, texto
