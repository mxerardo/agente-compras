from datetime import datetime, timezone

import pytest

from agente import bitacora, modelo
from agente.esquemas import CotizacionExtraida, Pesos, Proyecto
from agente.extraccion import extraer, verificar_citas
from agente.flujo import MUESTRAS, procesar
from agente.lectura import ErrorLectura, leer_pdf

from conftest import ALFA, BAJIO, CENTRO, ESPERADO, ClienteFalso


def pdf(nombre):
    return nombre, (MUESTRAS / nombre).read_bytes()


def test_pdf_de_muestra_texto_e_imagen():
    assert "USD 1,150.00" in leer_pdf(pdf(ALFA)[1]).texto  # sin letras de la marca de agua
    doc = leer_pdf(pdf(BAJIO)[1])
    assert doc.texto is None and doc.imagenes[0].startswith(b"\x89PNG")


def test_pdf_ilegible():
    with pytest.raises(ErrorLectura):
        leer_pdf(b"esto no es un pdf")


def test_reintenta_una_vez():
    cliente = ClienteFalso({"mal": 1}, ESPERADO[ALFA])
    obj, respuestas = extraer(cliente, leer_pdf(pdf(ALFA)[1]))
    assert obj.moneda == "USD" and len(respuestas) == 2 and len(cliente.llamadas) == 2


def test_un_fallo_no_detiene_los_demas(tmp_path, fx):
    ruta = str(tmp_path / "b.db")
    cliente = ClienteFalso(ESPERADO[ALFA], {"mal": 1}, {"mal": 2}, ESPERADO[CENTRO])
    archivos = [pdf(ALFA), pdf(BAJIO), pdf(CENTRO), ("roto.pdf", b"xx")]
    r, _ = procesar(archivos, Proyecto(), Pesos(), fx, cliente, ruta_bitacora=ruta)
    assert set(r.errores) == {BAJIO, "roto.pdf"} and len(r.cotizaciones) == 2
    assert r.metricas["costo_usd"] == pytest.approx(0.004)  # también cuenta los intentos fallidos
    fila, = bitacora.listar(ruta)
    assert fila["costo_usd"] == pytest.approx(0.004) and "roto.pdf" in fila["archivos"]


def test_cita_inventada_marca_dudoso():
    c = CotizacionExtraida(**ESPERADO[ALFA])
    c.citas = []
    verificar_citas(c, "texto cualquiera")
    assert "moneda" in c.campos_dudosos


def test_tarifa_pico_al_doble():
    pico = datetime(2026, 12, 18, 2, tzinfo=timezone.utc)      # viernes
    valle = datetime(2026, 12, 19, 2, tzinfo=timezone.utc)     # sábado
    assert modelo.costo(1_000_000, 0, 0, valle) == pytest.approx(0.15)
    assert modelo.costo(1_000_000, 0, 0, pico) == pytest.approx(0.30)


def test_esquema_estricto_sin_referencias():
    texto = str(modelo.esquema_estricto(CotizacionExtraida))
    assert "$ref" not in texto and "$defs" not in texto


def test_fichas_cargadas_tienen_prioridad(tmp_path, fx, fichas):
    nueva = fichas[1][1].model_copy(update={"vdc_max_v": 1100}).model_dump()
    cliente = ClienteFalso({"modulos": [], "inversores": [nueva]}, ESPERADO[CENTRO])
    r, _ = procesar([pdf(CENTRO)], Proyecto(), Pesos(), fx, cliente,
                    fichas_pdf=[("ficha.pdf", pdf(ALFA)[1])], ruta_bitacora=str(tmp_path / "b.db"))
    assert {a.regla for a in r.cotizaciones[0].alertas if a.nivel == "rojo"} == {"vigencia"}
    assert r.metricas["costo_usd"] == pytest.approx(0.002)


def test_campos_dudosos_solo_nombres_de_campo():
    with pytest.raises(ValueError):
        CotizacionExtraida(**ESPERADO[ALFA] | {"campos_dudosos": ["se ve una marca de agua"]})


def test_recupera_la_aclaracion_del_proveedor():
    sin = ESPERADO[CENTRO] | {"proveedor": "Fotovoltaica Centro"}
    obj, _ = extraer(ClienteFalso(sin), leer_pdf(pdf(CENTRO)[1]))
    assert obj.proveedor == "Fotovoltaica Centro (ficticia)"
