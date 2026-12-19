"""FIX de Banxico (serie SF43718)."""
from datetime import date, timedelta

import requests

from .esquemas import TipoCambio

URL = "https://www.banxico.org.mx/SieAPIRest/service/v1/series/SF43718/datos/{}/{}"


class SinTipoCambio(Exception):
    pass


def obtener_fix(fecha: date, token: str | None) -> TipoCambio:
    """Último FIX publicado en los 10 días previos a la fecha (fines de semana no hay dato)."""
    if not token:
        raise SinTipoCambio("No hay token de Banxico configurado")
    try:
        r = requests.get(URL.format(fecha - timedelta(days=10), fecha),
                         headers={"Bmx-Token": token.strip(), "Accept": "application/json"}, timeout=10)
        if r.status_code == 400:
            raise SinTipoCambio("Banxico rechazó el token")
        r.raise_for_status()
        datos = r.json()["bmx"]["series"][0].get("datos", [])
    except (requests.RequestException, ValueError, KeyError, IndexError) as e:
        raise SinTipoCambio(f"Banxico no respondió ({type(e).__name__})") from e
    for d in reversed(datos):
        try:
            return TipoCambio(valor=float(d["dato"].replace(",", "")), fecha=d["fecha"],
                              fuente="Banxico FIX")
        except ValueError:
            continue
    raise SinTipoCambio("Banxico no tiene datos en ese periodo")
