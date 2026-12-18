"""Interfaz Streamlit del agente de compras."""
import hmac
import json
import os
from datetime import date

import streamlit as st
from dotenv import load_dotenv

from agente import bitacora, exportar, flujo
from agente.esquemas import CotizacionExtraida, Pesos, Proyecto, TipoCambio
from agente.lectura import MAX_BYTES
from agente.modelo import ClienteDeepSeek, ErrorModelo
from agente.tipo_cambio import SinTipoCambio, obtener_fix

MAX_ARCHIVOS = 5
CORRIDAS_POR_DIA = 20
FIX_SUPUESTO = 18.50
ICONO = {"rojo": "🔴", "amarillo": "🟡", "verde": "🟢", "no_evaluada": "⚪"}

load_dotenv()
st.set_page_config(page_title="Agente de compras solar (demo)", page_icon="🛒", layout="wide")


def secreto(nombre):
    try:
        if nombre in st.secrets:
            return st.secrets[nombre]
    except FileNotFoundError:
        pass
    return os.getenv(nombre)


@st.cache_resource
def contador():
    return {}


@st.cache_data(ttl=3600, show_spinner=False)
def fix_del_dia(fecha: date, token: str):
    return obtener_fix(fecha, token)


def cargar_demo():
    grabado = flujo.MUESTRAS / "demo_grabado.json"
    if grabado.exists():
        d = json.loads(grabado.read_text(encoding="utf-8"))
        origen = f"Corrida del modelo grabada el {d['grabado'][:10]}. No gasta crédito."
        cots, metricas = d["cotizaciones"], d["metricas"]
    else:
        cots = json.loads((flujo.MUESTRAS / "esperado.json").read_text(encoding="utf-8"))
        origen = ("Valores de referencia de los PDFs de muestra, capturados sin el modelo "
                  "(todavía no hay una corrida grabada).")
        metricas = {}
    return {k: CotizacionExtraida(**v) for k, v in cots.items()}, {}, metricas, origen


st.title("🛒 Agente de compras para integrador solar")
st.warning("**Demo con datos ficticios** (proveedores, precios y condiciones). La revisión eléctrica "
           "es preliminar y no sustituye el diseño de un ingeniero.")

with st.sidebar:
    st.header("Proyecto (ficticio)")
    base = Proyecto()
    proyecto = Proyecto(
        nombre=st.text_input("Nombre", base.nombre),
        kwp_objetivo=st.number_input("Potencia objetivo (kWp)", 1.0, 5000.0, base.kwp_objetivo),
        num_inversores=st.number_input("Número de inversores", 1, 100, base.num_inversores),
        modulos_en_serie=st.number_input("Módulos en serie", 1, 40, base.modulos_en_serie),
        strings_por_mppt=st.number_input("Strings por MPPT", 1, 6, base.strings_por_mppt),
        t_min_c=st.number_input("Temperatura mínima (°C)", -30.0, 25.0, base.t_min_c),
        t_max_c=st.number_input("Temperatura máxima (°C)", 20.0, 55.0, base.t_max_c),
        fecha_compra=st.date_input("Fecha de compra", base.fecha_compra, format="DD/MM/YYYY"),
    )
    with st.expander("Parámetros de revisión"):
        proyecto.delta_celda_c = st.number_input("Calentamiento de celda (°C)", 0.0, 45.0,
                                                 base.delta_celda_c)
        proyecto.dcac_min, proyecto.dcac_max = st.slider(
            "Rango DC/AC", 0.8, 1.6, (base.dcac_min, base.dcac_max), 0.05)
        proyecto.tolerancia_potencia = st.slider("Tolerancia de potencia (%)", 0, 15, 3) / 100

    st.header("Pesos de decisión")
    pesos = Pesos(precio=st.slider("Precio", 0, 100, 50), entrega=st.slider("Entrega", 0, 100, 20),
                  garantia=st.slider("Garantía", 0, 100, 15),
                  pago=st.slider("Condiciones de pago", 0, 100, 15))

    st.header("Tipo de cambio")
    try:
        fx = fix_del_dia(proyecto.fecha_compra, secreto("BANXICO_TOKEN"))
        st.success(f"FIX {fx.valor:.4f} ({fx.fecha})")
    except SinTipoCambio as e:
        st.info(f"{e}. Captura manual.")
        valor = st.number_input("MXN por USD", 0.0, 100.0, FIX_SUPUESTO, format="%.4f")
        fx = TipoCambio(valor=valor or None, fecha=None,
                        fuente="supuesto capturado a mano, no es dato de Banxico")

modo = st.radio("Origen de las cotizaciones", ["Demo", "Subir PDFs"], horizontal=True)

if modo == "Demo":
    fichas = None
    cots, errores, metricas, origen = cargar_demo()
    st.caption(origen)
else:
    st.info("Cada PDF se envía a DeepSeek. "
            "No subas documentos confidenciales ni con datos personales.")
    clave = st.text_input("Contraseña para usar API", type="password")
    esperada = secreto("APP_PASSWORD")
    subidos = st.file_uploader(f"Cotizaciones en PDF (máx. {MAX_ARCHIVOS}, "
                               f"{MAX_BYTES // 1024 // 1024} MB cada una)",
                               type="pdf", accept_multiple_files=True)
    subidas = st.file_uploader("Fichas técnicas en PDF (opcional; ya se incluyen las del demo)",
                               type="pdf", accept_multiple_files=True)
    autorizado = bool(esperada) and hmac.compare_digest(clave.encode(), str(esperada).encode())
    if not esperada:
        st.caption("El procesamiento en vivo está desactivado: falta configurar APP_PASSWORD.")
    elif clave and not autorizado:
        st.error("Contraseña incorrecta.")
    if st.button("Procesar", type="primary", disabled=not (autorizado and subidos)):
        usadas = contador().get(date.today(), 0)
        if len(subidos) + len(subidas) > MAX_ARCHIVOS:
            st.error(f"Máximo {MAX_ARCHIVOS} archivos entre cotizaciones y fichas.")
        elif usadas >= CORRIDAS_POR_DIA:
            st.error("Se alcanzó el límite de corridas de hoy.")
        else:
            try:
                cliente = ClienteDeepSeek(secreto("DEEPSEEK_API_KEY"))
                contador()[date.today()] = usadas + 1
                archivos = [(f"{i}_{f.name}", f.getvalue()) for i, f in enumerate(subidos, 1)]
                pdf_fichas = [(f"ficha_{i}_{f.name}", f.getvalue()) for i, f in enumerate(subidas, 1)]
                with st.spinner("Leyendo documentos..."):
                    r, fichas = flujo.procesar(archivos, proyecto, pesos, fx, cliente, pdf_fichas)
                st.session_state.corrida = (
                    {e.archivo: e.cotizacion for e in r.cotizaciones}, r.errores, r.metricas, fichas)
            except ErrorModelo as e:
                st.error(str(e))
    if not (autorizado and "corrida" in st.session_state):
        st.stop()
    cots, errores, metricas, fichas = st.session_state.corrida

# Las reglas se recalculan al mover parámetros, sin volver a llamar al modelo.
r = flujo.evaluar(cots, proyecto, pesos, fx, fichas, errores=errores, metricas=metricas)

for archivo, error in r.errores.items():
    st.error(f"{archivo}: {error}")

st.header("Recomendación")
ganador = next((e for e in r.cotizaciones
                if e.cotizacion.proveedor == r.recomendacion.proveedor and e.puntaje), None)


def razones():
    for linea in r.recomendacion.justificacion:
        st.markdown("- " + linea.replace("$", "\\$"))


with st.container(border=True):
    if not ganador:
        razones()
    else:
        c = ganador.cotizacion
        izq, der = st.columns([3, 1], vertical_alignment="center")
        with izq:
            st.caption("Comprar a")
            st.subheader(c.proveedor.replace(" (ficticia)", ""), anchor=False)
        der.metric("MXN/W sin IVA", f"${ganador.mxn_por_watt:,.2f}")

        with st.container(horizontal=True):
            if c.entrega_dias is not None:
                st.badge("Entrega inmediata" if c.entrega_dias == 0
                         else f"Entrega en {c.entrega_dias} días", color="green")
            if c.garantia_producto_anios is not None:
                st.badge(f"{c.garantia_producto_anios:g} años de garantía", color="blue")
            if c.anticipo_pct is not None:
                st.badge(f"{c.anticipo_pct:g}% de anticipo", color="gray")
            st.badge(f"{ganador.puntaje:g} de 100 puntos", color="gray")

        descartadas = sum(not e.elegible for e in r.cotizaciones)
        if descartadas:
            st.caption("1 cotización descartada" if descartadas == 1
                       else f"{descartadas} cotizaciones descartadas")

        with st.expander("Por qué esta opción y no las otras"):
            razones()
            otros = [e.mxn_por_watt for e in r.cotizaciones if e.elegible and e is not ganador]
            if otros:
                dif = (sum(otros) / len(otros) - ganador.mxn_por_watt) * ganador.watts
                st.caption(f"En total cuesta \\${abs(dif):,.0f} {'menos' if dif >= 0 else 'más'} "
                           "que el promedio de las otras elegibles.")

st.header("Comparativo")
if r.cotizaciones:
    st.table(exportar.vista(r))

st.header("Alertas")
for col, e in zip(st.columns(max(len(r.cotizaciones), 1)), r.cotizaciones):
    with col:
        peor = next((n for n in ("rojo", "amarillo", "no_evaluada")
                     if any(a.nivel == n for a in e.alertas)), "verde")
        st.subheader(f"{ICONO[peor]} {e.cotizacion.proveedor}")
        orden = list(ICONO)
        for a in sorted(e.alertas, key=lambda a: orden.index(a.nivel)):
            if a.nivel != "verde":
                st.markdown(f"{ICONO[a.nivel]} **{a.regla}**: {a.detalle}".replace("$", "\\$"))
        with st.expander("Revisiones que pasaron"):
            for a in e.alertas:
                if a.nivel == "verde":
                    st.markdown(f"🟢 **{a.regla}**: {a.detalle}".replace("$", "\\$"))

st.header("Métricas de la corrida")
m = r.metricas
manual = st.number_input("Minutos que toma hacer este comparativo a mano.",
                         1, 600, 45)
c1, c2, c3, c4 = st.columns(4)
if m:
    c1.metric("Tiempo del agente", f"{m['segundos']:.1f} s")
    c2.metric("Costo del modelo", f"US$ {m['costo_usd']:.4f}",
              f"${m['costo_usd'] * fx.valor:.3f} MXN" if fx.valor else None, delta_color="off")
    c3.metric("Tokens entrada / salida", f"{m['tokens_entrada']:,} / {m['tokens_salida']:,}")
    c4.metric("Tiempo ahorrado estimado", f"{manual - m['segundos'] / 60:.0f} min",
              help="Supuesto manual menos tiempo del agente. No incluye la revisión humana.")
    st.caption(f"Modelo: {m['modelo']} · por documento (s): {m['segundos_por_documento']}")
else:
    st.info("Sin métricas: todavía no hay una corrida del modelo.")
if r.cotizaciones:
    campos = [v for e in r.cotizaciones
              for k, v in e.cotizacion.model_dump().items() if k not in ("citas", "campos_dudosos")]
    dudosos = {e.cotizacion.proveedor: e.cotizacion.campos_dudosos
               for e in r.cotizaciones if e.cotizacion.campos_dudosos}
    st.caption(f"Campos con dato: {sum(v is not None for v in campos)} de {len(campos)}. "
               f"Para revisar a mano: {dudosos or 'ninguno'}.")

st.header("Exportar")
c1, c2 = st.columns(2)
c1.download_button("Descargar JSON", exportar.a_json(r), "comparativo.json", "application/json")
c2.download_button("Descargar CSV", exportar.a_csv(r), "comparativo.csv", "text/csv")

with st.expander("Bitácora de corridas en vivo"):
    if modo == "Subir PDFs":
        filas = bitacora.listar()
        st.dataframe(filas, hide_index=True)
        st.download_button("Descargar bitácora", json.dumps(filas, ensure_ascii=False, indent=2),
                           "bitacora.json")
    else:
        st.caption("Visible en modo «Subir PDFs» con contraseña. En la app publicada es temporal.")
