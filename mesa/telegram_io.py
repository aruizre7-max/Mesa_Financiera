"""Comunicación con Telegram mediante la Bot API (solo peticiones HTTP, sin librerías extra)."""
import requests

from . import config

LIMITE_MENSAJE = 4000          # Telegram acepta hasta 4096 caracteres por mensaje


def _url(metodo):
    if not config.TELEGRAM_BOT_TOKEN:
        raise RuntimeError("Falta TELEGRAM_BOT_TOKEN (créalo con @BotFather).")
    return f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/{metodo}"


def enviar(chat_id, texto):
    respuesta = requests.post(_url("sendMessage"),
                              data={"chat_id": chat_id, "text": texto[:LIMITE_MENSAJE]}, timeout=20)
    datos = respuesta.json()
    if not datos.get("ok"):
        raise RuntimeError(f"Telegram rechazó el mensaje: {datos.get('description')}")
    return datos


def verificar_bot():
    """Devuelve el @usuario del bot o lanza un error claro si el token es inválido."""
    datos = requests.get(_url("getMe"), timeout=20).json()
    if not datos.get("ok"):
        raise RuntimeError("Token de Telegram inválido. Revísalo con @BotFather.")
    return datos["result"]["username"]


def preparar_polling():
    """Quita un webhook previo; si existe, getUpdates no funciona."""
    requests.get(_url("deleteWebhook"), timeout=20)


def obtener_mensajes(offset=None, espera=0):
    """Mensajes pendientes. Telegram los guarda hasta 24 h si nadie los lee."""
    parametros = {"timeout": espera}
    if offset is not None:
        parametros["offset"] = offset
    datos = requests.get(_url("getUpdates"), params=parametros, timeout=espera + 15).json()
    if not datos.get("ok"):
        raise RuntimeError(f"getUpdates falló: {datos.get('description')}")
    return datos["result"]


def confirmar_leidos(ultimo_update_id):
    """Marca como leídos todos los mensajes hasta ese id, para no procesarlos dos veces."""
    obtener_mensajes(offset=ultimo_update_id + 1)


def chat_autorizado(chat_id):
    """Si TELEGRAM_CHAT_ID está configurado, solo ese chat puede usar el bot."""
    return not config.TELEGRAM_CHAT_ID or str(chat_id) == config.TELEGRAM_CHAT_ID


# ----------------------------------------------------------------------
# Menú de comandos, botones y envío de archivos
# ----------------------------------------------------------------------
COMANDOS_MENU = [                                  # nombres en minúsculas y sin acentos (regla de Telegram)
    ("start", "Iniciar y abrir el menú"),
    ("menu", "Mostrar el menú de opciones"),
    ("analiza", "Analizar una acción · ejemplo: /analiza AAPL"),
    ("pdf", "Reporte en PDF · ejemplo: /pdf MSFT"),
    ("ayuda", "Cómo usar la Mesa Financiera"),
]
TICKERS_RAPIDOS = ["AAPL", "MSFT", "NVDA"]


def teclado_menu():
    """Botones bajo el mensaje del menú: analizar o pedir PDF de los tickers más usados."""
    return {"inline_keyboard": [
        [{"text": f"📊 {t}", "callback_data": f"analiza:{t}"} for t in TICKERS_RAPIDOS],
        [{"text": f"📄 PDF {t}", "callback_data": f"pdf:{t}"} for t in TICKERS_RAPIDOS],
        [{"text": "✏️ Otro ticker", "callback_data": "otro"}, {"text": "❓ Ayuda", "callback_data": "ayuda"}],
    ]}


def configurar_menu():
    """Registra la lista de comandos: aparece al pulsar el botón «Menú» junto al cuadro de texto."""
    comandos = [{"command": c, "description": d} for c, d in COMANDOS_MENU]
    try:
        datos = requests.post(_url("setMyCommands"), json={"commands": comandos}, timeout=20).json()
        return bool(datos.get("ok"))
    except requests.RequestException:
        return False


def enviar_menu(chat_id, texto):
    """Envía un mensaje con los botones del menú."""
    respuesta = requests.post(_url("sendMessage"), json={
        "chat_id": chat_id, "text": texto[:LIMITE_MENSAJE], "reply_markup": teclado_menu()}, timeout=20)
    datos = respuesta.json()
    if not datos.get("ok"):
        raise RuntimeError(f"Telegram rechazó el menú: {datos.get('description')}")
    return datos


def responder_boton(callback_id):
    """Quita el relojito del botón pulsado."""
    try:
        requests.post(_url("answerCallbackQuery"), data={"callback_query_id": callback_id}, timeout=20)
    except requests.RequestException:
        pass


def enviar_documento(chat_id, ruta, leyenda=""):
    """Envía un archivo (por ejemplo el PDF) al chat."""
    with open(ruta, "rb") as archivo:
        respuesta = requests.post(_url("sendDocument"), data={"chat_id": chat_id, "caption": leyenda[:900]},
                                  files={"document": archivo}, timeout=60)
    datos = respuesta.json()
    if not datos.get("ok"):
        raise RuntimeError(f"Telegram rechazó el archivo: {datos.get('description')}")
    return datos
