"""Interpreta los mensajes y botones de Telegram (lo comparten el bot continuo y GitHub Actions)."""
from .pipeline import normalizar_ticker, pipeline
from .reporte_pdf import generar_pdf
from .telegram_io import chat_autorizado, enviar, enviar_documento, enviar_menu, responder_boton

AYUDA = ("🤖 Mesa Financiera de 3 agentes\n"
         "Batuta dirige: Iris (datos de Yahoo Finance) → Euler (análisis) → Vera (nota)\n\n"
         "Comandos:\n"
         "/analiza TICKER → nota en el chat · ejemplo: /analiza AAPL\n"
         "/pdf TICKER → reporte en PDF · ejemplo: /pdf MSFT\n"
         "/menu → botones rápidos\n"
         "/ayuda → este mensaje\n\n"
         "Tip: en acciones mexicanas añade .MX, por ejemplo /analiza WALMEX.MX")

TEXTO_MENU = "📋 Menú de la Mesa Financiera\nElige una opción o escribe /analiza TICKER:"
PIDE_TICKER = "✏️ Escribe el ticker que quieras, por ejemplo:\n/analiza TSLA\n/pdf TSLA"


def _comando(texto):
    """'/Analiza@MiBot aapl' → ('/analiza', ['aapl'])."""
    partes = (texto or "").strip().split()
    if not partes or not partes[0].startswith("/"):
        return "", partes
    return partes[0].split("@")[0].lower(), partes[1:]


def es_analisis(texto):
    return _comando(texto)[0] == "/analiza"


def _ejecutar(chat_id, ticker_crudo, con_pdf):
    """Corre la cadena para un ticker y responde con la nota (y el PDF si se pidió)."""
    try:
        ticker = normalizar_ticker(ticker_crudo)
    except ValueError:
        ejemplo = "/pdf MSFT" if con_pdf else "/analiza MSFT"
        enviar(chat_id, f"Escribe un ticker válido. Ejemplo: {ejemplo}")
        return None
    try:
        resultado = pipeline(ticker, avisar=lambda t: enviar(chat_id, t))
        enviar(chat_id, resultado["entrega_3_nota"])
        if con_pdf:
            ruta = generar_pdf(resultado)
            enviar_documento(chat_id, ruta, f"📄 Reporte de {ticker} · Nota educativa, no es recomendación de inversión.")
            resultado["pdf"] = ruta
        return resultado
    except Exception as error:
        enviar(chat_id, f"⚠️ No pude completar el análisis ({type(error).__name__}). "
                        "Revisa la conexión o intenta en unos minutos.")
        raise


def atender(mensaje):
    """Procesa un mensaje de Telegram. Devuelve el resultado del pipeline o None."""
    chat_id = mensaje["chat"]["id"]
    comando, argumentos = _comando(mensaje.get("text"))

    if not chat_autorizado(chat_id):
        enviar(chat_id, "Este bot es privado.")
        return None
    if comando in ("/analiza", "/pdf"):
        return _ejecutar(chat_id, argumentos[0] if argumentos else "", con_pdf=comando == "/pdf")
    if comando == "/ayuda":
        enviar(chat_id, AYUDA)
        return None
    enviar_menu(chat_id, TEXTO_MENU if comando in ("/start", "/menu") else AYUDA)   # /start, /menu o texto libre
    return None


def atender_boton(consulta):
    """Procesa un botón del menú (callback_query)."""
    responder_boton(consulta["id"])
    chat_id = consulta["message"]["chat"]["id"]
    accion, _, valor = (consulta.get("data") or "").partition(":")

    if not chat_autorizado(chat_id):
        enviar(chat_id, "Este bot es privado.")
        return None
    if accion in ("analiza", "pdf"):
        return _ejecutar(chat_id, valor, con_pdf=accion == "pdf")
    if accion == "otro":
        enviar(chat_id, PIDE_TICKER)
    elif accion == "ayuda":
        enviar(chat_id, AYUDA)
    return None


def atender_actualizacion(actualizacion):
    """Punto de entrada único: decide si llegó un mensaje o un botón."""
    if "callback_query" in actualizacion:
        return atender_boton(actualizacion["callback_query"])
    if "message" in actualizacion:
        return atender(actualizacion["message"])
    return None
