"""Exportación del reporte en PDF (HU14): resumen de los datos filtrados con tablas y un gráfico."""
import io
from datetime import datetime

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from datos import bonito, numero


def _tabla(filas, encabezado, anchos=None):
    t = Table([encabezado] + filas, colWidths=anchos, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B6EF3")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F5F9")]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#DDE3EE")),
        ("ALIGN", (-1, 0), (-1, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def generar_pdf(df, descripcion_filtros: str, usuario: str = "") -> bytes:
    """Devuelve el PDF (bytes) con indicadores, casos por año, tipología y departamento del DataFrame filtrado."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                            bottomMargin=1.8 * cm, title="Reporte de delitos informáticos en Colombia")
    est = getSampleStyleSheet()
    titulo = ParagraphStyle("t", parent=est["Title"], fontSize=18, textColor=colors.HexColor("#0B2545"))
    h2 = ParagraphStyle("h2", parent=est["Heading2"], fontSize=12, textColor=colors.HexColor("#0B2545"))
    peq = ParagraphStyle("p", parent=est["BodyText"], fontSize=9, textColor=colors.HexColor("#5B6B8C"))

    historia = [Paragraph("Delitos informáticos en Colombia", titulo),
                Paragraph(f"Reporte generado el {datetime.now():%d/%m/%Y %H:%M}"
                          + (f" por {usuario}" if usuario else ""), peq),
                Paragraph(f"Filtros aplicados: {descripcion_filtros}", peq), Spacer(1, 10)]

    casos = int(df["cantidad"].sum())
    historia += [Paragraph("Indicadores", h2), _tabla(
        [["Total de casos", numero(casos)], ["Registros", numero(len(df))],
         ["Años", f"{int(df['anio'].min())} – {int(df['anio'].max())}"]], ["Indicador", "Valor"],
        [8 * cm, 4 * cm]), Spacer(1, 10)]

    por_anio = df.groupby("anio")["cantidad"].sum().sort_index()
    dib = Drawing(16 * cm, 6 * cm)
    graf = VerticalBarChart()
    graf.x, graf.y, graf.width, graf.height = 40, 25, 15 * cm - 10, 5 * cm - 15
    graf.data = [list(por_anio.values.astype(int))]
    graf.categoryAxis.categoryNames = [str(a) for a in por_anio.index]
    graf.categoryAxis.labels.fontSize = 7
    graf.categoryAxis.labels.angle = 45
    graf.categoryAxis.labels.dy = -8
    graf.valueAxis.labels.fontSize = 7
    graf.bars[0].fillColor = colors.HexColor("#1B6EF3")
    dib.add(graf)
    historia += [Paragraph("Casos por año", h2), dib, Spacer(1, 6)]

    por_tipo = df.groupby("tipologia", observed=True)["cantidad"].sum().sort_values(ascending=False)
    historia += [Paragraph("Casos por tipología", h2), _tabla(
        [[str(t), numero(v), f"{v / casos * 100:.1f} %"] for t, v in por_tipo.items()],
        ["Tipología", "Casos", "% del total"], [8 * cm, 4 * cm, 4 * cm]), Spacer(1, 10)]

    por_depto = df.groupby("departamento", observed=True)["cantidad"].sum().sort_values(ascending=False).head(10)
    historia += [Paragraph("Los 10 departamentos con más casos", h2), _tabla(
        [[bonito(d), numero(v), f"{v / casos * 100:.1f} %"] for d, v in por_depto.items()],
        ["Departamento", "Casos", "% del total"], [8 * cm, 4 * cm, 4 * cm]), Spacer(1, 10)]

    historia.append(Paragraph("Fuente: datos.gov.co, «Delitos informáticos» (4v6r-wu98), Ley 1273 de 2009.", peq))
    doc.build(historia)
    return buf.getvalue()
