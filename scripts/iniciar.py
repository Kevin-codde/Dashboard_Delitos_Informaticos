"""
Inicia todo el sistema con un solo comando (API + tablero) y lo apaga con Ctrl+C.

Uso, desde la raíz del proyecto y con el entorno virtual activo:
    python scripts/iniciar.py            # inicia la API y el tablero
    python scripts/iniciar.py --demo     # además crea los usuarios de prueba (Analista y Consultor)
    python scripts/iniciar.py --etl      # antes de iniciar, carga el CSV a la base (ejecuta el ETL)

Antes de usarlo: MongoDB encendido y el archivo delitos_informaticos.csv en la carpeta data/.
Variables opcionales: PUERTO_API (8000), PUERTO_WEB (8501), API_URL, MONGO_URI, SECRET_KEY,
ADMIN_EMAIL y ADMIN_PASSWORD.
"""
import argparse
import os
import subprocess
import sys
import time

import requests

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PUERTO_API = int(os.getenv("PUERTO_API", "8000"))
PUERTO_WEB = int(os.getenv("PUERTO_WEB", "8501"))


def _entorno() -> dict:
    env = {**os.environ}
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [RAIZ, os.path.join(RAIZ, "backend"), env.get("PYTHONPATH", "")]))
    env.setdefault("API_URL", f"http://localhost:{PUERTO_API}")
    return env


def _esperar_api(proceso: subprocess.Popen, segundos: int = 40) -> bool:
    limite = time.time() + segundos
    while time.time() < limite:
        if proceso.poll() is not None:
            return False
        try:
            if requests.get(f"http://localhost:{PUERTO_API}/docs", timeout=2).status_code == 200:
                return True
        except requests.RequestException:
            pass
        time.sleep(0.5)
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description="Inicia la API y el tablero de delitos informáticos.")
    ap.add_argument("--demo", action="store_true", help="crea los usuarios de prueba (Analista y Consultor)")
    ap.add_argument("--etl", action="store_true", help="ejecuta el ETL antes de iniciar")
    ap.add_argument("--sin-navegador", action="store_true", help="no abre el navegador automáticamente")
    args = ap.parse_args()
    env = _entorno()

    if args.etl:
        print("Ejecutando el ETL (puede tardar unos segundos)...")
        if subprocess.call([sys.executable, os.path.join(RAIZ, "etl", "etl.py")], cwd=RAIZ, env=env) != 0:
            print("El ETL falló: revisa que el CSV esté en data/delitos_informaticos.csv.")
            return 1

    print(f"Iniciando la API en el puerto {PUERTO_API}...")
    api = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "login:app", "--app-dir", os.path.join(RAIZ, "backend"),
         "--port", str(PUERTO_API), "--log-level", "warning"],
        cwd=RAIZ, env=env,
    )
    web = None
    try:
        if not _esperar_api(api):
            print("La API no arrancó. Causa más común: MongoDB apagado (los usuarios se guardan ahí).")
            return 1
        print("API lista.")
        if args.demo:
            subprocess.call([sys.executable, os.path.join(RAIZ, "scripts", "crear_usuarios_demo.py")], cwd=RAIZ, env=env)

        print(f"Iniciando el tablero en http://localhost:{PUERTO_WEB} (Ctrl+C para apagar todo)...")
        comando = [sys.executable, "-m", "streamlit", "run", os.path.join(RAIZ, "frontend", "app.py"),
                   "--server.port", str(PUERTO_WEB)]
        if args.sin_navegador:
            comando += ["--server.headless", "true"]
        web = subprocess.Popen(comando, cwd=RAIZ, env=env)
        while web.poll() is None and api.poll() is None:
            time.sleep(1)
        if api.poll() is not None:
            print("La API se detuvo de forma inesperada.")
            return 1
        return web.returncode or 0
    except KeyboardInterrupt:
        print("\nApagando...")
        return 0
    finally:
        for p in (web, api):
            if p is not None and p.poll() is None:
                p.terminate()
        for p in (web, api):
            if p is not None:
                try:
                    p.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    p.kill()


if __name__ == "__main__":
    sys.exit(main())
