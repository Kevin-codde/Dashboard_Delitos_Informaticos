"""
Crea los usuarios de prueba (Analista y Consultor) usando la API del backend.

Requisitos: el backend debe estar corriendo (uvicorn login:app --app-dir backend --port 8000).
Uso (desde la raíz del proyecto):
    python scripts/crear_usuarios_demo.py

Variables opcionales: API_URL, ADMIN_EMAIL, ADMIN_PASSWORD.
Si un usuario ya existe, lo deja como está.
"""
import os
import sys

import requests

API_URL = os.getenv("API_URL", "http://localhost:8000")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@delitos.com")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "Admin12345")

USUARIOS = [
    {"nombre": "Analista de prueba", "email": "analista@prueba.com", "password": "Clave12345", "rol": "Analista"},
    {"nombre": "Consultor de prueba", "email": "consultor@prueba.com", "password": "Clave12345", "rol": "Consultor"},
]


def main() -> int:
    try:
        r = requests.post(f"{API_URL}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=10)
    except requests.RequestException as e:
        print(f"No se pudo conectar con el backend en {API_URL}: {e}")
        return 1
    if r.status_code != 200:
        print("El administrador no pudo iniciar sesión: revisa ADMIN_EMAIL / ADMIN_PASSWORD.")
        return 1
    cabeceras = {"Authorization": f"Bearer {r.json()['access_token']}"}

    for u in USUARIOS:
        r = requests.post(f"{API_URL}/usuarios", json=u, headers=cabeceras, timeout=10)
        if r.status_code == 201:
            print(f"Creado: {u['email']} ({u['rol']}) clave {u['password']}")
        elif r.status_code == 409:
            print(f"Ya existía: {u['email']} (no se modificó)")
        else:
            print(f"Error con {u['email']}: {r.status_code} {r.text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
