"""Escribe demo/guia.pdf: un PDF de tres paginas, sin librerias.

Uso: python scripts/generar_guia.py
"""

from pathlib import Path

PAGINAS = (
    (
        "Guía del curso de ensayo (1/3): redes",
        "Este material es inventado y solo sirve para probar CertiAgent.",
        "Una red es un conjunto de equipos conectados que comparten recursos.",
        "El router conecta redes distintas y decide por dónde enviar cada paquete.",
        "El switch une los equipos de una misma red local.",
        "Para practicar: dibuja la red de tu casa y señala el router.",
    ),
    (
        "Guía del curso de ensayo (2/3): direcciones y protocolos",
        "Una dirección IP identifica a cada equipo dentro de una red.",
        "TCP confirma la entrega de los datos y reenvía lo que se pierde.",
        "UDP envía sin confirmar y por eso responde antes.",
        "Una videollamada suele usar UDP; la descarga de un archivo usa TCP.",
    ),
    (
        "Guía del curso de ensayo (3/3): el entorno de usuario",
        "La interfaz gráfica muestra ventanas, iconos y menús.",
        "En Linux, el gestor de sesión pide el usuario y abre el escritorio.",
        "El entorno de usuario reúne cuentas, grupos y variables como PATH.",
        "Fin de la guía.",
    ),
)


def literal(texto: str) -> bytes:
    crudo = texto.encode("cp1252")
    for signo in (b"\\", b"(", b")"):
        crudo = crudo.replace(signo, b"\\" + signo)
    return b"(" + crudo + b")"


def contenido(lineas) -> bytes:
    titulo, *resto = lineas
    ordenes = [b"BT /F2 15 Tf 56 780 Td " + literal(titulo) + b" Tj ET"]
    for i, linea in enumerate(resto):
        ordenes.append(b"BT /F1 11 Tf 56 %d Td " % (745 - 20 * i) + literal(linea) + b" Tj ET")
    return b"\n".join(ordenes)


def crear_pdf() -> bytes:
    fuente = b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>"
    hijas = b" ".join(b"%d 0 R" % (5 + 2 * i) for i in range(len(PAGINAS)))
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(PAGINAS), hijas),
        fuente % b"Helvetica",
        fuente % b"Helvetica-Bold",
    ]
    for i, lineas in enumerate(PAGINAS):
        flujo = contenido(lineas)
        objetos.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents %d 0 R "
            b"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>" % (6 + 2 * i)
        )
        objetos.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(flujo), flujo))
    salida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    posiciones = []
    for numero, objeto in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj\n%s\nendobj\n" % (numero, objeto)
    tabla = len(salida)
    salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    salida += b"".join(b"%010d 00000 n \n" % p for p in posiciones)
    salida += b"trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objetos) + 1)
    salida += b"startxref\n%d\n%%%%EOF\n" % tabla
    return bytes(salida)


if __name__ == "__main__":
    destino = Path(__file__).resolve().parents[1] / "demo" / "guia.pdf"
    destino.write_bytes(crear_pdf())
    print(f"{destino} ({destino.stat().st_size} bytes, {len(PAGINAS)} paginas)")
