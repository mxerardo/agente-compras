"""Orquesta: PDF -> extracción -> evaluación. Lo usan la app, las pruebas y los scripts."""
import hashlib
import json
import time
from pathlib import Path

from . import bitacora, comparador
from .esquemas import (CotizacionExtraida, FichaInversor, FichaModulo, FichasExtraidas, Pesos,
                       Proyecto, Resultado, TipoCambio)
from .extraccion import extraer
from .lectura import ErrorLectura, leer_pdf
from .modelo import ErrorModelo

MUESTRAS = Path(__file__).resolve().parent.parent / "datos_muestra"


def cargar_fichas(ruta: Path = MUESTRAS / "fichas.json"):
    d = json.loads(ruta.read_text(encoding="utf-8"))
    return ([FichaModulo(**m) for m in d["modulos"]], [FichaInversor(**i) for i in d["inversores"]])


def evaluar(cotizaciones: dict[str, CotizacionExtraida], proyecto: Proyecto, pesos: Pesos,
            fx: TipoCambio, fichas=None, errores=None, metricas=None) -> Resultado:
    """Sin modelo: se puede repetir al cambiar parámetros sin costo."""
    modulos, inversores = fichas or cargar_fichas()
    evs = [comparador.evaluar_una(a, c, proyecto, fx, modulos, inversores)
           for a, c in cotizaciones.items()]
    comparador.puntuar(evs, pesos)
    return Resultado(proyecto=proyecto, tipo_cambio=fx, cotizaciones=evs,
                     recomendacion=comparador.recomendar(evs, errores or {}),
                     errores=errores or {}, metricas=metricas or {})


def extraer_archivos(archivos: list[tuple[str, bytes]], cliente, clase=CotizacionExtraida):
    """Un archivo con error no detiene a los demás."""
    cotizaciones, errores, por_doc, respuestas = {}, {}, {}, []
    inicio = time.perf_counter()
    for nombre, datos in archivos:
        t0, propias = time.perf_counter(), []
        try:
            obj, propias = extraer(cliente, leer_pdf(datos), clase)
            cotizaciones[nombre] = obj
        except (ErrorLectura, ErrorModelo) as e:
            errores[nombre] = str(e)
            propias = getattr(e, "respuestas", [])
        respuestas += propias
        por_doc[nombre] = round(time.perf_counter() - t0, 2)
    metricas = {
        "segundos": round(time.perf_counter() - inicio, 2),
        "segundos_por_documento": por_doc,
        "tokens_entrada": sum(r.tokens_entrada for r in respuestas),
        "tokens_salida": sum(r.tokens_salida for r in respuestas),
        "costo_usd": round(sum(r.costo_usd for r in respuestas), 6),
        "modelo": ", ".join(sorted({r.modelo for r in respuestas})) or None,
    }
    return cotizaciones, errores, metricas


def sumar_metricas(a: dict, b: dict) -> dict:
    if not a:
        return b
    suma = {k: a[k] + b[k] for k in ("tokens_entrada", "tokens_salida")}
    suma["segundos"] = round(a["segundos"] + b["segundos"], 2)
    suma["costo_usd"] = round(a["costo_usd"] + b["costo_usd"], 6)
    suma["segundos_por_documento"] = a["segundos_por_documento"] | b["segundos_por_documento"]
    suma["modelo"] = b["modelo"] or a["modelo"]
    return suma


def procesar(archivos, proyecto, pesos, fx, cliente, fichas_pdf=(), ruta_bitacora=bitacora.RUTA):
    """Las fichas cargadas tienen prioridad sobre las incluidas."""
    modulos, inversores = cargar_fichas()
    nuevas, errores_fichas, m_fichas = {}, {}, {}
    if fichas_pdf:
        nuevas, errores_fichas, m_fichas = extraer_archivos(list(fichas_pdf), cliente, FichasExtraidas)
        modulos = [m for f in nuevas.values() for m in f.modulos] + modulos
        inversores = [i for f in nuevas.values() for i in f.inversores] + inversores
    fichas = (modulos, inversores)
    cotizaciones, errores, metricas = extraer_archivos(archivos, cliente)
    errores = errores_fichas | errores
    metricas = sumar_metricas(m_fichas, metricas)
    r = evaluar(cotizaciones, proyecto, pesos, fx, fichas, errores, metricas)
    entradas = list(archivos) + list(fichas_pdf)
    bitacora.registrar(r, {n: hashlib.sha256(d).hexdigest() for n, d in entradas}, ruta_bitacora)
    return r, fichas
