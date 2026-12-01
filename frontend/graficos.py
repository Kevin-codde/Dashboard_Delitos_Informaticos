"""Gráficos de Plotly del dashboard. Cada función recibe datos ya filtrados y la paleta activa."""

import plotly.graph_objects as go

from datos import MESES_CORTO, bonito
from tema import CATEGORICOS

CONFIG = {"displayModeBar": False}


def _base(fig: go.Figure, pal: dict, alto: int = 340) -> go.Figure:
    """Estilo común: fondo transparente (la tarjeta pone el color), texto y rejillas de la paleta."""
    fig.update_layout(
        height=alto, margin=dict(l=8, r=8, t=8, b=8),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=pal["text"], size=13),
        separators=",.",  # 38.088 y 26,0
        hoverlabel=dict(bgcolor=pal["card"], font_color=pal["text"], bordercolor=pal["border"]),
        legend=dict(font=dict(color=pal["text"]), bgcolor="rgba(0,0,0,0)"),
    )
    fig.update_xaxes(gridcolor=pal["grid"], zerolinecolor=pal["grid"], linecolor=pal["grid"],
                     tickfont=dict(color=pal["muted"]), automargin=True)
    fig.update_yaxes(gridcolor=pal["grid"], zerolinecolor=pal["grid"], linecolor=pal["grid"],
                     tickfont=dict(color=pal["muted"]), automargin=True)
    return fig


def colores_tipologia(df_total) -> dict:
    """Un color fijo por tipología (ordenadas por casos en toda la base), para que no cambie al filtrar."""
    orden = (df_total.groupby("tipologia", observed=True)["cantidad"].sum()
             .sort_values(ascending=False).index.tolist())
    return {t: CATEGORICOS[i % len(CATEGORICOS)] for i, t in enumerate(orden)}


# ------------------------------------------------------------------------------ resumen

def evolucion_anual(df, pal, anio_incompleto=None) -> go.Figure:
    s = df.groupby("anio")["cantidad"].sum().sort_index()
    fig = go.Figure()
    hover = "%{x}: %{y:,.0f} casos<extra></extra>"
    linea = dict(color=pal["accent"], width=3)
    if anio_incompleto in s.index and len(s) > 1:
        completos = s.drop(anio_incompleto)
        fig.add_scatter(x=completos.index, y=completos.values, mode="lines+markers", name="Año completo",
                        line=linea, marker=dict(size=6), hovertemplate=hover)
        fig.add_scatter(x=[completos.index[-1], anio_incompleto], y=[completos.iloc[-1], s[anio_incompleto]],
                        mode="lines+markers", name=f"{anio_incompleto} (incompleto)",
                        line=dict(color=pal["accent"], width=3, dash="dot"),
                        marker=dict(size=9, symbol="circle-open", line=dict(width=2)), hovertemplate=hover)
        fig.update_layout(showlegend=True, legend=dict(orientation="h", y=1.12, x=0))
    else:
        fig.add_scatter(x=s.index, y=s.values, mode="lines+markers", line=linea, marker=dict(size=6),
                        hovertemplate=hover, showlegend=False)
    fig.update_xaxes(dtick=2 if len(s) > 12 else 1)
    fig.update_yaxes(title_text="Casos", title_font=dict(color=pal["muted"]), rangemode="tozero")
    return _base(fig, pal)


def casos_por_tipologia(df, pal, colores) -> go.Figure:
    s = df.groupby("tipologia", observed=True)["cantidad"].sum().sort_values()
    fig = go.Figure(go.Bar(
        x=s.values, y=list(s.index), orientation="h",
        marker_color=[colores.get(t, pal["accent"]) for t in s.index],
        text=s.values, texttemplate="%{x:,.0f}", textposition="outside", cliponaxis=False,
        textfont=dict(color=pal["text"]), hovertemplate="%{y}: %{x:,.0f} casos<extra></extra>"))
    fig.update_xaxes(showgrid=False, showticklabels=False, range=[0, s.max() * 1.18])
    fig.update_yaxes(showgrid=False, tickfont=dict(color=pal["text"]))
    return _base(fig, pal)


def estacionalidad(df, pal) -> go.Figure:
    """Promedio de casos por mes entre los años que tienen datos de ese mes."""
    por_anio_mes = df.groupby(["anio", "mes_num"])["cantidad"].sum().reset_index()
    prom = por_anio_mes.groupby("mes_num")["cantidad"].mean().reindex(range(1, 13))
    fig = go.Figure(go.Bar(
        x=[MESES_CORTO[m] for m in prom.index], y=prom.values, marker_color=pal["accent"],
        text=prom.values, texttemplate="%{y:,.0f}", textposition="outside", cliponaxis=False,
        textfont=dict(color=pal["text"]), hovertemplate="%{x}: %{y:,.0f} casos por año<extra></extra>"))
    fig.update_yaxes(showticklabels=False, showgrid=False, range=[0, float(prom.max()) * 1.18])
    return _base(fig, pal, alto=300)


# ------------------------------------------------------------------------------ territorio

def mapa_departamentos(df, geojson, pal) -> go.Figure:
    """Mapa coroplético. Usa un fondo liso (sin teselas) para que funcione sin internet."""
    nombres = [f["properties"]["name"] for f in geojson["features"]]
    casos = df.groupby("departamento", observed=True)["cantidad"].sum()
    z = [int(casos.get(n, 0)) for n in nombres]
    fig = go.Figure(go.Choroplethmap(
        geojson=geojson, locations=nombres, z=z, featureidkey="properties.name",
        colorscale=pal["escala"], zmin=0, marker_line_color=pal["card"], marker_line_width=0.8,
        marker_opacity=1, customdata=[bonito(n) for n in nombres],
        hovertemplate="<b>%{customdata}</b><br>%{z:,.0f} casos<extra></extra>",
        colorbar=dict(title=dict(text="Casos", font=dict(color=pal["muted"])),
                      tickfont=dict(color=pal["muted"]), thickness=12, len=0.8, outlinewidth=0)))
    fondo = {"version": 8, "sources": {},
             "layers": [{"id": "fondo", "type": "background", "paint": {"background-color": pal["card"]}}]}
    fig.update_layout(map=dict(style=fondo, center=dict(lat=4.3, lon=-73.0), zoom=4.35))
    return _base(fig, pal, alto=470)


def ranking(df, pal, columna: str, n: int = 10) -> go.Figure:
    """Barras de las n primeras categorías de `columna` (departamento, municipio o tipología)."""
    s = df.groupby(columna, observed=True)["cantidad"].sum().sort_values().tail(n)
    etiquetas = [bonito(x) if columna != "tipologia" else str(x) for x in s.index]
    fig = go.Figure(go.Bar(
        x=s.values, y=etiquetas, orientation="h", marker_color=pal["accent"], width=0.7,
        text=s.values, texttemplate="%{x:,.0f}", textposition="outside", cliponaxis=False,
        textfont=dict(color=pal["text"]), hovertemplate="%{y}: %{x:,.0f} casos<extra></extra>"))
    fig.update_xaxes(showgrid=False, showticklabels=False, range=[0, s.max() * 1.2])
    fig.update_yaxes(showgrid=False, tickfont=dict(color=pal["text"]))
    return _base(fig, pal, alto=470)


# ------------------------------------------------------------------------------ tendencias

def mapa_de_calor(df, pal) -> go.Figure:
    pivote = df.pivot_table(index="anio", columns="mes_num", values="cantidad", aggfunc="sum")
    pivote = pivote.reindex(columns=range(1, 13)).sort_index(ascending=False)
    fig = go.Figure(go.Heatmap(
        z=pivote.values, x=[MESES_CORTO[m] for m in pivote.columns], y=[str(a) for a in pivote.index],
        colorscale=pal["escala"], xgap=2, ygap=2, hoverongaps=False,
        hovertemplate="%{y} · %{x}: %{z:,.0f} casos<extra></extra>",
        colorbar=dict(title=dict(text="Casos", font=dict(color=pal["muted"])),
                      tickfont=dict(color=pal["muted"]), thickness=12, outlinewidth=0)))
    fig.update_yaxes(type="category", autorange="reversed", showgrid=False)
    fig.update_xaxes(showgrid=False)
    return _base(fig, pal, alto=470)


def tipologia_en_el_tiempo(df, pal, colores) -> go.Figure:
    g = df.groupby(["anio", "tipologia"], observed=True)["cantidad"].sum().reset_index()
    orden = g.groupby("tipologia", observed=True)["cantidad"].sum().sort_values(ascending=False).index
    fig = go.Figure()
    for t in orden:
        d = g[g["tipologia"] == t]
        fig.add_scatter(x=d["anio"], y=d["cantidad"], mode="lines", name=str(t),
                        line=dict(color=colores.get(t, pal["accent"]), width=2.5),
                        hovertemplate=f"{t} · %{{x}}: %{{y:,.0f}} casos<extra></extra>")
    fig.update_xaxes(dtick=2 if g["anio"].nunique() > 12 else 1)
    fig.update_yaxes(title_text="Casos", title_font=dict(color=pal["muted"]), rangemode="tozero")
    fig.update_layout(legend=dict(orientation="h", y=-0.18, x=0))
    return _base(fig, pal, alto=470)


# ------------------------------------------------------------------------------ predicción

def prediccion(df_res, anio_base, anio_proyectado, pal) -> go.Figure:
    d = df_res.sort_values("casos_estimados_siguiente_anio")
    nombres = [str(t) for t in d["tipologia"]]
    fig = go.Figure()
    if "casos_historicos_ultimo_anio" in d.columns:
        fig.add_bar(y=nombres, x=d["casos_historicos_ultimo_anio"], orientation="h", name=f"{anio_base} (real)",
                    marker_color=pal["historico"], hovertemplate="%{y}: %{x:,.0f} casos<extra></extra>")
    error = None
    if {"limite_inferior", "limite_superior"} <= set(d.columns):  # intervalo de confianza del 80 % (HU23)
        error = dict(type="data", symmetric=False, color=pal["muted"], thickness=1.5,
                     array=(d["limite_superior"] - d["casos_estimados_siguiente_anio"]).clip(lower=0),
                     arrayminus=(d["casos_estimados_siguiente_anio"] - d["limite_inferior"]).clip(lower=0))
    fig.add_bar(y=nombres, x=d["casos_estimados_siguiente_anio"], orientation="h", error_x=error,
                name=f"{anio_proyectado} (estimado, con intervalo)", marker_color=pal["accent"],
                hovertemplate="%{y}: %{x:,.0f} casos<extra></extra>")
    fig.update_layout(barmode="group", legend=dict(orientation="h", y=1.1, x=0))
    fig.update_xaxes(title_text="Casos", title_font=dict(color=pal["muted"]))
    fig.update_yaxes(showgrid=False, tickfont=dict(color=pal["text"]))
    return _base(fig, pal, alto=420)



def proyeccion_total(serie, pal, anio_base) -> go.Figure:
    """Serie histórica real contra la proyección del modelo, con su intervalo de confianza (HU25)."""
    real = serie.dropna(subset=["real"])
    fut = serie[serie["anio"] >= anio_base].dropna(subset=["estimado"])
    fig = go.Figure()
    fig.add_scatter(x=fut["anio"], y=fut["limite_superior"], mode="lines", line=dict(width=0),
                    hoverinfo="skip", showlegend=False)
    fig.add_scatter(x=fut["anio"], y=fut["limite_inferior"], mode="lines", line=dict(width=0),
                    fill="tonexty", fillcolor="rgba(76,141,255,0.25)", name="Intervalo del 80 %",
                    hovertemplate="Límite inferior: %{y:,.0f}<extra></extra>")
    fig.add_scatter(x=real["anio"], y=real["real"], mode="lines+markers", name="Casos reales",
                    line=dict(color=pal["historico"], width=3), marker=dict(size=6),
                    hovertemplate="%{x}: %{y:,.0f} casos<extra></extra>")
    fig.add_scatter(x=fut["anio"], y=fut["estimado"], mode="lines+markers", name="Proyección",
                    line=dict(color=pal["accent"], width=3, dash="dot"), marker=dict(size=9),
                    hovertemplate="%{x}: %{y:,.0f} casos (estimado)<extra></extra>")
    fig.update_layout(legend=dict(orientation="h", y=1.12, x=0))
    fig.update_xaxes(dtick=2)
    fig.update_yaxes(title_text="Casos", title_font=dict(color=pal["muted"]), rangemode="tozero")
    return _base(fig, pal)


def comparar_departamentos(serie_a, serie_b, nombre_a, nombre_b, pal) -> go.Figure:
    """Casos por año de dos departamentos, en una misma gráfica (HU17)."""
    fig = go.Figure()
    for serie, nombre, color in ((serie_a, nombre_a, pal["accent"]), (serie_b, nombre_b, CATEGORICOS[1])):
        fig.add_scatter(x=serie.index, y=serie.values, mode="lines+markers", name=nombre,
                        line=dict(color=color, width=3), marker=dict(size=6),
                        hovertemplate=nombre + " · %{x}: %{y:,.0f} casos<extra></extra>")
    fig.update_layout(legend=dict(orientation="h", y=1.12, x=0))
    fig.update_xaxes(dtick=2)
    fig.update_yaxes(title_text="Casos", title_font=dict(color=pal["muted"]), rangemode="tozero")
    return _base(fig, pal)


def comparar_tipologias(serie_a, serie_b, nombre_a, nombre_b, pal) -> go.Figure:
    """Casos por tipología de dos departamentos, en barras agrupadas."""
    tipos = sorted(set(serie_a.index) | set(serie_b.index), key=lambda t: -(serie_a.get(t, 0) + serie_b.get(t, 0)))
    fig = go.Figure()
    for serie, nombre, color in ((serie_a, nombre_a, pal["accent"]), (serie_b, nombre_b, CATEGORICOS[1])):
        fig.add_bar(x=[str(t) for t in tipos], y=[serie.get(t, 0) for t in tipos], name=nombre, marker_color=color,
                    hovertemplate="%{x}: %{y:,.0f} casos<extra>" + nombre + "</extra>")
    fig.update_layout(barmode="group", legend=dict(orientation="h", y=1.12, x=0))
    fig.update_yaxes(title_text="Casos", title_font=dict(color=pal["muted"]))
    return _base(fig, pal)


def barras_horizontales(etiquetas, valores, pal, color=None) -> go.Figure:
    """Barras horizontales simples (la última etiqueta queda arriba)."""
    fig = go.Figure(go.Bar(y=list(etiquetas)[::-1], x=list(valores)[::-1], orientation="h",
                           marker_color=color or pal["accent"],
                           hovertemplate="%{y}: %{x:,.0f} casos<extra></extra>"))
    fig.update_yaxes(showgrid=False, tickfont=dict(color=pal["text"]))
    return _base(fig, pal, alto=380)
