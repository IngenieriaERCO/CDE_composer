"""«Agregar tabla» del editor (T3): la lista de Excel de `carpeta_tablas`, abrir uno y su vista
previa. Solo lee; nunca escribe en la carpeta de tablas.

- `listar()`: los .xlsx de la carpeta (y subcarpetas), menos los que empiezan por «000_» (como
  000_INDICE_TABLAS.xlsx) y los temporales de Excel («~$…»). Para cada uno, su ruta tal como la
  guarda el plano (relativa a la carpeta del editor).
- `abrir(archivo_plano, hoja, rango)`: lee la tabla y prepara su vista previa (PNG, el mismo
  dibujo que `componer`). El editor manda la ruta del plano; aquí se exige que caiga DENTRO de la
  carpeta de tablas (nunca se lee otra cosa).
"""

import itertools
import os
import threading
from pathlib import Path

from componedor.aplicacion_editor import ErrorAplicacion
from componedor.configuracion import ConfigTablas
from componedor.tablas_excel import TablaInvalida, leer_tabla
from componedor.tablas_pdf import cargar_fuentes, maquetar_tabla, png_tabla

MAX_PREVIAS = 48
EXTRA = 2  # columnas y filas vacías que se muestran después de la tabla al elegir el rango
MAX_COLUMNAS, MAX_FILAS = 80, 400
PREFIJO_OCULTO = "000_"


class TablasEditor:
    def __init__(self, carpeta: Path | None, carpeta_editor: Path, config: ConfigTablas | None = None):
        self.carpeta = Path(carpeta) if carpeta else None
        self.carpeta_editor = Path(carpeta_editor)
        self.config = config or ConfigTablas()
        self._previas: dict[str, bytes] = {}
        self._numeros = itertools.count(1)
        self._candado = threading.Lock()

    def _para_plano(self, ruta: Path) -> str:
        try:
            return os.path.relpath(ruta, self.carpeta_editor).replace(os.sep, "/")
        except ValueError:  # otro disco
            return str(ruta)

    def listar(self) -> dict:
        if self.carpeta is None:
            return {"carpeta": None, "tablas": [], "problema": "componedor.json no dice dónde están las tablas "
                                                             "(carpeta_tablas)."}
        if not self.carpeta.is_dir():
            return {"carpeta": self.carpeta.name, "tablas": [],
                    "problema": f"No existe la carpeta de tablas «{self.carpeta}»."}
        tablas = []
        for ruta in sorted(self.carpeta.rglob("*.xlsx"), key=lambda p: str(p).lower()):
            if ruta.name.startswith((PREFIJO_OCULTO, "~$")) or not ruta.is_file():
                continue
            relativa = ruta.relative_to(self.carpeta).as_posix()
            tablas.append({"nombre": ruta.stem, "relativa": relativa, "archivo_plano": self._para_plano(ruta)})
        return {"carpeta": self.carpeta.name, "tablas": tablas, "problema": None}

    def _ruta(self, archivo_plano) -> Path:
        if self.carpeta is None:
            raise ErrorAplicacion(409, "componedor.json no dice dónde están las tablas (carpeta_tablas).")
        if not isinstance(archivo_plano, str) or not archivo_plano.strip() or len(archivo_plano) > 1024:
            raise ErrorAplicacion(400, "Falta el archivo de la tabla.")
        try:
            ruta = (self.carpeta_editor / archivo_plano).resolve()
            dentro = ruta.is_relative_to(self.carpeta.resolve())
        except (OSError, ValueError):
            dentro = False
        if not dentro or ruta.suffix.lower() != ".xlsx":
            raise ErrorAplicacion(400, f"«{archivo_plano}» no es un Excel de la carpeta de tablas "
                                       f"(«{self.carpeta.name}»).")
        if not ruta.is_file():
            raise ErrorAplicacion(404, f"No se encontró la tabla «{archivo_plano}».")
        return ruta

    def abrir(self, archivo_plano, hoja=None, rango=None) -> dict:
        ruta = self._ruta(archivo_plano)
        for nombre, valor in (("hoja", hoja), ("rango", rango)):
            if valor is not None and not (isinstance(valor, str) and 0 < len(valor) <= 100):
                raise ErrorAplicacion(400, f"«{nombre}» debe ser un texto.")
        try:
            tabla = leer_tabla(ruta, hoja or None, rango or None, self.config.separador_decimal,
                               self.config.separador_miles)
            fuentes = cargar_fuentes(self.config)
        except TablaInvalida as e:
            raise ErrorAplicacion(400, str(e)) from None
        m = maquetar_tabla(tabla, None, fuentes)
        ident = self._guardar_png(png_tabla(m, fuentes))
        return {"tabla": {
            "archivo_plano": self._para_plano(ruta), "nombre": tabla.nombre, "sha256": tabla.sha256,
            "hoja": tabla.hoja, "hojas": tabla.hojas, "rango": tabla.rango,
            "natural_mm": [round(m.ancho_mm, 3), round(m.alto_mm, 3)],
            # Altura de las mayúsculas más chicas a tamaño natural (en la hoja: por la escala).
            "letra_mm": round(m.letra_min_mm, 4) if m.letra_min_mm else None,
            "avisos": m.avisos, "imagenes": tabla.imagenes, "url": f"/api/tablas/previa/{ident}"}}

    def _guardar_png(self, png: bytes) -> str:
        with self._candado:
            ident = f"x-{next(self._numeros)}"
            self._previas[ident] = png
            while len(self._previas) > MAX_PREVIAS:
                self._previas.pop(next(iter(self._previas)))
        return ident

    def vista_hoja(self, archivo_plano, hoja=None) -> dict:
        """Para elegir el rango: la hoja desde A1 hasta 2 columnas y 2 filas después de lo que
        tiene, con la cuadrícula de Excel; dónde está cada columna y fila (mm de la imagen, Y
        hacia abajo), las ocultas, las combinadas y el rango automático."""
        from openpyxl.utils import get_column_letter, range_boundaries

        ruta = self._ruta(archivo_plano)
        if hoja is not None and not (isinstance(hoja, str) and 0 < len(hoja) <= 100):
            raise ErrorAplicacion(400, "«hoja» debe ser un texto.")
        try:
            auto = leer_tabla(ruta, hoja or None, None, self.config.separador_decimal, self.config.separador_miles)
            _, _, c1, f1 = range_boundaries(auto.rango)
            c1 = min(max(c1, *(c for (_, _, c, _) in auto.combinadas), 1) + EXTRA, MAX_COLUMNAS)
            f1 = min(max(f1, *(f for (_, _, _, f) in auto.combinadas), 1) + EXTRA, MAX_FILAS)
            amplia = leer_tabla(ruta, auto.hoja, f"A1:{get_column_letter(c1)}{f1}", self.config.separador_decimal,
                                self.config.separador_miles)
            fuentes = cargar_fuentes(self.config)
        except TablaInvalida as e:
            raise ErrorAplicacion(400, str(e)) from None
        m = maquetar_tabla(amplia, None, fuentes)
        ident = self._guardar_png(png_tabla(m, fuentes, cuadricula=True))

        def ejes(visibles, ocultas, medidas, letra):
            salida, pos = [], 0.0
            todas = sorted([(v, False) for v in visibles] + [(o, True) for o in ocultas])
            medida = dict(zip(visibles, medidas))
            for n, oculta in todas:
                ancho = 0.0 if oculta else medida[n]
                salida.append({"n": n, "nombre": letra(n), "desde": round(pos, 3), "hasta": round(pos + ancho, 3),
                               "oculta": oculta})
                pos += ancho
            return salida
        return {"vista": {
            "hoja": amplia.hoja, "hojas": amplia.hojas, "rango_auto": auto.rango,
            "ancho_mm": round(m.ancho_mm, 3), "alto_mm": round(m.alto_mm, 3),
            "columnas": ejes(amplia.columnas, amplia.columnas_ocultas, amplia.anchos_mm, get_column_letter),
            "filas": ejes(amplia.filas, amplia.filas_ocultas, amplia.altos_mm, str),
            "combinadas": [list(c) for c in amplia.combinadas],
            "url": f"/api/tablas/previa/{ident}"}}

    def png(self, ident: str) -> bytes:
        png = self._previas.get(ident)
        if png is None:
            raise ErrorAplicacion(404, f"No hay vista previa «{ident}».")
        return png
