"""
Datos del dashboard: lectura desde la base NoSQL, filtros, indicadores y apoyo a la predicción.

No dibuja nada. Lee con backend.db (MongoDB, o TinyDB si Mongo no está disponible),
la misma fuente que llena etl/etl.py.
"""

import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:  # permite importar backend.* y ml.* al ejecutar desde cualquier carpeta
    sys.path.insert(0, str(RAIZ))

COLUMNAS = ["fecha", "anio", "mes_num", "mes_nombre", "departamento", "municipio", "tipologia", "cantidad"]

# El ETL guarda el código del artículo (Ley 1273 de 2009); aquí su nombre corto y legible.
NOMBRES_TIPOLOGIA = {
    "269A": "Hacking",
    "269B": "DDoS",
    "269C": "Sniffing",
    "269D": "Ransomware",
    "269E": "Malware",
    "269F": "Data breach",
    "269G": "Phishing",
    "269H": "Agravación punitiva",
    "269I": "Fraude informático",
    "269J": "Fraude financiero",
}

MESES = {1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril", 5: "Mayo", 6: "Junio", 7: "Julio",
         8: "Agosto", 9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre"}
MESES_CORTO = {n: m[:3] for n, m in MESES.items()}

_PARTICULAS = {"De", "Del", "La", "Las", "Y", "E"}


def bonito(texto: str) -> str:
    """'NORTE DE SANTANDER' -> 'Norte de Santander'."""
    palabras = str(texto).title().split(" ")
    return " ".join(p.lower() if (i > 0 and p in _PARTICULAS) else p for i, p in enumerate(palabras))


def numero(valor) -> str:
    """Formato colombiano: 280336 -> '280.336'."""
    return f"{int(round(valor)):,}".replace(",", ".")


def porcentaje(valor: float, signo: bool = False) -> str:
    txt = f"{valor:+.1f}" if signo else f"{valor:.1f}"
    return txt.replace(".", ",") + " %"


_MES_A_NUMERO = {m.upper(): n for n, m in MESES.items()}


def _completar_columnas(df: pd.DataFrame) -> pd.DataFrame:
    """El ETL guarda fecha, mes_num y mes_nombre. Si alguna falta (datos de prueba, cargas antiguas)
    se reconstruye a partir del año y del mes en texto o número, para no romper el dashboard."""
    df = df.copy()
    if "mes_num" not in df.columns:
        origen = next((c for c in ("mes_nombre", "mes") if c in df.columns), None)
        if origen is not None:
            df["mes_num"] = df[origen].map(lambda m: _MES_A_NUMERO.get(str(m).strip().upper()))
    if "mes_nombre" not in df.columns and "mes_num" in df.columns:
        df["mes_nombre"] = df["mes_num"].map(lambda n: MESES.get(int(n), "").upper() if pd.notna(n) else "")
    if "fecha" not in df.columns and {"anio", "mes_num"} <= set(df.columns):
        df["fecha"] = pd.to_datetime({"year": df["anio"], "month": df["mes_num"], "day": 1}, errors="coerce")
    return df


# ----------------------------------------------------------------------------- lectura

def cargar_todo() -> pd.DataFrame:
    """Lee toda la colección y deja el DataFrame listo para filtrar. Vacío si no hay datos."""
    from backend.db import consultar_datos_filtrados

    df = consultar_datos_filtrados()
    if df is None or df.empty:
        return pd.DataFrame(columns=COLUMNAS)

    df = _completar_columnas(df)
    faltan = set(COLUMNAS) - set(df.columns)
    if faltan:
        raise ValueError(f"Faltan columnas en la base de datos: {sorted(faltan)}")

    df = df[COLUMNAS].copy()
    df["fecha"] = pd.to_datetime(df["fecha"])
    df["anio"] = df["anio"].astype(int)
    df["mes_num"] = df["mes_num"].astype(int)
    df["cantidad"] = df["cantidad"].astype(int)
    df["tipologia"] = df["tipologia"].map(lambda c: NOMBRES_TIPOLOGIA.get(c, c))
    for col in ("departamento", "municipio", "tipologia"):
        df[col] = df[col].astype("category")
    return df


def motor_bd() -> str:
    """'MongoDB' o 'TinyDB (respaldo)', según lo que responda en este momento."""
    try:
        from backend.db import get_db_engine
        return "MongoDB" if get_db_engine()["type"] == "mongodb" else "TinyDB (respaldo)"
    except Exception:
        return "No disponible"


# ----------------------------------------------------------------------------- filtros

def filtrar(df: pd.DataFrame, anios=None, meses=None, departamento=None, municipio=None,
            tipologias=None) -> pd.DataFrame:
    """Filtros combinables (HU2). Una lista vacía o None significa 'sin filtrar por eso'."""
    mascara = pd.Series(True, index=df.index)
    if anios:
        mascara &= df["anio"].between(int(anios[0]), int(anios[1]))
    if meses:
        mascara &= df["mes_num"].isin(meses)
    if departamento and departamento != "TODOS":
        mascara &= df["departamento"] == departamento
    if municipio and municipio != "TODOS":
        mascara &= df["municipio"] == municipio
    if tipologias:
        mascara &= df["tipologia"].isin(tipologias)
    return df[mascara]


def fecha_corte(df: pd.DataFrame):
    return df["fecha"].max()


def mes_de_corte(df_total: pd.DataFrame) -> tuple:
    """(último año con datos, último mes con datos de ese año) en toda la base."""
    ultimo = int(df_total["anio"].max())
    return ultimo, int(df_total.loc[df_total["anio"] == ultimo, "mes_num"].max())


# ----------------------------------------------------------------------------- indicadores

def indicadores(df: pd.DataFrame, df_total: pd.DataFrame) -> dict:
    """Cifras de las tarjetas. La variación compara el último año del filtro con el anterior,
    usando solo los meses que ya existen en el último año (si está incompleto, la comparación es justa)."""
    por_depto = df.groupby("departamento", observed=True)["cantidad"].sum().sort_values(ascending=False)
    por_tipo = df.groupby("tipologia", observed=True)["cantidad"].sum().sort_values(ascending=False)

    variacion, etiqueta = None, ""
    ultimo = int(df["anio"].max())
    anio_corte, mes_corte = mes_de_corte(df_total)
    limite = mes_corte if ultimo == anio_corte else 12
    actual = df[(df["anio"] == ultimo) & (df["mes_num"] <= limite)]["cantidad"].sum()
    previo = df[(df["anio"] == ultimo - 1) & (df["mes_num"] <= limite)]["cantidad"].sum()
    if previo > 0:
        variacion = (actual - previo) / previo * 100
        periodo = f" (ene–{MESES_CORTO[limite].lower()})" if limite < 12 else ""
        etiqueta = f"{ultimo} vs {ultimo - 1}{periodo}"

    return {
        "casos": int(df["cantidad"].sum()),
        "registros": len(df),
        "variacion": variacion,
        "variacion_etiqueta": etiqueta,
        "depto_top": (por_depto.index[0], int(por_depto.iloc[0])) if not por_depto.empty else None,
        "tipo_top": (por_tipo.index[0], int(por_tipo.iloc[0])) if not por_tipo.empty else None,
    }


def casos_por_anio(df: pd.DataFrame) -> pd.DataFrame:
    """Registros y casos por año (tabla de estado de los datos)."""
    g = df.groupby("anio").agg(registros=("cantidad", "size"), casos=("cantidad", "sum")).reset_index()
    return g.sort_values("anio", ascending=False)


# ----------------------------------------------------------------------------- predicción

def preparar_para_modelo(df: pd.DataFrame, df_total: pd.DataFrame) -> tuple:
    """Quita el último año de la base si está incompleto (por ejemplo 2026 hasta agosto):
    ml/modelo.py lo trataría como un año completo y subestimaría el futuro.
    Devuelve (df_para_el_modelo, año_excluido o None)."""
    anio_corte, mes_corte = mes_de_corte(df_total)
    if mes_corte < 12 and (df["anio"] == anio_corte).any():
        return df[df["anio"] != anio_corte], anio_corte
    return df, None
