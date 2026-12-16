"""quickXorHash (quickxor.py) comparado con una transcripción literal del algoritmo publicado por Microsoft
(la versión C# de OneDrive, celda por celda), escrita aparte aquí. Datos sintéticos."""

import base64
import random

import pytest

from componedor.quickxor import QuickXor, quickxor_de_archivo, quickxor_de_bytes


def _referencia(datos: bytes) -> str:
    """La implementación de Microsoft (QuickXorHash.cs), paso por paso: 3 celdas de 64 bits (la última
    usa 32), el byte en el desplazamiento actual, saltos de 11 bits, y la longitud al final."""
    ancho, salto, bits_ultima = 160, 11, 32
    celdas = [0, 0, 0]
    mascara = (1 << 64) - 1
    indice, desplazamiento = 0, 0
    for b in datos:
        es_ultima = indice == len(celdas) - 1
        bits_celda = bits_ultima if es_ultima else 64
        if desplazamiento <= bits_celda - 8:
            celdas[indice] = (celdas[indice] ^ (b << desplazamiento)) & mascara
        else:
            siguiente = 0 if es_ultima else indice + 1
            bajo = bits_celda - desplazamiento
            celdas[indice] = (celdas[indice] ^ (b << desplazamiento)) & mascara
            celdas[siguiente] = (celdas[siguiente] ^ (b >> bajo)) & mascara
        desplazamiento += salto
        while desplazamiento >= bits_celda:
            indice = 0 if es_ultima else indice + 1
            desplazamiento -= bits_celda
            es_ultima = indice == len(celdas) - 1
            bits_celda = bits_ultima if es_ultima else 64
    salida = bytearray(20)
    salida[0:8] = celdas[0].to_bytes(8, "little")
    salida[8:16] = celdas[1].to_bytes(8, "little")
    salida[16:20] = celdas[2].to_bytes(8, "little")[:4]
    for i, b in enumerate(len(datos).to_bytes(8, "little")):
        salida[ancho // 8 - 8 + i] ^= b
    return base64.b64encode(bytes(salida)).decode("ascii")


def _datos(n: int, semilla: int = 7) -> bytes:
    return random.Random(semilla).randbytes(n)


def test_archivo_vacio_da_el_valor_conocido():
    assert quickxor_de_bytes(b"") == "AAAAAAAAAAAAAAAAAAAAAAAAAAA="
    assert _referencia(b"") == "AAAAAAAAAAAAAAAAAAAAAAAAAAA="


@pytest.mark.parametrize("n", [1, 2, 7, 8, 19, 20, 21, 159, 160, 161, 319, 320, 321, 1000, 4096, 65537])
def test_coincide_con_la_referencia(n):
    datos = _datos(n, n)
    assert quickxor_de_bytes(datos) == _referencia(datos)


def test_un_mega_pseudoaleatorio():
    datos = _datos(1024 * 1024, 2026)
    assert quickxor_de_bytes(datos) == _referencia(datos)


@pytest.mark.parametrize("cortes", [[1], [3, 157], [160], [161, 1], [7] * 40, [1000, 1, 159, 2]])
def test_por_trozos_da_lo_mismo(cortes):
    datos = _datos(5000, 11)
    q, i = QuickXor(), 0
    for c in cortes:
        q.actualizar(datos[i:i + c])
        i += c
    q.actualizar(datos[i:])
    assert q.resumen() == quickxor_de_bytes(datos) == _referencia(datos)


def test_un_byte_distinto_cambia_el_resumen():
    datos = bytearray(_datos(3000, 5))
    antes = quickxor_de_bytes(bytes(datos))
    datos[1234] ^= 1
    assert quickxor_de_bytes(bytes(datos)) != antes


def test_de_archivo(tmp_path):
    datos = _datos(300000, 9)
    ruta = tmp_path / "bloque.dxf"
    ruta.write_bytes(datos)
    assert quickxor_de_archivo(ruta, trozo=1000) == _referencia(datos)
