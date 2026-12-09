"""Bot que responde al instante mientras este programa esté corriendo.

Úsalo en clase desde tu computadora, Colab o GitHub Codespaces. Detenlo con Ctrl + C.
Para que funcione con la computadora apagada usa GitHub Actions (revisar_telegram.py).
"""
import time

import requests

from mesa import config
from mesa.comandos import atender_actualizacion
from mesa.telegram_io import configurar_menu, obtener_mensajes, preparar_polling, verificar_bot


def main():
    print("Configuración:", config.resumen())
    print(f"✅ Bot @{verificar_bot()} escuchando. Escríbele /start o /analiza AAPL. Ctrl + C para detener.")
    preparar_polling()
    print("📋 Menú de comandos en Telegram:", "✅ listo" if configurar_menu() else "⚠️ no se pudo registrar")
    offset = None
    while True:
        try:
            for actualizacion in obtener_mensajes(offset=offset, espera=30):
                offset = actualizacion["update_id"] + 1
                try:
                    atender_actualizacion(actualizacion)
                except Exception as error:
                    print(f"⚠️ {type(error).__name__}: {error}")
        except requests.RequestException as error:
            print("Conexión inestable, reintento en 5 s:", error)
            time.sleep(5)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n👋 Bot detenido.")
