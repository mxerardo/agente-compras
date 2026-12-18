from datetime import date

import pytest

from agente import reglas
from agente.esquemas import CotizacionExtraida, Proyecto

from conftest import ALFA, BAJIO, ESPERADO


def nivel(alertas, regla):
    return next(a.nivel for a in alertas if a.regla == regla)


def test_voc_en_frio_calculo(fichas):
    modulo = fichas[0][0]
    assert reglas.voc_frio(modulo, 0, 19) == pytest.approx(49.80 * 1.06625 * 19)


def test_voltaje_pasa_con_1100_y_falla_con_1000(fichas):
    modulo, (huawei, sma) = fichas[0][0], fichas[1]
    assert nivel(reglas.electricas(modulo, huawei, Proyecto()), "voc_frio") == "verde"
    assert nivel(reglas.electricas(modulo, sma, Proyecto()), "voc_frio") == "rojo"
    assert reglas.max_modulos_serie(modulo, sma, 0) == 18
    assert nivel(reglas.electricas(modulo, sma, Proyecto(modulos_en_serie=18)), "voc_frio") == "verde"


def test_vmp_bajo_el_minimo_mppt(fichas):
    modulo, sma = fichas[0][0], fichas[1][1]
    assert nivel(reglas.electricas(modulo, sma, Proyecto(modulos_en_serie=10)), "vmp_calor") == "amarillo"


@pytest.mark.parametrize("strings,esperado", [(1, "verde"), (2, "amarillo"), (3, "rojo")])
def test_corriente(fichas, strings, esperado):
    modulo, sma = fichas[0][0], fichas[1][1]
    alertas = reglas.electricas(modulo, sma, Proyecto(strings_por_mppt=strings))
    assert nivel(alertas, "corriente_mppt") == esperado


def test_sin_ficha_no_queda_en_verde(fichas):
    alertas = reglas.electricas(fichas[0][0], None, Proyecto())
    assert {a.nivel for a in alertas} == {"no_evaluada"}


@pytest.mark.parametrize("kwp,esperado", [(250.8, "verde"), (240, "amarillo")])
def test_potencia(kwp, esperado):
    assert reglas.potencia(kwp * 1000, Proyecto()).nivel == esperado


def test_potencia_sin_datos():
    assert reglas.potencia(None, Proyecto()).nivel == "no_evaluada"


def test_dc_ac_fuera_de_rango(fichas):
    assert reglas.dc_ac(250_800, fichas[1][0], 3, Proyecto()).nivel == "amarillo"


@pytest.mark.parametrize("vence,esperado", [
    ("2026-12-17", "rojo"), ("2026-12-18", "amarillo"), ("2026-12-22", "amarillo"),
    ("2026-12-23", "verde"), (None, "amarillo"), ("pronto", "amarillo")])
def test_vigencia(vence, esperado):
    assert reglas.vigencia(vence, date(2026, 12, 18)).nivel == esperado


def test_aritmetica():
    assert all(reglas.aritmetica(CotizacionExtraida(**v)).nivel == "verde" for v in ESPERADO.values())
    malo = CotizacionExtraida(**ESPERADO[ALFA])
    malo.partidas[0].subtotal += 100
    assert reglas.aritmetica(malo).nivel == "amarillo"
    malo = CotizacionExtraida(**ESPERADO[BAJIO])
    malo.total_documento += 500
    assert reglas.aritmetica(malo).nivel == "amarillo"


def test_alcance_sin_estructura():
    c = CotizacionExtraida(**ESPERADO[ALFA])
    c.partidas = c.partidas[:2]
    assert "estructura" in reglas.alcance(c, Proyecto())[0].detalle
