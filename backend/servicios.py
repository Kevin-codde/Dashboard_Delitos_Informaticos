"""
servicios.py - Lógica que ejecutan los endpoints del pipeline (ETL y modelo).
Se mantiene separada de login.py para poder reemplazarla en las pruebas.
"""
import os
import subprocess
import sys

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def ejecutar_etl() -> dict:
    """Corre etl/etl.py en un proceso aparte y devuelve el resultado."""
    r = subprocess.run(
        [sys.executable, os.path.join(RAIZ, "etl", "etl.py")],
        capture_output=True,
        text=True,
        cwd=RAIZ,
        env={**os.environ, "PYTHONPATH": RAIZ},
        timeout=600,
    )
    return {"exito": r.returncode == 0, "salida": (r.stdout + r.stderr)[-4000:]}


# ----------------------------------------------------------------------------------------------
# Consultas de datos y predicciones (HU6, HU18, HU21, HU24, HU26)
# ----------------------------------------------------------------------------------------------
def _db():
    if RAIZ not in sys.path:
        sys.path.append(RAIZ)
    import backend.db as db
    return db


def _filtros_db(anio_min=None, anio_max=None, departamento=None, codigo_dane=None, municipio=None,
                tipologia=None):
    """Filtros de la API en el formato de backend.db. El código DANE se traduce al nombre normalizado.
    Devuelve None si el código DANE no existe."""
    from backend.dane import CODIGO_DANE_DEPARTAMENTO

    if codigo_dane:
        por_codigo = {c: n for n, c in CODIGO_DANE_DEPARTAMENTO.items()}
        departamento = por_codigo.get(str(codigo_dane).zfill(2))
        if departamento is None:
            return None
    rango = (anio_min, anio_max) if anio_min is not None and anio_max is not None else None
    return {"anio_range": rango, "departamento": departamento, "municipio": municipio,
            "tipologias": [tipologia] if tipologia else None}


def consultar_incidentes(pagina: int = 1, tamanio: int = 50, **filtros) -> dict:
    """Vista paginada del detalle de los registros (HU18). La paginación se hace en la base de datos."""
    pagina, tamanio = max(1, int(pagina)), min(500, max(1, int(tamanio)))
    f = _filtros_db(**filtros)
    vacio = {"total": 0, "pagina": pagina, "tamanio": tamanio, "paginas": 0, "registros": []}
    if f is None:
        return vacio
    total, registros = _db().consultar_pagina(pagina, tamanio, **f)
    if not total:
        return vacio
    for r in registros:
        r["fecha"] = str(r["fecha"])[:10]
    return {"total": int(total), "pagina": pagina, "tamanio": tamanio, "paginas": -(-int(total) // tamanio),
            "registros": registros}


def indicadores(**filtros) -> dict:
    """Total de casos, departamento y tipología más frecuentes y variación del último año (HU9).
    Las sumas las hace MongoDB con el pipeline de agregación."""
    f = _filtros_db(**filtros)
    sin_datos = {"casos": 0, "registros": 0, "departamento_top": None, "tipologia_top": None, "variacion_pct": None}
    if f is None:
        return sin_datos
    db = _db()
    por_depto = db.agregar_casos(["departamento"], **f)
    if por_depto.empty:
        return sin_datos
    por_depto = por_depto.set_index("departamento")["cantidad"].sort_values(ascending=False)
    por_tipo = db.agregar_casos(["tipologia"], **f).set_index("tipologia")["cantidad"].sort_values(ascending=False)
    por_anio = db.agregar_casos(["anio"], **f).set_index("anio")["cantidad"].sort_index()
    variacion = None
    if len(por_anio) >= 2 and por_anio.iloc[-2] > 0:
        variacion = round(float((por_anio.iloc[-1] - por_anio.iloc[-2]) / por_anio.iloc[-2] * 100), 2)
    return {"casos": int(por_depto.sum()), "registros": int(db.consultar_pagina(1, 1, **f)[0]),
            "departamento_top": {"nombre": por_depto.index[0], "casos": int(por_depto.iloc[0])},
            "tipologia_top": {"nombre": por_tipo.index[0], "casos": int(por_tipo.iloc[0])},
            "variacion_pct": variacion}


def comparar_departamentos(departamento_a: str, departamento_b: str, **filtros) -> dict:
    """Métricas de dos departamentos lado a lado (HU17)."""
    salida = {}
    for clave, nombre in (("a", departamento_a), ("b", departamento_b)):
        resumen = indicadores(departamento=nombre, **filtros)
        resumen["departamento"] = nombre
        salida[clave] = resumen
    a, b = salida["a"]["casos"], salida["b"]["casos"]
    salida["diferencia_casos"] = a - b
    return salida


def reentrenar_modelo() -> dict:
    """Reentrena el modelo con los datos de la base, guarda el resultado y lo devuelve (HU20, HU22-HU26)."""
    from datetime import datetime, timezone

    if RAIZ not in sys.path:
        sys.path.append(RAIZ)
    from ml.modelo import analizar, excluir_anio_incompleto

    df = _db().consultar_datos_filtrados()
    df, excluido = excluir_anio_incompleto(df)
    a = analizar(df)
    if a["resultados"] is None or a["resultados"].empty:
        return {"entrenado": False, "detalle": "No hay suficientes años de datos para entrenar."}

    generado = datetime.now(timezone.utc).isoformat(timespec="seconds")
    predicciones = a["resultados"].to_dict("records")
    metricas = {m["modelo"]: {k: round(m[k], 3) for k in ("MAE", "RMSE", "MAPE")}
                for m in a["metricas"].to_dict("records")}
    guardadas = _db().guardar_predicciones([
        {**p, "generado_en": generado, "anio_proyectado": a["anio_proyectado"],
         "mae": a["mae"], "rmse": a["rmse"], "mape": a["mape"]} for p in predicciones])
    return {
        "entrenado": True,
        "anio_proyectado": int(a["anio_proyectado"]),
        "anio_excluido": excluido,
        "tipologia_mayor_riesgo": a["tipologia_mayor_riesgo"],
        "mae": a["mae"], "rmse": a["rmse"], "mape": a["mape"],
        "metricas_por_modelo": metricas,
        "predicciones": predicciones,
        "alertas": a["alertas"],
        "guardadas": guardadas,
        "generado_en": generado,
    }


def predicciones_guardadas(limite: int = 200) -> list:
    """Historial de predicciones guardadas (HU26)."""
    return _db().listar_predicciones(limite)


def prediccion_por_departamento() -> list:
    """Tipología más probable del siguiente año en cada departamento (HU21)."""
    if RAIZ not in sys.path:
        sys.path.append(RAIZ)
    from ml.modelo import excluir_anio_incompleto, predecir_por_departamento

    df, _ = excluir_anio_incompleto(_db().consultar_datos_filtrados())
    return predecir_por_departamento(df).to_dict("records")