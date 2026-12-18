"""Trazabilidad de cada corrida en SQLite."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

RUTA = "bitacora.db"


def _conectar(ruta):
    con = sqlite3.connect(ruta)
    con.execute("""CREATE TABLE IF NOT EXISTS corridas (
        id INTEGER PRIMARY KEY, momento TEXT, modelo TEXT, archivos TEXT, segundos REAL,
        costo_usd REAL, tokens_entrada INTEGER, tokens_salida INTEGER, recomendado TEXT,
        resultado TEXT)""")
    return con


def registrar(resultado, archivos: dict[str, str], ruta: str = RUTA) -> None:
    """archivos: nombre -> sha256 de lo que entró."""
    m = resultado.metricas
    with closing(_conectar(ruta)) as con, con:
        con.execute("INSERT INTO corridas VALUES (NULL,?,?,?,?,?,?,?,?,?)", (
            datetime.now(timezone.utc).isoformat(timespec="seconds"), m.get("modelo"),
            json.dumps(archivos), m.get("segundos"), m.get("costo_usd"), m.get("tokens_entrada"),
            m.get("tokens_salida"), resultado.recomendacion.proveedor,
            resultado.model_dump_json()))


def listar(ruta: str = RUTA) -> list[dict]:
    with closing(_conectar(ruta)) as con:
        con.row_factory = sqlite3.Row
        filas = con.execute("""SELECT id, momento, modelo, archivos, segundos, costo_usd,
            tokens_entrada, tokens_salida, recomendado FROM corridas ORDER BY id DESC""")
        return [dict(f) for f in filas]
