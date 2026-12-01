"""Levanta la API con una base simulada (mongomock) para las pruebas de extremo a extremo y de carga."""
import os
import sys

import mongomock
import pymongo
import uvicorn

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path[:0] = [RAIZ, os.path.join(RAIZ, "backend")]

crear_original = mongomock.database.Database.create_collection


def crear_sin_validador(self, nombre, **kwargs):
    kwargs.pop("validator", None)  # mongomock no soporta $jsonSchema
    return crear_original(self, nombre, **kwargs)


mongomock.database.Database.create_collection = crear_sin_validador
pymongo.MongoClient = mongomock.MongoClient

import login  # noqa: E402

if __name__ == "__main__":
    uvicorn.run(login.app, host="127.0.0.1", port=int(os.getenv("PUERTO_API", "8010")), log_level="warning")
