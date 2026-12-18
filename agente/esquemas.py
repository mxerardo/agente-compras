"""Modelos de datos. Lo que extrae el modelo no tiene valores por omisión: lo ausente llega como null."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Partida(Estricto):
    tipo: Literal["modulo", "inversor", "estructura", "otro"]
    marca: str | None
    modelo: str | None
    descripcion: str
    cantidad: float | None
    precio_unitario: float | None
    subtotal: float | None = Field(description="Subtotal impreso en el documento, sin recalcular")
    watts_unitario: float | None = Field(description="Solo módulos: potencia pico en W")


class Cita(Estricto):
    campo: str
    cita: str = Field(description="Fragmento textual del documento de donde salió el dato")


CampoDudoso = Literal[
    "proveedor", "moneda", "fecha_emision", "vigencia", "incluye_iva", "incluye_flete", "flete",
    "entrega_dias", "garantia_producto_anios", "garantia_desempeno_anios", "condiciones_pago",
    "anticipo_pct", "incoterm", "partidas", "total_documento"]


class CotizacionExtraida(Estricto):
    proveedor: str
    moneda: Literal["USD", "MXN"] | None
    fecha_emision: str | None = Field(description="AAAA-MM-DD")
    vigencia: str | None = Field(description="Último día de validez, AAAA-MM-DD")
    incluye_iva: bool | None = Field(description="true si los precios ya incluyen IVA")
    incluye_flete: bool | None = Field(description="true si el flete ya va en los precios")
    flete: float | None = Field(description="Cargo de flete aparte, si lo hay")
    entrega_dias: int | None = Field(description="Días naturales; inmediata = 0")
    garantia_producto_anios: float | None = Field(description="Garantía de producto del módulo")
    garantia_desempeno_anios: float | None
    condiciones_pago: str | None
    anticipo_pct: float | None = Field(description="Porcentaje de anticipo, 0 a 100")
    incoterm: str | None
    partidas: list[Partida]
    total_documento: float | None = Field(description="Total impreso en el documento")
    citas: list[Cita]
    campos_dudosos: list[CampoDudoso]


class FichaModulo(Estricto):
    modelo: str
    marca: str
    pmax_w: float
    voc_v: float
    vmp_v: float
    isc_a: float
    imp_a: float
    coef_voc_pct: float
    coef_pmax_pct: float
    fuente: str


class FichaInversor(Estricto):
    modelo: str
    marca: str
    kw_ac: float
    vdc_max_v: float
    mppt_min_v: float
    i_max_mppt_a: float
    isc_max_mppt_a: float
    n_mppt: int
    fuente: str


class FichasExtraidas(Estricto):
    modulos: list[FichaModulo]
    inversores: list[FichaInversor]


class Proyecto(BaseModel):
    nombre: str = "Plaza comercial ficticia, León, Gto."
    kwp_objetivo: float = 250.0
    num_inversores: int = 4
    modulos_en_serie: int = 19
    strings_por_mppt: int = 2
    t_min_c: float = 0.0
    t_max_c: float = 36.0
    delta_celda_c: float = 30.0
    fecha_compra: date = date(2026, 12, 18)
    dcac_min: float = 1.0
    dcac_max: float = 1.3
    tolerancia_potencia: float = 0.03


class Pesos(BaseModel):
    precio: float = 50
    entrega: float = 20
    garantia: float = 15
    pago: float = 15


class TipoCambio(BaseModel):
    valor: float | None = None
    fecha: str | None = None
    fuente: str = "sin tipo de cambio"


class Alerta(BaseModel):
    nivel: Literal["rojo", "amarillo", "verde", "no_evaluada"]
    regla: str
    detalle: str


class Evaluacion(BaseModel):
    archivo: str
    cotizacion: CotizacionExtraida
    subtotal_mxn: float | None = None
    flete_mxn: float | None = None
    total_mxn_sin_iva: float | None = None
    watts: float | None = None
    mxn_por_watt: float | None = None
    alertas: list[Alerta] = []
    elegible: bool = False
    puntaje: float | None = None


class Recomendacion(BaseModel):
    proveedor: str | None
    justificacion: list[str]


class Resultado(BaseModel):
    proyecto: Proyecto
    tipo_cambio: TipoCambio
    cotizaciones: list[Evaluacion]
    recomendacion: Recomendacion
    errores: dict[str, str] = {}
    metricas: dict = {}
