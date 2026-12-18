"""Normaliza a MXN sin IVA y con flete, evalúa reglas, puntúa y redacta la justificación."""
from . import reglas
from .esquemas import (Alerta, CotizacionExtraida, Evaluacion, Pesos, Proyecto, Recomendacion,
                       TipoCambio)


def evaluar_una(archivo: str, c: CotizacionExtraida, p: Proyecto, fx: TipoCambio,
                modulos, inversores) -> Evaluacion:
    ev = Evaluacion(archivo=archivo, cotizacion=c)
    al = ev.alertas

    factor = None
    if c.moneda is None:
        al.append(Alerta(nivel="rojo", regla="moneda", detalle="No está clara la moneda"))
    elif c.moneda == "MXN":
        factor = 1.0
    elif fx.valor:
        factor = fx.valor
        al.append(Alerta(nivel="verde", regla="moneda",
                         detalle=f"USD a {fx.valor:.4f} MXN ({fx.fuente}, {fx.fecha or 's/f'})"))
    else:
        al.append(Alerta(nivel="rojo", regla="moneda", detalle="Cotiza en USD y no hay tipo de cambio"))

    if c.incluye_iva is None:
        al.append(Alerta(nivel="amarillo", regla="iva_flete",
                         detalle="No dice si incluye IVA; se tomó como sin IVA"))
    divisor = 1 + reglas.IVA if c.incluye_iva else 1
    flete = 0.0
    if not c.incluye_flete:
        if c.flete is not None:
            flete = c.flete
        else:
            al.append(Alerta(nivel="amarillo", regla="iva_flete",
                             detalle="No se sabe cuánto cuesta el flete; no está sumado"))

    completas = bool(c.partidas) and all(
        x.cantidad is not None and x.precio_unitario is not None for x in c.partidas)
    mods = [x for x in c.partidas if x.tipo == "modulo"]
    invs = [x for x in c.partidas if x.tipo == "inversor"]
    ficha_m = reglas.buscar_ficha(mods[0].modelo, modulos) if mods else None
    ficha_i = reglas.buscar_ficha(invs[0].modelo, inversores) if invs else None
    n_mod = sum(x.cantidad or 0 for x in mods)
    n_inv = sum(x.cantidad or 0 for x in invs)
    watts = sum((x.cantidad or 0) * (x.watts_unitario or (ficha_m.pmax_w if ficha_m else 0))
                for x in mods)
    ev.watts = watts or None

    if not completas:
        al.append(Alerta(nivel="rojo", regla="datos", detalle="Faltan cantidades o precios"))
    elif factor:
        subtotal = sum(x.cantidad * x.precio_unitario for x in c.partidas)
        ev.subtotal_mxn = round(subtotal / divisor * factor, 2)
        ev.flete_mxn = round(flete / divisor * factor, 2)
        ev.total_mxn_sin_iva = round(ev.subtotal_mxn + ev.flete_mxn, 2)
        if watts:
            ev.mxn_por_watt = round(ev.total_mxn_sin_iva / watts, 4)

    al.extend(reglas.electricas(ficha_m, ficha_i, p))
    if len({x.modelo for x in mods}) > 1 or len({x.modelo for x in invs}) > 1:
        al.append(Alerta(nivel="amarillo", regla="alcance",
                         detalle="Mezcla varios modelos; solo se revisó eléctricamente el primero"))
    al.extend(reglas.arreglo(n_mod, ficha_m, ficha_i, n_inv, p))
    al.append(reglas.potencia(ev.watts, p))
    al.append(reglas.dc_ac(ev.watts, ficha_i, n_inv, p))
    al.append(reglas.vigencia(c.vigencia, p.fecha_compra))
    al.extend(reglas.alcance(c, p))
    al.append(reglas.aritmetica(c))
    if c.campos_dudosos:
        al.append(Alerta(nivel="amarillo", regla="campos_dudosos",
                         detalle="Revisar a mano: " + ", ".join(c.campos_dudosos)))

    ev.elegible = ev.mxn_por_watt is not None and not any(a.nivel == "rojo" for a in al)
    return ev


def puntuar(evs: list[Evaluacion], pesos: Pesos) -> None:
    elegibles = [e for e in evs if e.elegible]
    total = pesos.precio + pesos.entrega + pesos.garantia + pesos.pago
    if not elegibles or total <= 0:
        return
    mejor_precio = min(e.mxn_por_watt for e in elegibles)
    mejor_gar = max((e.cotizacion.garantia_producto_anios or 0) for e in elegibles)
    for e in elegibles:
        c = e.cotizacion
        partes = {
            "tiempo de entrega": (pesos.entrega, None if c.entrega_dias is None
                                  else max(0.0, 1 - c.entrega_dias / 60)),
            "garantía": (pesos.garantia, None if c.garantia_producto_anios is None or not mejor_gar
                         else c.garantia_producto_anios / mejor_gar),
            "condiciones de pago": (pesos.pago, None if c.anticipo_pct is None
                                    else 1 - min(max(c.anticipo_pct, 0), 100) / 100),
        }
        puntos = pesos.precio * mejor_precio / e.mxn_por_watt
        for nombre, (peso, valor) in partes.items():
            if valor is None:
                e.alertas.append(Alerta(nivel="amarillo", regla="puntaje",
                                        detalle=f"Sin dato de {nombre}: suma 0 puntos"))
            else:
                puntos += peso * valor
        e.puntaje = round(puntos * 100 / total, 1)


def _entrega(d):
    if d is None:
        return "no indica entrega"
    return "entrega inmediata" if d == 0 else f"entrega en {d} días"


def recomendar(evs: list[Evaluacion], errores: dict[str, str]) -> Recomendacion:
    elegibles = sorted((e for e in evs if e.puntaje is not None), key=lambda e: -e.puntaje)
    descartados = [e for e in evs if not e.elegible]
    lineas = []
    if not elegibles:
        lineas.append("Sin recomendación: ninguna cotización pasa las validaciones.")
    else:
        g = elegibles[0]
        c = g.cotizacion
        gar = "" if c.garantia_producto_anios is None else f", {c.garantia_producto_anios:g} años de garantía"
        lineas.append(f"Comprar a {c.proveedor}: ${g.mxn_por_watt:,.2f} MXN/W sin IVA "
                      f"(${g.total_mxn_sin_iva:,.0f}), {_entrega(c.entrega_dias)}{gar}. "
                      f"Puntaje {g.puntaje:g} de 100.")
        if len(elegibles) > 1:
            s = elegibles[1]
            dif = g.mxn_por_watt / s.mxn_por_watt - 1
            rel = "cuesta lo mismo" if abs(dif) < 0.0005 else (
                f"es {abs(dif):.1%} {'más barato' if dif < 0 else 'más caro'} por watt")
            lineas.append(f"Frente a {s.cotizacion.proveedor} ({s.puntaje:g} puntos) {rel}; "
                          f"el otro tiene {_entrega(s.cotizacion.entrega_dias)}.")
    for e in descartados:
        rojas = [a.detalle for a in e.alertas if a.nivel == "rojo"] or ["no se pudo calcular su costo"]
        lineas.append(f"Descartado {e.cotizacion.proveedor}: {'; '.join(rojas)}.")
    if errores:
        lineas.append(f"No se pudieron leer: {', '.join(errores)}.")
    if elegibles and any(a.nivel == "no_evaluada" for a in elegibles[0].alertas):
        lineas.append("Ojo: hay revisiones técnicas sin evaluar para el proveedor recomendado.")
    ganador = elegibles[0].cotizacion.proveedor if elegibles else None
    return Recomendacion(proveedor=ganador, justificacion=lineas)
