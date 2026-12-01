"""Mide los tiempos del código propio con el dataset completo (274.840 registros).

Uso:  python tests/rendimiento/medir_dataset_completo.py
Lee delitos_db.json (TinyDB) o MongoDB, según lo que haya. No mide la base de datos en sí: para eso, repetir con
MongoDB real y la prueba de carga de Locust.
"""
import json
import os
import sys
import time

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path[:0] = [RAIZ, os.path.join(RAIZ, "frontend")]

import pandas as pd  # noqa: E402

import datos  # noqa: E402
import graficos  # noqa: E402
from ml.modelo import analizar, excluir_anio_incompleto, predecir_por_departamento  # noqa: E402
from reportes import generar_pdf  # noqa: E402
from tema import PALETAS  # noqa: E402

resultados = {}


def medir(nombre, f):
    t = time.perf_counter()
    salida = f()
    resultados[nombre] = round(time.perf_counter() - t, 2)
    print(f"{nombre:<52}{resultados[nombre]:>8.2f} s")
    return salida


total = medir("Leer y preparar toda la base (primera carga)", datos.cargar_todo)
resultados["registros"] = len(total)
pal = PALETAS["claro"]
geo = json.load(open(os.path.join(RAIZ, "frontend", "assets", "colombia_departamentos.geojson"), encoding="utf-8"))
medir("Filtrar por departamento y años", lambda: datos.filtrar(total, anios=(2018, 2026), departamento="ANTIOQUIA"))
medir("Indicadores", lambda: datos.indicadores(total, total))
medir("Gráfico: evolución anual", lambda: graficos.evolucion_anual(total, pal))
medir("Gráfico: mapa de departamentos", lambda: graficos.mapa_departamentos(total, geo, pal))
medir("Gráfico: mapa de calor año-mes", lambda: graficos.mapa_de_calor(total, pal))
medir("Gráfico: tipología en el tiempo", lambda: graficos.tipologia_en_el_tiempo(total, pal, graficos.colores_tipologia(total)))
modelo_df, _ = excluir_anio_incompleto(total.assign(tipologia=total["tipologia"].astype(str)))
a = medir("Modelo: entrenar y validar Prophet y Random Forest", lambda: analizar(modelo_df))
medir("Modelo: tipología más probable por departamento", lambda: predecir_por_departamento(
    modelo_df.assign(departamento=modelo_df["departamento"].astype(str))))
pdf = medir("Reporte PDF con todos los datos", lambda: generar_pdf(total, "todos los datos"))
resultados["tamano_pdf_kb"] = round(len(pdf) / 1024, 1)
os.makedirs(os.path.join(RAIZ, "reports"), exist_ok=True)
json.dump(resultados, open(os.path.join(RAIZ, "reports", "rendimiento_dataset_completo.json"), "w"), indent=2)
