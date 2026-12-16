"""Las tablas de Excel de una hoja, listas para `componer` (T2).

`preparar_tablas` lee cada Excel (el de ahora: si cambió desde que se puso, avisa), lo maqueta
al ancho del plano, comprueba que quede entero dentro del área de dibujo (si no, error, como un
detalle) y avisa si se pisa con un detalle u otra tabla, o si su letra queda chica. Devuelve el
PDF de cada tabla (uno por tabla) para ponerlo en la hoja con `show_pdf_page`.
"""

from dataclasses import dataclass
from pathlib import Path

import pymupdf

from componedor import sharepoint_local
from componedor.colocar import motivo_fuera_de_zona
from componedor.configuracion import ConfigTablas
from componedor.formato import RectMM
from componedor.tablas_excel import TablaInvalida, leer_tabla
from componedor.tablas_pdf import FuentesTabla, TablaMaquetada, cargar_fuentes, maquetar_tabla, tabla_a_pdf

ZONA = "area_dibujo"


@dataclass
class TablaColocada:
    id: str
    rect: RectMM  # mm de papel (Y arriba)
    maquetada: TablaMaquetada
    documento: pymupdf.Document
    cambio: bool = False  # el Excel no es el que se puso (otro sha256)


def ruta_tabla(t, config: ConfigTablas | None = None) -> Path | None:
    """Dónde está el Excel de una tabla del plano. Con carpeta (lo de siempre): donde dice. Solo el
    nombre (bajada de SharePoint): junto al plano si está; si no, por nombre + SHA-256 en la carpeta
    de tablas y luego en la carpeta local del equipo. None: no está en este equipo."""
    archivo = Path(t.archivo)
    if not getattr(t, "solo_nombre", False) or archivo.is_file():
        return archivo
    carpetas = [*(config.carpetas if config else ()), sharepoint_local.carpeta_local("tabla")]
    return sharepoint_local.buscar(archivo.name, carpetas, t.sha256)


def preparar_tablas(plano, zona: RectMM, ocupados: list[tuple[str, RectMM]],
                    config: ConfigTablas | None = None) -> tuple[list[TablaColocada], list[str], list[str]]:
    """(tablas, errores, avisos). `ocupados`: [(id, rect)] de los detalles ya colocados."""
    if not plano.tablas:
        return [], [], []
    config = config or ConfigTablas()
    errores, avisos, colocadas = [], [], []
    try:
        fuentes: FuentesTabla = cargar_fuentes(config)
    except TablaInvalida as e:
        return [], [str(e)], []
    for t in plano.tablas:
        ruta = ruta_tabla(t, config)
        if ruta is None:
            errores.append(f"tabla '{t.id}': " + sharepoint_local.no_esta(Path(t.archivo).name, "ábrala"))
            continue
        try:
            tabla = leer_tabla(ruta, t.hoja, t.rango, config.separador_decimal, config.separador_miles)
        except TablaInvalida as e:
            errores.append(f"tabla '{t.id}': {e}")
            continue
        m = maquetar_tabla(tabla, t.ancho_mm, fuentes)
        cx, cy = t.centro_mm
        rect = (cx - m.ancho_mm / 2, cy - m.alto_mm / 2, cx + m.ancho_mm / 2, cy + m.alto_mm / 2)
        motivo = motivo_fuera_de_zona(rect, ZONA, zona, que="La tabla")
        if motivo:
            errores.append(f"tabla '{t.id}': {motivo}")
            continue
        cambio = t.sha256 is not None and t.sha256 != tabla.sha256
        if cambio:
            avisos.append(f"La tabla '{t.id}' cambió desde que se puso en el plano («{tabla.archivo.name}»): "
                          f"se usa la versión de ahora ({m.ancho_mm:.1f} × {m.alto_mm:.1f} mm).")
        for a in m.avisos:
            avisos.append(f"Tabla '{t.id}': {a}")
        colocadas.append(TablaColocada(t.id, rect, m, tabla_a_pdf(m, fuentes), cambio))
    # Se pisan: con los detalles y entre ellas (aviso, como los traslapes de detalles).
    for i, a in enumerate(colocadas):
        for nombre, r in ocupados:
            inter = _interseccion(a.rect, r)
            if inter:
                avisos.append(f"La tabla '{a.id}' se pisa con el detalle '{nombre}' ({inter[0]:.1f} × {inter[1]:.1f} mm).")
        for b in colocadas[i + 1:]:
            inter = _interseccion(a.rect, b.rect)
            if inter:
                avisos.append(f"Las tablas '{a.id}' y '{b.id}' se pisan ({inter[0]:.1f} × {inter[1]:.1f} mm).")
    if errores:
        for c in colocadas:
            c.documento.close()
        colocadas = []
    return colocadas, errores, avisos


def _interseccion(a: RectMM, b: RectMM) -> tuple[float, float] | None:
    ancho = min(a[2], b[2]) - max(a[0], b[0])
    alto = min(a[3], b[3]) - max(a[1], b[1])
    return (ancho, alto) if ancho > 0.01 and alto > 0.01 else None
