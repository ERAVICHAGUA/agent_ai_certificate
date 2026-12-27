"""Abre el navegador del proyecto para que inicies sesion a mano.

La sesion queda guardada en browser-profile/. Aqui no hay automatizacion.
"""

from playwright.sync_api import Error, sync_playwright

from backend.auth import gestor


def main():
    with sync_playwright() as pw:
        contexto = gestor.abrir_contexto(pw)
        pagina = contexto.pages[0] if contexto.pages else contexto.new_page()
        print("Inicia sesion con usuario y clave en tus plataformas y cierra el navegador.")
        print("El acceso con Google no funciona aqui; para esas cuentas usa la extension.")
        try:
            pagina.wait_for_event("close", timeout=0)
            while contexto.pages:
                contexto.pages[0].wait_for_event("close", timeout=0)
            contexto.close()
        except Error:
            pass  # el navegador ya se cerro
    print("Sesion guardada.")


if __name__ == "__main__":
    main()
