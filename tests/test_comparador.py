from datetime import date

import pytest

from agente.esquemas import Pesos, Proyecto, TipoCambio
from agente.exportar import a_csv, a_json
from agente.flujo import evaluar
from agente.tipo_cambio import SinTipoCambio, obtener_fix

from conftest import ALFA, BAJIO, CENTRO


def por_archivo(r):
    return {e.archivo: e for e in r.cotizaciones}


def test_normaliza_usd_flete_e_iva(cotizaciones, fx):
    e = por_archivo(evaluar(cotizaciones, Proyecto(), Pesos(), fx))
    assert e[ALFA].total_mxn_sin_iva == pytest.approx(62418 * 18.5)
    assert e[BAJIO].total_mxn_sin_iva == pytest.approx(1_432_968 / 1.16, abs=0.01)
    assert e[CENTRO].mxn_por_watt == pytest.approx(1_077_600 / 250_800, abs=1e-4)


def test_el_mas_barato_queda_descalificado(cotizaciones, fx):
    r = evaluar(cotizaciones, Proyecto(), Pesos(), fx)
    e = por_archivo(r)
    assert min(e.values(), key=lambda x: x.mxn_por_watt).archivo == CENTRO
    assert not e[CENTRO].elegible and e[CENTRO].puntaje is None
    assert "Bajío" in r.recomendacion.proveedor


def test_temperatura_alta_quita_voltaje_pero_sigue_vencida(cotizaciones, fx):
    e = por_archivo(evaluar(cotizaciones, Proyecto(t_min_c=15), Pesos(), fx))[CENTRO]
    rojas = {a.regla for a in e.alertas if a.nivel == "rojo"}
    assert rojas == {"vigencia"}


def test_los_pesos_cambian_el_ganador(cotizaciones, fx):
    r = evaluar(cotizaciones, Proyecto(), Pesos(precio=100, entrega=0, garantia=0, pago=0), fx)
    assert "Alfa" in r.recomendacion.proveedor


def test_sin_tipo_de_cambio(cotizaciones):
    r = evaluar(cotizaciones, Proyecto(), Pesos(), TipoCambio())
    alfa = por_archivo(r)[ALFA]
    assert not alfa.elegible and alfa.mxn_por_watt is None


def test_todos_descalificados(cotizaciones, fx):
    r = evaluar(cotizaciones, Proyecto(fecha_compra=date(2027, 6, 1)), Pesos(), fx)
    assert r.recomendacion.proveedor is None


def test_exportacion(cotizaciones, fx):
    r = evaluar(cotizaciones, Proyecto(), Pesos(), fx)
    assert b"MXN por watt" in a_csv(r) and b'"recomendacion"' in a_json(r)


def test_csv_neutraliza_formulas(cotizaciones, fx):
    cotizaciones[ALFA].proveedor = "=HYPERLINK(1)"
    assert b"'=HYPERLINK" in a_csv(evaluar(cotizaciones, Proyecto(), Pesos(), fx))


class Respuesta:
    status_code = 200

    def __init__(self, datos):
        self.datos = datos

    def raise_for_status(self):
        pass

    def json(self):
        return {"bmx": {"series": [{"datos": self.datos}]}}


def test_fix_salta_dias_sin_dato(monkeypatch):
    datos = [{"fecha": "18/12/2026", "dato": "18.1234"}, {"fecha": "19/12/2026", "dato": "N/E"}]
    monkeypatch.setattr("requests.get", lambda *a, **k: Respuesta(datos))
    fx = obtener_fix(date(2026, 12, 19), "x")
    assert (fx.valor, fx.fecha) == (18.1234, "18/12/2026")


def test_fix_sin_token():
    with pytest.raises(SinTipoCambio):
        obtener_fix(date(2026, 12, 18), None)


def test_fix_token_rechazado(monkeypatch):
    mala = Respuesta([])
    mala.status_code = 400
    monkeypatch.setattr("requests.get", lambda *a, **k: mala)
    with pytest.raises(SinTipoCambio, match="rechazó el token"):
        obtener_fix(date(2026, 12, 18), "x")
