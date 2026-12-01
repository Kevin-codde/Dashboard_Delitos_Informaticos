"""
Módulo de acceso a datos (db.py)
Gestión de conexión NoSQL (MongoDB local con fallback a TinyDB) y consultas.
"""

import os
import pandas as pd

# Intentar importar pymongo y tinydb
try:
    from pymongo import MongoClient
    from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
    HAS_PYMONGO = True
except ImportError:
    HAS_PYMONGO = False

try:
    from tinydb import TinyDB
    HAS_TINYDB = True
except ImportError:
    HAS_TINYDB = False


DB_NAME = os.getenv("DB_NAME", "bi_delitos_db")  # las pruebas usan otra base para no tocar la real
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
COLLECTION_NAME = "delitos_informaticos"
TINYDB_FILE = os.getenv("TINYDB_FILE", "delitos_db.json")


def check_mongo_connection(uri=None, timeout_ms=2000):
    """Verifica si MongoDB local está activo y respondiendo."""
    if not HAS_PYMONGO:
        return None
    uri = uri or MONGO_URI
    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=timeout_ms)
        client.admin.command('ping')
        return client
    except (ConnectionFailure, ServerSelectionTimeoutError):
        return None


def get_db_engine():
    """
    Retorna el motor de base de datos disponible.
    Prioridad: 1. MongoDB Local -> 2. TinyDB Local.
    """
    client = check_mongo_connection()
    if client:
        return {"type": "mongodb", "client": client, "db": client[DB_NAME]}
    elif HAS_TINYDB:
        db = TinyDB(TINYDB_FILE)
        return {"type": "tinydb", "db": db}
    else:
        raise RuntimeError("No se encontró ni MongoDB ni TinyDB instalados.")


def cargar_datos_nosql(df: pd.DataFrame):
    """
    Inserta o reemplaza el dataframe limpio en la base NoSQL elegida.
    """
    engine = get_db_engine()
    records = df.to_dict(orient="records")

    # Asegurar tipos nativos de Python para JSON/BSON
    for r in records:
        if isinstance(r.get('fecha'), pd.Timestamp):
            r['fecha'] = r['fecha'].strftime('%Y-%m-%d')

    if engine["type"] == "mongodb":
        db = engine["db"]
        collection = db[COLLECTION_NAME]
        collection.drop()  # Limpiar carga previa para idempotencia
        if records:
            collection.insert_many(records)
            for campos in (["anio"], ["departamento"], ["tipologia"], ["anio", "departamento"], ["fecha"]):
                collection.create_index([(c, 1) for c in campos])
        print(f"[BD] MongoDB: Se insertaron {len(records)} registros exitosamente.")
        try:  # además de la colección plana, se arma el esquema en estrella (HU5)
            cargar_esquema_estrella(df)
        except Exception as error:  # noqa: BLE001
            print(f"[BD] Aviso: no se pudo crear el esquema en estrella ({error}).")
    else:
        db = engine["db"]
        db.truncate()  # Limpiar carga previa
        if records:
            db.insert_multiple(records)
        print(f"[BD] TinyDB (Fallback): Se insertaron {len(records)} registros en '{TINYDB_FILE}'.")


# --------------------------------------------------------------------------------------------
# Esquema en estrella (HU5): una colección de hechos y cuatro de dimensiones, en MongoDB
# --------------------------------------------------------------------------------------------
COL_HECHOS = "Hechos_Incidentes"
COL_DIM_TIEMPO = "Dimension_Tiempo"
COL_DIM_UBICACION = "Dimension_Ubicacion"
COL_DIM_TIPOLOGIA = "Dimension_Tipologia"
COL_DIM_ATAQUE = "Dimension_TipoAtaque"
COL_PREDICCIONES = "predicciones"

NOMBRES_ATAQUE = {
    "269A": ("Hacking", "Acceso e intrusión"), "269B": ("DDoS", "Interrupción del servicio"),
    "269C": ("Sniffing", "Acceso e intrusión"), "269D": ("Ransomware", "Daño informático"),
    "269E": ("Malware", "Daño informático"), "269F": ("Data breach", "Datos personales"),
    "269G": ("Phishing", "Suplantación y fraude"), "269H": ("Agravación punitiva", "Circunstancias agravantes"),
    "269I": ("Fraude informático", "Suplantación y fraude"), "269J": ("Fraude financiero", "Suplantación y fraude"),
}
DIAS_SEMANA = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def construir_esquema_estrella(df: pd.DataFrame) -> dict:
    """Convierte el DataFrame limpio en las cinco tablas del modelo (listas de diccionarios)."""
    from backend.dane import codigo_departamento

    d = df.copy()
    d["fecha"] = pd.to_datetime(d["fecha"])

    tiempo = d[["fecha"]].drop_duplicates().sort_values("fecha").reset_index(drop=True)
    tiempo["idTiempo"] = tiempo.index + 1
    tiempo["anyo"] = tiempo["fecha"].dt.year
    tiempo["trimestre"] = tiempo["fecha"].dt.quarter
    tiempo["mes"] = tiempo["fecha"].dt.month
    tiempo["nombreMes"] = d.drop_duplicates("fecha").set_index("fecha")["mes_nombre"].reindex(tiempo["fecha"]).values
    tiempo["semana"] = tiempo["fecha"].dt.isocalendar().week.astype(int)
    tiempo["diaSemana"] = tiempo["fecha"].dt.dayofweek.map(lambda i: DIAS_SEMANA[i])

    ubic = d[["departamento", "municipio"]].drop_duplicates().sort_values(["departamento", "municipio"])
    ubic = ubic.reset_index(drop=True)
    ubic["idUbicacion"] = ubic.index + 1
    ubic["codDepartamento"] = ubic["departamento"].map(codigo_departamento)
    ubic["codMunicipio"] = None  # la fuente no trae el código DANE del municipio

    tipos = sorted(d["tipologia"].unique())
    tipologia = pd.DataFrame({"idTipologia": range(1, len(tipos) + 1), "articuloLey": tipos})
    tipologia["nombreTipologia"] = tipologia["articuloLey"].map(lambda a: NOMBRES_ATAQUE.get(a, (a, ""))[0])
    tipologia["descripcion"] = "Artículo " + tipologia["articuloLey"] + " de la Ley 1273 de 2009"

    ataque = pd.DataFrame({"idAtaque": range(1, len(tipos) + 1)})
    ataque["nombreAtaque"] = [NOMBRES_ATAQUE.get(a, (a, "Otros"))[0] for a in tipos]
    ataque["categoria"] = [NOMBRES_ATAQUE.get(a, (a, "Otros"))[1] for a in tipos]

    hechos = (
        d.merge(tiempo[["fecha", "idTiempo"]], on="fecha")
        .merge(ubic[["departamento", "municipio", "idUbicacion"]], on=["departamento", "municipio"])
        .merge(tipologia[["articuloLey", "idTipologia"]], left_on="tipologia", right_on="articuloLey")
    )
    hechos["idAtaque"] = hechos["idTipologia"]  # cada artículo corresponde a un tipo de ataque
    hechos = hechos.groupby(["idTiempo", "idUbicacion", "idTipologia", "idAtaque"], as_index=False)["cantidad"].sum()
    hechos = hechos.rename(columns={"cantidad": "Cantidad_Casos"})

    tiempo["fecha"] = tiempo["fecha"].dt.strftime("%Y-%m-%d")
    return {
        COL_HECHOS: hechos.to_dict("records"),
        COL_DIM_TIEMPO: tiempo.to_dict("records"),
        COL_DIM_UBICACION: ubic.to_dict("records"),
        COL_DIM_TIPOLOGIA: tipologia.to_dict("records"),
        COL_DIM_ATAQUE: ataque.to_dict("records"),
    }


def cargar_esquema_estrella(df: pd.DataFrame) -> dict:
    """Crea en MongoDB las colecciones del esquema en estrella, con validación e índices.
    Devuelve el número de documentos por colección ({} si la base activa no es MongoDB)."""
    engine = get_db_engine()
    if engine["type"] != "mongodb":
        return {}
    db = engine["db"]
    tablas = construir_esquema_estrella(df)
    conteo = {}
    for nombre, docs in tablas.items():
        db[nombre].drop()
        if nombre == COL_HECHOS:
            try:
                db.create_collection(nombre, validator={"$jsonSchema": {
                    "bsonType": "object",
                    "required": ["idTiempo", "idUbicacion", "idTipologia", "idAtaque", "Cantidad_Casos"],
                    "properties": {"Cantidad_Casos": {"bsonType": ["int", "long"], "minimum": 0}},
                }})
            except Exception:  # noqa: BLE001  (validador no soportado: se crea sin él)
                pass
        if docs:
            db[nombre].insert_many(docs)
        conteo[nombre] = len(docs)
    from pymongo import ASCENDING

    db[COL_HECHOS].create_index(
        [("idTiempo", ASCENDING), ("idUbicacion", ASCENDING), ("idTipologia", ASCENDING), ("idAtaque", ASCENDING)],
        name="ix_hechos_dimensiones",
    )
    db[COL_DIM_UBICACION].create_index([("departamento", ASCENDING), ("municipio", ASCENDING)], name="ix_ubicacion")
    db[COL_DIM_TIEMPO].create_index([("anyo", ASCENDING), ("mes", ASCENDING)], name="ix_tiempo")
    print(f"[BD] Esquema en estrella cargado: {conteo}")
    return conteo


# --------------------------------------------------------------------------------------------
# Predicciones guardadas (HU26)
# --------------------------------------------------------------------------------------------
def guardar_predicciones(documentos: list) -> int:
    """Guarda en la colección 'predicciones' los resultados del modelo (historial). Devuelve cuántos."""
    if not documentos:
        return 0
    engine = get_db_engine()
    if engine["type"] == "mongodb":
        engine["db"][COL_PREDICCIONES].insert_many([dict(d) for d in documentos])
    else:
        engine["db"].table(COL_PREDICCIONES).insert_multiple([dict(d) for d in documentos])
    return len(documentos)


def listar_predicciones(limite: int = 200) -> list:
    """Predicciones guardadas, las más recientes primero."""
    engine = get_db_engine()
    if engine["type"] == "mongodb":
        docs = list(engine["db"][COL_PREDICCIONES].find({}, {"_id": 0}).sort("generado_en", -1).limit(limite))
    else:
        docs = sorted(engine["db"].table(COL_PREDICCIONES).all(), key=lambda d: d.get("generado_en", ""), reverse=True)
        docs = docs[:limite]
    return docs


def _consulta_mongo(anio_range=None, meses=None, departamento=None, municipio=None, tipologias=None) -> dict:
    """Filtros del dashboard convertidos en un filtro de MongoDB."""
    query = {}
    if anio_range:
        query["anio"] = {"$gte": int(anio_range[0]), "$lte": int(anio_range[1])}
    if meses:
        query["mes_nombre"] = {"$in": meses}
    if departamento and departamento != "TODOS":
        query["departamento"] = departamento
    if municipio and municipio != "TODOS":
        query["municipio"] = municipio
    if tipologias:
        query["tipologia"] = {"$in": tipologias}
    return query


def _coincide(r: dict, anio_range=None, meses=None, departamento=None, municipio=None, tipologias=None) -> bool:
    """Mismo filtro que _consulta_mongo, para el respaldo con TinyDB."""
    if anio_range and not (anio_range[0] <= r.get("anio", 0) <= anio_range[1]):
        return False
    if meses and r.get("mes_nombre") not in meses:
        return False
    if departamento and departamento != "TODOS" and r.get("departamento") != departamento:
        return False
    if municipio and municipio != "TODOS" and r.get("municipio") != municipio:
        return False
    if tipologias and r.get("tipologia") not in tipologias:
        return False
    return True


def consultar_datos_filtrados(anio_range=None, meses=None, departamento=None, municipio=None, tipologias=None) -> pd.DataFrame:
    """
    Realiza la consulta de datos aplicando los filtros de la historia de usuario HU2.
    """
    engine = get_db_engine()
    filtros = dict(anio_range=anio_range, meses=meses, departamento=departamento, municipio=municipio,
                   tipologias=tipologias)

    if engine["type"] == "mongodb":
        collection = engine["db"][COLLECTION_NAME]
        cursor = collection.find(_consulta_mongo(**filtros), {"_id": 0})
        df = pd.DataFrame(list(cursor))
    else:
        df = pd.DataFrame(engine["db"].search(lambda r: _coincide(r, **filtros)))

    if not df.empty and "fecha" in df.columns:
        df["fecha"] = pd.to_datetime(df["fecha"])

    return df


def agregar_casos(campos: list, **filtros) -> pd.DataFrame:
    """
    Suma los casos agrupados por uno o más campos (por ejemplo ['departamento']).
    En MongoDB la suma se hace en la base con el pipeline de agregación ($match, $group), sin traer
    los 274.840 registros a Python. Columnas del resultado: los campos pedidos y 'cantidad'.
    """
    engine = get_db_engine()
    if engine["type"] == "mongodb":
        pipeline = [{"$match": _consulta_mongo(**filtros)},
                    {"$group": {"_id": {c: f"${c}" for c in campos}, "cantidad": {"$sum": "$cantidad"}}}]
        filas = [{**doc["_id"], "cantidad": doc["cantidad"]} for doc in engine["db"][COLLECTION_NAME].aggregate(pipeline)]
        return pd.DataFrame(filas, columns=[*campos, "cantidad"])
    df = pd.DataFrame(engine["db"].search(lambda r: _coincide(r, **filtros)))
    if df.empty:
        return pd.DataFrame(columns=[*campos, "cantidad"])
    return df.groupby(campos, as_index=False)["cantidad"].sum()


def consultar_pagina(pagina: int, tamanio: int, **filtros):
    """
    Una página del detalle de registros, de la fecha más reciente a la más antigua.
    Devuelve (total de registros que cumplen el filtro, lista de registros de la página).
    En MongoDB usa conteo, orden, salto y límite en la base, sin cargar todo.
    """
    engine = get_db_engine()
    saltar = (pagina - 1) * tamanio
    if engine["type"] == "mongodb":
        col = engine["db"][COLLECTION_NAME]
        consulta = _consulta_mongo(**filtros)
        total = col.count_documents(consulta)
        cursor = (col.find(consulta, {"_id": 0}).sort([("fecha", -1), ("departamento", 1), ("municipio", 1)])
                  .skip(saltar).limit(tamanio))
        return total, list(cursor)
    todos = sorted(engine["db"].search(lambda r: _coincide(r, **filtros)),
                   key=lambda r: (r.get("departamento", ""), r.get("municipio", "")))
    todos.sort(key=lambda r: r.get("fecha", ""), reverse=True)
    return len(todos), todos[saltar:saltar + tamanio]


def obtener_metadatos_estado():
    """Retorna métricas generales para la sección 'Estado de los datos' (HU1)."""
    engine = get_db_engine()
    if engine["type"] == "mongodb":
        col = engine["db"][COLLECTION_NAME]
        total = col.count_documents({})
        if total == 0:
            return 0, "N/A", 0, 0
        
        deptos = len(col.distinct("departamento"))
        tipos = len(col.distinct("tipologia"))
        
        min_doc = col.find_one(sort=[("anio", 1)])
        max_doc = col.find_one(sort=[("anio", -1)])
        rango_fechas = f"{min_doc.get('anio', 'N/A')} - {max_doc.get('anio', 'N/A')}"
        return total, rango_fechas, deptos, tipos
    else:
        db = engine["db"]
        docs = db.all()
        total = len(docs)
        if total == 0:
            return 0, "N/A", 0, 0
        df = pd.DataFrame(docs)
        deptos = df["departamento"].nunique() if "departamento" in df.columns else 0
        tipos = df["tipologia"].nunique() if "tipologia" in df.columns else 0
        min_a = df["anio"].min() if "anio" in df.columns else "N/A"
        max_a = df["anio"].max() if "anio" in df.columns else "N/A"
        return total, f"{min_a} - {max_a}", deptos, tipos