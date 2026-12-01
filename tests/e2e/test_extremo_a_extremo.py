"""
Extremo a extremo (HU30), usabilidad y diseño adaptable (HU29, RNF 7) con Playwright.

Levanta la API (base simulada), el dashboard de Streamlit y un navegador real. Se ejecuta solo si
E2E=1 y Playwright está instalado:

    pip install playwright && playwright install chromium
    E2E=1 python -m pytest tests/e2e -v --no-cov
"""
import os
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd
import pytest
import requests

from conftest import df_historia

pytestmark = pytest.mark.skipif(os.getenv("E2E") != "1", reason="Define E2E=1 para ejecutar las pruebas de extremo a extremo")

RAIZ = Path(__file__).resolve().parents[2]
PUERTO_API, PUERTO_FRONT = 8010, 8610
URL_FRONT = f"http://127.0.0.1:{PUERTO_FRONT}"
EVIDENCIAS = RAIZ / "reports" / "evidencias"
CLAVE = "Clave12345"


def _esperar(url, intentos=60):
    for _ in range(intentos):
        try:
            requests.get(url, timeout=1)
            return
        except requests.RequestException:
            time.sleep(1)
    raise RuntimeError(f"No respondió {url}")


@pytest.fixture(scope="module")
def sistema(tmp_path_factory):
    """API + Streamlit + CSV de prueba. Devuelve el total de casos del CSV."""
    tmp = tmp_path_factory.mktemp("e2e")
    df = df_historia(2016, 2025)
    csv = tmp / "delitos_informaticos.csv"
    pd.DataFrame({"AÑO": df["anio"], "MES": df["mes_nombre"].str.capitalize(), "DIA": 15,
                  "DEPARTAMENTO": df["departamento"], "MUNICIPIO": df["municipio"], "CANTIDAD": df["cantidad"],
                  "ARTICULO": df["tipologia"], "NOMBRE LEGAL": "DELITO"}).to_csv(csv, sep=";", index=False,
                                                                              encoding="latin-1")
    entorno = {**os.environ, "PYTHONPATH": str(RAIZ), "TINYDB_FILE": str(tmp / "delitos_db.json"),
               "CSV_DATOS": str(csv), "API_URL": f"http://127.0.0.1:{PUERTO_API}", "PUERTO_API": str(PUERTO_API),
               "ADMIN_EMAIL": "admin@delitos.com", "ADMIN_PASSWORD": "Admin12345", "SECRET_KEY": "clave-e2e-" * 4,
               "MONGO_URI": "mongodb://127.0.0.1:1/"}  # sin MongoDB: el dashboard usa el respaldo TinyDB
    api = subprocess.Popen([sys.executable, str(RAIZ / "tests" / "e2e" / "servidor_api.py")], env=entorno, cwd=RAIZ)
    front = subprocess.Popen([sys.executable, "-m", "streamlit", "run", str(RAIZ / "frontend" / "app.py"),
                              "--server.port", str(PUERTO_FRONT), "--server.headless", "true",
                              "--browser.gatherUsageStats", "false"], env=entorno, cwd=RAIZ,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        _esperar(f"http://127.0.0.1:{PUERTO_API}/docs")
        _esperar(URL_FRONT)
        token = requests.post(f"http://127.0.0.1:{PUERTO_API}/auth/login",
                              json={"email": "admin@delitos.com", "password": "Admin12345"}).json()["access_token"]
        for rol in ("Analista", "Consultor"):
            requests.post(f"http://127.0.0.1:{PUERTO_API}/usuarios", headers={"Authorization": f"Bearer {token}"},
                          json={"nombre": f"{rol} E2E", "email": f"{rol.lower()}@prueba.com", "password": CLAVE,
                                "rol": rol})
        EVIDENCIAS.mkdir(parents=True, exist_ok=True)
        yield {"total": int(df["cantidad"].sum())}
    finally:
        for p in (front, api):
            p.terminate()


@pytest.fixture(scope="module")
def navegador():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        nav = p.chromium.launch()
        yield nav
        nav.close()


@pytest.fixture
def pagina(navegador):
    contexto = navegador.new_context(viewport={"width": 1280, "height": 800}, accept_downloads=True)
    pg = contexto.new_page()
    pg.set_default_timeout(60000)
    yield pg
    contexto.close()


def entrar(pg, correo, clave):
    pg.goto(URL_FRONT)
    pg.get_by_label("Correo").fill(correo)
    pg.get_by_label("Contraseña").fill(clave)
    pg.get_by_role("button", name="Iniciar sesión").click()
    pg.get_by_text("Cerrar sesión").wait_for()


def sin_errores(pg):
    assert pg.locator('[data-testid="stException"]').count() == 0


def elegir(pg, opcion):
    pg.get_by_text(opcion, exact=True).first.click()
    pg.wait_for_timeout(2500)


@pytest.mark.caso("E2E-01", modulo="Extremo a extremo", puntos=20)
def test_flujo_completo_desde_la_carga_hasta_la_prediccion(sistema, pagina):
    """Administrador carga los datos con el ETL, el analista los consulta, predice y exporta, y el consultor los ve (HU30)"""
    pg = pagina
    # 1. El administrador ejecuta el ETL
    entrar(pg, "admin@delitos.com", "Admin12345")
    elegir(pg, "Ejecutar pipeline ETL de datos")
    pg.get_by_role("button", name="Ejecutar ETL").click()
    pg.get_by_text("ETL finalizado correctamente").wait_for(timeout=120000)
    pg.screenshot(path=str(EVIDENCIAS / "e2e_01_etl.png"))
    pg.get_by_text("Cerrar sesión").click()

    # 2. El analista ve los mismos totales que el CSV
    entrar(pg, "analista@prueba.com", CLAVE)
    pg.get_by_text("Total de Casos Filtrados").first.wait_for()
    esperado = f"{sistema['total']:,}".replace(",", ".")
    pg.get_by_text(esperado).first.wait_for()
    sin_errores(pg)
    pg.screenshot(path=str(EVIDENCIAS / "e2e_02_analista_resumen.png"), full_page=True)

    # 3. Entrena el modelo y obtiene la predicción con intervalo
    elegir(pg, "Entrenar modelo predictivo ML")
    pg.get_by_role("button", name="Entrenar modelo").click()
    pg.get_by_text("Se guardaron").wait_for(timeout=180000)
    pg.get_by_text("Intervalo 80 %").first.wait_for()
    sin_errores(pg)
    pg.screenshot(path=str(EVIDENCIAS / "e2e_03_prediccion.png"), full_page=True)

    # 4. Métricas del modelo
    elegir(pg, "Consultar métricas MAE/RMSE/MAPE")
    pg.get_by_text("RMSE").first.wait_for()
    pg.screenshot(path=str(EVIDENCIAS / "e2e_04_metricas.png"), full_page=True)

    # 5. Exporta el PDF
    elegir(pg, "Exportar reportes PDF / CSV")
    with pg.expect_download() as descarga:
        pg.get_by_role("button", name="Descargar PDF").click()
    ruta = EVIDENCIAS / "e2e_reporte.pdf"
    descarga.value.save_as(str(ruta))
    assert ruta.read_bytes()[:5] == b"%PDF-"
    pg.get_by_text("Cerrar sesión").click()

    # 6. El consultor solo ve sus opciones y las predicciones por departamento
    entrar(pg, "consultor@prueba.com", CLAVE)
    menu = pg.locator('[data-testid="stSidebar"]').inner_text()
    assert "Entrenar modelo" not in menu and "Ejecutar pipeline" not in menu
    elegir(pg, "Consultar predicciones por departamento")
    pg.get_by_text("Tipología más probable en").first.wait_for(timeout=120000)
    sin_errores(pg)
    pg.screenshot(path=str(EVIDENCIAS / "e2e_05_consultor_predicciones.png"), full_page=True)


@pytest.mark.caso("E2E-02", modulo="Usabilidad", puntos=10)
def test_login_con_clave_incorrecta_no_deja_entrar(sistema, pagina):
    """Una contraseña incorrecta muestra el error y no abre el dashboard"""
    pg = pagina
    pg.goto(URL_FRONT)
    pg.get_by_label("Correo").fill("analista@prueba.com")
    pg.get_by_label("Contraseña").fill("incorrecta")
    pg.get_by_role("button", name="Iniciar sesión").click()
    pg.get_by_text("Correo o contraseña incorrectos").wait_for()
    assert pg.get_by_text("Cerrar sesión").count() == 0


@pytest.mark.caso("E2E-03", modulo="Usabilidad", puntos=15)
@pytest.mark.parametrize("ancho, alto", [(1024, 768), (1366, 768), (1920, 1080)])
def test_interfaz_adaptable_sin_desborde_horizontal(sistema, navegador, ancho, alto):
    """Todas las vistas del analista se ven completas, sin desborde horizontal, desde 1024x768 (HU29, RNF 7)"""
    contexto = navegador.new_context(viewport={"width": ancho, "height": alto})
    pg = contexto.new_page()
    pg.set_default_timeout(60000)
    try:
        entrar(pg, "analista@prueba.com", CLAVE)
        for opcion in ("Consultar y filtrar incidentes", "Visualizar mapa de calor",
                       "Entrenar modelo predictivo ML", "Exportar reportes PDF / CSV"):
            elegir(pg, opcion)
            pg.wait_for_timeout(2500)
            sin_errores(pg)
            desborde = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            assert desborde <= 0, f"{opcion} a {ancho}x{alto}: desborde de {desborde}px"
        pg.screenshot(path=str(EVIDENCIAS / f"adaptable_{ancho}x{alto}.png"))
    finally:
        contexto.close()


@pytest.mark.caso("E2E-04", modulo="Usabilidad", puntos=10)
def test_modo_oscuro_funciona_en_el_analista(sistema, pagina):
    """El interruptor de modo oscuro cambia los colores sin errores"""
    pg = pagina
    entrar(pg, "analista@prueba.com", CLAVE)
    fondo_claro = pg.evaluate("getComputedStyle(document.querySelector('[data-testid=stApp]')).backgroundColor")
    pg.get_by_text("Modo oscuro").first.click()
    pg.wait_for_timeout(4000)
    sin_errores(pg)
    fondo_oscuro = pg.evaluate("getComputedStyle(document.querySelector('[data-testid=stApp]')).backgroundColor")
    assert fondo_claro != fondo_oscuro
    pg.screenshot(path=str(EVIDENCIAS / "modo_oscuro.png"))
