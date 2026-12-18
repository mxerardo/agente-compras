"""Único punto que conoce al proveedor del modelo (DeepSeek, API compatible con OpenAI)."""
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone

from openai import BadRequestError, OpenAI

MODELO = os.getenv("MODELO", "deepseek-flash")
# USD por millón de tokens fuera de hora pico (consultado 2026-12-18). En pico se duplica.
TARIFA = {"entrada": 0.15, "cache": 0.003, "salida": 0.60}
FUNCION = "registrar_datos"


class ErrorModelo(Exception):
    pass


@dataclass
class Respuesta:
    datos: dict
    tokens_entrada: int = 0
    tokens_cache: int = 0
    tokens_salida: int = 0
    costo_usd: float = 0.0
    modelo: str = MODELO


def es_pico(momento: datetime) -> bool:
    """01-04 y 06-10 UTC de lunes a viernes. Ignora feriados chinos: puede sobrestimar."""
    m = momento.astimezone(timezone.utc)
    return m.weekday() < 5 and (1 <= m.hour < 4 or 6 <= m.hour < 10)


def costo(entrada: int, cache: int, salida: int, momento: datetime) -> float:
    usd = ((entrada - cache) * TARIFA["entrada"] + cache * TARIFA["cache"]
           + salida * TARIFA["salida"]) / 1e6
    return usd * (2 if es_pico(momento) else 1)


def esquema_estricto(clase) -> dict:
    """JSON Schema sin $ref ni títulos, con todo obligatorio."""
    raiz = clase.model_json_schema()
    definiciones = raiz.pop("$defs", {})

    def limpiar(nodo):
        if isinstance(nodo, list):
            return [limpiar(x) for x in nodo]
        if not isinstance(nodo, dict):
            return nodo
        if "$ref" in nodo:
            return limpiar(definiciones[nodo["$ref"].split("/")[-1]])
        salida = {}
        for k, v in nodo.items():
            if k == "title":
                continue
            salida[k] = ({n: limpiar(s) for n, s in v.items()} if k == "properties" else limpiar(v))
        if salida.get("type") == "object":
            salida["required"] = list(salida.get("properties", {}))
            salida["additionalProperties"] = False
        return salida

    return limpiar(raiz)


class ClienteDeepSeek:
    def __init__(self, api_key: str | None = None):
        clave = api_key or os.getenv("DEEPSEEK_API_KEY")
        if not clave:
            raise ErrorModelo("Falta DEEPSEEK_API_KEY")
        self.estricto = OpenAI(api_key=clave, base_url="https://api.deepseek.com/beta", timeout=120)
        self.normal = OpenAI(api_key=clave, base_url="https://api.deepseek.com", timeout=120)

    def extraer(self, sistema: str, contenido: list[dict], clase) -> Respuesta:
        """Una llamada. Intenta function calling estricto; si la API rechaza el esquema, JSON mode."""
        esquema = esquema_estricto(clase)
        mensajes = [{"role": "system", "content": sistema}, {"role": "user", "content": contenido}]
        comun = {"model": MODELO, "max_tokens": 8000, "extra_body": {"thinking": {"type": "disabled"}}}
        try:
            try:
                r = self.estricto.chat.completions.create(
                    **comun, messages=mensajes,
                    tools=[{"type": "function", "function": {
                        "name": FUNCION, "description": "Registra los datos del documento",
                        "strict": True, "parameters": esquema}}],
                    tool_choice={"type": "function", "function": {"name": FUNCION}})
                llamadas = r.choices[0].message.tool_calls
                crudo = llamadas[0].function.arguments if llamadas else ""
            except BadRequestError:
                mensajes[0]["content"] = (sistema + "\nResponde solo con un objeto JSON que cumpla "
                                          "este esquema:\n" + json.dumps(esquema, ensure_ascii=False))
                r = self.normal.chat.completions.create(
                    **comun, messages=mensajes, response_format={"type": "json_object"})
                crudo = r.choices[0].message.content or ""
        except Exception as e:
            raise ErrorModelo(f"Falló la llamada al modelo ({type(e).__name__}: {e})") from e

        u = r.usage
        entrada = u.prompt_tokens if u else 0
        salida = u.completion_tokens if u else 0
        cache = getattr(u, "prompt_cache_hit_tokens", 0) or 0
        try:
            datos = json.loads(crudo)
        except json.JSONDecodeError:
            datos = {"_respuesta_invalida": crudo[:500]}
        return Respuesta(datos, entrada, cache, salida,
                         costo(entrada, cache, salida, datetime.now(timezone.utc)), r.model)
