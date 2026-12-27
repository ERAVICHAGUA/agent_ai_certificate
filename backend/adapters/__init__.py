"""Eleccion del adaptador: primero los especializados, al final el generico."""

from backend.adapters.generic import GenericPlatformAdapter
from backend.adapters.linux_foundation import LinuxFoundationAdapter

ADAPTADORES = (LinuxFoundationAdapter, GenericPlatformAdapter)


def adaptador_para(pagina):
    for clase in ADAPTADORES:
        if clase.detect_platform(pagina.url):
            return clase(pagina)
    return None
