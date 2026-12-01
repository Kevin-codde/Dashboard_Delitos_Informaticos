"""Pruebas unitarias del ETL (limpieza) y de los códigos DANE."""
import pandas as pd
import pytest

from backend.dane import codigo_departamento
from etl import etl


@pytest.mark.caso("UN-12", modulo="ETL", puntos=5)
@pytest.mark.parametrize("valor, esperado", [("Mayo", 5), ("mayo", 5), ("May", 5), ("08", 8), ("Agos", 8)])
def test_conversion_de_meses(valor, esperado):
    """'Mayo', 'mayo' y 'May' se convierten en 5 (HU4)"""
    assert etl.parsear_mes_a_numero(valor) == esperado


@pytest.mark.caso("UN-13", modulo="ETL", puntos=5)
def test_mes_invalido_queda_vacio():
    """Un mes inválido no se convierte en un número"""
    assert etl.parsear_mes_a_numero("Octubrr") is None
    assert etl.parsear_mes_a_numero("13") is None


@pytest.mark.caso("UN-14", modulo="ETL", puntos=5)
def test_normalizacion_de_textos():
    """'Bogotá ' se convierte en 'BOGOTA' y un texto vacío en 'NO REPORTADO'"""
    assert etl.normalizar_texto("  Bogotá ") == "BOGOTA"
    assert etl.normalizar_texto("Nariño") == "NARINO"
    assert etl.normalizar_texto(None) == "NO REPORTADO"


@pytest.mark.caso("UN-15", modulo="ETL", puntos=10)
def test_etl_descarta_registros_invalidos(tmp_path, monkeypatch):
    """El ETL descarta fechas, meses y cantidades inválidos, calcula el código DANE e informa cuántos descartó (HU3, HU4)"""
    csv = tmp_path / "datos.csv"
    csv.write_text(
        "AÑO;MES;DIA;DEPARTAMENTO;MUNICIPIO;CANTIDAD;ARTICULO;NOMBRE LEGAL\n"
        "2024;Mayo;31;ANTIOQUIA;MEDELLIN;2;269I;FRAUDE\n"
        "2024;Octubrr;10;ANTIOQUIA;MEDELLIN;1;269I;FRAUDE\n"
        "2024;Mayo;15;BOGOTA D.C.;BOGOTA D.C.;0;269A;HACKING\n"
        "2024;Junio;20;VALLE DEL CAUCA;CALI;3;269G;PHISHING\n",
        encoding="latin-1",  # como el archivo original de datos.gov.co
    )
    cargado = {}
    monkeypatch.setattr(etl, "cargar_datos_nosql", lambda df: cargado.setdefault("df", df))
    etl.inspeccionar_y_limpiar_csv(str(csv))
    df = cargado["df"]
    assert len(df) == 2                                  # sin mes inválido y sin cantidad 0
    assert set(df["codigo_dane_depto"]) == {"05", "76"}
    assert df["cantidad"].sum() == 5


@pytest.mark.caso("UN-16", modulo="ETL", puntos=5)
@pytest.mark.parametrize("nombre, codigo", [
    ("ANTIOQUIA", "05"), ("BOGOTA D.C.", "11"), ("SAN ANDRES ISLAS", "88"), ("VALLE DEL CAUCA", "76"),
    ("Nariño", "52"), ("DEPARTAMENTO INVENTADO", "00"),
])
def test_codigos_dane_de_departamento(nombre, codigo):
    """Cada departamento recibe su código DANE de 2 dígitos y los desconocidos reciben '00' (RNF 14)"""
    assert codigo_departamento(nombre) == codigo
