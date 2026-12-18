"""Validaciones técnicas y de compra: código determinista y funciones puras."""
import math
import re
from datetime import date

from .esquemas import Alerta, CotizacionExtraida, FichaInversor, FichaModulo, Proyecto

IVA = 0.16


def _a(nivel, regla, detalle):
    return Alerta(nivel=nivel, regla=regla, detalle=detalle)


def _norm(texto: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (texto or "").upper())


def buscar_ficha(modelo: str | None, fichas):
    buscado = _norm(modelo)
    if not buscado:
        return None
    return next((f for f in fichas if _norm(f.modelo) in buscado), None)


def voc_frio(m: FichaModulo, t_min: float, serie: int) -> float:
    return m.voc_v * (1 + m.coef_voc_pct / 100 * (t_min - 25)) * serie


def vmp_calor(m: FichaModulo, t_celda: float, serie: int) -> float:
    # La ficha no trae coeficiente de Vmp; se usa el de Pmax, que es conservador.
    return m.vmp_v * (1 + m.coef_pmax_pct / 100 * (t_celda - 25)) * serie


def max_modulos_serie(m: FichaModulo, inv: FichaInversor, t_min: float) -> int:
    return math.floor(inv.vdc_max_v / voc_frio(m, t_min, 1))


def electricas(m: FichaModulo | None, inv: FichaInversor | None, p: Proyecto) -> list[Alerta]:
    if m is None or inv is None:
        falta = "módulo" if m is None else "inversor"
        return [_a("no_evaluada", r, f"Sin ficha técnica del {falta} cotizado")
                for r in ("voc_frio", "vmp_calor", "corriente_mppt")]
    salida = []

    v = voc_frio(m, p.t_min_c, p.modulos_en_serie)
    detalle = (f"{p.modulos_en_serie} módulos en serie a {p.t_min_c:g} °C dan {v:,.0f} V; "
               f"{inv.marca} {inv.modelo} admite {inv.vdc_max_v:,.0f} V "
               f"(máximo {max_modulos_serie(m, inv, p.t_min_c)} módulos en serie)")
    salida.append(_a("rojo" if v > inv.vdc_max_v else "verde", "voc_frio", detalle))

    t_celda = p.t_max_c + p.delta_celda_c
    v = vmp_calor(m, t_celda, p.modulos_en_serie)
    salida.append(_a("amarillo" if v < inv.mppt_min_v else "verde", "vmp_calor",
                     f"Con celda a {t_celda:g} °C el string da {v:,.0f} V; "
                     f"mínimo MPPT {inv.mppt_min_v:,.0f} V"))

    isc = m.isc_a * p.strings_por_mppt
    imp = m.imp_a * p.strings_por_mppt
    detalle = (f"{p.strings_por_mppt} strings por MPPT: Isc {isc:.1f} A (máx. {inv.isc_max_mppt_a:g} A), "
               f"operación {imp:.1f} A (máx. {inv.i_max_mppt_a:g} A)")
    if isc > inv.isc_max_mppt_a:
        nivel = "rojo"
    elif imp > inv.i_max_mppt_a:
        nivel, detalle = "amarillo", detalle + ". El inversor recortará producción"
    else:
        nivel = "verde"
    salida.append(_a(nivel, "corriente_mppt", detalle))
    return salida


def arreglo(n_modulos: float, m: FichaModulo | None, inv: FichaInversor | None,
            n_inversores: float, p: Proyecto) -> list[Alerta]:
    salida = []
    if not n_modulos:
        return salida
    strings = n_modulos / p.modulos_en_serie
    if not strings.is_integer():
        salida.append(_a("amarillo", "strings",
                         f"{n_modulos:g} módulos no se reparten en strings de {p.modulos_en_serie}"))
    if inv and n_inversores:
        capacidad = n_inversores * inv.n_mppt * p.strings_por_mppt
        if math.ceil(strings) > capacidad:
            salida.append(_a("amarillo", "strings",
                             f"Se necesitan {math.ceil(strings)} strings y los inversores admiten {capacidad:g}"))
    return salida


def potencia(watts: float | None, p: Proyecto) -> Alerta:
    if not watts:
        return _a("no_evaluada", "potencia_total", "Sin cantidad o potencia de módulos")
    dif = watts / 1000 / p.kwp_objetivo - 1
    nivel = "amarillo" if abs(dif) > p.tolerancia_potencia + 1e-9 else "verde"
    return _a(nivel, "potencia_total",
              f"{watts / 1000:,.1f} kWp contra {p.kwp_objetivo:g} kWp objetivo ({dif:+.1%})")


def dc_ac(watts: float | None, inv: FichaInversor | None, n_inv: float, p: Proyecto) -> Alerta:
    if not watts or not inv or not n_inv:
        return _a("no_evaluada", "dc_ac", "Faltan datos de módulos o inversores")
    r = watts / 1000 / (inv.kw_ac * n_inv)
    nivel = "verde" if p.dcac_min <= r <= p.dcac_max else "amarillo"
    return _a(nivel, "dc_ac", f"Relación DC/AC {r:.2f} (rango {p.dcac_min:g} a {p.dcac_max:g})")


def vigencia(texto: str | None, fecha_compra: date) -> Alerta:
    try:
        vence = date.fromisoformat(texto or "")
    except ValueError:
        return _a("amarillo", "vigencia", "La cotización no indica una vigencia clara")
    dias = (vence - fecha_compra).days
    if dias < 0:
        return _a("rojo", "vigencia", f"Venció el {vence:%d/%m/%Y}, {-dias} días antes de la compra")
    if dias < 5:
        return _a("amarillo", "vigencia", f"Vence en {dias} días ({vence:%d/%m/%Y})")
    return _a("verde", "vigencia", f"Vigente hasta el {vence:%d/%m/%Y}")


def alcance(c: CotizacionExtraida, p: Proyecto) -> list[Alerta]:
    tipos = {x.tipo for x in c.partidas}
    faltan = [n for n in ("modulo", "inversor", "estructura") if n not in tipos]
    salida = []
    if faltan:
        salida.append(_a("amarillo", "alcance",
                         f"No cotiza: {', '.join(faltan)}. Su MXN/W no es comparable"))
    n_inv = sum(x.cantidad or 0 for x in c.partidas if x.tipo == "inversor")
    if n_inv and n_inv != p.num_inversores:
        salida.append(_a("amarillo", "alcance",
                         f"Cotiza {n_inv:g} inversores y el proyecto pide {p.num_inversores}"))
    return salida


def aritmetica(c: CotizacionExtraida) -> Alerta:
    fallas, suma = [], 0.0
    for x in c.partidas:
        if x.cantidad is None or x.precio_unitario is None:
            fallas.append(f"falta cantidad o precio en «{x.descripcion}»")
            continue
        calculado = x.cantidad * x.precio_unitario
        suma += calculado
        if x.subtotal is not None and abs(calculado - x.subtotal) > 1:
            fallas.append(f"«{x.descripcion}»: {calculado:,.2f} calculado contra {x.subtotal:,.2f} impreso")
    if c.total_documento is not None and not fallas:
        flete = c.flete or 0
        validos = [suma, suma + flete, suma * (1 + IVA), (suma + flete) * (1 + IVA)]
        if min(abs(c.total_documento - v) for v in validos) > 1:
            fallas.append(f"el total impreso {c.total_documento:,.2f} no cuadra con las partidas")
    if fallas:
        return _a("amarillo", "aritmetica", "; ".join(fallas))
    return _a("verde", "aritmetica", "Cantidades, precios y total cuadran")
