"""API con ~20.000 registros en una base simulada (mongomock), para medir con Locust sin depender de MongoDB."""
import os
import sys

import mongomock
import pandas as pd
import pymongo
import uvicorn

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path[:0] = [RAIZ, os.path.join(RAIZ, "backend"), os.path.join(RAIZ, "tests")]

crear_original = mongomock.database.Database.create_collection
mongomock.database.Database.create_collection = lambda self, n, **k: crear_original(self, n, **{x: v for x, v in k.items() if x != "validator"})
pymongo.MongoClient = mongomock.MongoClient

import backend.db as db  # noqa: E402
from conftest import df_historia  # noqa: E402

cliente = mongomock.MongoClient()
motor = {"type": "mongodb", "client": cliente, "db": cliente["bi_delitos_carga"]}
db.get_db_engine = lambda: motor
db.cargar_datos_nosql(pd.concat([df_historia()] * 28, ignore_index=True))

import login  # noqa: E402

# Usuarios que usa locustfile.py (el administrador inicial lo crea inicializar_bd)
login.inicializar_bd()
for _rol, _correo in (("Analista", "analista@prueba.com"), ("Consultor", "consultor@prueba.com")):
    try:
        login.repo.crear(login._nuevo_documento(f"Usuario {_rol}", _correo, "Clave12345", _rol))
    except Exception:  # noqa: BLE001  (ya existe)
        pass

if __name__ == "__main__":
    uvicorn.run(login.app, host="127.0.0.1", port=int(os.getenv("PUERTO_API", "8020")), log_level="warning")
