"""Las pruebas no dependen de que Ollama este instalado ni abierto."""

import pytest


@pytest.fixture(autouse=True)
def sin_ollama(monkeypatch, tmp_path):
    monkeypatch.setenv("CERTIAGENT_IA", "off")
    # las pruebas no escriben en los registros de la persona
    monkeypatch.setattr("backend.api.panel.REGISTRO_ESTUDIO", tmp_path / "estudio.jsonl")
    monkeypatch.setattr("backend.api.agente.MATERIALES", tmp_path / "materiales")
    monkeypatch.setattr("backend.api.agente.PARADA", tmp_path / "DETENER")
