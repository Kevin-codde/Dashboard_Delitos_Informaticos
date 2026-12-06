# Dashboard de delitos informáticos en Colombia

Tablero de inteligencia de negocios con los datos abiertos de delitos informáticos (Ley 1273 de 2009,
datos.gov.co, conjunto `4v6r-wu98`). Python, Streamlit, Plotly, FastAPI, MongoDB y un modelo predictivo
(Prophet y Random Forest). Proyecto de la Universidad del Valle, Sede Tuluá.

Integrantes: Juan David Gutiérrez Florez (2060104), Kevin Andrés Bejarano (2067678) y Juan José Millan (2266393).

## Cómo está organizado

| Carpeta | Contenido |
|---|---|
| `etl/` | Lee el CSV, lo limpia y lo carga en la base (esquema en estrella). |
| `backend/` | API con FastAPI: inicio de sesión (JWT), roles, datos, predicciones y ETL. |
| `frontend/` | Tablero de Streamlit (pantalla de ingreso y una vista por rol). |
| `ml/` | Modelo predictivo: Prophet, Random Forest y línea base, con validación temporal. |
| `scripts/` | `iniciar.py` (arranque en un paso), `crear_usuarios_demo.py` y `reporte_ci.py`. |
| `tests/` | 98 pruebas: unitarias, integración, funcionales, extremo a extremo, rendimiento, seguridad y usabilidad. |
| `reports/` | Evidencia de la última corrida de pruebas (resultados, cobertura, capturas y rendimiento). |
| `postman/` | Colección para probar la API a mano. |

## Requisitos

- Python 3.11 o superior (probado con 3.13).
- MongoDB Community Server encendido en `localhost:27017`. Los usuarios y las contraseñas se guardan ahí;
  los datos usan TinyDB (`delitos_db.json`) si MongoDB no responde.
- El archivo `data/delitos_informaticos.csv` (viene en el repositorio).
- Un navegador moderno (se probó con Chrome).

## Instalación (Windows, PowerShell, desde la carpeta del proyecto)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend\requirements.txt -r frontend\requirements.txt
```

Si PowerShell bloquea la activación, ejecuta una vez:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Arranque en un paso

```powershell
python scripts\iniciar.py --etl --demo
```

- `--etl` carga el CSV en la base (solo hace falta la primera vez o cuando cambie el archivo).
- `--demo` crea los usuarios de prueba (si ya existen, no los toca).
- Abre `http://localhost:8501`. Para apagar todo, `Ctrl + C` en esa terminal.

Las siguientes veces basta con `python scripts\iniciar.py`.

### Arranque manual (tres terminales)

```powershell
python etl\etl.py                                               # 1. cargar los datos
uvicorn login:app --app-dir backend --port 8000                 # 2. API (terminal aparte)
python scripts\crear_usuarios_demo.py                           # 3. usuarios de prueba (opcional)
streamlit run frontend\app.py                                   # 4. tablero (terminal aparte)
```

## Usuarios

| Rol | Correo | Contraseña |
|---|---|---|
| Administrador | `admin@delitos.com` | `Admin12345` |
| Analista | `analista@prueba.com` | `Clave12345` |
| Consultor | `consultor@prueba.com` | `Clave12345` |

El administrador se crea solo la primera vez que arranca la API. Los otros dos los crea `--demo`
(o el propio administrador desde la opción *Gestionar usuarios y roles*). **Cambia estas claves antes de
desplegar** y define `SECRET_KEY`, `ADMIN_EMAIL` y `ADMIN_PASSWORD`.

## Qué puede hacer cada rol

- **Administrador:** gestionar usuarios y roles; ejecutar el ETL.
- **Analista:** consultar y filtrar (años, meses, departamento con código DANE, municipio y tipología) en seis
  pestañas (Resumen, Territorio, Tendencias, Comparar departamentos, Detalle de registros y Estado de los
  datos); mapa de calor; entrenar el modelo; consultar MAE, RMSE y MAPE; exportar PDF y CSV; modo oscuro.
- **Consultor:** resumen ejecutivo; predicciones por departamento; tableros de Power BI; exportar PDF y CSV.

El manual completo, con capturas, está en el documento *Manual de usuario* de la entrega.

## Variables de entorno (opcionales)

| Variable | Para qué sirve | Valor por defecto |
|---|---|---|
| `MONGO_URI` | Dirección de MongoDB | `mongodb://localhost:27017` |
| `SECRET_KEY` | Clave con la que se firman las sesiones (JWT) | una de ejemplo: **cámbiala** |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Administrador inicial | `admin@delitos.com` / `Admin12345` |
| `API_URL` | Dónde encuentra el tablero a la API | `http://localhost:8000` |
| `CSV_DATOS` | Ruta del CSV, si está en otra carpeta | `data/delitos_informaticos.csv` |
| `POWERBI_URL`, `POWERBI_URL_OSCURO` | Enlaces de los reportes de Power BI | los de `frontend/config.py` |

## Pruebas

```powershell
pip install -r requirements-dev.txt
pytest                      # 98 pruebas con cobertura (usa MongoDB si está encendido; si no, mongomock)
```

Las pruebas de navegador y de carga son opcionales:

```powershell
pip install playwright locust
playwright install chromium
pytest tests\e2e
```

Para la prueba de carga, con la API encendida (`python scripts\iniciar.py --demo` en otra terminal):

```powershell
locust -f tests\rendimiento\locustfile.py --host http://localhost:8000 --headless -u 20 -r 5 -t 60s
```

Para exigir MongoDB real (sin simulación), define `EXIGIR_MONGO_REAL=1` antes de `pytest`.
El flujo de GitHub Actions (`.github/workflows/ci.yml`) corre las pruebas con MongoDB 7.0 de verdad.

## Datos y límites que conviene conocer

- Fuente: 274.840 registros que suman 280.336 casos, de 2006 al 31/08/2026. Los totales son sumas de
  `CANTIDAD`, no conteos de filas.
- 2026 está incompleto (hasta agosto): el modelo lo excluye del entrenamiento y la pantalla lo avisa.
- La fuente trae el departamento y el municipio por nombre, no el código DANE del municipio; el código
  que se muestra es el del departamento.
- Con series anuales cortas, la línea base (repetir el último año) tiene menos error que Prophet y
  Random Forest; el tablero lo informa en *Métricas*.
- Los reportes de Power BI se muestran incrustados (enlaces públicos de *Publicar en la web*).



## Link del video
https://youtu.be/5W5n-zZOLe4
