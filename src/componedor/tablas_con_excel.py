"""Una tabla de Excel tal como la imprime Excel: el rango, en un PDF vectorial del tamaño de la tabla (lote D).

Para las tablas con imágenes, formas, gráficos o dibujos a lápiz, que tablas_pdf.py no dibuja. `tabla_de_excel` da la
ruta de un PDF de una página, recortado al rango, que se pone en la hoja con `show_pdf_page` (sigue siendo vector;
las fotos siguen siendo imagen).

- Convierte el Excel instalado, en un proceso aparte (excel_com.py), sobre una copia temporal: el original no se abre,
  y da igual que el usuario lo tenga abierto (vale lo último guardado). Si el archivo trae la marca de «descargado de
  internet», la copia la lleva también: decide Excel, como siempre.
- El PDF queda en `%LOCALAPPDATA%/Componedor/tablas_excel/`, con nombre por contenido (SHA-256 del libro, hoja y
  rango): Excel solo se abre si cambia el libro o el rango. Lo que no se usa en `DIAS_SIN_USO` días se borra.
- Excel colgado: a los `TIEMPO_S` segundos se cierra ese Excel (el que abrió este pedido, y solo ese).
- Si no se puede, `ErrorExcel` con el motivo, sin rutas del equipo. Nunca se devuelve una tabla incompleta.
"""

import contextlib
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from componedor import excel_com, temporal_local
from componedor.proceso_windows import ProcesoAjeno, cerrar_job, lanzar_en_job
from componedor.renombrar import reemplazar
from componedor.unidades import mm_a_pt

VERSION = 1  # súbala si cambia la conversión: los PDF guardados dejan de valer
TIEMPO_S = 120.0  # Excel en frío puede tardar medio minuto
CIERRE_S = 10.0
DIAS_SIN_USO = 60
COMANDO = (sys.executable, "-P", "-m", "componedor.excel_com")
_RANGO = re.compile(r"^[A-Z]{1,3}[1-9]\d{0,6}:[A-Z]{1,3}[1-9]\d{0,6}$")
_MARCA = ":Zone.Identifier"  # la marca de «descargado de internet» (flujo NTFS)
_UNO_A_LA_VEZ = threading.Lock()


class ErrorExcel(ValueError):
    """No se pudo convertir con Excel (mensaje en español; `codigo`, estable)."""

    def __init__(self, codigo: str, mensaje: str):
        super().__init__(mensaje)
        self.codigo = codigo


@dataclass(frozen=True)
class TablaDeExcel:
    pdf: Path
    ancho_pt: float
    alto_pt: float
    convertida: bool  # False: ya estaba guardada


def carpeta_guardadas() -> Path:
    return temporal_local.carpeta_temporal().parent / "tablas_excel"


def tabla_de_excel(ruta: Path | str, hoja: str, rango: str) -> TablaDeExcel:
    """El PDF de `rango` de `hoja`, convirtiéndolo solo si hace falta. Lanza `ErrorExcel`."""
    ruta = Path(ruta)
    contenido, guardada = _ubicar(ruta, hoja, rango)
    lista = _ya_guardada(guardada)
    if lista is not None:
        return lista  # sin esperar a la conversión de otra tabla
    with _UNO_A_LA_VEZ:
        lista = _ya_guardada(guardada)  # la pudo convertir otro pedido mientras tanto
        if lista is not None:
            return lista
        try:
            _convertir(ruta, contenido, hoja, rango.replace("$", "").upper(), guardada)
        except OSError:
            raise ErrorExcel(excel_com.FALLO, _mensaje(ruta, "no se pudo escribir en la carpeta temporal de este "
                                                             "equipo")) from None
        _borrar_sin_uso(guardada.parent)
        medidas = _medidas(guardada)
        if not medidas:
            raise ErrorExcel(excel_com.FALLO, _mensaje(ruta, "el PDF que dio Excel no se puede leer"))
        return TablaDeExcel(guardada, *medidas, True)


def tabla_guardada(ruta: Path | str, hoja: str, rango: str) -> TablaDeExcel | None:
    """La de `tabla_de_excel` si ya está convertida; None si haría falta abrir Excel (no lo abre)."""
    return _ya_guardada(_ubicar(Path(ruta), hoja, rango)[1])


def esperar_conversion(segundos: float) -> None:
    """Al cerrar: deja terminar la conversión en marcha (hasta `segundos`), para no dejar un Excel a medias."""
    if _UNO_A_LA_VEZ.acquire(timeout=segundos):
        _UNO_A_LA_VEZ.release()


def _ubicar(ruta: Path, hoja: str, rango: str) -> tuple[bytes, Path]:
    """El contenido del libro y dónde va (o está) el PDF de ese rango."""
    rango = rango.replace("$", "").upper()
    if not _RANGO.match(rango):
        raise ErrorExcel(excel_com.FALLO, f"El rango «{rango}» no es válido (se espera algo como A1:H13).")
    try:
        contenido = ruta.read_bytes()
    except OSError:
        raise ErrorExcel(excel_com.NO_ABRE, f"No se pudo leer el Excel «{ruta.name}».") from None
    clave = json.dumps([VERSION, hashlib.sha256(contenido).hexdigest(), hoja, rango], ensure_ascii=False)
    return contenido, carpeta_guardadas() / f"{hashlib.sha256(clave.encode('utf-8')).hexdigest()[:32]}.pdf"


def _ya_guardada(guardada: Path) -> TablaDeExcel | None:
    medidas = _medidas(guardada)
    if not medidas:
        return None
    with contextlib.suppress(OSError):
        os.utime(guardada)  # recién usada
    return TablaDeExcel(guardada, *medidas, False)


def _mensaje(ruta: Path, motivo: str) -> str:
    return f"«{ruta.name}» no se pudo convertir con Excel: {motivo}."


def _medidas(pdf: Path) -> tuple[float, float] | None:
    try:
        with pymupdf.open(pdf) as doc:
            return (doc[0].rect.width, doc[0].rect.height) if len(doc) == 1 else None
    except (RuntimeError, OSError, ValueError):  # no está o está dañado
        return None


def _convertir(ruta: Path, contenido: bytes, hoja: str, rango: str, guardada: Path) -> None:
    base = temporal_local.carpeta_temporal()
    base.mkdir(parents=True, exist_ok=True)
    temporal = Path(tempfile.mkdtemp(prefix=f"{temporal_local.PREFIJO}excel-", dir=base))
    try:
        libro, crudo = temporal / "libro.xlsx", temporal / "excel.pdf"
        libro.write_bytes(contenido)
        if not zipfile.is_zipfile(libro):  # con clave, un .xlsx deja de ser un ZIP: Excel la pediría
            raise ErrorExcel(excel_com.NO_ABRE, _mensaje(ruta, "el archivo está dañado, tiene clave o está cifrado"))
        _copiar_marca(ruta, libro)
        pedido = {"libro": str(libro), "hoja": hoja, "rango": rango, "salida": str(crudo)}
        for intento in range(2):
            error = _pedir(pedido)
            if error is None or error[0] != excel_com.OCUPADO or intento:
                break
        if error is not None:
            raise ErrorExcel(error[0], _mensaje(ruta, error[1]))
        guardada.parent.mkdir(parents=True, exist_ok=True)
        recortado = temporal / "tabla.pdf"
        try:
            recortar(crudo, recortado)
        except (RuntimeError, ValueError) as e:
            motivo = str(e) if isinstance(e, NoCabe) else "el PDF que dio Excel no se puede leer"
            raise ErrorExcel(excel_com.FALLO, _mensaje(ruta, motivo)) from None
        reemplazar(recortado, guardada)
    finally:
        shutil.rmtree(temporal, ignore_errors=True)


def _copiar_marca(origen: Path, copia: Path) -> None:
    """La copia temporal conserva la marca de «descargado de internet» del original, si la tiene."""
    try:
        marca = Path(str(origen) + _MARCA).read_bytes()
    except OSError:
        return  # sin marca (o un disco que no las guarda)
    Path(str(copia) + _MARCA).write_bytes(marca)


def _pedir(pedido: dict) -> tuple[str, str] | None:
    """Lanza excel_com.py y espera: None si terminó bien; si no, (código, motivo)."""
    try:
        lanzado = lanzar_en_job(list(COMANDO), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL)
    except OSError:
        return excel_com.FALLO, "no arrancó el proceso que maneja Excel"
    lineas: queue.Queue = queue.Queue()
    lector = threading.Thread(target=_leer, args=(lanzado.proceso.stdout, lineas), daemon=True)
    lector.start()
    excel, resultado, ajeno, bien = None, None, False, False
    limite = time.monotonic() + TIEMPO_S
    try:
        with contextlib.suppress(OSError):  # si ya se cerró, lo dice el fin de la salida
            lanzado.proceso.stdin.write(json.dumps(pedido).encode("ascii"))
            lanzado.proceso.stdin.close()
        while True:
            try:
                m = lineas.get(timeout=max(0.0, limite - time.monotonic()))
            except queue.Empty:
                resultado = excel_com.FALLO, f"Excel no respondió en {TIEMPO_S:.0f} segundos"
                break
            if m is None:
                if not bien and resultado is None:
                    resultado = excel_com.FALLO, "se cerró el proceso que maneja Excel"
                break
            if "excel_pid" in m:
                excel = ProcesoAjeno.abrir(m["excel_pid"], "EXCEL.EXE")
            ajeno = ajeno or bool(m.get("ajeno"))
            bien = bien or bool(m.get("listo"))
            if "error" in m:
                resultado = str(m["error"]), str(m.get("mensaje", ""))
        return resultado
    finally:
        cerrar_job(lanzado)
        lector.join(timeout=5)
        lanzado.proceso.stdout.close()
        if excel is not None:
            # Uno en uso (o con un libro del usuario) no se cierra; uno que no alcanzó a salir solo, sí.
            if not ajeno and not (resultado and resultado[0] == excel_com.OCUPADO):
                excel.cerrar_si_sigue(CIERRE_S if bien else 0.0)
            excel.soltar()


def _leer(salida, lineas: queue.Queue) -> None:
    try:
        for linea in salida:
            with contextlib.suppress(ValueError):
                m = json.loads(linea)
                if isinstance(m, dict):
                    lineas.put(m)
    except (OSError, ValueError):
        pass
    lineas.put(None)


class NoCabe(ValueError):
    pass


def recortar(crudo: Path, destino: Path) -> None:
    """De la página que dio Excel, solo el rango (sin márgenes), como vector. Excel recorta todo lo que dibuja al
    área de impresión: el mayor de esos recortes ES el rango, con sus bordes de afuera."""
    with pymupdf.open(crudo) as doc:
        if len(doc) != 1:
            raise NoCabe("el rango es demasiado grande para una sola página")
        pagina = doc[0]
        zona = pymupdf.Rect()
        for d in pagina.get_drawings(extended=True):
            if d["type"] == "clip":
                r = pymupdf.Rect(d["scissor"]) & pagina.rect
                if r.get_area() > zona.get_area() and r != pagina.rect:
                    zona = r
        if zona.is_empty:
            raise NoCabe("el rango está vacío")
        with pymupdf.open() as nuevo:
            hoja = nuevo.new_page(width=zona.width, height=zona.height)
            hoja.show_pdf_page(hoja.rect, doc, 0, clip=zona)
            nuevo.save(destino, garbage=3, deflate=True)


def pdf_a_medida(tabla: TablaDeExcel, ancho_mm: float, alto_mm: float) -> pymupdf.Document:
    """La tabla en una página de ese tamaño: fondo blanco (tapa la ortofoto, como las demás tablas) y encima la de
    Excel, centrada y sin deformarla (su proporción difiere menos de un 1 % de la que calcula tablas_excel.py)."""
    doc = pymupdf.open()
    pagina = doc.new_page(width=mm_a_pt(ancho_mm), height=mm_a_pt(alto_mm))
    pagina.draw_rect(pagina.rect, color=None, fill=(1, 1, 1), width=0)
    with pymupdf.open(tabla.pdf) as origen:
        pagina.show_pdf_page(pagina.rect, origen, 0)
    return doc


def verificar_puesta(page: pymupdf.Page, doc: pymupdf.Document, destino: pymupdf.Rect, trazos: list[dict],
                     nombre: str, tol_pt: float) -> list[str]:
    """En la hoja ya guardada: los trazos de la tabla están donde los lleva `destino` y cada letra suya, en su punto
    (± `tol_pt`). `trazos`: los que la hoja tiene de esta tabla."""
    problemas = []
    propios, puestos = (_union(t) for t in (doc[0].get_drawings(), trazos))
    dx, dy = destino.x0, destino.y0
    if propios is not None and (puestos is None or max(
            abs(a - b) for a, b in zip(puestos, propios + (dx, dy, dx, dy))) > tol_pt):
        problemas.append(f"tabla '{nombre}': sus trazos no quedaron en su sitio")
    en_hoja: dict[str, list] = {}
    for c, (x, y) in _letras(page):
        en_hoja.setdefault(c, []).append((x, y))
    faltan = [c for c, (x, y) in _letras(doc[0])
              if not any(abs(a - x - dx) <= tol_pt and abs(b - y - dy) <= tol_pt for a, b in en_hoja.get(c, ()))]
    if faltan:
        problemas.append(f"tabla '{nombre}': {len(faltan)} letra(s) no quedaron en su sitio")
    return problemas


def _union(trazos: list[dict]) -> pymupdf.Rect | None:
    if not trazos:
        return None
    return pymupdf.Rect(min(t["rect"].x0 for t in trazos), min(t["rect"].y0 for t in trazos),
                        max(t["rect"].x1 for t in trazos), max(t["rect"].y1 for t in trazos))


def _letras(page: pymupdf.Page) -> list[tuple[str, tuple[float, float]]]:
    return [(ch["c"], ch["origin"]) for b in page.get_text("rawdict")["blocks"] for linea in b.get("lines", [])
            for s in linea["spans"] for ch in s["chars"] if not ch["c"].isspace()]


def _borrar_sin_uso(carpeta: Path) -> None:
    limite = time.time() - DIAS_SIN_USO * 24 * 3600
    for pdf in carpeta.glob("*.pdf"):
        with contextlib.suppress(OSError):
            if pdf.stat().st_mtime < limite:
                pdf.unlink()
