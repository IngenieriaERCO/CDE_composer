"""Un DXF por bloque («Agregar bloque»): la carpeta de bloques y la caja completa del dibujo.

Cada DXF de `carpeta_bloques` (componedor.json) es UN dibujo suelto en el Model Space y entra
entero en la hoja. Por dentro es una zona del tamaño de todo el dibujo, así que el resto (vista
previa, exportar, plano.json) es el de las zonas.

- `BibliotecaBloques`: solo se abren archivos .dxf de esa carpeta o de sus subcarpetas (y de las
  raíces `extras`: la carpeta local de lo bajado de SharePoint, sharepoint_local.py). El editor no
  manda rutas: al abrir un plano pide el bloque por su SHA-256 y aquí se busca, primero en la
  carpeta de bloques y luego en las extras.
- `caja_con_tinta`: la caja que da el trabajador estima los textos (dependen de la fuente) y un
  texto largo puede salirse de ella. Se mira lo dibujado de verdad en una vista previa con más
  campo (`vista_ampliada`), que trae el texto real, y la caja crece hasta cubrirlo.
- `zona_completa`: esa caja con holgura (5 % por borde): en el PDF un texto largo llega algo más
  lejos que en la vista previa.
- `avisos_de_caja`: algo suelto muy lejos del dibujo (la caja saldría enorme) y lo que está en
  capas apagadas o congeladas (no se dibuja).
"""

import hashlib
import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pymupdf

from componedor.dialogo_dxf import validar_dxf

CAMPO = 0.6  # campo alrededor de la caja para ver la tinta, del lado mayor
MAX_AMPLIACIONES = 3
# Por cada borde, del lado mayor de la caja. En el PDF un texto largo puede llegar más lejos que en
# la vista previa (medido: 4,2 % en un renglón de 96 letras). Al componer se recorta al dibujo.
HOLGURA = 0.05
HOLGURAS = (HOLGURA, 0.03, 0.01, 0.003)  # de más a menos, si con la mayor no cabe a su escala
LEJOS = 10  # la caja entera mide más de esto por el grupo principal: hay algo suelto lejos
CIFRAS = 9
MAX_CARPETA = 30


class BloqueInvalido(ValueError):
    """El archivo elegido no se puede usar como bloque (mensaje en español)."""


class BibliotecaBloques:
    def __init__(self, carpeta: Path | str, extras: tuple[tuple[Path | str, str], ...] = ()):
        """`extras`: (raíz, prefijo) de solo lectura después de la carpeta; el prefijo va delante del
        nombre de la carpeta de paquetes (con "sharepoint", igual que la subcarpeta vieja)."""
        self.carpeta = Path(carpeta).resolve()
        self.extras = tuple((Path(r).resolve(), prefijo) for r, prefijo in extras)
        self._huellas: dict[Path, tuple[tuple[int, int], str]] = {}  # ruta → (firma, sha256)

    def _raiz(self, ruta: Path) -> tuple[Path, str | None] | None:
        """(raíz, prefijo) de la ruta: la carpeta (prefijo None) o una extra; None si no es de ninguna."""
        if ruta.is_relative_to(self.carpeta):
            return self.carpeta, None
        for raiz, prefijo in self.extras:
            if ruta.is_relative_to(raiz):
                return raiz, prefijo
        return None

    def validar(self, ruta: Path | str) -> Path:
        """La ruta (absoluta) de un .dxf de la carpeta o de una subcarpeta (o de una raíz extra).
        DxfInvalido o BloqueInvalido si no."""
        ruta = validar_dxf(ruta)
        if self._raiz(ruta) is None:
            raise BloqueInvalido(f"«{ruta.name}» está fuera de la carpeta de bloques: elija un "
                                 f"archivo de «{self.carpeta}» o de sus subcarpetas (o cópielo "
                                 f"ahí).")
        return ruta

    def nombre_carpeta(self, ruta: Path) -> str:
        """Nombre (sin extensión) para la carpeta de sus paquetes: con la subcarpeta, para que
        dos archivos iguales en subcarpetas distintas no compartan paquetes. Corto: en Windows
        la ruta entera del paquete (mientras se prepara) no puede pasar de 260 letras. Uno de una
        raíz extra lleva su prefijo («sharepoint__P», como los de la subcarpeta vieja)."""
        hallada = self._raiz(ruta)
        if hallada is None:
            raise ValueError(f"{ruta!s} no está en la carpeta de bloques")
        raiz, prefijo = hallada
        partes = ruta.relative_to(raiz).with_suffix("").parts
        nombre = "__".join(((prefijo,) if prefijo else ()) + partes)
        if len(nombre) <= MAX_CARPETA:
            return nombre
        huella = hashlib.sha1(nombre.lower().encode("utf-8")).hexdigest()[:6]
        return f"{nombre[:MAX_CARPETA - 7]}_{huella}"

    def sha256(self, ruta: Path) -> str:
        estado = ruta.stat()
        firma = (estado.st_size, estado.st_mtime_ns)
        guardada = self._huellas.get(ruta)
        if guardada is None or guardada[0] != firma:
            with ruta.open("rb") as f:
                guardada = (firma, hashlib.file_digest(f, "sha256").hexdigest())
            self._huellas[ruta] = guardada
        return guardada[1]

    def buscar(self, sha256: str) -> Path | None:
        """El archivo con ese SHA-256: primero en la carpeta, luego en las raíces extra; o None."""
        for raiz in (self.carpeta, *(r for r, _ in self.extras)):
            if not raiz.is_dir():
                continue
            for hallada in sorted(raiz.rglob("*")):
                if hallada.suffix.lower() != ".dxf" or not hallada.is_file():
                    continue
                ruta = hallada.resolve()
                try:
                    if ruta.is_relative_to(raiz) and self.sha256(ruta) == sha256:
                        return ruta
                except OSError:
                    continue
        return None


def vista_ampliada(caja: list[float], factor: float = CAMPO) -> list[float]:
    """La caja con `factor` × su lado mayor de campo por cada borde."""
    x0, y0, x1, y1 = caja
    borde = max(x1 - x0, y1 - y0) * factor
    return [x0 - borde, y0 - borde, x1 + borde, y1 + borde]


def caja_con_tinta(png: Path | str, matriz: list[float], caja: list[float]
                   ) -> tuple[list[float], bool]:
    """(la caja ampliada hasta cubrir lo dibujado en el PNG, si la tinta llega al borde de la
    imagen). `matriz`: CAD → píxel, sin giro (contrato §4: b = c = 0)."""
    pix = pymupdf.Pixmap(str(png))
    if not pix.alpha:
        return caja, False
    alfa = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)
    alfa = alfa[:, pix.n - 1:pix.width * pix.n:pix.n] > 0
    filas, columnas = np.flatnonzero(alfa.any(axis=1)), np.flatnonzero(alfa.any(axis=0))
    if not len(filas):
        return caja, False
    f0, f1, c0, c1 = int(filas[0]), int(filas[-1]), int(columnas[0]), int(columnas[-1])
    a, _, _, d, e, f = matriz
    x = sorted(((c0 - e) / a, (c1 + 1 - e) / a))
    y = sorted(((f0 - f) / d, (f1 + 1 - f) / d))
    toca = f0 == 0 or c0 == 0 or f1 == pix.height - 1 or c1 == pix.width - 1
    return [min(caja[0], x[0]), min(caja[1], y[0]), max(caja[2], x[1]), max(caja[3], y[1])], toca


def _redondear(v: float, hacia_arriba: bool) -> float:
    f = 10 ** CIFRAS
    return (math.ceil(v * f) if hacia_arriba else math.floor(v * f)) / f


def zona_completa(caja: list[float], holgura: float = HOLGURA) -> list[float]:
    """La caja [x0, y0, x1, y1] con `holgura` × su lado mayor por cada borde."""
    x0, y0, x1, y1 = caja
    borde = max(x1 - x0, y1 - y0) * holgura
    if not borde > 0:
        raise BloqueInvalido("El dibujo no tiene tamaño: no hay nada visible que poner en la "
                             "hoja.")
    return [_redondear(x0 - borde, False), _redondear(y0 - borde, False),
            _redondear(x1 + borde, True), _redondear(y1 + borde, True)]


def zona_que_cabe(caja: list[float], cabe: Callable[[list[float]], bool]) -> list[float]:
    """La zona completa con la mayor holgura con la que `cabe(zona)`: el espacio en blanco no debe
    impedir poner el bloque a la escala de su dibujo. Si con ninguna cabe, la de siempre."""
    zonas = [zona_completa(caja, h) for h in HOLGURAS]
    return next((z for z in zonas if cabe(z)), zonas[0])


def avisos_de_caja(caja: list[float], grupos: list[dict], filas_capas: list[dict],
                   sin_caja: int = 0) -> list[str]:
    """Lo que el usuario debe saber antes de ponerlo en la hoja (datos de `leer_previa_zona`)."""
    avisos = []
    if len(grupos) > 1:
        g = max(grupos, key=lambda x: x["entidades"])["caja"]
        principal = max(g[2] - g[0], g[3] - g[1])
        if max(caja[2] - caja[0], caja[3] - caja[1]) > LEJOS * principal:
            avisos.append("Hay algo suelto muy lejos del dibujo principal: la caja sale mucho "
                          "más grande que el dibujo. Revíselo en AutoCAD (ZOOM Extensión).")
    ocultas = sum(f["entidades"] for f in filas_capas if f["estado_cad"])
    if ocultas:
        avisos.append(f"{ocultas} objeto(s) en capas apagadas o congeladas: no se dibujan.")
    if sin_caja:
        avisos.append(f"{sin_caja} objeto(s) sin tamaño conocido: pueden no salir.")
    return avisos
