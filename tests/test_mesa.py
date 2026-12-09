"""Pruebas en modo simulación: verifican la cadena sin llaves ni internet.  Ejecutar: pytest -q"""
import json
import os

import pytest

os.environ["MODO_SIMULACION"] = "1"

from mesa import agentes, config, pipeline as pl          # noqa: E402
from mesa import comandos, reporte_pdf, telegram_io, yahoo   # noqa: E402


@pytest.fixture(autouse=True)
def simulacion(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "MODO_SIMULACION", True)
    monkeypatch.setattr(config, "CARPETA_SALIDAS", str(tmp_path))


def test_formula_posicion_rango_52_semanas():
    ind = agentes.calcular_indicadores({"precio": "250.5", "max_52s": "300", "min_52s": "200", "beta": "0.7"})
    assert ind["posicion_rango_52s_pct"] == 50.5          # (250.5-200)/(300-200)*100
    assert ind["semaforo_beta"].startswith("🟢")


@pytest.mark.parametrize("beta, color", [(0.5, "🟢"), (0.8, "🟡"), (1.2, "🟡"), (1.3, "🔴"), (None, "⚪")])
def test_semaforo_beta(beta, color):
    assert agentes.calcular_indicadores({"beta": beta})["semaforo_beta"].startswith(color)


def test_datos_faltantes_no_rompen_el_calculo():
    ind = agentes.calcular_indicadores({"precio": None, "max_52s": "100", "min_52s": "100"})
    assert ind["posicion_rango_52s_pct"] is None


def test_extraer_json_con_texto_alrededor():
    assert agentes.extraer_json('Aquí tienes: {"a": 1} listo')["a"] == 1
    with pytest.raises(ValueError):
        agentes.extraer_json("sin json")


@pytest.mark.parametrize("entrada, esperado", [(" aapl ", "AAPL"), ("brk.b", "BRK.B")])
def test_ticker_valido(entrada, esperado):
    assert pl.normalizar_ticker(entrada) == esperado


@pytest.mark.parametrize("entrada", ["", "AAPL; rm -rf", "ACCIONMUYLARGAXYZ"])
def test_ticker_invalido(entrada):
    with pytest.raises(ValueError):
        pl.normalizar_ticker(entrada)


def test_cadena_completa_output_es_input():
    avisos = []
    r = pl.pipeline("msft", avisar=avisos.append)
    assert r["entrega_2_analisis"]["ficha"] == r["entrega_1_ficha"]       # 1 → 2
    assert r["entrega_1_ficha"]["ticker"] in r["entrega_3_nota"]          # 2 → 3
    assert agentes.DESCARGO in r["entrega_3_nota"]
    assert any("Entrega 1→2" in a for a in avisos) and any("Entrega 2→3" in a for a in avisos)
    with open(r["archivo"], encoding="utf-8") as f:
        assert json.load(f)["ticker"] == "MSFT"


INFO_YAHOO = {"longName": "IBM Corp", "sector": "Technology", "currentPrice": 250.5,
              "regularMarketPreviousClose": 252.5, "trailingPE": 40.1, "beta": 0.7,
              "fiftyTwoWeekHigh": 300, "fiftyTwoWeekLow": 200, "marketCap": 2.3e11, "currency": "USD"}


def test_ficha_de_yahoo_calcula_el_cambio_en_python():
    ficha = yahoo.construir_ficha("IBM", INFO_YAHOO)
    assert ficha["precio"] == 250.5 and ficha["cambio_pct"] == -0.79      # (250.5-252.5)/252.5*100
    assert ficha["nombre"] == "IBM Corp" and ficha["max_52s"] == 300


def test_yahoo_sin_precio_lanza_error():
    with pytest.raises(ValueError):
        yahoo.construir_ficha("XXXX", {"longName": "nada"})


def test_yahoo_caido_usa_respaldo_demo(monkeypatch):
    monkeypatch.setattr(config, "MODO_SIMULACION", False)

    def falla(*args, **kwargs):
        raise ConnectionError("sin red")
    monkeypatch.setattr(yahoo, "obtener_info", falla)
    ficha, herramientas = agentes.agente_recolector("AAPL")
    assert "DEMO" in ficha["fuente"] and herramientas == []


def test_agentes_reales_encadenan_con_yahoo_y_claude_simulados(monkeypatch):
    """Imita Yahoo y Claude para revisar el camino 'real' sin red ni llaves."""
    monkeypatch.setattr(config, "MODO_SIMULACION", False)
    monkeypatch.setattr(yahoo, "obtener_info", lambda ticker: dict(INFO_YAHOO))

    def claude_falso(system, mensaje, max_tokens=900):
        if "Analista" in system:
            datos = json.loads(mensaje)
            assert datos["indicadores"]["posicion_rango_52s_pct"] == 50.5   # recibió la entrega 1
            return '{"lectura_precio":"a","lectura_riesgo":"b","lectura_valuacion":"c","pregunta_para_investigar":"d"}'
        assert '"lectura_precio": "a"' in mensaje                           # recibió la entrega 2
        return "IBM: nota sin descargo"

    monkeypatch.setattr(agentes, "llamar_claude", claude_falso)
    r = pl.pipeline("IBM", avisar=lambda t: None)
    assert r["herramientas"] == ["yfinance.Ticker.get_info"]
    assert r["entrega_1_ficha"]["fuente"] == agentes.FUENTE_YAHOO
    assert r["entrega_3_nota"].endswith(agentes.DESCARGO)                   # el descargo se garantiza


def test_pdf_se_genera_en_colores_frios_sin_emojis(tmp_path):
    r = pl.pipeline("AAPL", avisar=lambda t: None)
    ruta = reporte_pdf.generar_pdf(r, str(tmp_path / "reporte.pdf"))
    with open(ruta, "rb") as f:
        assert f.read(5) == b"%PDF-"
    assert reporte_pdf.limpiar("📊 AAPL · precio ✅") == "AAPL · precio"
    for color in (reporte_pdf.AZUL_MEDIANOCHE, reporte_pdf.AZUL_ACERO, reporte_pdf.CIAN, reporte_pdf.HIELO):
        assert color.blue >= color.red                                      # tonos fríos: más azul que rojo


def test_menu_de_telegram_define_comandos_y_botones():
    nombres = [c for c, _ in telegram_io.COMANDOS_MENU]
    assert {"start", "menu", "analiza", "pdf", "ayuda"} <= set(nombres)
    assert all(c == c.lower() and c.isascii() for c in nombres)
    datos = [b["callback_data"] for fila in telegram_io.teclado_menu()["inline_keyboard"] for b in fila]
    assert "analiza:AAPL" in datos and "pdf:AAPL" in datos


def _falsos_telegram(monkeypatch, enviados, menus=None, documentos=None):
    monkeypatch.setattr(comandos, "enviar", lambda chat, texto: enviados.append(texto))
    monkeypatch.setattr(comandos, "enviar_menu", lambda chat, texto: (menus if menus is not None else []).append(texto))
    monkeypatch.setattr(comandos, "enviar_documento",
                        lambda chat, ruta, leyenda="": (documentos if documentos is not None else []).append(ruta))
    monkeypatch.setattr(comandos, "responder_boton", lambda callback_id: None)
    monkeypatch.setattr(config, "TELEGRAM_CHAT_ID", "111")


def test_bot_ignora_chats_ajenos_y_responde_ayuda(monkeypatch):
    enviados, menus = [], []
    _falsos_telegram(monkeypatch, enviados, menus)
    assert comandos.atender({"chat": {"id": 999}, "text": "/analiza AAPL"}) is None
    assert enviados[-1] == "Este bot es privado."
    comandos.atender({"chat": {"id": 111}, "text": "hola"})
    assert "Mesa Financiera" in menus[-1]
    r = comandos.atender({"chat": {"id": 111}, "text": "/analiza aapl"})
    assert r["ticker"] == "AAPL" and agentes.DESCARGO in enviados[-1]


def test_comandos_start_menu_y_ayuda(monkeypatch):
    enviados, menus = [], []
    _falsos_telegram(monkeypatch, enviados, menus)
    comandos.atender({"chat": {"id": 111}, "text": "/start"})
    comandos.atender({"chat": {"id": 111}, "text": "/menu@MiBot"})
    assert len(menus) == 2 and "Menú" in menus[0]
    comandos.atender({"chat": {"id": 111}, "text": "/ayuda"})
    assert "/pdf TICKER" in enviados[-1] and "Yahoo" in enviados[-1]


def test_comando_pdf_y_boton_envian_el_documento(monkeypatch, tmp_path):
    enviados, documentos = [], []
    _falsos_telegram(monkeypatch, enviados, documentos=documentos)
    monkeypatch.setattr(config, "CARPETA_SALIDAS", str(tmp_path))
    r = comandos.atender({"chat": {"id": 111}, "text": "/pdf msft"})
    assert r["ticker"] == "MSFT" and documentos[-1].endswith(".pdf")
    comandos.atender_actualizacion({"callback_query": {"id": "1", "data": "pdf:NVDA", "message": {"chat": {"id": 111}}}})
    assert len(documentos) == 2
    comandos.atender_actualizacion({"callback_query": {"id": "2", "data": "analiza:AAPL", "message": {"chat": {"id": 111}}}})
    assert agentes.DESCARGO in enviados[-1] and len(documentos) == 2


def test_ticker_invalido_pide_ejemplo(monkeypatch):
    enviados = []
    _falsos_telegram(monkeypatch, enviados)
    assert comandos.atender({"chat": {"id": 111}, "text": "/analiza"}) is None
    assert "Ejemplo" in enviados[-1]


def test_revision_de_github_actions_atiende_y_confirma(monkeypatch):
    """Simula la corrida de GitHub Actions: 4 mensajes pendientes, límite de 3 por revisión."""
    import revisar_telegram as rt
    pendientes = [{"update_id": i, "message": {"chat": {"id": 111}, "text": t}}
                  for i, t in enumerate(["/analiza AAPL", "hola", "/analiza MSFT", "/analiza NVDA"], start=10)]
    confirmados, enviados = [], []
    monkeypatch.setattr(config, "TELEGRAM_CHAT_ID", "111")
    monkeypatch.setattr(config, "MAX_ANALISIS_POR_RUN", 3)
    monkeypatch.setattr(config, "TELEGRAM_BOT_TOKEN", "token-de-prueba")
    monkeypatch.setattr(rt, "verificar_bot", lambda: "bot_prueba")
    monkeypatch.setattr(rt, "preparar_polling", lambda: None)
    monkeypatch.setattr(rt, "configurar_menu", lambda: True)
    monkeypatch.setattr(rt, "obtener_mensajes", lambda: pendientes)
    monkeypatch.setattr(rt, "confirmar_leidos", confirmados.append)
    _falsos_telegram(monkeypatch, enviados)
    rt.main()
    assert confirmados == [10, 11, 12]                      # NVDA queda para la siguiente revisión
    assert sum(agentes.DESCARGO in t for t in enviados) == 2  # AAPL y MSFT recibieron su nota


def test_revision_sin_token_termina_sin_error(monkeypatch, capsys):
    """Una copia de la plantilla sin Secrets no debe marcar error en Actions cada 10 minutos."""
    import revisar_telegram as rt
    monkeypatch.setattr(config, "TELEGRAM_BOT_TOKEN", "")
    rt.main()
    assert "nada que revisar" in capsys.readouterr().out


def test_los_agentes_se_presentan_con_su_nombre():
    """Los nombres del mockup (Batuta, Iris, Euler, Vera) aparecen en Telegram."""
    avisos = []
    r = pl.pipeline("AAPL", avisar=avisos.append)
    texto = "\n".join(avisos)
    for nombre in ("Batuta", "Iris", "Euler", "Vera"):
        assert nombre in texto
    assert r["entrega_3_nota"].startswith(agentes.FIRMA_VERA)
