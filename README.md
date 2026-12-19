# Agente de compras para integrador solar (demo)

Recibe cotizaciones de distribuidores en PDF, las normaliza a pesos por watt, revisa la
compatibilidad eléctrica panel–inversor y recomienda a quién comprar, dejando escrito por qué.

> **Todos los proveedores, precios y condiciones son ficticios.** La revisión eléctrica es
> preliminar y no sustituye el diseño de un ingeniero.

**App publicada:** <https://agente-compras-jny9uhfzzp8jkuzwn9hurk.streamlit.app/>

## Cómo funciona

```
PDF -> texto o imagen -> DeepSeek (solo extrae) -> Pydantic
    -> normalizar (FIX, IVA, flete) -> reglas en Python -> puntaje -> recomendación, JSON/CSV, SQLite
```

El modelo **solo transcribe datos**. Las cuentas, las alertas, el puntaje y la justificación son
código determinista: cada alerta se puede explicar y repetir.

## Ejecutar

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # llenar DEEPSEEK_API_KEY, BANXICO_TOKEN, APP_PASSWORD
streamlit run app.py
```

Sin claves abre el demo con los datos de muestra. El token de Banxico es gratuito:
<https://www.banxico.org.mx/SieAPIRest/service/v1/token>. Sin él, el tipo de cambio se captura a mano.

## Pruebas

```bash
pytest                                      # sin red
pytest -m api                               # extrae los 3 PDFs con el modelo (cuesta dinero)
python scripts/probar_modelo.py --grabar    # compara campos y graba la corrida del demo
python scripts/generar_cotizaciones.py      # regenera los PDFs de muestra
```

## Reglas

| Regla | Alerta |
| --- | --- |
| Voc del string en frío supera el voltaje máximo DC | roja |
| Isc × strings supera la corriente de cortocircuito del MPPT | roja |
| Imp × strings supera la corriente de operación del MPPT | amarilla |
| Vmp en calor bajo el mínimo MPPT (usa el coeficiente de Pmax) | amarilla |
| Cotización vencida / vence en menos de 5 días | roja / amarilla |
| Sin moneda o sin tipo de cambio | roja |
| IVA o flete ambiguos, potencia ±3 %, DC/AC 1.0–1.3, aritmética, alcance distinto | amarilla |

Cualquier roja **descalifica**. Puntaje entre elegibles (pesos editables): precio 50
(mejor MXN/W ÷ MXN/W), entrega 20 (1 − días/60), garantía 15 (años/mejor), pago 15 (1 − anticipo).
Una revisión sin ficha técnica queda como «no evaluada», nunca en verde.

## Publicar en Streamlit Community Cloud

Archivo principal `app.py`; en *Secrets* poner `DEEPSEEK_API_KEY`, `BANXICO_TOKEN` y `APP_PASSWORD`.
El demo no gasta crédito; procesar en vivo pide la contraseña (máx. 5 archivos y 20 corridas por
día; el contador se reinicia con la app, así que el límite firme es el saldo prepagado).

## Limitaciones

- Los PDFs que se procesan se envían a DeepSeek (proveedor externo, servidores en China).
- La bitácora SQLite en la app publicada es temporal; se puede descargar.
- El costo usa las tarifas del 2026-12-18 y no considera feriados chinos (puede sobrestimar).
- `deepseek-flash` es un alias: la versión detrás puede cambiar. La bitácora guarda modelo y fecha.
- No lee correos, no genera órdenes de compra y no hace diseño eléctrico completo.
