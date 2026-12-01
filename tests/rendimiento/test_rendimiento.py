"""Rendimiento (RNF 3 y 12): tiempos de las consultas, del modelo y de los reportes con volumen alto."""
import time

import numpy as np
import pandas as pd
import pytest

from conftest import MOTOR_BD, df_historia

# RNF 3: respuestas de consulta en menos de 2 segundos. Con MongoDB real (GitHub Actions o tu equipo) se exige
# ese límite; con mongomock (Python puro, solo para desarrollo local) solo se vigila que no haya una regresión.
LIMITE_CONSULTA_S = 2.0 if MOTOR_BD == "MongoDB real" else 15.0


def _crece(df: pd.DataFrame, veces: int) -> pd.DataFrame:
    """Repite el conjunto de datos para simular el crecimiento (los casos de cada fila se conservan)."""
    return pd.concat([df] * veces, ignore_index=True)


def _medir(f, repeticiones=3):
    tiempos = []
    for _ in range(repeticiones):
        t = time.perf_counter()
        f()
        tiempos.append(time.perf_counter() - t)
    return float(np.median(tiempos))


@pytest.mark.caso("RN-01", modulo="Rendimiento", puntos=10)
def test_consulta_de_incidentes_con_volumen_alto_responde_en_menos_de_2_s(cliente, cabeceras, bd_demo):
    """El servicio /incidentes con filtros responde en menos de 2 s con ~20.000 registros (RNF 3)"""
    bd_demo.cargar_datos_nosql(_crece(df_historia(), 28))  # 720 filas x 28 = 20.160
    t = _medir(lambda: cliente.get("/incidentes?codigo_dane=05&anio_min=2018&anio_max=2025&tamanio=50",
                                   headers=cabeceras["Analista"]))
    assert t < LIMITE_CONSULTA_S, f"{t:.2f} s"


@pytest.mark.caso("RN-02", modulo="Rendimiento", puntos=10)
def test_indicadores_con_volumen_alto_responden_en_menos_de_2_s(cliente, cabeceras, bd_demo):
    """El servicio /indicadores responde en menos de 2 s con ~20.000 registros (RNF 3)"""
    bd_demo.cargar_datos_nosql(_crece(df_historia(), 28))
    t = _medir(lambda: cliente.get("/indicadores", headers=cabeceras["Consultor"]))
    assert t < LIMITE_CONSULTA_S, f"{t:.2f} s"


@pytest.mark.caso("RN-03", modulo="Rendimiento", puntos=10)
def test_el_tiempo_crece_de_forma_moderada_al_duplicar_los_datos(cliente, cabeceras, bd_demo):
    """Al duplicar el volumen, el tiempo de consulta no se multiplica por más de 3 con MongoDB real (RNF 12)"""
    base = df_historia()
    bd_demo.cargar_datos_nosql(_crece(base, 10))
    t1 = _medir(lambda: cliente.get("/indicadores", headers=cabeceras["Consultor"]), 5)
    bd_demo.cargar_datos_nosql(_crece(base, 20))
    t2 = _medir(lambda: cliente.get("/indicadores", headers=cabeceras["Consultor"]), 5)
    factor = 3 if MOTOR_BD == "MongoDB real" else 8  # mongomock no escala como MongoDB: solo vigila regresiones
    assert t2 < max(t1 * factor, 0.15), f"{t1:.3f} s -> {t2:.3f} s"


@pytest.mark.caso("RN-04", modulo="Rendimiento", puntos=10)
def test_entrenamiento_del_modelo_termina_en_tiempo_razonable():
    """Entrenar y validar los modelos (Prophet y Random Forest) por tipología tarda menos de 30 s"""
    from ml.modelo import analizar

    t = time.perf_counter()
    analizar(df_historia())
    assert time.perf_counter() - t < 30
