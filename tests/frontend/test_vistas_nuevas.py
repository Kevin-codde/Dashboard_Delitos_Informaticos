"""Pruebas funcionales del front: comparación, detalle paginado, DANE, entrenamiento, alertas y exportación PDF."""
import os

import pytest
import requests
from streamlit.testing.v1 import AppTest

from test_app_roles import MENU_ANALISTA, MENU_CONSULTOR, RUTA_APP
from test_login_ui import RespuestaFalsa


def _abrir(monkeypatch, rol, menu, opcion=None):
    monkeypatch.setattr(requests, "get", lambda *a, **k: RespuestaFalsa(200, {"rol": rol, "menu": menu}))
    at = AppTest.from_file(RUTA_APP, default_timeout=120)
    at.session_state["token"] = "tok"
    at.session_state["nombre"] = f"Usuario {rol}"
    at.session_state["rol"] = rol
    at.session_state["menu"] = menu
    at.run()
    if opcion:
        at.sidebar.radio[0].set_value(opcion).run()
    return at


def _texto(at) -> str:
    return " ".join(m.value for m in at.markdown)


@pytest.mark.caso("FU-01", modulo="Frontend", puntos=5)
def test_analista_tiene_las_pestanas_nuevas(front_con_historia, monkeypatch):
    """El analista ve las pestañas de comparación y de detalle de registros (HU17, HU18)"""
    at = _abrir(monkeypatch, "Analista", MENU_ANALISTA)
    assert not at.exception
    etiquetas = [t.label for t in at.tabs]
    assert "Comparar departamentos" in etiquetas and "Detalle de registros" in etiquetas


@pytest.mark.caso("FU-02", modulo="Frontend", puntos=10)
def test_detalle_de_registros_esta_paginado(front_con_historia, monkeypatch):
    """El detalle muestra 50 registros por página y cambia el tamaño y la página (HU18)"""
    at = _abrir(monkeypatch, "Analista", MENU_ANALISTA)
    assert len(at.dataframe[0].value) == 50
    at.selectbox(key="det_tam").set_value(25).run()
    assert len(at.dataframe[0].value) == 25
    at.number_input(key="det_pag").set_value(3).run()
    assert "Página 3 de" in " ".join(c.value for c in at.caption)


@pytest.mark.caso("FU-03", modulo="Frontend", puntos=10)
def test_comparar_dos_departamentos_lado_a_lado(front_con_historia, monkeypatch):
    """Elegir dos departamentos muestra sus métricas lado a lado (HU17)"""
    at = _abrir(monkeypatch, "Analista", MENU_ANALISTA)
    assert not at.exception
    tabla = _texto(at)
    assert "Antioquia" in tabla and "Valle del Cauca" in tabla and "% del total nacional" in tabla
    assert any("casos más que" in c.value for c in at.caption)


@pytest.mark.caso("FU-04", modulo="Frontend", puntos=5)
def test_comparar_el_mismo_departamento_avisa(front_con_historia, monkeypatch):
    """Elegir el mismo departamento en A y B muestra un aviso en lugar de un error (HU15)"""
    at = _abrir(monkeypatch, "Analista", MENU_ANALISTA)
    at.selectbox(key="cmp_b").set_value("ANTIOQUIA").run()
    assert not at.exception
    assert any("distintos" in w.value for w in at.warning)


@pytest.mark.caso("FU-05", modulo="Frontend", puntos=5)
def test_filtro_de_departamento_muestra_el_codigo_dane(front_con_historia, monkeypatch):
    """Las opciones del filtro de departamento llevan el código DANE (HU7)"""
    at = _abrir(monkeypatch, "Analista", MENU_ANALISTA)
    opciones = list(at.sidebar.selectbox(key="f_depto").options)
    assert "05 · Antioquia" in opciones and "76 · Valle del Cauca" in opciones


@pytest.mark.caso("FU-06", modulo="Frontend", puntos=10)
def test_detalle_de_municipios_al_elegir_un_departamento(front_con_historia, monkeypatch):
    """Al elegir un departamento aparece el detalle de sus municipios con el código DANE (HU16)"""
    at = _abrir(monkeypatch, "Analista", MENU_ANALISTA)
    assert any("Elige un departamento" in i.value for i in at.info)
    at.sidebar.selectbox(key="f_depto").set_value("ANTIOQUIA").run()
    assert not at.exception
    assert "código DANE 05" in _texto(at)
    assert "Municipios con casos" in [m.label for m in at.metric]


@pytest.mark.caso("FU-07", modulo="Frontend", puntos=10)
def test_entrenar_modelo_muestra_alertas_intervalos_y_guarda(front_con_historia, monkeypatch):
    """Entrenar el modelo muestra el resultado con intervalo, lo guarda en la base y lo lista (HU20, HU23, HU26)"""
    _, guardadas = front_con_historia
    at = _abrir(monkeypatch, "Analista", MENU_ANALISTA, "Entrenar modelo predictivo ML")
    [b for b in at.button if "Entrenar modelo" in b.label][0].click().run()
    assert not at.exception
    assert guardadas, "no se guardaron las predicciones"
    assert any("Se guardaron" in s.value for s in at.success)
    assert "Intervalo 80 %" in _texto(at)
    assert "Año proyectado" in [m.label for m in at.metric]


@pytest.mark.caso("FU-08", modulo="Frontend", puntos=10)
def test_metricas_mae_rmse_mape_despues_de_entrenar(front_con_historia, monkeypatch):
    """La vista de métricas muestra MAE, RMSE y MAPE y la comparación de modelos (HU22)"""
    at = _abrir(monkeypatch, "Analista", MENU_ANALISTA, "Entrenar modelo predictivo ML")
    [b for b in at.button if "Entrenar modelo" in b.label][0].click().run()
    at.sidebar.radio[0].set_value("Consultar métricas MAE/RMSE/MAPE").run()
    assert not at.exception
    assert {"MAE", "RMSE", "MAPE"} <= {m.label for m in at.metric}
    assert "Línea base" in _texto(at) and "Random Forest" in _texto(at)


@pytest.mark.caso("FU-09", modulo="Frontend", puntos=5)
def test_metricas_sin_entrenar_piden_entrenar_primero(front_con_historia, monkeypatch):
    """Sin haber entrenado, la vista de métricas explica qué hacer en vez de fallar"""
    at = _abrir(monkeypatch, "Analista", MENU_ANALISTA, "Consultar métricas MAE/RMSE/MAPE")
    assert not at.exception
    assert any("Primero entrena" in i.value for i in at.info)


@pytest.mark.caso("FU-10", modulo="Frontend", puntos=10)
def test_consultor_ve_el_ataque_mas_probable_por_departamento(front_con_historia, monkeypatch):
    """El consultor ve la tipología más probable de cada departamento y la proyección nacional (HU21)"""
    at = _abrir(monkeypatch, "Consultor", MENU_CONSULTOR, "Consultar predicciones por departamento")
    assert not at.exception
    texto = _texto(at)
    assert "Tipología más probable en 2026" in texto and "Fraude informático" in texto
    assert "Alertas" in texto or any("incrementos anómalos" in s.value for s in at.success)


@pytest.mark.caso("FU-11", modulo="Frontend", puntos=5)
def test_exportacion_ofrece_csv_y_pdf(front_con_historia, monkeypatch):
    """La exportación ofrece los dos formatos, CSV y PDF (HU14)"""
    at = _abrir(monkeypatch, "Analista", MENU_ANALISTA, "Exportar reportes PDF / CSV")
    assert not at.exception
    botones = " ".join(str(e.proto) for e in at.get("download_button"))
    assert "Descargar CSV" in botones and "Descargar PDF" in botones


@pytest.mark.caso("FU-12", modulo="Frontend", puntos=10)
def test_pdf_es_valido_y_trae_los_mismos_totales(front_con_historia):
    """El PDF es un archivo válido, con los mismos totales que los datos filtrados (HU14)"""
    import sys

    sys.path.insert(0, os.path.join(os.path.dirname(RUTA_APP)))
    from reportes import generar_pdf

    df, _ = front_con_historia
    df = df.assign(tipologia=df["tipologia"].astype(str))
    pdf = generar_pdf(df, "años 2016–2025", "Prueba")
    assert pdf[:5] == b"%PDF-" and len(pdf) > 2000
    import io

    from pypdf import PdfReader

    texto = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)
    assert f"{int(df['cantidad'].sum()):,}".replace(",", ".") in texto


@pytest.mark.caso("FU-13", modulo="Frontend", puntos=10)
def test_filtros_de_anios_meses_y_tipologia_se_combinan(front_con_historia, monkeypatch):
    """Los filtros de años, meses y tipología se combinan y reducen el total de casos (HU8, HU15)"""
    df, _ = front_con_historia
    at = _abrir(monkeypatch, "Analista", MENU_ANALISTA)
    total = {m.label: m.value for m in at.metric}["Total de Casos Filtrados"]
    assert total.replace(".", "") == str(int(df["cantidad"].sum()))
    at.sidebar.slider(key="f_anios").set_value((2020, 2025)).run()
    at.sidebar.multiselect(key="f_meses").set_value([1, 2, 3]).run()
    at.sidebar.multiselect(key="f_tipos").set_value(["Hacking"]).run()
    assert not at.exception
    esperado = df[(df["anio"] >= 2020) & (df["mes_num"] <= 3) & (df["tipologia"] == "269A")]["cantidad"].sum()
    filtrado = {m.label: m.value for m in at.metric}["Total de Casos Filtrados"]
    assert filtrado.replace(".", "") == str(int(esperado))


@pytest.mark.caso("FU-14", modulo="Frontend", puntos=5)
def test_tablero_de_power_bi_con_y_sin_enlace(front_con_historia, monkeypatch):
    """Sin enlace configurado, la vista de Power BI lo explica; con enlace válido, incrusta el tablero (HU13)"""
    monkeypatch.setenv("POWERBI_URL", "")
    at = _abrir(monkeypatch, "Consultor", MENU_CONSULTOR, "Consultar tableros de Power BI")
    assert not at.exception and any("POWERBI_URL" in i.value for i in at.info)
    monkeypatch.setenv("POWERBI_URL", "https://app.powerbi.com/view?r=prueba")
    at = _abrir(monkeypatch, "Consultor", MENU_CONSULTOR, "Consultar tableros de Power BI")
    assert not at.exception and not any("POWERBI_URL" in i.value for i in at.info)
