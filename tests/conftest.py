import json

import pytest

from agente.esquemas import CotizacionExtraida, TipoCambio
from agente.flujo import MUESTRAS, cargar_fichas
from agente.modelo import Respuesta

ESPERADO = json.loads((MUESTRAS / "esperado.json").read_text(encoding="utf-8"))
ALFA, BAJIO, CENTRO = ESPERADO


@pytest.fixture
def cotizaciones():
    return {k: CotizacionExtraida(**v) for k, v in ESPERADO.items()}


@pytest.fixture
def fichas():
    return cargar_fichas()


@pytest.fixture
def fx():
    return TipoCambio(valor=18.5, fuente="prueba")


class ClienteFalso:
    """Devuelve respuestas en orden, sin red."""

    def __init__(self, *datos):
        self.datos, self.llamadas = list(datos), []

    def extraer(self, sistema, contenido, clase):
        self.llamadas.append(contenido)
        d = self.datos.pop(0)
        if isinstance(d, Exception):
            raise d
        return Respuesta(d, 1000, 0, 200, 0.001, "falso")
