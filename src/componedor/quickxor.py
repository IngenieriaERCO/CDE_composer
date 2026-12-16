"""quickXorHash: el resumen que Microsoft Graph da de cada archivo de SharePoint (`file.hashes.quickXorHash`).

En SharePoint, Graph NO da el SHA-256 de un archivo; da este. Sirve para comprobar que lo que se bajó a la
caché es lo mismo que hay en SharePoint, sin confiar solo en el tamaño.

El algoritmo (el publicado por Microsoft para OneDrive): un registro circular de 160 bits; el byte número k
del archivo se combina (XOR) en la posición de bit (11·k) mod 160, dando la vuelta al pasar del bit 159. Al
final, los 20 bytes del registro (de menor a mayor) con la longitud del archivo (entero de 64 bits, de menor
a mayor) combinada en los 8 últimos, en base64.

Como la posición depende solo de k mod 160, se combinan primero todos los bytes de cada una de las 160
posiciones (numpy, rápido aun con la ortofoto de cientos de MB) y se rotan al final.
"""

import base64

import numpy as np

ANCHO = 160  # bits del registro
SALTO = 11  # bits que avanza cada byte
_MASCARA = (1 << ANCHO) - 1


class QuickXor:
    """Se le dan los datos por trozos (`actualizar`) y al final `resumen()` (base64, como Graph)."""

    def __init__(self) -> None:
        self._columnas = np.zeros(ANCHO, dtype=np.uint8)  # XOR de los bytes con k mod 160 = i
        self._largo = 0

    def actualizar(self, datos: bytes | bytearray | memoryview) -> None:
        a = np.frombuffer(datos, dtype=np.uint8)
        desfase = self._largo % ANCHO
        self._largo += len(a)
        if desfase:
            cabeza = a[:ANCHO - desfase]
            self._columnas[desfase:desfase + len(cabeza)] ^= cabeza
            a = a[len(cabeza):]
        completas = len(a) // ANCHO * ANCHO
        if completas:
            self._columnas ^= np.bitwise_xor.reduce(a[:completas].reshape(-1, ANCHO), axis=0)
        resto = a[completas:]
        self._columnas[:len(resto)] ^= resto

    def resumen(self) -> str:
        registro = 0
        for i, b in enumerate(self._columnas.tolist()):
            if b:
                p = SALTO * i % ANCHO
                registro ^= ((b << p) | (b >> (ANCHO - p))) & _MASCARA
        salida = bytearray(registro.to_bytes(ANCHO // 8, "little"))
        for i, b in enumerate(self._largo.to_bytes(8, "little")):
            salida[ANCHO // 8 - 8 + i] ^= b
        return base64.b64encode(bytes(salida)).decode("ascii")


def quickxor_de_bytes(datos: bytes) -> str:
    q = QuickXor()
    q.actualizar(datos)
    return q.resumen()


def quickxor_de_archivo(ruta, trozo: int = 4 * 1024 * 1024) -> str:
    q = QuickXor()
    with open(ruta, "rb") as f:
        while bloque := f.read(trozo):
            q.actualizar(bloque)
    return q.resumen()
