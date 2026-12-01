"""
Módulo de Inteligencia Artificial / Predicción (modelo.py)

Proyecta los casos de delitos informáticos del siguiente año por tipología (artículo de la
Ley 1273 de 2009) con dos modelos que se comparan entre sí y contra una línea base:

    - Prophet (series de tiempo con tendencia).
    - Random Forest de Scikit-Learn (año y casos del año anterior como variables).
    - Línea base: repetir el valor del último año.

La validación es temporal (HU22): se entrena con los años anteriores y se prueba con los últimos
años disponibles. Se reportan MAE, RMSE y MAPE. Para cada tipología se usa el modelo con menor
error en esa validación, y se entrega un intervalo de confianza del 80 % (HU23).

Si Prophet no está instalado, el módulo sigue funcionando solo con Random Forest.
"""

import logging
import warnings
from typing import Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

try:  # Prophet es opcional: sin él se usa solo Random Forest
    from prophet import Prophet

    HAY_PROPHET = True
    for _nombre in ("cmdstanpy", "prophet"):
        _log = logging.getLogger(_nombre)
        _log.handlers = [logging.NullHandler()]  # evita el ruido "Chain [1] start processing"
        _log.propagate = False
        _log.setLevel(logging.ERROR)
except Exception:  # noqa: BLE001  (ImportError o fallo al cargar cmdstan)
    HAY_PROPHET = False

Z_80 = 1.2816  # factor del intervalo de confianza del 80 %
MIN_ANIOS = 3  # mínimo de años para entrenar una tipología
PRUEBAS_MAX = 3  # años finales que se usan para validar
UMBRAL_AVISO = 20.0  # % de aumento proyectado que se considera aviso
UMBRAL_CRITICO = 50.0  # % de aumento proyectado que se considera crítico

LINEA_BASE = "Línea base"
RANDOM_FOREST = "Random Forest"
PROPHET = "Prophet"


# ----------------------------------------------------------------------------- utilidades

def excluir_anio_incompleto(df: pd.DataFrame):
    """Quita el último año si no llega a diciembre (por ejemplo 2026 hasta agosto): el modelo lo
    trataría como un año completo y subestimaría el futuro. Devuelve (df, año_excluido | None)."""
    if df.empty or "mes_num" not in df.columns:
        return df, None
    ultimo = int(df["anio"].max())
    if int(df.loc[df["anio"] == ultimo, "mes_num"].max()) < 12:
        return df[df["anio"] != ultimo], ultimo
    return df, None


def _serie_anual(df: pd.DataFrame) -> pd.DataFrame:
    """Tabla año × tipología con los casos de cada año (0 si no hubo)."""
    tabla = df.groupby(["anio", "tipologia"], observed=True)["cantidad"].sum().unstack(fill_value=0)
    tabla = tabla.reindex(range(int(tabla.index.min()), int(tabla.index.max()) + 1), fill_value=0)
    tabla.columns = [str(c) for c in tabla.columns]
    return tabla


def _rf(anios: np.ndarray, y: np.ndarray, objetivo: int, arboles: int = 50) -> float:
    """Random Forest con el año y los casos del año anterior. Predice el año `objetivo`."""
    if len(y) < 2:
        return float(y[-1])
    x = np.column_stack([anios[1:], y[:-1]])
    modelo = RandomForestRegressor(n_estimators=arboles, random_state=42)
    modelo.fit(x, y[1:])
    return float(modelo.predict([[objetivo, y[-1]]])[0])


def _prophet(anios: np.ndarray, y: np.ndarray, objetivo: int):
    """Prophet con una observación por año. Devuelve (estimación, límite inferior, límite superior)."""
    historia = pd.DataFrame({"ds": pd.to_datetime([f"{a}-01-01" for a in anios]), "y": y.astype(float)})
    modelo = Prophet(yearly_seasonality=False, weekly_seasonality=False, daily_seasonality=False,
                     interval_width=0.8)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        modelo.fit(historia)
        futuro = pd.DataFrame({"ds": [pd.Timestamp(f"{objetivo}-01-01")]})
        r = modelo.predict(futuro).iloc[0]
    return float(r["yhat"]), float(r["yhat_lower"]), float(r["yhat_upper"])


def metricas_error(real, estimado) -> dict:
    """MAE, RMSE y MAPE (el MAPE ignora los valores reales iguales a 0)."""
    real, estimado = np.asarray(real, dtype=float), np.asarray(estimado, dtype=float)
    if real.size == 0:
        return {"MAE": 0.0, "RMSE": 0.0, "MAPE": 0.0}
    error = estimado - real
    con_casos = real > 0
    mape = float(np.mean(np.abs(error[con_casos] / real[con_casos])) * 100) if con_casos.any() else 0.0
    return {"MAE": float(np.mean(np.abs(error))), "RMSE": float(np.sqrt(np.mean(error ** 2))), "MAPE": mape}


# ----------------------------------------------------------------------------- validación temporal

def _validar_serie(anios: np.ndarray, y: np.ndarray, usar_prophet: bool) -> dict:
    """Prueba cada modelo con los últimos años de la serie. Devuelve {modelo: (reales, estimados)}."""
    n = len(y)
    pruebas = min(PRUEBAS_MAX, n - MIN_ANIOS)
    salida = {LINEA_BASE: ([], []), RANDOM_FOREST: ([], [])}
    if usar_prophet:
        salida[PROPHET] = ([], [])
    for k in range(pruebas, 0, -1):
        corte = n - k  # se entrena con y[:corte] y se prueba con y[corte]
        a_tr, y_tr, objetivo, real = anios[:corte], y[:corte], int(anios[corte]), y[corte]
        estimaciones = {LINEA_BASE: float(y_tr[-1]), RANDOM_FOREST: _rf(a_tr, y_tr, objetivo)}
        if usar_prophet:
            estimaciones[PROPHET] = _prophet(a_tr, y_tr, objetivo)[0]
        for nombre, valor in estimaciones.items():
            salida[nombre][0].append(real)
            salida[nombre][1].append(max(0.0, valor))
    return salida


# ----------------------------------------------------------------------------- análisis completo

def analizar(df: pd.DataFrame, usar_prophet: Optional[bool] = None) -> dict:
    """
    Entrena, valida y proyecta el siguiente año por tipología.

    Devuelve un diccionario con:
        resultados   DataFrame por tipología (casos del último año, estimación, intervalo, modelo elegido)
        metricas     DataFrame MAE / RMSE / MAPE por modelo (validación sobre todas las tipologías)
        serie        DataFrame año, real, estimado, limite_inferior, limite_superior (total de casos)
        alertas      lista de avisos por aumentos proyectados anómalos (HU27)
        anio_proyectado, anio_base, tipologia_mayor_riesgo, mae, rmse, mape, modelos, excluidas
    """
    usar_prophet = HAY_PROPHET if usar_prophet is None else (usar_prophet and HAY_PROPHET)
    vacio = {"resultados": None, "metricas": pd.DataFrame(), "serie": pd.DataFrame(), "alertas": [],
             "anio_proyectado": 0, "anio_base": 0, "tipologia_mayor_riesgo": "Sin datos suficientes",
             "mae": 0.0, "rmse": 0.0, "mape": 0.0, "modelos": [], "excluidas": []}
    if df is None or df.empty or "anio" not in df.columns or "tipologia" not in df.columns:
        return vacio

    tabla = _serie_anual(df)
    if len(tabla.index) < 2:
        return {**vacio, "tipologia_mayor_riesgo": "Requiere al menos 2 años de datos históricos"}

    anios = np.array(tabla.index)
    anio_base = int(anios[-1])
    objetivo = anio_base + 1
    filas, excluidas = [], []
    validaciones: dict = {}

    for tipo in tabla.columns:
        y = tabla[tipo].to_numpy(dtype=float)
        if (y > 0).sum() < MIN_ANIOS or len(y) < MIN_ANIOS:
            excluidas.append(tipo)
            continue
        val = _validar_serie(anios, y, usar_prophet)
        for nombre, (r, e) in val.items():
            validaciones.setdefault(nombre, ([], []))
            validaciones[nombre][0].extend(r)
            validaciones[nombre][1].extend(e)

        errores = {m: metricas_error(*val[m])["RMSE"] for m in val if m != LINEA_BASE}
        elegido = min(errores, key=errores.get)
        if elegido == PROPHET:
            est, bajo, alto = _prophet(anios, y, objetivo)
        else:
            est = _rf(anios, y, objetivo)
            margen = Z_80 * errores[elegido]
            bajo, alto = est - margen, est + margen
        est, bajo, alto = max(0.0, est), max(0.0, bajo), max(0.0, alto)
        ultimo = float(y[-1])
        filas.append({
            "tipologia": tipo,
            "casos_historicos_ultimo_anio": int(ultimo),
            "casos_estimados_siguiente_anio": int(round(est)),
            "limite_inferior": int(round(min(bajo, est))),
            "limite_superior": int(round(max(alto, est))),
            "modelo": elegido,
            "variacion_pct": float((est - ultimo) / ultimo * 100) if ultimo > 0 else 0.0,
        })

    if not filas:
        return {**vacio, "excluidas": excluidas,
                "tipologia_mayor_riesgo": "No hay tipologías con suficiente historia"}

    resultados = pd.DataFrame(filas).sort_values("casos_estimados_siguiente_anio", ascending=False)
    resultados = resultados.reset_index(drop=True)

    metricas = pd.DataFrame(
        [{"modelo": nombre, **metricas_error(r, e)} for nombre, (r, e) in validaciones.items()]
    ).sort_values("RMSE").reset_index(drop=True)
    mejor = metricas[metricas["modelo"] != LINEA_BASE].iloc[0]

    # Serie del total de casos: real hasta el último año y proyección del siguiente (HU25)
    total = tabla.sum(axis=1)
    serie = pd.DataFrame({"anio": anios, "real": total.to_numpy(dtype=float)})
    serie["estimado"] = np.nan
    serie["limite_inferior"] = np.nan
    serie["limite_superior"] = np.nan
    suma_est = float(resultados["casos_estimados_siguiente_anio"].sum())
    # los límites del total se combinan como suma de los de cada tipología (aproximación conservadora)
    fila_futura = pd.DataFrame([{
        "anio": objetivo, "real": np.nan, "estimado": suma_est,
        "limite_inferior": float(resultados["limite_inferior"].sum()),
        "limite_superior": float(resultados["limite_superior"].sum()),
    }])
    serie.loc[serie.index[-1], ["estimado", "limite_inferior", "limite_superior"]] = serie["real"].iloc[-1]
    serie = pd.concat([serie, fila_futura], ignore_index=True)

    return {
        "resultados": resultados,
        "metricas": metricas,
        "serie": serie,
        "alertas": detectar_alertas(resultados, tabla),
        "anio_proyectado": objetivo,
        "anio_base": anio_base,
        "tipologia_mayor_riesgo": str(resultados.iloc[0]["tipologia"]),
        "mae": float(mejor["MAE"]), "rmse": float(mejor["RMSE"]), "mape": float(mejor["MAPE"]),
        "modelos": list(metricas["modelo"]),
        "excluidas": excluidas,
    }


# ----------------------------------------------------------------------------- alertas (HU27)

def detectar_alertas(resultados: pd.DataFrame, tabla_anual: Optional[pd.DataFrame] = None) -> list:
    """
    Avisa cuando el aumento proyectado de una tipología es anómalo:
        - 'Crítica' si la proyección sube 50 % o más frente al último año.
        - 'Aviso'   si sube 20 % o más y supera lo habitual de esa tipología
                    (promedio de sus variaciones anuales + 1,5 desviaciones).
    """
    alertas = []
    if resultados is None or resultados.empty:
        return alertas
    for r in resultados.itertuples():
        var = float(r.variacion_pct)
        if var < UMBRAL_AVISO:
            continue
        habitual = None
        if tabla_anual is not None and r.tipologia in tabla_anual.columns:
            y = tabla_anual[r.tipologia].to_numpy(dtype=float)
            previo = y[:-1]
            validos = previo > 0
            cambios = (y[1:][validos] - previo[validos]) / previo[validos] * 100 if validos.any() else np.array([])
            if len(cambios) >= 3:
                habitual = float(cambios.mean() + 1.5 * cambios.std())
        if var >= UMBRAL_CRITICO:
            nivel = "Crítica"
        elif habitual is None or var > habitual:
            nivel = "Aviso"
        else:
            continue
        alertas.append({
            "tipologia": r.tipologia, "nivel": nivel, "variacion_pct": round(var, 1),
            "estimado": int(r.casos_estimados_siguiente_anio), "ultimo_anio": int(r.casos_historicos_ultimo_anio),
        })
    return sorted(alertas, key=lambda a: -a["variacion_pct"])


# ----------------------------------------------------------------------------- por departamento (HU21)

def predecir_por_departamento(df: pd.DataFrame) -> pd.DataFrame:
    """
    Para cada departamento, la tipología con más casos estimados el siguiente año.
    Usa Random Forest (un modelo por departamento y tipología). Columnas: departamento, tipologia,
    casos_estimados, total_estimado, anio_proyectado.
    """
    if df is None or df.empty:
        return pd.DataFrame(columns=["departamento", "tipologia", "casos_estimados", "total_estimado",
                                     "anio_proyectado"])
    filas = []
    for depto, parte in df.groupby("departamento", observed=True):
        tabla = _serie_anual(parte)
        if len(tabla.index) < 2:
            continue
        anios = np.array(tabla.index)
        objetivo = int(anios[-1]) + 1
        estimado = {}
        for tipo in tabla.columns:
            y = tabla[tipo].to_numpy(dtype=float)
            if y.sum() <= 0:
                continue
            estimado[tipo] = max(0.0, _rf(anios, y, objetivo, arboles=20))
        if not estimado:
            continue
        mejor = max(estimado, key=estimado.get)
        filas.append({"departamento": str(depto), "tipologia": mejor,
                      "casos_estimados": int(round(estimado[mejor])),
                      "total_estimado": int(round(sum(estimado.values()))), "anio_proyectado": objetivo})
    return pd.DataFrame(filas).sort_values("total_estimado", ascending=False).reset_index(drop=True)


# ----------------------------------------------------------------------------- compatibilidad

def entrenar_y_predecir_siguiente_anio(df: pd.DataFrame):
    """
    Interfaz que usaban el dashboard y el backend: (resultados, tipología de mayor riesgo, MAE, año proyectado).
    Ahora se apoya en analizar(); los resultados incluyen intervalo de confianza y modelo elegido.
    """
    a = analizar(df)
    if a["resultados"] is None:
        return None, a["tipologia_mayor_riesgo"], 0.0, 0
    return a["resultados"], a["tipologia_mayor_riesgo"], a["mae"], a["anio_proyectado"]