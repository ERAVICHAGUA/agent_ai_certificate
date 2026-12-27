"""0.9.2 en Chromium: el acceso al reproductor se quita y se devuelve como lo haria la persona."""

from playwright.sync_api import expect

from tests.test_academia_extremo import modelo, montaje, recuerdos, terminar  # noqa: F401
from tests.test_reproductor import academia  # noqa: F401

LOCAL = "http://localhost/*"


def acceso(curso, accion: str, extension: str) -> None:
    """Acceso a sitios desde chrome://extensions, donde la persona lo concede o lo retira."""
    pagina = curso.context.new_page()
    pagina.goto("chrome://extensions")
    pagina.evaluate(
        """async ([id, accion, host]) => {
            const d = chrome.developerPrivate;
            if (accion === 'quitar') {
                const hostAccess = 'ON_SPECIFIC_SITES';
                await d.updateExtensionConfiguration({ extensionId: id, hostAccess });
                await d.addHostPermission(id, 'http://127.0.0.1/*').catch(() => {});
                await d.removeHostPermission(id, host).catch(() => {});
            } else {
                await d.addHostPermission(id, host);
            }
        }""",
        [extension, accion, LOCAL],
    )
    pagina.close()


def test_sin_permiso_avisa_una_vez_y_al_concederlo_sigue_solo(modelo, montaje):  # noqa: F811
    curso, abrir_panel, bd = montaje
    trabajador = curso.context.service_workers[0]
    extension = trabajador.url.split("/")[2]
    acceso(curso, "quitar", extension)
    assert not trabajador.evaluate(f"chrome.permissions.contains({{origins: ['{LOCAL}']}})")

    panel = abrir_panel()
    # el aviso nativo de Chrome no se puede pulsar en pruebas: se cierra sin conceder nada
    panel.evaluate("chrome.permissions.request = async () => true")
    panel.click("#iniciar")
    # el boton esta, dice de quien es, y las dos lecciones quedan en cola sin bucle
    expect(panel.locator("#agenteEstado")).to_have_text("falta un permiso", timeout=60000)
    expect(panel.locator("#agentePermitir")).to_be_visible()
    expect(panel.locator("#agentePermitir")).to_contain_text("localhost")
    expect(panel.locator("#agenteAviso")).to_contain_text("2 en cola")
    assert not [f for f in recuerdos(bd) if f.tipo == "leccion"]

    acceso(curso, "dar", extension)  # nadie pulsa Reanudar
    informe = terminar(panel)
    assert "Reproductores revisados: 2" in informe
    assert "Veces que interviniste: 1." in informe
    assert len([f for f in recuerdos(bd) if f.tipo == "leccion"]) == 2
