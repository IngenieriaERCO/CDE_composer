"""Lo máximo que se acepta al ELEGIR una imagen de localización nueva (de este equipo o de SharePoint): 25 MB y
50 megapíxeles. Un plano guardado que ya tenga una más grande se sigue abriendo y componiendo."""

MAXIMO_BYTES = 25 * 1024 * 1024
MAXIMO_PIXELES = 50_000_000


def _coma(v: float) -> str:
    return f"{v:.1f}".replace(".", ",")


def demasiado_grande(nombre: str, tamano: int) -> str:
    return (f"«{nombre}» pesa {_coma(tamano / (1024 * 1024))} MB: la imagen de localización puede pesar hasta 25 MB. "
            f"Expórtela de QGIS con menos resolución.")


def demasiados_pixeles(nombre: str, px: tuple[int, int]) -> str:
    return (f"«{nombre}» tiene {px[0]} × {px[1]} px ({_coma(px[0] * px[1] / 1e6)} megapíxeles): la imagen de "
            f"localización puede tener hasta 50. Expórtela de QGIS con menos resolución.")


def pixeles(datos: bytes) -> tuple[int, int] | None:
    """(ancho, alto) leídos del encabezado del PNG o del JPG, sin descomprimir la imagen; None si no se hallan."""
    if datos[:8] == b"\x89PNG\r\n\x1a\n" and datos[12:16] == b"IHDR" and len(datos) >= 24:
        return int.from_bytes(datos[16:20], "big"), int.from_bytes(datos[20:24], "big")
    if datos[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 <= len(datos):  # los segmentos del JPG, hasta el del tamaño (SOF)
        if datos[i] != 0xFF:
            return None
        marca = datos[i + 1]
        if marca == 0xFF:  # relleno
            i += 1
        elif 0xC0 <= marca <= 0xCF and marca not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(datos[i + 7:i + 9], "big"), int.from_bytes(datos[i + 5:i + 7], "big")
        elif marca == 0x01 or 0xD0 <= marca <= 0xD7:  # sin contenido
            i += 2
        else:
            i += 2 + int.from_bytes(datos[i + 2:i + 4], "big")
    return None


def revisar(nombre: str, datos: bytes) -> None:
    """ValueError si es demasiado grande para una imagen nueva."""
    if len(datos) > MAXIMO_BYTES:
        raise ValueError(demasiado_grande(nombre, len(datos)))
    px = pixeles(datos)
    if px is not None and px[0] * px[1] > MAXIMO_PIXELES:
        raise ValueError(demasiados_pixeles(nombre, px))
