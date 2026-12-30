"""«Agregar tabla» del editor (T3): la lista de Excel de `carpeta_tablas`, abrir uno y su vista
previa. Solo lee; nunca escribe en la carpeta de tablas.

- `listar()`: los .xlsx de la carpeta (y subcarpetas), menos los que empiezan por «000_» (como
  000_INDICE.xlsx) y los temporales de Excel («~$…»). Para cada uno, su ruta tal como la
  guarda el plano (relativa a la carpeta del editor).
- `abrir(archivo_plano, hoja, rango)`: lee la tabla y prepara su vista previa (PNG, el mismo
  dibujo que `componer`). El editor manda la ruta del plano; aquí se exige que caiga DENTRO de la
  carpeta de tablas o de la carpeta local de SharePoint de este equipo (nunca se lee otra cosa).
- Con imágenes o dibujos dentro del rango (lote D), la que se ve es la de Excel, como al componer. Si ya está convertida,
  `abrir` la da de una vez; si no, da la de siempre con `excel: "pendiente"` y el editor pide `convertir` aparte, que
  tarda (Excel) sin detener lo demás: cada pedido va en su hilo. Si no se puede, `convertir` dice por qué.
- Una tabla de SharePoint (F5, R1b) está en la caché de este equipo y el plano la nombra con
  «sp:<ruta en la biblioteca>» (más su biblioteca y su id, `sp` en la ficha): se busca en la caché. Si no está:
  «no está en este equipo: conéctese a SharePoint una vez para bajarlo» (cache_sharepoint.no_esta).
- Antes de R1b, una tabla bajada de SharePoint se guardaba en el plano SOLO con su nombre («tabla.xlsx», sin la ruta
  local, que lleva el usuario de Windows). Se busca: junto al editor; si no, por nombre + SHA-256 en
  la carpeta de tablas y luego en la carpeta local (sharepoint_local.py). Si no está: «no está en
  este equipo: ábrala de nuevo desde SharePoint».
"""

import itertools
import threading
from pathlib import Path

from componedor import sharepoint_local
from componedor.aplicacion_editor import ErrorAplicacion
from componedor.cache_sharepoint import CacheSharePoint, no_esta
from componedor.configuracion import ConfigTablas
from componedor.plano_sharepoint import es_sp, ruta_sp
from componedor.tablas_con_excel import ErrorExcel, esperar_conversion, pdf_a_medida, tabla_de_excel, tabla_guardada
from componedor.tablas_dibujos import aviso_fuera, dentro_y_fuera
from componedor.tablas_excel import TablaInvalida, leer_tabla
from componedor.tablas_hoja import letra_minima
from componedor.tablas_pdf import cargar_fuentes, maquetar_tabla, png_pagina, png_tabla

MAX_PREVIAS = 48
EXTRA = 2  # columnas y filas vacías que se muestran después de la tabla al elegir el rango
MAX_COLUMNAS, MAX_FILAS = 80, 400
PREFIJO_OCULTO = "000_"
PENDIENTE, CONVERTIDA = "pendiente", "convertida"  # `excel` en la ficha; None: no tiene dibujos en el rango
ESPERA_AL_CERRAR_S = 20.0


class TablasEditor:
    def __init__(self, carpeta: Path | None, carpeta_editor: Path, config: ConfigTablas | None = None,
                 cache: CacheSharePoint | None = None):
        self.carpeta = Path(carpeta) if carpeta else None
        self.cache = cache or CacheSharePoint()
        self.carpeta_editor = Path(carpeta_editor)
        self.config = config or ConfigTablas()
        self._previas: dict[str, bytes] = {}
        self._numeros = itertools.count(1)
        self._candado = threading.Lock()

    def _para_plano(self, ruta: Path) -> str:
        ref = self.cache.referencia(ruta)
        if ref is not None:
            return ref["archivo"]
        return sharepoint_local.para_plano(ruta, self.carpeta_editor, "tabla")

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

    def _ruta(self, archivo_plano, sha256=None) -> Path:
        if self.carpeta is None:
            raise ErrorAplicacion(409, "componedor.json no dice dónde están las tablas (carpeta_tablas).")
        if not isinstance(archivo_plano, str) or not archivo_plano.strip() or len(archivo_plano) > 1024:
            raise ErrorAplicacion(400, "Falta el archivo de la tabla.")
        if sha256 is not None and not isinstance(sha256, str):
            raise ErrorAplicacion(400, "«sha256» debe ser un texto.")
        if es_sp(archivo_plano):
            return self._ruta_sp(archivo_plano)
        local = sharepoint_local.carpeta_local("tabla")
        ruta = (self.carpeta_editor / archivo_plano).resolve()
        if sharepoint_local.solo_nombre(archivo_plano) and not ruta.is_file():
            # Solo el nombre y no está junto al editor: bajada de SharePoint (o en la carpeta de tablas).
            if not archivo_plano.lower().endswith(".xlsx"):
                raise ErrorAplicacion(400, f"«{archivo_plano}» no es un Excel (.xlsx).")
            hallada = sharepoint_local.buscar(archivo_plano, [self.carpeta, local], sha256)
            if hallada is None:
                raise ErrorAplicacion(404, sharepoint_local.no_esta(archivo_plano, "ábrala"))
            ruta = hallada.resolve()
        dentro = sharepoint_local.dentro(ruta, self.carpeta) or sharepoint_local.dentro(ruta, local)
        if not dentro or ruta.suffix.lower() != ".xlsx":
            raise ErrorAplicacion(400, f"«{archivo_plano}» no es un Excel de la carpeta de tablas "
                                       f"(«{self.carpeta.name}»).")
        if not ruta.is_file():
            raise ErrorAplicacion(404, f"No se encontró la tabla «{archivo_plano}».")
        return ruta

    def _ruta_sp(self, archivo_plano: str) -> Path:
        """La copia en la caché de una tabla «sp:…» (F5, R1b)."""
        ruta = ruta_sp(archivo_plano)
        if ruta is None or not ruta.lower().endswith(".xlsx"):
            raise ErrorAplicacion(400, f"«{archivo_plano}» no es un Excel de SharePoint.")
        hallada = self.cache.buscar_sp(ruta)
        if hallada is None:
            raise ErrorAplicacion(404, no_esta(ruta.rsplit("/", 1)[-1]) + ".")
        return hallada

    def abrir(self, archivo_plano, hoja=None, rango=None, sha256=None) -> dict:
        return self._ficha(archivo_plano, hoja, rango, sha256, convertir=False)

    def convertir(self, archivo_plano, hoja=None, rango=None, sha256=None) -> dict:
        """La ficha de `abrir`, con la tabla como la da Excel: lo abre si hace falta (tarda)."""
        return self._ficha(archivo_plano, hoja, rango, sha256, convertir=True)

    def cerrar(self) -> None:
        esperar_conversion(ESPERA_AL_CERRAR_S)

    def _ficha(self, archivo_plano, hoja, rango, sha256, convertir: bool) -> dict:
        ruta = self._ruta(archivo_plano, sha256)
        for nombre, valor in (("hoja", hoja), ("rango", rango)):
            if valor is not None and not (isinstance(valor, str) and 0 < len(valor) <= 100):
                raise ErrorAplicacion(400, f"«{nombre}» debe ser un texto.")
        try:
            tabla = leer_tabla(ruta, hoja or None, rango or None, self.config.separador_decimal,
                               self.config.separador_miles)
            fuentes = cargar_fuentes(self.config)
            dentro, fuera = dentro_y_fuera(ruta, tabla.hoja, tabla.rango)
        except ValueError as e:  # TablaInvalida, o no se sabe si tiene dibujos: componer tampoco la acepta
            raise ErrorAplicacion(400, str(e)) from None
        m = maquetar_tabla(tabla, None, fuentes)
        letra, avisos, excel, de_excel = m.letra_min_mm, list(m.avisos), None, None
        if dentro:
            excel = PENDIENTE
            try:
                de_excel = (tabla_de_excel if convertir else tabla_guardada)(ruta, tabla.hoja, tabla.rango)
            except ErrorExcel as e:
                if convertir:
                    raise ErrorAplicacion(409, str(e)) from None
        if de_excel is None:
            png = png_tabla(m, fuentes)
        else:
            # Al tamaño que se calcula aquí: el sitio y la escala de la tabla no cambian al convertirla.
            with pdf_a_medida(de_excel, m.ancho_mm, m.alto_mm) as doc:
                png, letra = png_pagina(doc[0]), letra_minima(doc)
            avisos, excel = list(tabla.avisos_rango), CONVERTIDA
        ident = self._guardar_png(png)
        return {"tabla": {
            "archivo_plano": self._para_plano(ruta), "nombre": tabla.nombre, "sha256": tabla.sha256,
            "hoja": tabla.hoja, "hojas": tabla.hojas, "rango": tabla.rango,
            "natural_mm": [round(m.ancho_mm, 3), round(m.alto_mm, 3)],
            # Altura de las mayúsculas más chicas a tamaño natural (en la hoja: por la escala).
            "letra_mm": round(letra, 4) if letra else None,
            "avisos": avisos + aviso_fuera(fuera, tabla.rango), "excel": excel, "url": f"/api/tablas/previa/{ident}",
            # De SharePoint (F5, R1b): lo que el plano guarda además de «sp:…» (biblioteca, id, quickXor…).
            "sp": self._extras_sp(ruta)}}

    def _extras_sp(self, ruta: Path) -> dict | None:
        ref = self.cache.referencia(ruta)
        return {k: v for k, v in ref.items() if k != "archivo"} if ref else None

    def _guardar_png(self, png: bytes) -> str:
        with self._candado:
            ident = f"x-{next(self._numeros)}"
            self._previas[ident] = png
            while len(self._previas) > MAX_PREVIAS:
                self._previas.pop(next(iter(self._previas)))
        return ident

    def vista_hoja(self, archivo_plano, hoja=None, sha256=None) -> dict:
        """Para elegir el rango: la hoja desde A1 hasta 2 columnas y 2 filas después de lo que
        tiene, con la cuadrícula de Excel; dónde está cada columna y fila (mm de la imagen, Y
        hacia abajo), las ocultas, las combinadas y el rango automático."""
        from openpyxl.utils import get_column_letter, range_boundaries

        ruta = self._ruta(archivo_plano, sha256)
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
