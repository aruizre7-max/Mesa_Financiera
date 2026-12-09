"""Reporte en PDF de una corrida de la Mesa Financiera, en paleta de colores fríos (azules, cian y grises azulados).

Uso:  ruta = generar_pdf(resultado)      # `resultado` es lo que devuelve mesa.pipeline.pipeline()
"""
import os
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Circle, Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import config
from .agentes import DESCARGO

# ---- Paleta fría ------------------------------------------------------------
AZUL_MEDIANOCHE = colors.HexColor("#0B2545")   # encabezados y banda superior
AZUL_ACERO      = colors.HexColor("#1D4E89")   # títulos de sección
CIAN            = colors.HexColor("#3FA7D6")   # acentos
TURQUESA        = colors.HexColor("#2A9D8F")   # marcador y detalles
HIELO           = colors.HexColor("#E8F1F8")   # fondo de tarjetas
NIEBLA          = colors.HexColor("#C9DCEB")   # líneas y bordes
GRIS_AZULADO    = colors.HexColor("#5C6F82")   # texto secundario
TINTA           = colors.HexColor("#17212B")   # texto principal

_EXTRA_PERMITIDOS = set("–—‘’“”•…€")


def limpiar(texto):
    """Quita emojis y símbolos que la fuente estándar del PDF no puede dibujar."""
    texto = str(texto if texto is not None else "")
    return "".join(c for c in texto if ord(c) <= 0xFF or c in _EXTRA_PERMITIDOS).strip()


def _p(texto):
    return escape(limpiar(texto)).replace("\n", "<br/>")


def _fmt(valor, sufijo="", defecto="n/d"):
    if valor is None:
        return defecto
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return f"{valor:,}{sufijo}"


def _fmt_cap(valor):
    if not isinstance(valor, (int, float)):
        return "n/d"
    for limite, etiqueta in ((1e12, "billones"), (1e9, "mil millones"), (1e6, "millones")):
        if valor >= limite:
            return f"{valor / limite:,.2f} {etiqueta}"
    return f"{valor:,.0f}"


def _estilos():
    base = dict(fontName="Helvetica", textColor=TINTA, alignment=TA_LEFT)
    return {
        "titulo": ParagraphStyle("titulo", fontName="Helvetica-Bold", fontSize=24, leading=28, textColor=colors.white),
        "subtitulo": ParagraphStyle("subtitulo", fontName="Helvetica", fontSize=11, leading=14, textColor=NIEBLA),
        "seccion": ParagraphStyle("seccion", fontName="Helvetica-Bold", fontSize=13, leading=16,
                                  textColor=AZUL_ACERO, spaceBefore=12, spaceAfter=10),
        "texto": ParagraphStyle("texto", fontSize=10.5, leading=15, **base),
        "pequeno": ParagraphStyle("pequeno", fontName="Helvetica", fontSize=8.5, leading=11, textColor=GRIS_AZULADO),
        "etiqueta": ParagraphStyle("etiqueta", fontName="Helvetica", fontSize=8.5, leading=10, textColor=GRIS_AZULADO),
        "valor": ParagraphStyle("valor", fontName="Helvetica-Bold", fontSize=15, leading=18, textColor=AZUL_MEDIANOCHE),
        "nota": ParagraphStyle("nota", fontSize=9.5, leading=13, backColor=HIELO, borderPadding=(8, 8, 8, 8),
                               borderColor=NIEBLA, borderWidth=0.6, borderRadius=4, **base),
    }


def _banda_titulo(ficha, ancho, est):
    celda = [Paragraph(_p(f"{ficha['ticker']} · {ficha.get('nombre') or ''}"), est["titulo"]),
             Spacer(1, 4),
             Paragraph(_p(f"Sector: {ficha.get('sector') or 'n/d'}   |   Dato: {ficha.get('fecha_dato') or 'n/d'}"),
                       est["subtitulo"])]
    tabla = Table([[celda]], colWidths=[ancho])
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), AZUL_MEDIANOCHE),
        ("LINEBELOW", (0, 0), (-1, -1), 4, CIAN),
        ("LEFTPADDING", (0, 0), (-1, -1), 16), ("RIGHTPADDING", (0, 0), (-1, -1), 16),
        ("TOPPADDING", (0, 0), (-1, -1), 16), ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
    ]))
    return tabla


def _tarjetas(ficha, ind, ancho, est):
    cambio = ind.get("cambio_pct")
    moneda = ficha.get("moneda") or "USD"
    datos = [
        ("Precio", f"{_fmt(ficha.get('precio'))} {moneda}"),
        ("Cambio del día", _fmt(cambio, " %")),
        ("P/E", _fmt(ind.get("pe_ratio"))),
        ("Beta", _fmt(ind.get("beta"))),
        ("Máximo 52 sem.", _fmt(ficha.get("max_52s"))),
        ("Mínimo 52 sem.", _fmt(ficha.get("min_52s"))),
        ("Cap. de mercado", _fmt_cap(ficha.get("cap_mercado_usd"))),
        ("Posición en rango", _fmt(ind.get("posicion_rango_52s_pct"), " %")),
    ]
    celdas = [[Paragraph(_p(e), est["etiqueta"]), Paragraph(_p(v), est["valor"])] for e, v in datos]
    filas = [[[c[0], c[1]] for c in celdas[i:i + 4]] for i in (0, 4)]
    tabla = Table(filas, colWidths=[ancho / 4] * 4, rowHeights=[1.6 * cm, 1.6 * cm])
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), HIELO),
        ("BOX", (0, 0), (-1, -1), 0.8, NIEBLA), ("INNERGRID", (0, 0), (-1, -1), 0.8, colors.white),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("LINEABOVE", (0, 0), (-1, 0), 3, TURQUESA),
    ]))
    return tabla


def _barra_rango(ficha, ind, ancho):
    """Barra horizontal: mínimo ←→ máximo de 52 semanas, con un punto donde está el precio."""
    alto, margen = 52, 6
    d = Drawing(ancho, alto)
    x0, x1, y = margen + 4, ancho - margen - 4, 26
    d.add(Rect(x0, y - 4, x1 - x0, 8, rx=4, ry=4, fillColor=NIEBLA, strokeColor=None))
    pos = ind.get("posicion_rango_52s_pct")
    if pos is not None:
        pos = max(0.0, min(100.0, pos))
        xp = x0 + (x1 - x0) * pos / 100
        d.add(Rect(x0, y - 4, xp - x0, 8, rx=4, ry=4, fillColor=CIAN, strokeColor=None))
        d.add(Circle(xp, y, 8, fillColor=AZUL_MEDIANOCHE, strokeColor=colors.white, strokeWidth=2))
        d.add(String(xp, y + 14, f"{pos} %", fontName="Helvetica-Bold", fontSize=9,
                     fillColor=AZUL_MEDIANOCHE, textAnchor="middle"))
    d.add(String(x0, 4, f"Mín. {_fmt(ficha.get('min_52s'))}", fontName="Helvetica", fontSize=8.5,
                 fillColor=GRIS_AZULADO, textAnchor="start"))
    d.add(String(x1, 4, f"Máx. {_fmt(ficha.get('max_52s'))}", fontName="Helvetica", fontSize=8.5,
                 fillColor=GRIS_AZULADO, textAnchor="end"))
    return d


def _pie(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(NIEBLA)
    canvas.line(2 * cm, 1.7 * cm, letter[0] - 2 * cm, 1.7 * cm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(GRIS_AZULADO)
    canvas.drawString(2 * cm, 1.2 * cm, DESCARGO)
    canvas.drawRightString(letter[0] - 2 * cm, 1.2 * cm, f"Mesa Financiera · página {doc.page}")
    canvas.restoreState()


def generar_pdf(resultado, ruta=None):
    """Crea el PDF de una corrida y devuelve su ruta (por defecto en CARPETA_SALIDAS)."""
    ficha = resultado["entrega_1_ficha"]
    analisis = resultado["entrega_2_analisis"]
    ind, lectura = analisis["indicadores"], analisis["lectura"]
    if ruta is None:
        os.makedirs(config.CARPETA_SALIDAS, exist_ok=True)
        sello = datetime.now().strftime("%Y%m%d_%H%M%S")
        ruta = os.path.join(config.CARPETA_SALIDAS, f"{resultado['ticker']}_{sello}.pdf")

    est = _estilos()
    ancho = letter[0] - 4 * cm
    doc = SimpleDocTemplate(ruta, pagesize=letter, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=1.5 * cm, bottomMargin=2.2 * cm,
                            title=f"Mesa Financiera · {resultado['ticker']}", author="Mesa Financiera")

    historia = [_banda_titulo(ficha, ancho, est), Spacer(1, 14),
                Paragraph("Indicadores clave", est["seccion"]), _tarjetas(ficha, ind, ancho, est),
                Paragraph("Posición del precio en su rango de 52 semanas", est["seccion"]),
                _barra_rango(ficha, ind, ancho),
                Paragraph("Lectura de Euler · Analista", est["seccion"])]

    etiquetas = (("lectura_precio", "Precio"), ("lectura_riesgo", "Riesgo"), ("lectura_valuacion", "Valuación"))
    for clave, titulo in etiquetas:
        if lectura.get(clave):
            historia.append(Paragraph(f"<b><font color='#1D4E89'>{titulo}.</font></b> {_p(lectura[clave])}", est["texto"]))
            historia.append(Spacer(1, 4))
    if not lectura.get("lectura_riesgo"):
        historia.append(Paragraph(f"<b><font color='#1D4E89'>Semáforo de beta.</font></b> {_p(ind.get('semaforo_beta'))}",
                                  est["texto"]))
    if lectura.get("pregunta_para_investigar"):
        historia += [Paragraph("Para investigar", est["seccion"]),
                     Paragraph(_p(lectura["pregunta_para_investigar"]), est["texto"])]

    historia += [Paragraph("Nota de Vera · Comunicadora", est["seccion"]),
                 Paragraph(_p(resultado["entrega_3_nota"]), est["nota"]),
                 Spacer(1, 10),
                 Paragraph(_p(f"Fuente: {ficha.get('fuente')} · Modo: {resultado.get('modo')} · "
                              f"Generado: {resultado.get('fecha_utc')}"), est["pequeno"])]

    doc.build(historia, onFirstPage=_pie, onLaterPages=_pie)
    return ruta
