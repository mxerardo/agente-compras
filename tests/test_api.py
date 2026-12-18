"""Llama a DeepSeek de verdad:  pytest -m api"""
import pytest
from dotenv import load_dotenv

from agente.extraccion import extraer
from agente.flujo import MUESTRAS
from agente.lectura import leer_pdf
from agente.modelo import ClienteDeepSeek

from conftest import ESPERADO

load_dotenv()
pytestmark = pytest.mark.api

CAMPOS = ("moneda", "vigencia", "incluye_iva", "incluye_flete", "entrega_dias",
          "garantia_producto_anios", "anticipo_pct", "total_documento")


@pytest.mark.parametrize("nombre", ESPERADO)
def test_extraccion(nombre):
    obj, _ = extraer(ClienteDeepSeek(), leer_pdf((MUESTRAS / nombre).read_bytes()))
    esperado = ESPERADO[nombre]
    for campo in CAMPOS:
        assert getattr(obj, campo) == esperado[campo], campo
    if not esperado["incluye_flete"]:
        assert obj.flete == esperado["flete"]
    assert [(p.tipo, p.cantidad, p.precio_unitario) for p in obj.partidas] == \
        [(p["tipo"], p["cantidad"], p["precio_unitario"]) for p in esperado["partidas"]]
