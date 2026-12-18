"""Genera las 3 cotizaciones FICTICIAS y sus valores de referencia (esperado.json)."""
import io
import json
import random
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageFilter
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

SALIDA = Path(__file__).resolve().parent.parent / "datos_muestra"
AVISO = "DOCUMENTO FICTICIO PARA DEMOSTRACIÓN. No es una oferta real."
W, H = letter
EST = getSampleStyleSheet()


def partida(tipo, marca, modelo, desc, cantidad, precio, watts=None):
    return {"tipo": tipo, "marca": marca, "modelo": modelo, "descripcion": desc,
            "cantidad": cantidad, "precio_unitario": precio,
            "subtotal": round(cantidad * precio, 2), "watts_unitario": watts}


def cot(proveedor, partidas, **extra):
    base = {"proveedor": proveedor, "partidas": partidas, "citas": [], "campos_dudosos": [],
            "flete": None, "incoterm": None}
    base.update(extra)
    return base


MOD = ("modulo", "Longi", "LR5-72HPH-550M", "Módulo fotovoltaico monocristalino 550 W")
HUA = ("inversor", "Huawei", "SUN2000-50KTL-M3", "Inversor trifásico 50 kW")
SMA = ("inversor", "SMA", "STP 50-40", "Inversor Sunny Tripower CORE1 50 kW")
EST_D = ("estructura", None, None, "Estructura de aluminio para techo plano (lote)")

alfa = cot("Distribuidora Solar Alfa (ficticia)",
           [partida(*MOD, 456, 78.00, 550), partida(*HUA, 4, 3350.00), partida(*EST_D, 1, 12300.00)],
           moneda="USD", fecha_emision="2026-12-14", vigencia="2026-12-29", incluye_iva=False,
           incluye_flete=False, flete=1150.00, entrega_dias=28, garantia_producto_anios=12,
           garantia_desempeno_anios=25, condiciones_pago="50% de anticipo, 50% contra entrega",
           anticipo_pct=50, incoterm="FCA Guadalajara")
alfa["total_documento"] = round(sum(p["subtotal"] for p in alfa["partidas"]) + alfa["flete"], 2)

bajio = cot("Energía Bajío Mayoreo (ficticia)",
            [partida(*MOD, 456, 1810.00, 550), partida(*HUA, 4, 77952.00),
             partida(*EST_D, 1, 295800.00)],
            moneda="MXN", fecha_emision="2026-12-17", vigencia="2027-01-17", incluye_iva=True,
            incluye_flete=True, entrega_dias=0, garantia_producto_anios=15,
            garantia_desempeno_anios=25, condiciones_pago="30% de anticipo, 70% a 30 días",
            anticipo_pct=30, incoterm="DAP León")
bajio["total_documento"] = round(sum(p["subtotal"] for p in bajio["partidas"]), 2)

centro = cot("Fotovoltaica Centro (ficticia)",
             [partida(*MOD, 456, 1350.00, 550), partida(*SMA, 4, 56500.00),
              partida(*EST_D, 1, 236000.00)],
             moneda="MXN", fecha_emision="2026-11-02", vigencia="2026-12-02", incluye_iva=False,
             incluye_flete=True, entrega_dias=14, garantia_producto_anios=10,
             garantia_desempeno_anios=25, condiciones_pago="60% de anticipo, 40% contra entrega",
             anticipo_pct=60, incoterm="DAP León")
centro["total_documento"] = round(sum(p["subtotal"] for p in centro["partidas"]), 2)


def marca_agua(c, _doc=None):
    c.saveState()
    c.setFont("Helvetica-Bold", 90)
    c.setFillColor(colors.Color(0.8, 0.1, 0.1, alpha=0.10))
    c.translate(W / 2, H / 2)
    c.rotate(45)
    c.drawCentredString(0, 0, "FICTICIO")
    c.restoreState()
    c.setFont("Helvetica", 8)
    c.setFillColor(colors.grey)
    c.drawCentredString(W / 2, 30, AVISO)


def doc_alfa(ruta):
    """Formato tabular en dólares, flete aparte."""
    d = SimpleDocTemplate(str(ruta), pagesize=letter)
    filas = [["Cant.", "Marca / Modelo", "Descripción", "P. unitario USD", "Importe USD"]]
    for p in alfa["partidas"]:
        filas.append([p["cantidad"], f'{p["marca"] or ""} {p["modelo"] or "N/A"}'.strip(),
                      Paragraph(p["descripcion"], EST["BodyText"]),
                      f'{p["precio_unitario"]:,.2f}', f'{p["subtotal"]:,.2f}'])
    t = Table(filas, colWidths=[35, 135, 165, 75, 75])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
                           ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("FONTSIZE", (0, 0), (-1, -1), 8),
                           ("GRID", (0, 0), (-1, -1), 0.4, colors.grey)]))
    sub = sum(p["subtotal"] for p in alfa["partidas"])
    cuerpo = [Paragraph("Distribuidora Solar Alfa (ficticia)", EST["Title"]),
              Paragraph("Cotización SA-2026-0412 · Fecha: 14 de diciembre de 2026 · "
                        "Moneda: dólares americanos (USD)", EST["BodyText"]),
              Paragraph("Cliente: Plaza comercial ficticia, León, Gto.", EST["BodyText"]),
              Spacer(1, 12), t, Spacer(1, 10),
              Paragraph(f"Subtotal: USD {sub:,.2f}<br/>Flete a obra (no incluido en precios): "
                        f"USD {alfa['flete']:,.2f}<br/><b>Total antes de IVA: "
                        f"USD {alfa['total_documento']:,.2f}</b>", EST["BodyText"]),
              Spacer(1, 12),
              Paragraph("Condiciones<br/>• Precios más IVA.<br/>• Vigencia: 15 días naturales.<br/>"
                        "• Tiempo de entrega: 4 semanas.<br/>• Pago: 50% de anticipo, 50% contra "
                        "entrega.<br/>• Incoterm: FCA Guadalajara.<br/>• Garantía del módulo: 12 años "
                        "de producto y 25 años de desempeño.", EST["BodyText"])]
    d.build(cuerpo, onFirstPage=marca_agua)


def doc_centro(ruta):
    """Formato tipo carta, en pesos, ya vencida."""
    c = canvas.Canvas(str(ruta), pagesize=letter)
    marca_agua(c)
    c.setFillColor(colors.black)
    y = H - 60

    def linea(texto, fuente="Times-Roman", tam=11, salto=16):
        nonlocal y
        c.setFont(fuente, tam)
        c.drawString(60, y, texto)
        y -= salto

    linea("FOTOVOLTAICA CENTRO (ficticia)", "Times-Bold", 16, 22)
    linea("Aguascalientes, Ags.  ·  Presupuesto FC-889  ·  2 de noviembre de 2026", salto=28)
    linea("Estimado cliente: ponemos a su consideración el siguiente presupuesto en pesos (MXN):",
          salto=26)
    for i, p in enumerate(centro["partidas"], 1):
        nombre = " ".join(x for x in (p["marca"], p["modelo"]) if x)
        linea(f"{i}) {p['descripcion']} {nombre}".strip(), "Times-Bold")
        linea(f"     {p['cantidad']} pza(s) x $ {p['precio_unitario']:,.2f} = $ {p['subtotal']:,.2f}",
              salto=20)
    y -= 8
    linea(f"IMPORTE TOTAL:  $ {centro['total_documento']:,.2f} MXN más IVA", "Times-Bold", 12, 28)
    for t in ("Flete incluido, entregado en obra (DAP León).",
              "Entrega: 14 días después del anticipo.",
              "Anticipo del 60% y 40% contra entrega.",
              "Garantía de producto del módulo: 10 años. Desempeño: 25 años.",
              "Precios sostenidos hasta el 2 de diciembre de 2026."):
        linea(t)
    c.save()


def doc_bajio(ruta):
    """Se genera con texto y luego se convierte en imagen para simular un escaneo."""
    buf = io.BytesIO()
    d = SimpleDocTemplate(buf, pagesize=letter)
    filas = [["CONCEPTO", "CANTIDAD", "PRECIO (IVA INCL.)", "IMPORTE"]]
    for p in bajio["partidas"]:
        nombre = " ".join(x for x in (p["marca"], p["modelo"]) if x)
        filas.append([Paragraph(f"{p['descripcion']}<br/>{nombre}", EST["BodyText"]),
                      p["cantidad"], f"$ {p['precio_unitario']:,.2f}", f"$ {p['subtotal']:,.2f}"])
    t = Table(filas, colWidths=[230, 60, 100, 100])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 1, colors.black),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f4b183"))]))
    d.build([Paragraph("ENERGÍA BAJÍO MAYOREO (ficticia)", EST["Heading1"]),
             Paragraph("Celaya, Gto. — COTIZACIÓN No. 3317 — 17/12/2026 — MONEDA NACIONAL (MXN)",
                       EST["BodyText"]), Spacer(1, 16), t, Spacer(1, 12),
             Paragraph(f"<b>TOTAL CON IVA: $ {bajio['total_documento']:,.2f} MXN</b>",
                       EST["Heading2"]),
             Paragraph("Flete incluido (DAP León). Entrega inmediata, material en existencia.<br/>"
                       "Vigencia: hasta el 17/01/2027.<br/>Condiciones de pago: 30% de anticipo, "
                       "70% a 30 días.<br/>Garantía del módulo: 15 años producto / 25 años "
                       "desempeño.", EST["BodyText"])], onFirstPage=marca_agua)
    img = pdfium.PdfDocument(buf.getvalue())[0].render(scale=2).to_pil().convert("L")
    random.seed(7)
    ruido = Image.effect_noise(img.size, 18)
    img = Image.blend(img, ruido, 0.07).rotate(0.6, fillcolor=245, expand=False)
    img.filter(ImageFilter.GaussianBlur(0.4)).save(ruta, "PDF", resolution=144, quality=75)


if __name__ == "__main__":
    SALIDA.mkdir(exist_ok=True)
    doc_alfa(SALIDA / "cotizacion_alfa.pdf")
    doc_bajio(SALIDA / "cotizacion_bajio_escaneada.pdf")
    doc_centro(SALIDA / "cotizacion_centro.pdf")
    esperado = {"cotizacion_alfa.pdf": alfa, "cotizacion_bajio_escaneada.pdf": bajio,
                "cotizacion_centro.pdf": centro}
    (SALIDA / "esperado.json").write_text(json.dumps(esperado, ensure_ascii=False, indent=2),
                                          encoding="utf-8")
    print("Listo:", *esperado)
