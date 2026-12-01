"""Pruebas unitarias del módulo predictivo (ml/modelo.py): métricas, intervalos, alertas y exclusiones."""
import numpy as np
import pandas as pd
import pytest

from conftest import df_historia
from ml import modelo


@pytest.fixture(scope="module")
def analisis():
    return modelo.analizar(df_historia())


@pytest.mark.caso("UN-01", modulo="Modelo predictivo", puntos=5)
def test_metricas_con_valores_calculados_a_mano():
    """MAE, RMSE y MAPE coinciden con el cálculo manual (HU22)"""
    m = modelo.metricas_error([10, 20], [12, 18])
    assert m["MAE"] == pytest.approx(2.0)
    assert m["RMSE"] == pytest.approx(2.0)
    assert m["MAPE"] == pytest.approx(15.0)  # (20 % + 10 %) / 2


@pytest.mark.caso("UN-02", modulo="Modelo predictivo", puntos=5)
def test_mape_ignora_valores_reales_en_cero():
    """El MAPE no se rompe cuando un valor real es 0"""
    m = modelo.metricas_error([0, 10], [5, 10])
    assert m["MAPE"] == pytest.approx(0.0) and np.isfinite(m["MAPE"])


@pytest.mark.caso("UN-03", modulo="Modelo predictivo", puntos=5)
def test_se_excluye_el_ultimo_anio_si_esta_incompleto():
    """Un último año que termina en agosto se excluye del entrenamiento y se informa cuál fue"""
    df = df_historia(2018, 2025, ultimo_mes=8)
    limpio, excluido = modelo.excluir_anio_incompleto(df)
    assert excluido == 2025 and limpio["anio"].max() == 2024
    completo, ninguno = modelo.excluir_anio_incompleto(df_historia(2018, 2025, ultimo_mes=12))
    assert ninguno is None and completo["anio"].max() == 2025


@pytest.mark.caso("UN-04", modulo="Modelo predictivo", puntos=10)
def test_intervalo_de_confianza_es_coherente(analisis):
    """El límite inferior nunca supera al estimado ni al límite superior, y no hay casos negativos (HU23)"""
    r = analisis["resultados"]
    assert (r["limite_inferior"] <= r["casos_estimados_siguiente_anio"]).all()
    assert (r["casos_estimados_siguiente_anio"] <= r["limite_superior"]).all()
    assert (r[["limite_inferior", "casos_estimados_siguiente_anio", "limite_superior"]] >= 0).all().all()


@pytest.mark.caso("UN-05", modulo="Modelo predictivo", puntos=5)
def test_proyecta_el_anio_siguiente_al_ultimo(analisis):
    """El año proyectado es el siguiente al último año con datos y la tendencia creciente se refleja"""
    assert analisis["anio_proyectado"] == 2026 and analisis["anio_base"] == 2025
    r = analisis["resultados"].set_index("tipologia")
    assert r.loc["269I", "casos_estimados_siguiente_anio"] > r.loc["269I", "casos_historicos_ultimo_anio"] * 0.9
    assert analisis["tipologia_mayor_riesgo"] == "269I"


@pytest.mark.caso("UN-06", modulo="Modelo predictivo", puntos=5)
def test_se_comparan_los_modelos_con_la_linea_base(analisis):
    """Se reportan MAE, RMSE y MAPE de Random Forest, Prophet (si está instalado) y la línea base (HU20, HU22)"""
    tabla = analisis["metricas"].set_index("modelo")
    assert {"Línea base", "Random Forest"} <= set(tabla.index)
    if modelo.HAY_PROPHET:
        assert "Prophet" in tabla.index
    assert {"MAE", "RMSE", "MAPE"} <= set(tabla.columns)
    assert (tabla[["MAE", "RMSE", "MAPE"]] >= 0).all().all()


@pytest.mark.caso("UN-07", modulo="Modelo predictivo", puntos=5)
def test_tipologia_con_poca_historia_se_excluye_y_se_informa():
    """Una tipología con menos de 3 años con casos no se proyecta y queda en la lista de excluidas"""
    df = df_historia()
    rara = df[(df["tipologia"] == "269A") & (df["anio"] >= 2024)].assign(tipologia="269E")
    a = modelo.analizar(pd.concat([df, rara]))
    assert "269E" in a["excluidas"]
    assert "269E" not in set(a["resultados"]["tipologia"])


@pytest.mark.caso("UN-08", modulo="Modelo predictivo", puntos=5)
def test_alertas_por_incrementos_proyectados():
    """Un aumento proyectado de 60 % es alerta crítica, uno de 30 % es aviso y uno de 5 % no alerta (HU27)"""
    res = pd.DataFrame({
        "tipologia": ["A", "B", "C"], "casos_historicos_ultimo_anio": [100, 100, 100],
        "casos_estimados_siguiente_anio": [160, 130, 105], "variacion_pct": [60.0, 30.0, 5.0],
    })
    alertas = {a["tipologia"]: a["nivel"] for a in modelo.detectar_alertas(res)}
    assert alertas == {"A": "Crítica", "B": "Aviso"}


@pytest.mark.caso("UN-09", modulo="Modelo predictivo", puntos=5)
def test_serie_real_contra_proyeccion(analisis):
    """La serie para la gráfica trae el real hasta el último año y la estimación del siguiente (HU25)"""
    s = analisis["serie"]
    assert s["anio"].iloc[-1] == 2026 and np.isnan(s["real"].iloc[-1])
    assert s["estimado"].iloc[-1] > 0
    assert s["limite_inferior"].iloc[-1] <= s["estimado"].iloc[-1] <= s["limite_superior"].iloc[-1]


@pytest.mark.caso("UN-10", modulo="Modelo predictivo", puntos=5)
def test_tipologia_mas_probable_por_departamento():
    """Cada departamento recibe una sola tipología más probable, con sus casos estimados (HU21)"""
    r = modelo.predecir_por_departamento(df_historia())
    assert sorted(r["departamento"]) == ["ANTIOQUIA", "VALLE DEL CAUCA"]
    assert (r["tipologia"] == "269I").all()
    assert (r["casos_estimados"] <= r["total_estimado"]).all()


@pytest.mark.caso("UN-11", modulo="Modelo predictivo", puntos=5)
def test_datos_insuficientes_no_rompen_el_modelo():
    """Con un solo año de datos el modelo responde con un mensaje, no con un error"""
    a = modelo.analizar(df_historia(2025, 2025))
    assert a["resultados"] is None and "2 años" in a["tipologia_mayor_riesgo"]
    assert modelo.analizar(pd.DataFrame())["resultados"] is None
