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
        png = png_tabla(m, fuentes)
        with self._candado:
            ident = f"x-{next(self._numeros)}"
            self._previas[ident] = png
            while len(self._previas) > MAX_PREVIAS:
                self._previas.pop(next(iter(self._previas)))
        return {"tabla": {
            "archivo_plano": self._para_plano(ruta), "nombre": tabla.nombre, "sha256": tabla.sha256,
            "hoja": tabla.hoja, "hojas": tabla.hojas, "rango": tabla.rango,
            "natural_mm": [round(m.ancho_mm, 3), round(m.alto_mm, 3)],
            # Altura de las mayúsculas más chicas a tamaño natural (en la hoja: por la escala).
            "letra_mm": round(m.letra_min_mm, 4) if m.letra_min_mm else None,
            "avisos": m.avisos, "imagenes": tabla.imagenes, "url": f"/api/tablas/previa/{ident}"}}

    def png(self, ident: str) -> bytes:
        png = self._previas.get(ident)
        if png is None:
            raise ErrorAplicacion(404, f"No hay vista previa «{ident}».")
        return png
