"""Integración: ETL → MongoDB (esquema en estrella) → API de datos y predicciones, con control de acceso."""
import pytest

from conftest import df_historia


# ----------------------------------------------------------------------------- base de datos (HU5)

@pytest.mark.caso("IN-01", modulo="Base de datos", puntos=10)
def test_carga_crea_el_esquema_en_estrella(bd_cargada):
    """Tras la carga existen los hechos y las cuatro dimensiones, y los hechos suman los mismos casos (HU5)"""
    db, df = bd_cargada
    motor = db.get_db_engine()["db"]
    for coleccion in (db.COL_HECHOS, db.COL_DIM_TIEMPO, db.COL_DIM_UBICACION, db.COL_DIM_TIPOLOGIA,
                      db.COL_DIM_ATAQUE):
        assert motor[coleccion].count_documents({}) > 0, coleccion
    suma = sum(h["Cantidad_Casos"] for h in motor[db.COL_HECHOS].find())
    assert suma == df["cantidad"].sum()


@pytest.mark.caso("IN-02", modulo="Base de datos", puntos=10)
def test_hechos_apuntan_a_dimensiones_existentes(bd_cargada):
    """Cada identificador de los hechos existe en su dimensión (integridad referencial)"""
    db, _ = bd_cargada
    motor = db.get_db_engine()["db"]
    ids = {
        "idTiempo": {d["idTiempo"] for d in motor[db.COL_DIM_TIEMPO].find()},
        "idUbicacion": {d["idUbicacion"] for d in motor[db.COL_DIM_UBICACION].find()},
        "idTipologia": {d["idTipologia"] for d in motor[db.COL_DIM_TIPOLOGIA].find()},
        "idAtaque": {d["idAtaque"] for d in motor[db.COL_DIM_ATAQUE].find()},
    }
    for hecho in motor[db.COL_HECHOS].find():
        for campo, validos in ids.items():
            assert hecho[campo] in validos


@pytest.mark.caso("IN-03", modulo="Base de datos", puntos=5)
def test_cargar_dos_veces_no_duplica_datos(bd_cargada):
    """Ejecutar la carga dos veces deja los mismos registros (idempotencia)"""
    db, df = bd_cargada
    motor = db.get_db_engine()["db"]
    antes = (motor[db.COLECCION_NAME if hasattr(db, "COLECCION_NAME") else db.COLLECTION_NAME].count_documents({}),
             motor[db.COL_HECHOS].count_documents({}))
    db.cargar_datos_nosql(df)
    despues = (motor[db.COLLECTION_NAME].count_documents({}), motor[db.COL_HECHOS].count_documents({}))
    assert antes == despues == (len(df), antes[1])


@pytest.mark.caso("IN-04", modulo="Base de datos", puntos=5)
def test_dimension_ubicacion_lleva_el_codigo_dane(bd_cargada):
    """La dimensión de ubicación guarda el código DANE del departamento (el del municipio no viene en la fuente)"""
    db, _ = bd_cargada
    por_depto = {u["departamento"]: u["codDepartamento"]
                 for u in db.get_db_engine()["db"][db.COL_DIM_UBICACION].find()}
    assert por_depto == {"ANTIOQUIA": "05", "VALLE DEL CAUCA": "76"}


@pytest.mark.caso("IN-05", modulo="Base de datos", puntos=5)
def test_predicciones_se_guardan_y_se_listan(bd_demo):
    """Las predicciones guardadas se pueden listar, las más recientes primero (HU26)"""
    bd_demo.guardar_predicciones([{"tipologia": "269I", "generado_en": "2026-01-01T00:00:00"}])
    bd_demo.guardar_predicciones([{"tipologia": "269A", "generado_en": "2026-02-01T00:00:00"}])
    assert [p["tipologia"] for p in bd_demo.listar_predicciones()] == ["269A", "269I"]


# ----------------------------------------------------------------------------- API de datos (HU6, HU18)

@pytest.mark.caso("IN-06", modulo="API de datos", puntos=10)
def test_incidentes_paginados_y_con_el_mismo_total_que_la_base(cliente, cabeceras, bd_cargada):
    """El servicio /incidentes pagina el detalle y su total coincide con la base (HU6, HU18)"""
    _, df = bd_cargada
    r = cliente.get("/incidentes?tamanio=100&pagina=2", headers=cabeceras["Analista"])
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["total"] == len(df) and cuerpo["pagina"] == 2 and len(cuerpo["registros"]) == 100
    assert cuerpo["paginas"] == -(-len(df) // 100)
    assert cuerpo["registros"][0]["fecha"] >= cuerpo["registros"][-1]["fecha"]  # más recientes primero


@pytest.mark.caso("IN-07", modulo="API de datos", puntos=10)
def test_filtro_por_codigo_dane_de_departamento(cliente, cabeceras, bd_cargada):
    """Filtrar por código DANE '76' deja solo los registros del Valle del Cauca (HU7)"""
    _, df = bd_cargada
    r = cliente.get("/incidentes?codigo_dane=76&tamanio=500", headers=cabeceras["Analista"]).json()
    assert r["total"] == (df["departamento"] == "VALLE DEL CAUCA").sum()
    assert {x["departamento"] for x in r["registros"]} == {"VALLE DEL CAUCA"}
    vacio = cliente.get("/incidentes?codigo_dane=99", headers=cabeceras["Analista"]).json()
    assert vacio["total"] == 0 and vacio["registros"] == []


@pytest.mark.caso("IN-08", modulo="API de datos", puntos=5)
def test_indicadores_coinciden_con_la_suma_directa(cliente, cabeceras, bd_cargada):
    """El total de casos y el departamento más afectado coinciden con el cálculo directo (HU9)"""
    _, df = bd_cargada
    r = cliente.get("/indicadores?anio_min=2020&anio_max=2025", headers=cabeceras["Consultor"]).json()
    sub = df[(df["anio"] >= 2020) & (df["anio"] <= 2025)]
    assert r["casos"] == sub["cantidad"].sum()
    assert r["departamento_top"]["nombre"] == sub.groupby("departamento")["cantidad"].sum().idxmax()


@pytest.mark.caso("IN-09", modulo="API de datos", puntos=5)
def test_comparacion_de_dos_departamentos(cliente, cabeceras, bd_cargada):
    """El servicio /comparacion devuelve las métricas de los dos departamentos y su diferencia (HU17)"""
    _, df = bd_cargada
    r = cliente.get("/comparacion?departamento_a=ANTIOQUIA&departamento_b=VALLE DEL CAUCA",
                    headers=cabeceras["Analista"]).json()
    a = df[df["departamento"] == "ANTIOQUIA"]["cantidad"].sum()
    b = df[df["departamento"] == "VALLE DEL CAUCA"]["cantidad"].sum()
    assert (r["a"]["casos"], r["b"]["casos"], r["diferencia_casos"]) == (a, b, a - b)


# ----------------------------------------------------------------------------- predicción (HU24, HU26)

@pytest.mark.caso("IN-10", modulo="API de predicción", puntos=10)
def test_reentrenar_responde_y_guarda_el_resultado(cliente, cabeceras, bd_cargada):
    """El servicio de reentrenamiento devuelve métricas, intervalos y alertas, y guarda el historial (HU24, HU26)"""
    r = cliente.post("/modelo/reentrenar", headers=cabeceras["Analista"])
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["entrenado"] and cuerpo["anio_proyectado"] == 2026
    assert {"mae", "rmse", "mape", "metricas_por_modelo", "alertas", "predicciones"} <= set(cuerpo)
    assert all(p["limite_inferior"] <= p["casos_estimados_siguiente_anio"] <= p["limite_superior"]
               for p in cuerpo["predicciones"])
    guardadas = cliente.get("/predicciones", headers=cabeceras["Consultor"]).json()
    assert len(guardadas) == cuerpo["guardadas"] == len(cuerpo["predicciones"])


@pytest.mark.caso("IN-11", modulo="API de predicción", puntos=5)
def test_prediccion_por_departamento_responde_un_ataque_por_departamento(cliente, cabeceras, bd_cargada):
    """El servicio devuelve una tipología más probable por cada departamento (HU21)"""
    r = cliente.get("/predicciones/departamentos", headers=cabeceras["Consultor"]).json()
    assert sorted(x["departamento"] for x in r) == ["ANTIOQUIA", "VALLE DEL CAUCA"]


# ----------------------------------------------------------------------------- control de acceso (RNF 5)

RUTAS_NUEVAS = ["/incidentes", "/indicadores", "/comparacion?departamento_a=A&departamento_b=B",
                "/predicciones", "/predicciones/departamentos"]


@pytest.mark.caso("SG-01", modulo="Seguridad", puntos=10)
@pytest.mark.parametrize("ruta", RUTAS_NUEVAS)
def test_servicios_de_datos_exigen_iniciar_sesion(cliente, ruta):
    """Sin token, cada servicio de datos responde 401"""
    assert cliente.get(ruta).status_code == 401


@pytest.mark.caso("SG-02", modulo="Seguridad", puntos=10)
def test_consultor_no_accede_al_detalle_ni_a_la_comparacion(cliente, cabeceras):
    """El consultor recibe 403 en el detalle de registros y en la comparación (solo resumen)"""
    assert cliente.get("/incidentes", headers=cabeceras["Consultor"]).status_code == 403
    assert cliente.get("/comparacion?departamento_a=A&departamento_b=B",
                       headers=cabeceras["Consultor"]).status_code == 403


@pytest.mark.caso("SG-03", modulo="Seguridad", puntos=5)
def test_administrador_no_consulta_datos_de_negocio(cliente, cabeceras):
    """El administrador (gestión y pipeline) recibe 403 en el detalle de incidentes, según la matriz de roles"""
    assert cliente.get("/incidentes", headers=cabeceras["Administrador"]).status_code == 403
