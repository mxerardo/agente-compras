"""Prueba rápida con el modelo real y graba la corrida para el demo.

    python scripts/probar_modelo.py            # los 3 PDFs
    python scripts/probar_modelo.py --grabar   # además guarda datos_muestra/demo_grabado.json
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

from agente.flujo import MUESTRAS, extraer_archivos  # noqa: E402
from agente.modelo import ClienteDeepSeek  # noqa: E402

load_dotenv()
esperado = json.loads((MUESTRAS / "esperado.json").read_text(encoding="utf-8"))
archivos = [(n, (MUESTRAS / n).read_bytes()) for n in esperado]
cots, errores, metricas = extraer_archivos(archivos, ClienteDeepSeek())

total = aciertos = 0
for nombre, c in cots.items():
    obtenido = c.model_dump()
    for campo, valor in esperado[nombre].items():
        if campo in ("citas", "campos_dudosos", "partidas", "proveedor", "condiciones_pago"):
            continue
        total += 1
        if obtenido[campo] == valor:
            aciertos += 1
        else:
            print(f"{nombre}: {campo} = {obtenido[campo]!r}, esperado {valor!r}")
    for i, p in enumerate(esperado[nombre]["partidas"]):
        for campo in ("tipo", "modelo", "cantidad", "precio_unitario"):
            total += 1
            real = obtenido["partidas"][i][campo] if i < len(obtenido["partidas"]) else None
            if real == p[campo]:
                aciertos += 1
            else:
                print(f"{nombre}: partida {i + 1} {campo} = {real!r}, esperado {p[campo]!r}")
    print(nombre, "dudosos:", c.campos_dudosos)
print(f"Campos correctos: {aciertos}/{total}. Errores: {errores}. Métricas: {metricas}")

if "--grabar" in sys.argv:
    if errores:
        sys.exit("No se graba: hubo archivos con error.")
    (MUESTRAS / "demo_grabado.json").write_text(json.dumps({
        "grabado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "cotizaciones": {n: c.model_dump() for n, c in cots.items()},
        "metricas": metricas}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Demo grabado.")
