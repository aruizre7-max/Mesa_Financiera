"""Datos de mercado desde Yahoo Finance (librería yfinance, sin llave y sin cuenta).

Iris usa este módulo: consulta Yahoo y arma la ficha. Aquí nunca se inventa un dato:
si Yahoo no entrega algo, el campo queda en None.
"""
from datetime import datetime, timezone

CAMPOS = ("ticker", "nombre", "sector", "precio", "cambio_pct", "fecha_dato",
          "pe_ratio", "beta", "max_52s", "min_52s", "cap_mercado_usd")


def _numero(valor):
    """Devuelve un float válido o None (Yahoo a veces entrega None, texto o NaN)."""
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    return numero if numero == numero else None          # descarta NaN


def _redondear(valor, decimales=2):
    numero = _numero(valor)
    return None if numero is None else round(numero, decimales)


def construir_ficha(ticker, info):
    """Convierte el diccionario `info` de Yahoo en la ficha de Iris. Es una función pura (fácil de probar)."""
    precio = _numero(info.get("currentPrice")) or _numero(info.get("regularMarketPrice"))
    anterior = _numero(info.get("regularMarketPreviousClose")) or _numero(info.get("previousClose"))
    if precio is None:
        raise ValueError(f"Yahoo Finance no devolvió precio para {ticker}")

    cambio = None
    if anterior:
        cambio = round((precio - anterior) / anterior * 100, 2)       # lo calcula Python, no la IA

    momento = info.get("regularMarketTime")
    if isinstance(momento, (int, float)):
        fecha = datetime.fromtimestamp(momento, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    else:
        fecha = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    return {
        "ticker": ticker,
        "nombre": info.get("longName") or info.get("shortName") or ticker,
        "sector": info.get("sector") or info.get("quoteType") or None,
        "precio": _redondear(precio),
        "cambio_pct": cambio,
        "fecha_dato": fecha,
        "pe_ratio": _redondear(info.get("trailingPE")),
        "beta": _redondear(info.get("beta")),
        "max_52s": _redondear(info.get("fiftyTwoWeekHigh")),
        "min_52s": _redondear(info.get("fiftyTwoWeekLow")),
        "cap_mercado_usd": _numero(info.get("marketCap")),
        "moneda": info.get("currency") or "USD",
    }


def obtener_info(ticker):
    """Consulta Yahoo Finance. Separada para poder simularla en las pruebas."""
    import yfinance as yf
    accion = yf.Ticker(ticker)
    info = dict(accion.get_info() or {})
    if _numero(info.get("currentPrice")) is None and _numero(info.get("regularMarketPrice")) is None:
        rapido = accion.fast_info                      # respaldo ligero si `info` viene incompleto
        info.setdefault("regularMarketPrice", rapido.get("lastPrice"))
        info.setdefault("regularMarketPreviousClose", rapido.get("previousClose"))
        info.setdefault("fiftyTwoWeekHigh", rapido.get("yearHigh"))
        info.setdefault("fiftyTwoWeekLow", rapido.get("yearLow"))
        info.setdefault("marketCap", rapido.get("marketCap"))
        info.setdefault("currency", rapido.get("currency"))
    return info


def obtener_ficha(ticker):
    """Ficha de Iris con datos reales de Yahoo Finance."""
    return construir_ficha(ticker, obtener_info(ticker))
