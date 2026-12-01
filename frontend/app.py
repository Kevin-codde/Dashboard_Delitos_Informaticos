"""
Dashboard de delitos informáticos en Colombia (Streamlit).

Con inicio de sesión (API FastAPI) y menú según el rol: Administrador, Analista o Consultor.
Lee los datos que carga el ETL en la base NoSQL (MongoDB, o TinyDB como respaldo), los filtra
y los muestra con gráficos interactivos, en modo claro u oscuro.

Ejecutar desde la raíz del proyecto (con el backend corriendo en el puerto 8000):
    streamlit run frontend/app.py
"""
import html
import inspect
import json
import os
import subprocess
import sys
from pathlib import Path

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.append(RAIZ)  # permite importar backend.* y ml.*

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import datos
import graficos
from admin_ui import vista_usuarios
from backend.dane import codigo_departamento
from auth import cerrar_sesion, pantalla_login, sesion_activa
from config import REPORTE_CLARO, REPORTE_OSCURO  # enlaces públicos: ver frontend/config.py
from datos import bonito, numero, porcentaje
from reportes import generar_pdf
from tema import PALETAS, css

ASSETS = Path(__file__).resolve().parent / "assets"
# Streamlit >= 1.50 usa width="stretch"; las versiones anteriores, use_container_width.
_ANCHO = ({"width": "stretch"} if "width" in inspect.signature(st.plotly_chart).parameters
          else {"use_container_width": True})

# Opciones del menú que usan los filtros laterales y los datos; en estas el indicador de arriba
# es la fila completa de tarjetas, y en las demás solo el total de casos.
KPIS_COMPLETOS = {"consultar_incidentes", "resumen_ejecutivo"}


# ----------------------------------------------------------------------------- caché

@st.cache_data(ttl=600, show_spinner="Leyendo la base de datos…")
def cargar() -> pd.DataFrame:
    return datos.cargar_todo()


@st.cache_data
def cargar_geojson() -> dict:
    return json.loads((ASSETS / "colombia_departamentos.geojson").read_text(encoding="utf-8"))


@st.cache_data(ttl=300)
def motor() -> str:
    return datos.motor_bd()


@st.cache_data(ttl=600, show_spinner="Calculando la predicción (Prophet y Random Forest)…")
def calcular_prediccion(anios, departamento, municipio, tipologias):
    """Análisis completo de ml/modelo.py sobre los filtros de año, territorio y tipología (no el de mes)."""
    from ml.modelo import analizar

    total = cargar()
    df = datos.filtrar(total, anios=anios, departamento=departamento, municipio=municipio,
                       tipologias=list(tipologias))
    df, excluido = datos.preparar_para_modelo(df, total)
    real_parcial = None
    if excluido:  # casos reales del año incompleto, para compararlos con la estimación
        real_parcial = int(datos.filtrar(total, anios=(excluido, excluido), departamento=departamento,
                                         municipio=municipio, tipologias=list(tipologias))["cantidad"].sum())
    return {"a": analizar(df.assign(tipologia=df["tipologia"].astype(str))) if not df.empty else None,
            "excluido": excluido, "real_parcial": real_parcial}


@st.cache_data(ttl=600, show_spinner="Estimando la tipología más probable de cada departamento…")
def calcular_por_departamento(anios, tipologias):
    from ml.modelo import predecir_por_departamento

    total = cargar()
    df = datos.filtrar(total, anios=anios, tipologias=list(tipologias))
    df, _ = datos.preparar_para_modelo(df, total)
    if df.empty:
        return None
    return predecir_por_departamento(df.assign(departamento=df["departamento"].astype(str),
                                               tipologia=df["tipologia"].astype(str)))


# ----------------------------------------------------------------------------- piezas de interfaz

def kpi(col, valor: str, etiqueta: str, sub: str = "") -> None:
    col.metric(etiqueta, valor, help=sub or None)


def caja(clave: str):
    """Tarjeta con borde; la clave le pone una clase CSS (st-key-card-...) que usa el tema."""
    return st.container(border=True, key=f"card-{clave}")


def tarjeta(clave: str, titulo: str, figura, nota: str = "") -> None:
    with caja(clave):
        st.markdown(f'<p class="ctitulo">{html.escape(titulo)}</p>', unsafe_allow_html=True)
        st.plotly_chart(figura, theme=None, config=graficos.CONFIG, key=f"grafico-{clave}", **_ANCHO)
        if nota:
            st.markdown(f'<p class="cnota">{html.escape(nota)}</p>', unsafe_allow_html=True)


def tabla_html(filas: list, columnas: list, total: dict = None) -> str:
    """columnas = [(titulo, clave, 'txt'|'num')]; devuelve una tabla que respeta el tema activo."""
    def celda(valor, tipo):
        return f'<td class="{"izq" if tipo == "txt" else ""}">{html.escape(str(valor))}</td>'

    cab = "".join(f'<th class="{"izq" if t == "txt" else ""}">{html.escape(n)}</th>' for n, _, t in columnas)
    cuerpo = "".join("<tr>" + "".join(celda(f[k], t) for _, k, t in columnas) + "</tr>" for f in filas)
    pie = ("<tr class=\"total\">" + "".join(celda(total.get(k, ""), t) for _, k, t in columnas) + "</tr>"
           if total else "")
    return (f'<div class="tabla-caja"><table class="tbl"><thead><tr>{cab}</tr></thead>'
            f'<tbody>{cuerpo}{pie}</tbody></table></div>')


def indicadores_superiores(df: pd.DataFrame, total: pd.DataFrame, completos: bool) -> None:
    ind = datos.indicadores(df, total)
    c = st.columns(4)
    if ind["variacion"] is None:
        c[0].metric("Total de Casos Filtrados", numero(ind["casos"]))
    else:
        c[0].metric("Total de Casos Filtrados", numero(ind["casos"]),
                    delta=porcentaje(ind["variacion"], signo=True), delta_color="inverse",
                    help=f"Variación {ind['variacion_etiqueta']}")  # más delitos es malo: rojo
    if completos:
        por_anio = df.groupby("anio")["cantidad"].sum()
        kpi(c[1], f"{int(por_anio.idxmax())} ({numero(por_anio.max())})", "Año con más casos")
        kpi(c[2], str(ind["tipo_top"][0]), "Tipología más frecuente", f"{numero(ind['tipo_top'][1])} casos")
        kpi(c[3], bonito(ind["depto_top"][0]), "Departamento con más casos",
            f"{numero(ind['depto_top'][1])} casos")
    st.write("")


# ----------------------------------------------------------------------------- filtros

def filtros_laterales(total: pd.DataFrame) -> dict:
    amin, amax = int(total["anio"].min()), int(total["anio"].max())
    previo = st.session_state.get("f_anios")
    if not previo or previo[0] < amin or previo[1] > amax:  # primera vez o datos nuevos tras el ETL
        st.session_state["f_anios"] = (amin, amax)

    def limpiar():
        st.session_state["f_anios"] = (amin, amax)
        st.session_state["f_meses"] = []
        st.session_state["f_depto"] = "TODOS"
        st.session_state["f_muni"] = "TODOS"
        st.session_state["f_tipos"] = []

    def cambio_departamento():
        st.session_state["f_muni"] = "TODOS"

    with st.sidebar:
        st.markdown("---")
        st.markdown("### Filtros")
        if amin == amax:
            anios = (amin, amax)
            st.caption(f"Año disponible: {amin}")
        else:
            anios = st.slider("Años", amin, amax, key="f_anios")
        meses = st.multiselect("Meses", list(datos.MESES), format_func=datos.MESES.get, key="f_meses",
                               placeholder="Todos")
        deptos = sorted(total["departamento"].cat.categories)
        depto = st.selectbox("Departamento", ["TODOS"] + deptos, key="f_depto", on_change=cambio_departamento,
                             format_func=lambda d: "Todos" if d == "TODOS" else f"{codigo_departamento(d)} · {bonito(d)}",
                             help="Cada departamento lleva su código DANE. Puedes escribirlo para buscarlo (por ejemplo, 05).")
        if depto == "TODOS":
            munis = sorted(total["municipio"].cat.categories)
        else:
            munis = sorted(total.loc[total["departamento"] == depto, "municipio"].unique())
        muni = st.selectbox("Municipio", ["TODOS"] + munis, key="f_muni",
                            format_func=lambda m: "Todos" if m == "TODOS" else bonito(m))
        orden = (total.groupby("tipologia", observed=True)["cantidad"].sum()
                 .sort_values(ascending=False).index.tolist())
        tipos = st.multiselect("Tipología", orden, key="f_tipos", placeholder="Todas")
        st.button("Limpiar filtros", on_click=limpiar, **_ANCHO)
        st.caption("Los filtros se combinan entre sí. Sin elegir meses o tipologías se muestran todos.")
    return {"anios": anios, "meses": meses, "departamento": depto, "municipio": muni, "tipologias": tipos}


# ----------------------------------------------------------------------------- bloques reutilizables

def bloque_resumen(c):
    df, total, pal, colores = c["df"], c["total"], c["pal"], c["colores"]
    anio_incompleto = c["anio_incompleto"]
    c1, c2 = st.columns([3, 2])
    with c1:
        nota = (f"{anio_incompleto} tiene datos hasta {datos.MESES[datos.mes_de_corte(total)[1]].lower()}: "
                "la línea punteada no es una caída real." if anio_incompleto else "")
        tarjeta("resumen-evolucion", "Evolución anual de los casos",
                graficos.evolucion_anual(df, pal, anio_incompleto), nota)
    with c2:
        tarjeta("resumen-tipologia", "Casos por tipología", graficos.casos_por_tipologia(df, pal, colores))
    tarjeta("resumen-estacionalidad", "Estacionalidad: casos promedio por mes", graficos.estacionalidad(df, pal),
            "Promedio entre los años del filtro que tienen datos de ese mes.")


def bloque_mapa_y_ranking(c, clave: str):
    df, pal = c["df"], c["pal"]
    c1, c2 = st.columns([3, 2])
    with c1:
        tarjeta(f"{clave}-mapa", "Casos por departamento", graficos.mapa_departamentos(df, cargar_geojson(), pal))
    with c2:
        # con varios departamentos se ordenan los departamentos; con uno solo, sus municipios;
        # con un solo municipio, sus tipologías
        if df["departamento"].nunique() > 1:
            columna, titulo = "departamento", "Los 10 departamentos con más casos"
        elif df["municipio"].nunique() > 1:
            columna, titulo = "municipio", "Los 10 municipios con más casos"
        else:
            columna, titulo = "tipologia", "Casos por tipología"
        tarjeta(f"{clave}-ranking", titulo, graficos.ranking(df, pal, columna))


def bloque_municipios(c):
    df = c["df"]
    casos_total = max(int(df["cantidad"].sum()), 1)
    g = (df.groupby(["municipio", "departamento"], observed=True)["cantidad"].sum()
         .sort_values(ascending=False).head(10).reset_index())
    filas = [{"muni": bonito(r.municipio), "depto": bonito(r.departamento), "casos": numero(r.cantidad),
              "pct": porcentaje(r.cantidad / casos_total * 100)} for r in g.itertuples()]
    with caja("territorio-municipios"):
        st.markdown('<p class="ctitulo">Los 10 municipios con más casos</p>', unsafe_allow_html=True)
        st.markdown(tabla_html(filas, [("Municipio", "muni", "txt"), ("Departamento", "depto", "txt"),
                                       ("Casos", "casos", "num"), ("% del total", "pct", "num")]),
                    unsafe_allow_html=True)


def bloque_tendencias(c):
    df, pal, colores = c["df"], c["pal"], c["colores"]
    c1, c2 = st.columns(2)
    with c1:
        tarjeta("tendencias-calor", "Mapa de calor: casos por año y mes", graficos.mapa_de_calor(df, pal),
                "Más oscuro, más casos. Los meses sin datos quedan vacíos.")
    with c2:
        tarjeta("tendencias-tipologia", "Evolución por tipología", graficos.tipologia_en_el_tiempo(df, pal, colores))


def bloque_estado(c):
    total, pal = c["total"], c["pal"]
    fila = st.columns(5)
    kpi(fila[0], numero(len(total)), "Registros cargados")
    kpi(fila[1], numero(total["cantidad"].sum()), "Casos (suma de cantidad)")
    kpi(fila[2], numero(len(total.groupby(["departamento", "municipio"], observed=True))), "Municipios con casos")
    kpi(fila[3], f"{int(total['anio'].min())} – {int(total['anio'].max())}", "Años con datos")
    kpi(fila[4], datos.fecha_corte(total).strftime("%d/%m/%Y"), "Fecha de corte")
    st.write("")
    anio = datos.casos_por_anio(total)
    filas = [{"anio": r.anio, "reg": numero(r.registros), "casos": numero(r.casos)} for r in anio.itertuples()]
    resumen = {"anio": "Total", "reg": numero(anio["registros"].sum()), "casos": numero(anio["casos"].sum())}
    c1, c2 = st.columns([2, 3])
    with c1, caja("estado-tabla"):
        st.markdown('<p class="ctitulo">Registros y casos por año</p>', unsafe_allow_html=True)
        st.markdown(tabla_html(filas, [("Año", "anio", "txt"), ("Registros", "reg", "num"), ("Casos", "casos", "num")],
                               total=resumen), unsafe_allow_html=True)
    with c2:
        tarjeta("estado-evolucion", "Casos por año (todos los datos)", graficos.evolucion_anual(
            total, pal, datos.mes_de_corte(total)[0] if datos.mes_de_corte(total)[1] < 12 else None))
    st.caption(f"Registros son las filas del archivo; casos son la suma de la columna CANTIDAD, porque una fila "
               f"puede reunir varios casos. Datos leídos de {motor()}. Fuente: datos.gov.co, «Delitos informáticos» "
               "(4v6r-wu98).")


def _alertas(a) -> None:
    """Avisos visuales por aumentos anómalos proyectados (HU27)."""
    alertas = a["alertas"]
    if not alertas:
        st.success("✅ No se proyectan incrementos anómalos: ninguna tipología sube más de lo habitual.")
        return
    st.markdown("**Alertas de incrementos proyectados**")
    for al in alertas:
        texto = (f"**{al['tipologia']}**: se proyecta un aumento de **{al['variacion_pct']:+.0f} %** "
                 f"({numero(al['ultimo_anio'])} → {numero(al['estimado'])} casos).")
        (st.error if al["nivel"] == "Crítica" else st.warning)(f"{'🚨' if al['nivel'] == 'Crítica' else '⚠️'} "
                                                                f"{al['nivel']}. {texto}")


def panel_prediccion(r, total, pal) -> None:
    """Resultado del modelo: alertas, proyección contra datos reales, intervalos y detalle por tipología."""
    a = r["a"] if r else None
    if a is None or a["resultados"] is None or a["resultados"].empty:
        detalle = a["tipologia_mayor_riesgo"] if a else "sin datos"
        st.info(f"No se puede proyectar con estos filtros: {detalle}. Elige un rango con al menos 3 años de datos.")
        return
    resultado, anio_sig = a["resultados"], a["anio_proyectado"]
    st.warning("⚠️ Estimación basada en datos históricos, no es una certeza.")
    _alertas(a)
    st.write("")
    c = st.columns(4)
    kpi(c[0], str(anio_sig), "Año proyectado")
    kpi(c[1], numero(resultado["casos_estimados_siguiente_anio"].sum()), "Casos estimados",
        f"Entre {numero(resultado['limite_inferior'].sum())} y {numero(resultado['limite_superior'].sum())} (80 %)")
    kpi(c[2], str(a["tipologia_mayor_riesgo"]), "Tipología con mayor riesgo estimado")
    kpi(c[3], "± " + numero(a["mae"]), "Error absoluto medio (MAE)", "Promedio por tipología, validado con los últimos años")
    st.write("")
    tarjeta("prediccion-serie", f"Casos reales y proyección para {anio_sig}",
            graficos.proyeccion_total(a["serie"], pal, a["anio_base"]),
            "La línea punteada es la estimación y la banda, su intervalo de confianza del 80 %.")
    c1, c2 = st.columns([3, 2])
    with c1:
        tarjeta("prediccion-barras", f"Casos estimados para {anio_sig} por tipología",
                graficos.prediccion(resultado, anio_sig - 1, anio_sig, pal),
                "Las líneas finas de cada barra marcan el intervalo de confianza del 80 %.")
    with c2:
        filas = [{"tipo": r_.tipologia, "base": numero(r_.casos_historicos_ultimo_anio),
                  "est": numero(r_.casos_estimados_siguiente_anio),
                  "int": f"{numero(r_.limite_inferior)} – {numero(r_.limite_superior)}",
                  "var": f"{r_.variacion_pct:+.0f} %" if r_.casos_historicos_ultimo_anio else "—",
                  "mod": r_.modelo} for r_ in resultado.itertuples()]
        with caja("prediccion-detalle"):
            st.markdown('<p class="ctitulo">Detalle por tipología</p>', unsafe_allow_html=True)
            st.markdown(tabla_html(filas, [("Tipología", "tipo", "txt"), (str(anio_sig - 1), "base", "num"),
                                           (f"{anio_sig} est.", "est", "num"), ("Intervalo 80 %", "int", "num"),
                                           ("Cambio", "var", "num"), ("Modelo", "mod", "txt")]),
                        unsafe_allow_html=True)
    if r["excluido"]:
        mes = datos.MESES[datos.mes_de_corte(total)[1]].lower()
        st.caption(f"{r['excluido']} no se usa para entrenar porque solo tiene datos hasta {mes}: ya suma "
                   f"{numero(r['real_parcial'])} casos reales en esos meses. Con un año incompleto el modelo "
                   "subestimaría el futuro.")
    if a["excluidas"]:
        st.caption("Sin proyección por tener menos de 3 años con casos: " + ", ".join(a["excluidas"]) + ".")
    st.caption("Para cada tipología se usa Prophet o Random Forest, el que tuvo menor error al probarse con los "
               "últimos años. Usa los filtros de año, territorio y tipología, pero no el de mes.")

def _clave_filtros(f: dict) -> tuple:
    return (tuple(f["anios"]), f["departamento"], f["municipio"], tuple(f["tipologias"]))


# ----------------------------------------------------------------------------- vistas (una por caso de uso)

# --- CU2: Gestionar usuarios y roles (Administrador) -------------------------
def vista_gestion_usuarios(c) -> None:
    vista_usuarios()


# --- CU3: Ejecutar pipeline ETL (Administrador) ------------------------------
def vista_etl(c) -> None:
    st.subheader("⚙️ Pipeline ETL de datos")
    st.write("Ejecuta `etl/etl.py` para limpiar el dataset y recargarlo en MongoDB.")
    if st.button("▶️ Ejecutar ETL"):
        with st.spinner("Ejecutando ETL, esto puede tardar un momento..."):
            try:
                r = subprocess.run(
                    [sys.executable, os.path.join(RAIZ, "etl", "etl.py")],
                    capture_output=True,
                    text=True,
                    cwd=RAIZ,
                    env={**os.environ, "PYTHONPATH": RAIZ},
                    timeout=600,
                )
            except subprocess.TimeoutExpired:
                st.error("El ETL superó el tiempo máximo (10 min).")
                return
        if r.returncode == 0:
            st.cache_data.clear()
            st.success("✅ ETL finalizado correctamente.")
        else:
            st.error("❌ El ETL falló. Revisa el detalle:")
        st.code((r.stdout + r.stderr) or "(sin salida)")


# --- CU4: Consultar y filtrar incidentes (Analista) --------------------------
def bloque_detalle_departamento(c) -> None:
    """Detalle de los municipios del departamento elegido (HU16)."""
    depto = c["filtros"]["departamento"]
    if depto == "TODOS":
        st.info("Elige un departamento en el filtro lateral para desplegar el detalle de sus municipios.")
        return
    df = c["df"]
    st.markdown(f"#### {bonito(depto)} · código DANE {codigo_departamento(depto)}")
    k = st.columns(3)
    kpi(k[0], numero(df["cantidad"].sum()), "Casos en el departamento")
    kpi(k[1], numero(df["municipio"].nunique()), "Municipios con casos")
    por_muni = df.groupby("municipio", observed=True)["cantidad"].sum().sort_values(ascending=False)
    kpi(k[2], bonito(por_muni.index[0]), "Municipio con más casos", f"{numero(por_muni.iloc[0])} casos")
    st.write("")


def bloque_comparar(c) -> None:
    """Compara dos departamentos lado a lado (HU17). Respeta los filtros de años, meses y tipología."""
    total, f, pal = c["total"], c["filtros"], c["pal"]
    base = datos.filtrar(total, anios=f["anios"], meses=f["meses"], tipologias=f["tipologias"])
    deptos = base.groupby("departamento", observed=True)["cantidad"].sum().sort_values(ascending=False)
    deptos = [d for d in deptos.index if deptos[d] > 0]
    if len(deptos) < 2:
        st.info("Hacen falta al menos dos departamentos con casos para compararlos.")
        return
    col_a, col_b = st.columns(2)
    dep_a = col_a.selectbox("Departamento A", deptos, index=0, key="cmp_a",
                            format_func=lambda d: f"{codigo_departamento(d)} · {bonito(d)}")
    dep_b = col_b.selectbox("Departamento B", deptos, index=1, key="cmp_b",
                            format_func=lambda d: f"{codigo_departamento(d)} · {bonito(d)}")
    if dep_a == dep_b:
        st.warning("Elige dos departamentos distintos para compararlos.")
        return
    da, db_ = base[base["departamento"] == dep_a], base[base["departamento"] == dep_b]
    casos_a, casos_b = int(da["cantidad"].sum()), int(db_["cantidad"].sum())
    nacional = max(int(base["cantidad"].sum()), 1)

    def resumen(d, nombre):
        tipo = d.groupby("tipologia", observed=True)["cantidad"].sum().sort_values(ascending=False)
        muni = d.groupby("municipio", observed=True)["cantidad"].sum().sort_values(ascending=False)
        return {"Casos": numero(d["cantidad"].sum()), "% del total nacional": porcentaje(d["cantidad"].sum() / nacional * 100),
                "Tipología más frecuente": str(tipo.index[0]) if not tipo.empty else "—",
                "Municipio con más casos": bonito(muni.index[0]) if not muni.empty else "—",
                "Municipios con casos": numero(d["municipio"].nunique())}

    ra, rb = resumen(da, bonito(dep_a)), resumen(db_, bonito(dep_b))
    filas = [{"metrica": m, "a": ra[m], "b": rb[m]} for m in ra]
    with caja("comparar-tabla"):
        st.markdown('<p class="ctitulo">Métricas lado a lado</p>', unsafe_allow_html=True)
        st.markdown(tabla_html(filas, [("Métrica", "metrica", "txt"), (bonito(dep_a), "a", "num"),
                                       (bonito(dep_b), "b", "num")]), unsafe_allow_html=True)
    mayor, menor = (dep_a, dep_b) if casos_a >= casos_b else (dep_b, dep_a)
    dif = abs(casos_a - casos_b)
    st.caption(f"{bonito(mayor)} tiene {numero(dif)} casos más que {bonito(menor)}"
               + (f" ({max(casos_a, casos_b) / max(min(casos_a, casos_b), 1):.1f} veces)." if min(casos_a, casos_b) else "."))
    g1, g2 = st.columns(2)
    with g1:
        tarjeta("comparar-anios", "Casos por año", graficos.comparar_departamentos(
            da.groupby("anio")["cantidad"].sum(), db_.groupby("anio")["cantidad"].sum(),
            bonito(dep_a), bonito(dep_b), pal))
    with g2:
        tarjeta("comparar-tipologias", "Casos por tipología", graficos.comparar_tipologias(
            da.groupby("tipologia", observed=True)["cantidad"].sum(),
            db_.groupby("tipologia", observed=True)["cantidad"].sum(), bonito(dep_a), bonito(dep_b), pal))


def bloque_detalle_registros(c) -> None:
    """Vista paginada del detalle de cada registro, para auditar la información (HU18)."""
    df = c["df"].sort_values(["fecha", "departamento", "municipio"], ascending=[False, True, True])
    total = len(df)
    col_a, col_b, _ = st.columns([1, 1, 3])
    tamanio = col_a.selectbox("Registros por página", [25, 50, 100, 200], index=1, key="det_tam")
    paginas = max(1, -(-total // tamanio))
    if st.session_state.get("det_pag", 1) > paginas:
        st.session_state["det_pag"] = 1
    pagina = col_b.number_input("Página", 1, paginas, step=1, key="det_pag")
    ini = (int(pagina) - 1) * tamanio
    parte = df.iloc[ini:ini + tamanio]
    vista = pd.DataFrame({
        "Fecha": parte["fecha"].dt.strftime("%d/%m/%Y"),
        "Departamento": [f"{codigo_departamento(d)} · {bonito(d)}" for d in parte["departamento"]],
        "Municipio": parte["municipio"].map(bonito),
        "Tipología": parte["tipologia"].astype(str),
        "Casos": parte["cantidad"],
    })
    st.dataframe(vista, hide_index=True, height=min(38 * (len(vista) + 1), 560), **_ANCHO)
    st.caption(f"Mostrando {numero(ini + 1)}–{numero(min(ini + tamanio, total))} de {numero(total)} registros. "
               f"Página {int(pagina)} de {numero(paginas)}.")


def vista_incidentes(c) -> None:
    t1, t2, t3, t4, t5, t6 = st.tabs(["Resumen", "Territorio", "Tendencias", "Comparar departamentos",
                                      "Detalle de registros", "Estado de los datos"])
    with t1:
        bloque_resumen(c)
    with t2:
        bloque_detalle_departamento(c)
        bloque_mapa_y_ranking(c, "territorio")
        bloque_municipios(c)
    with t3:
        bloque_tendencias(c)
    with t4:
        bloque_comparar(c)
    with t5:
        bloque_detalle_registros(c)
    with t6:
        bloque_estado(c)

# --- CU5: Mapa de calor (Analista) -------------------------------------------
def vista_mapa_calor(c) -> None:
    bloque_mapa_y_ranking(c, "mapa")
    df, pal = c["df"], c["pal"]
    tarjeta("mapa-calor", "Mapa de calor: casos por año y mes", graficos.mapa_de_calor(df, pal),
            "Más oscuro, más casos. Los meses sin datos quedan vacíos.")


# --- CU6: Entrenar modelo predictivo (Analista) ------------------------------
def vista_entrenar(c) -> None:
    st.subheader("🤖 Entrenar modelo predictivo")
    st.write("El modelo se entrena con los filtros de año, territorio y tipología (el de mes no se usa). "
             "Compara Prophet y Random Forest contra una línea base, y guarda el resultado en la base de datos.")
    clave = _clave_filtros(c["filtros"])
    if st.button("🚀 Entrenar modelo", type="primary"):
        calcular_prediccion.clear()
        resultado = calcular_prediccion(*clave)
        st.session_state["resultado_ml"] = resultado
        st.session_state["filtros_ml"] = clave
        a = resultado["a"]
        if a and a["resultados"] is not None:
            try:  # HU26: se guarda el historial de estimaciones
                from datetime import datetime, timezone

                from backend.db import guardar_predicciones

                generado = datetime.now(timezone.utc).isoformat(timespec="seconds")
                n = guardar_predicciones([
                    {**fila, "generado_en": generado, "anio_proyectado": a["anio_proyectado"], "mae": a["mae"],
                     "rmse": a["rmse"], "mape": a["mape"], "filtros": str(clave)}
                    for fila in a["resultados"].to_dict("records")])
                st.success(f"Modelo entrenado. Se guardaron {n} estimaciones en la base de datos.")
            except Exception as error:  # noqa: BLE001
                st.warning(f"Modelo entrenado, pero no se pudo guardar el resultado: {error}")
    if st.session_state.get("resultado_ml"):
        if st.session_state.get("filtros_ml") != clave:
            st.info("Cambiaste los filtros después de entrenar: pulsa «Entrenar modelo» para actualizar el resultado.")
        panel_prediccion(st.session_state["resultado_ml"], c["total"], c["pal"])
    with st.expander("Historial de predicciones guardadas"):
        try:
            from backend.db import listar_predicciones

            hist = listar_predicciones(50)
            if hist:
                st.dataframe(pd.DataFrame(hist)[["generado_en", "anio_proyectado", "tipologia",
                                                 "casos_estimados_siguiente_anio", "limite_inferior",
                                                 "limite_superior", "modelo"]], hide_index=True, **_ANCHO)
            else:
                st.caption("Aún no hay predicciones guardadas.")
        except Exception as error:  # noqa: BLE001
            st.caption(f"No se pudo leer el historial: {error}")

# --- CU7: Consultar métricas MAE / RMSE / MAPE (Analista) --------------------
def vista_metricas(c) -> None:
    st.subheader("📏 Métricas del modelo")
    r = st.session_state.get("resultado_ml")
    a = r["a"] if r else None
    if not a or a["resultados"] is None:
        st.info("Primero entrena el modelo en la opción «Entrenar modelo predictivo ML».")
        return
    m1, m2, m3 = st.columns(3)
    m1.metric("MAE", f"{a['mae']:.0f} casos", help="Error absoluto medio por tipología y año de prueba")
    m2.metric("RMSE", f"{a['rmse']:.0f} casos", help="Raíz del error cuadrático medio: castiga más los errores grandes")
    m3.metric("MAPE", f"{a['mape']:.1f} %", help="Error porcentual absoluto medio")
    st.write("")
    tabla = a["metricas"]
    filas = [{"modelo": f.modelo, "mae": numero(f.MAE), "rmse": numero(f.RMSE), "mape": f"{f.MAPE:.1f} %"}
             for f in tabla.itertuples()]
    with caja("metricas-modelos"):
        st.markdown('<p class="ctitulo">Comparación de modelos (validación con los últimos años)</p>',
                    unsafe_allow_html=True)
        st.markdown(tabla_html(filas, [("Modelo", "modelo", "txt"), ("MAE", "mae", "num"), ("RMSE", "rmse", "num"),
                                       ("MAPE", "mape", "num")]), unsafe_allow_html=True)
    base = tabla[tabla["modelo"] == "Línea base"]
    ml = tabla[tabla["modelo"] != "Línea base"]
    if not base.empty and not ml.empty and float(base["RMSE"].iloc[0]) < float(ml["RMSE"].iloc[0]):
        st.info("Ojo: la línea base (repetir el valor del último año) tiene menos error que los modelos. "
                "Las series anuales son cortas y cambian de tendencia, así que la estimación debe leerse "
                "como una referencia y no como una certeza.")
    st.caption("Se entrena con los años anteriores y se prueba con los últimos años disponibles (hasta 3) de cada "
               "tipología. Los errores se calculan sobre todas las pruebas.")

# --- CU8: Resumen ejecutivo (Consultor) --------------------------------------
def vista_resumen(c) -> None:
    c1, c2 = st.columns([3, 2])
    df, pal, colores = c["df"], c["pal"], c["colores"]
    with c1:
        tarjeta("resumen-evolucion", "Evolución anual de los casos",
                graficos.evolucion_anual(df, pal, c["anio_incompleto"]),
                f"{c['anio_incompleto']} tiene datos hasta "
                f"{datos.MESES[datos.mes_de_corte(c['total'])[1]].lower()}: la línea punteada no es una caída real."
                if c["anio_incompleto"] else "")
    with c2:
        tarjeta("resumen-tipologia", "Casos por tipología", graficos.casos_por_tipologia(df, pal, colores))
    bloque_mapa_y_ranking(c, "resumen")


# --- CU9: Predicciones por departamento (Consultor) --------------------------
def vista_predicciones_depto(c) -> None:
    st.subheader("🔮 Predicciones por departamento")
    f = c["filtros"]
    depto = f["departamento"]
    anios, tipos = tuple(f["anios"]), tuple(f["tipologias"])
    por_depto = calcular_por_departamento(anios, tipos)
    if por_depto is None or por_depto.empty:
        st.info("No hay datos suficientes para estimar por departamento con estos filtros.")
    else:
        anio_sig = int(por_depto["anio_proyectado"].iloc[0])
        if depto != "TODOS":
            fila = por_depto[por_depto["departamento"] == depto]
            if fila.empty:
                st.info(f"No hay estimación para {bonito(depto)} con estos filtros.")
            else:
                fila = fila.iloc[0]
                k = st.columns(3)
                kpi(k[0], str(anio_sig), "Año proyectado")
                kpi(k[1], str(fila["tipologia"]), f"Ataque más probable en {bonito(depto)}",
                    f"{numero(fila['casos_estimados'])} casos estimados")
                kpi(k[2], numero(fila["total_estimado"]), "Casos estimados (todas las tipologías)")
                st.write("")
        else:
            st.caption("Elige un departamento en el filtro lateral para ver su estimación. Abajo aparecen todos.")
        top = por_depto.head(10)
        c1, c2 = st.columns([1, 1])
        with c1:
            tarjeta("deptos-barras", f"Los 10 departamentos con más casos estimados en {anio_sig}",
                    graficos.barras_horizontales([bonito(d) for d in top["departamento"]],
                                                 top["total_estimado"], c["pal"]))
        with c2:
            filas = [{"dane": codigo_departamento(r.departamento), "depto": bonito(r.departamento),
                      "tipo": r.tipologia, "casos": numero(r.casos_estimados)} for r in por_depto.itertuples()]
            with caja("deptos-tabla"):
                st.markdown(f'<p class="ctitulo">Tipología más probable en {anio_sig}, por departamento</p>',
                            unsafe_allow_html=True)
                st.markdown(tabla_html(filas, [("DANE", "dane", "txt"), ("Departamento", "depto", "txt"),
                                               ("Tipología", "tipo", "txt"), ("Casos", "casos", "num")]),
                            unsafe_allow_html=True)
    st.markdown("### Proyección nacional" if depto == "TODOS" else f"### Proyección de {bonito(depto)}")
    panel_prediccion(calcular_prediccion(*_clave_filtros(f)), c["total"], c["pal"])

# --- CU10: Tableros de Power BI (Consultor) ----------------------------------
def obtener_url(oscuro: bool = False) -> str:
    """URL del reporte: variable de entorno, luego secrets.toml, luego frontend/config.py.
    En modo oscuro usa POWERBI_URL_OSCURO; si no está definida, cae al reporte claro."""
    clave = "POWERBI_URL_OSCURO" if oscuro else "POWERBI_URL"
    por_defecto = REPORTE_OSCURO if oscuro else REPORTE_CLARO
    if clave in os.environ:
        return os.environ[clave].strip()
    try:
        url = str(st.secrets.get(clave, "")).strip()
        if url:
            return url
    except Exception:  # no existe secrets.toml
        pass
    return por_defecto


def url_valida(url: str) -> bool:
    return url.startswith("https://app.powerbi.com/")


def vista_powerbi(c) -> None:
    st.subheader("📊 Tableros de Power BI")
    url = obtener_url(c["oscuro"])
    if not url_valida(url):
        st.info("Aún no hay un tablero configurado. Define la variable de entorno POWERBI_URL con el enlace del informe.")
        return
    components.html(
        '<style>html,body{margin:0;height:100%;background:transparent}</style>'
        f'<iframe title="Tablero de Power BI" src="{html.escape(url, quote=True)}" '
        'style="width:100%;height:100%;border:0;border-radius:10px" allowfullscreen></iframe>',
        height=760,
    )


# --- CU11: Exportar reportes (Analista y Consultor) --------------------------
def descripcion_filtros(f: dict) -> str:
    partes = [f"años {f['anios'][0]}–{f['anios'][1]}"]
    if f["meses"]:
        partes.append("meses " + ", ".join(datos.MESES[m] for m in f["meses"]))
    if f["departamento"] != "TODOS":
        partes.append(f"departamento {codigo_departamento(f['departamento'])} {bonito(f['departamento'])}")
    if f["municipio"] != "TODOS":
        partes.append(f"municipio {bonito(f['municipio'])}")
    if f["tipologias"]:
        partes.append("tipología " + ", ".join(str(t) for t in f["tipologias"]))
    return "; ".join(partes)


def vista_exportar(c) -> None:
    df = c["df"]
    st.subheader("📤 Exportar reportes")
    st.write(f"El reporte incluye los **{len(df):,}** registros que dejan los filtros actuales.")
    col_csv, col_pdf, _ = st.columns([1, 1, 2])
    col_csv.download_button(
        "⬇️ Descargar CSV",
        data=df.to_csv(index=False).encode("utf-8-sig"),
        file_name="reporte_delitos_informaticos.csv",
        mime="text/csv",
    )
    col_pdf.download_button(
        "⬇️ Descargar PDF",
        data=generar_pdf(df, descripcion_filtros(c["filtros"]), st.session_state.get("nombre", "")),
        file_name="reporte_delitos_informaticos.pdf",
        mime="application/pdf",
    )
    st.caption("El PDF resume indicadores, casos por año, por tipología y los 10 departamentos con más casos; "
               "el CSV trae el detalle completo de los registros.")

# permiso (backend/login.py) -> función que dibuja la vista
VISTAS = {
    "gestionar_usuarios": vista_gestion_usuarios,
    "ejecutar_etl": vista_etl,
    "consultar_incidentes": vista_incidentes,
    "mapa_calor": vista_mapa_calor,
    "entrenar_modelo": vista_entrenar,
    "consultar_metricas": vista_metricas,
    "resumen_ejecutivo": vista_resumen,
    "predicciones_departamento": vista_predicciones_depto,
    "tableros_powerbi": vista_powerbi,
    "exportar_reportes": vista_exportar,
}

# Vistas que necesitan los filtros y el DataFrame filtrado
VISTAS_CON_FILTROS = {
    "consultar_incidentes", "mapa_calor", "entrenar_modelo",
    "resumen_ejecutivo", "predicciones_departamento", "exportar_reportes",
}


# ----------------------------------------------------------------------------- aplicación

def main() -> None:
    st.set_page_config(page_title="BI Dashboard - Ciberdelitos Colombia", page_icon="🛡️", layout="wide",
                       initial_sidebar_state="expanded")

    cab, interruptor = st.columns([5, 1.6])
    with interruptor:
        st.write("")
        st.write("")
        oscuro = st.toggle("🌙 Modo oscuro", key="oscuro")
    pal = PALETAS["oscuro" if oscuro else "claro"]
    st.markdown(css(pal), unsafe_allow_html=True)

    # CU1: puerta de acceso
    if not sesion_activa():
        pantalla_login()
        st.stop()

    # Barra lateral: usuario, cierre de sesión y menú según el rol
    st.sidebar.title("🛡️ Ciberdelitos")
    st.sidebar.markdown(f"👤 **{st.session_state['nombre']}**  \nRol: {st.session_state['rol']}")
    if st.sidebar.button("Cerrar sesión"):
        cerrar_sesion()
        st.rerun()

    opciones = {item["opcion"]: item["permiso"] for item in st.session_state["menu"]}
    if not opciones:
        st.error("Tu rol no tiene opciones asignadas.")
        st.stop()
    opcion_elegida = st.sidebar.radio("Menú", list(opciones))
    permiso = opciones[opcion_elegida]

    titulo = '<p class="titulo">🛡️ Delitos informáticos en Colombia</p>'
    ctx = {"pal": pal, "oscuro": oscuro}

    if permiso not in VISTAS:
        cab.markdown(titulo + f'<p class="sub">{html.escape(opcion_elegida)}</p>', unsafe_allow_html=True)
        st.info("Esta opción aún no está implementada.")
    elif permiso in VISTAS_CON_FILTROS:
        try:
            total = cargar()
        except Exception as e:  # base caída o sin columnas
            cab.markdown(titulo, unsafe_allow_html=True)
            st.error(f"No se pudieron leer los datos: {e}")
            st.stop()
        if total.empty:
            cab.markdown(titulo, unsafe_allow_html=True)
            st.error("❌ No se encontraron datos en la base NoSQL. Pídele al Administrador que ejecute el ETL.")
            st.stop()

        cab.markdown(titulo + f'<p class="sub">{html.escape(opcion_elegida)} · Ley 1273 de 2009 · datos abiertos '
                     f'{int(total["anio"].min())}–{int(total["anio"].max())}, hasta el '
                     f'{datos.fecha_corte(total):%d/%m/%Y}</p>', unsafe_allow_html=True)
        filtros = filtros_laterales(total)
        df = datos.filtrar(total, **filtros)
        if df.empty:
            st.warning("⚠️ No hay registros con esa combinación de filtros. Amplía el rango de años o quita algún filtro.")
            st.stop()

        anio_corte, mes_corte = datos.mes_de_corte(total)
        ctx.update(
            df=df, total=total, filtros=filtros, colores=graficos.colores_tipologia(total),
            anio_incompleto=anio_corte if (mes_corte < 12 and (df["anio"] == anio_corte).any()) else None,
        )
        indicadores_superiores(df, total, permiso in KPIS_COMPLETOS)
        VISTAS[permiso](ctx)
    else:
        cab.markdown(titulo + f'<p class="sub">{html.escape(opcion_elegida)}</p>', unsafe_allow_html=True)
        VISTAS[permiso](ctx)


main()

