"""
Códigos DANE de los departamentos de Colombia (División Político-Administrativa, DIVIPOLA).

El conjunto de datos abiertos trae el nombre del departamento y del municipio, pero no sus códigos.
Aquí se asigna el código de departamento (2 dígitos) a partir del nombre normalizado que deja el ETL.
El código del municipio (5 dígitos) no viene en la fuente y no se inventa: queda sin valor.
"""
import re
import unicodedata

CODIGO_DANE_DEPARTAMENTO = {
    "ANTIOQUIA": "05", "ATLANTICO": "08", "BOGOTA D.C.": "11", "BOLIVAR": "13", "BOYACA": "15",
    "CALDAS": "17", "CAQUETA": "18", "CAUCA": "19", "CESAR": "20", "CORDOBA": "23",
    "CUNDINAMARCA": "25", "CHOCO": "27", "HUILA": "41", "LA GUAJIRA": "44", "MAGDALENA": "47",
    "META": "50", "NARINO": "52", "NORTE DE SANTANDER": "54", "QUINDIO": "63", "RISARALDA": "66",
    "SANTANDER": "68", "SUCRE": "70", "TOLIMA": "73", "VALLE DEL CAUCA": "76", "ARAUCA": "81",
    "CASANARE": "85", "PUTUMAYO": "86", "SAN ANDRES ISLAS": "88", "AMAZONAS": "91",
    "GUAINIA": "94", "GUAVIARE": "95", "VAUPES": "97", "VICHADA": "99",
}

SIN_CODIGO = "00"


def _normalizar(nombre: str) -> str:
    texto = unicodedata.normalize("NFKD", str(nombre)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", texto).strip().upper()


def codigo_departamento(nombre: str) -> str:
    """Código DANE de 2 dígitos del departamento ('00' si el nombre no se reconoce)."""
    n = _normalizar(nombre)
    if n in CODIGO_DANE_DEPARTAMENTO:
        return CODIGO_DANE_DEPARTAMENTO[n]
    if n.startswith("ARCHIPIELAGO DE SAN ANDRES") or n.startswith("SAN ANDRES"):
        return "88"
    if n.startswith("BOGOTA"):
        return "11"
    return SIN_CODIGO


def departamento_valido(nombre: str) -> bool:
    """True si el nombre corresponde a un departamento con código DANE conocido."""
    return codigo_departamento(nombre) != SIN_CODIGO