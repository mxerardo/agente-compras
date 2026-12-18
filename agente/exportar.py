"""Tabla comparativa y exportación JSON/CSV."""
import pandas as pd

from .esquemas import Resultado


def tabla(r: Resultado) -> pd.DataFrame:
    filas = []
    for e in r.cotizaciones:
        c = e.cotizacion
        equipo = "; ".join(
            f"{x.cantidad if x.cantidad is None else format(x.cantidad, 'g')} × "
            f"{x.modelo or x.descripcion}" for x in c.partidas)
        filas.append({
            "Proveedor": c.proveedor,
            "Elegible": "sí" if e.elegible else "no",
            "Puntaje": e.puntaje,
            "MXN por watt": e.mxn_por_watt,
            "Total MXN sin IVA": e.total_mxn_sin_iva,
            "Subtotal MXN": e.subtotal_mxn,
            "Flete MXN": e.flete_mxn,
            "Moneda original": c.moneda,
            "Equipo": equipo,
            "Precios unitarios (originales)": "; ".join(
                "?" if x.precio_unitario is None else f"{x.precio_unitario:,.2f}" for x in c.partidas),
            "Entrega (días)": c.entrega_dias,
            "Vigencia": c.vigencia,
            "Garantía producto (años)": c.garantia_producto_anios,
            "Garantía desempeño (años)": c.garantia_desempeno_anios,
            "Condiciones de pago": c.condiciones_pago,
            "Incoterm": c.incoterm,
            "Archivo": e.archivo,
        })
    return pd.DataFrame(filas)


def vista(r: Resultado) -> pd.DataFrame:
    """Un proveedor por columna, para que se lea sin desplazarse."""
    df = tabla(r).drop(columns=["Archivo"]).astype(object)
    formatos = {"Puntaje": "{:.1f}", "MXN por watt": "${:,.2f}", "Total MXN sin IVA": "${:,.0f}",
                "Subtotal MXN": "${:,.0f}", "Flete MXN": "${:,.0f}", "Entrega (días)": "{:.0f}",
                "Garantía producto (años)": "{:g}", "Garantía desempeño (años)": "{:g}"}
    for col in df.columns:
        df[col] = [("—" if pd.isna(v) else formatos.get(col, "{}").format(v)) for v in df[col]]
    return df.set_index("Proveedor").T


def a_csv(r: Resultado) -> bytes:
    df = tabla(r)
    # Evita que un texto del PDF se ejecute como fórmula al abrir en Excel.
    for col in df.columns:
        df[col] = df[col].map(lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v)
    return df.to_csv(index=False).encode("utf-8-sig")


def a_json(r: Resultado) -> bytes:
    return r.model_dump_json(indent=2).encode("utf-8")
