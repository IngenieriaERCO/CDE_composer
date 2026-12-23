"""Un símbolo de convenciones sacado de la HOJA (como Impr Pant): lo que se ve en un rectángulo.

`capturar_region` arma la hoja tal como está en el editor (`componer_plano`, en un PDF temporal) y
deja SOLO lo que cae dentro de `rect_mm` (mm de papel, origen abajo a la izquierda) como símbolo
de la biblioteca versión 2, listo para `simbolo_dxf.guardar_simbolo`. Es un recorte literal:

- Vector siempre: se copia lo dibujado tal cual, sin raster.
- Aislado de verdad: con redacciones se BORRA todo lo de fuera del rectángulo (un `clip` solo lo
  ocultaría), como `extraer-simbolos` (`simbolos._solo`), también lo que sale del papel (el dibujo
  de una ventana, oculto por su recorte). Después la página se vuelve a escribir desde su lista de
  visualización (vector): se van los rellenos de área cero (invisibles; la redacción no los
  alcanza) y lo que un recorte oculta del todo.
- Trazos cortados: un trazo que el borde del rectángulo corta (o que lo toca, con su grosor) se
  quita entero (MuPDF no recorta geometría); se avisa «N trazos cortados quedaron fuera».
- Texto: entra tal cual (el del Exportador ya son trazos, con su capa invisible; el de `componer`
  es texto con su fuente). Una palabra que el borde corta queda a medias: se avisa.
- Ortofoto: la hoja se arma SIN ella (es imagen); los detalles que la usaban llevan solo su
  cuadrícula (si la de la hoja está visible). Si el rectángulo cae sobre ella, se avisa.
- Otras imágenes (firma, logo, localización…) dentro del rectángulo: no se guarda.
- Un bloque o zona pendiente (sin exportar, sin vector) dentro del rectángulo: no se guarda
  («expórtelo primero»); los pendientes de fuera no estorban (se dejan fuera al armar).
- El símbolo queda del tamaño de la hoja; al componer se reduce a su casilla (nunca se agranda).
  El aviso de la letra más pequeña ya cuenta esa reducción.
"""

import hashlib
import io
import itertools
import json
import os
import shutil
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

import pymupdf
from pymupdf import mupdf

from componedor.bloques_dxf import pagina_mm
from componedor.componer import (
    ZONA,
    PlanoNoComponible,
    _formato,
    componer_plano,
    cuadricula_de_hoja,
)
from componedor.formato import Formato, RectMM
from componedor.fuente import NOMBRE_EN_PDF
from componedor.imagen_sharepoint import ImagenSp, imagenes_de_hoja
from componedor.plano import Plano, PlanoInvalido, plano_desde_datos
from componedor.plano_proyecto import VERSIONES, ProyectoInvalido, leer_proyecto
from componedor.recorte_detalle import MARGEN_POR_DEFECTO_MM
from componedor.simbolo_dxf import (
    PT_POR_MM,
    SimboloNoGuardado,
    SimboloPreparado,
    TextoDelRecorte,
    _caja_tinta,
    _mm,
    medir_texto,
)
from componedor.simbolos import MARGEN_MM, TOL_MM, BibliotecaInvalida, cargar_biblioteca
from componedor.tablas_hoja import ruta_tabla
from componedor.tablas_pdf import NOMBRES_PDF as NOMBRES_TABLAS
from componedor.transformaciones import rect_papel_a_pdf, rect_pdf_a_papel

LADO_MINIMO_MM = 1.0  # un rectángulo más chico es un clic, no una captura
TOL_PT = 0.01
PALABRAS_EN_AVISO = 5  # las que se nombran (el total va siempre)


@dataclass(frozen=True)
class CapturaHoja:
    """Lo que se capturó de la hoja, verificado y sin guardar (`preparado`), y lo que hay que avisar."""
    preparado: SimboloPreparado
    reduccion: float  # f = min(1, casilla / dibujo): cómo queda en la casilla
    cortados: int = 0  # trazos que el borde cortó (quedaron fuera)
    palabras_cortadas: list[str] = field(default_factory=list)
    ortofoto: bool = False  # el rectángulo cae sobre la ortofoto (que no entra)
    sobresale_mm: float = 0.0  # cuánto sobresale el texto de los trazos, ya en la casilla

    def avisos(self) -> list[str]:
        avisos = []
        if self.ortofoto:
            avisos.append("La ortofoto no entra en el símbolo (es imagen): solo lo dibujado encima.")
        if self.cortados:
            avisos.append(f"{self.cortados} trazo(s) cortado(s) por el borde del rectángulo "
                          f"quedaron fuera.")
        if self.palabras_cortadas:
            n = len(self.palabras_cortadas)
            nombres = ", ".join(f"«{p}»" for p in self.palabras_cortadas[:PALABRAS_EN_AVISO])
            avisos.append(f"{n} palabra(s) cortada(s) por el borde quedaron a medias: {nombres}"
                          + (" …" if n > PALABRAS_EN_AVISO else "") + ".")
        if self.preparado.texto is not None:
            avisos.append(self.preparado.texto.aviso())
        if self.sobresale_mm > 0.05:
            medida = f"{self.sobresale_mm:.1f}".replace(".", ",")
            avisos.append(f"Hay texto fuera de los trazos del símbolo: en la casilla se ajustan los "
                          f"trazos y ese texto puede salirse de ellos hasta {medida} mm.")
        return avisos


# --- la hoja que se captura -------------------------------------------------------------------

def plano_de_texto(texto: str, hoja: int | None, carpeta: Path) -> Plano:
    """La hoja `hoja` (0, 1, …) del plano que manda el editor (`texto`, el JSON entero), con sus
    rutas relativas a `carpeta` (la del editor). Un plano de una sola hoja (versión 1 a 7) no
    necesita `hoja`. Lanza SimboloNoGuardado con los problemas."""
    try:
        datos = json.loads(texto)
    except (TypeError, json.JSONDecodeError) as e:
        raise SimboloNoGuardado(f"El plano del editor no es un JSON válido: {e}.") from None
    if not isinstance(datos, dict):
        raise SimboloNoGuardado("El plano del editor debe ser un objeto JSON.")
    carpeta = Path(carpeta)
    if datos.get("version") not in VERSIONES:
        try:
            return plano_desde_datos(datos, carpeta / "captura.json")
        except PlanoInvalido as e:
            raise SimboloNoGuardado(f"No se pudo leer la hoja: {e}") from None
    # Un proyecto se lee de un archivo (sus rutas son relativas a él): una copia temporal en la
    # carpeta del editor, que se borra enseguida.
    fd, nombre = tempfile.mkstemp(prefix=".captura_simbolo_", suffix=".json", dir=carpeta)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(texto)
        proyecto = leer_proyecto(nombre)
    except ProyectoInvalido as e:
        raise SimboloNoGuardado(f"No se pudo leer el proyecto: {e}") from None
    finally:
        Path(nombre).unlink(missing_ok=True)
    if not (isinstance(hoja, int) and not isinstance(hoja, bool) and 0 <= hoja < len(proyecto.hojas)):
        raise SimboloNoGuardado(f"La hoja {hoja!r} no existe: el proyecto tiene "
                                f"{len(proyecto.hojas)}.")
    leida = proyecto.hojas[hoja]
    if leida.plano is None:
        raise SimboloNoGuardado(f"La hoja «{leida.nombre}» tiene problemas:\n"
                                + "\n".join(f"- {p}" for p in leida.problemas))
    return leida.plano


def huellas_pendientes(plano: Plano) -> list[tuple[str, RectMM]]:
    """[(nombre, rectángulo en la hoja, mm)] de lo que está en la hoja sin exportar: bloques
    pendientes (versión 3) y zonas borrador (versión 6; con ventana, su recuadro)."""
    margenes = {d.id: d.margen_mm for d in plano.dxf}
    huellas = []
    for b in plano.pendientes:
        w, h = pagina_mm(b.tamano_m, b.escala, margenes.get(b.dxf, 0.0))
        huellas.append((b.id, _centrado(b.centro_mm, w, h)))
    for z in plano.borradores:
        if z.ventana is not None:
            huellas.append((z.nombre, z.ventana.rect))
        else:
            w, h = pagina_mm(z.tamano_m, z.escala, margenes.get(z.dxf, 0.0))
            huellas.append((z.nombre, _centrado(z.centro_mm, w, h)))
    return huellas


def _centrado(centro, w: float, h: float) -> RectMM:
    return centro[0] - w / 2, centro[1] - h / 2, centro[0] + w / 2, centro[1] + h / 2


def _se_cruzan(a: RectMM, b: RectMM) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def revisar_pendientes(plano: Plano, rect_mm: RectMM) -> None:
    """SimboloNoGuardado si en el rectángulo hay algo pendiente (sin exportar, sin vector)."""
    dentro = [n for n, r in huellas_pendientes(plano) if _se_cruzan(r, rect_mm)]
    if dentro:
        raise SimboloNoGuardado(
            f"En el rectángulo hay {len(dentro)} bloque(s) pendiente(s) sin exportar "
            f"({', '.join(f'«{n}»' for n in dentro)}): todavía no tienen dibujo vectorial. "
            f"Expórtelo(s) primero y vuelva a capturar.")


def plano_para_capturar(plano: Plano) -> Plano:
    """El plano como se arma para la captura: sin ortofoto (los detalles que la usaban, con su
    cuadrícula si la de la hoja está visible) y sin lo pendiente (no tiene vector; el que cae
    dentro del rectángulo ya se rechazó con `revisar_pendientes`)."""
    exportadas = {d.zona for d in plano.detalles if d.zona}
    con_cuadricula = cuadricula_de_hoja(plano)[0]
    detalles = tuple(replace(d, ortofoto=False, cuadricula=d.cuadricula or con_cuadricula)
                     if d.ortofoto else d for d in plano.detalles)
    return replace(plano, detalles=detalles, pendientes=(),
                   zonas=tuple(z for z in plano.zonas if z.nombre in exportadas))


def _sobre_ortofoto(plano: Plano, formato_zona: RectMM, ocupados: dict[str, RectMM],
                    rect_mm: RectMM) -> bool:
    """¿El rectángulo cae sobre la ortofoto que tendría la hoja (lo que ocupa cada detalle que la
    usa, o el área de dibujo si va extendida)?"""
    if plano.ortofoto is None:
        return False
    usan = [d.id for d in plano.detalles if d.ortofoto]
    if not usan:
        return False
    if plano.ortofoto.extender:
        return _se_cruzan(formato_zona, rect_mm)
    return any(_se_cruzan(ocupados[i], rect_mm) for i in usan if i in ocupados)


# --- capturar ------------------------------------------------------------------------------------

def revisar_rect(rect_mm, formato: Formato) -> RectMM:
    """El rectángulo (x0, y0, x1, y1) en mm de papel, recortado a la hoja."""
    if not (isinstance(rect_mm, (list, tuple)) and len(rect_mm) == 4
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in rect_mm)):
        raise SimboloNoGuardado("El rectángulo debe ser [x0, y0, x1, y1] en mm de la hoja.")
    x0, y0, x1, y1 = (float(v) for v in rect_mm)
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    x0, y0 = max(x0, 0.0), max(y0, 0.0)
    x1, y1 = min(x1, formato.ancho_mm), min(y1, formato.alto_mm)
    if x1 - x0 < LADO_MINIMO_MM or y1 - y0 < LADO_MINIMO_MM:
        raise SimboloNoGuardado(f"El rectángulo es muy pequeño o está fuera de la hoja (cada lado "
                                f"debe medir al menos {LADO_MINIMO_MM:g} mm dentro de ella).")
    return x0, y0, x1, y1


@dataclass(frozen=True)
class HojaArmada:
    """La hoja armada para capturar (sin ortofoto): su PDF y lo que ocupa cada detalle."""
    pdf: Path
    ocupados: dict[str, RectMM]


def armar_hoja(plano: Plano, carpeta: Path, *, carpeta_simbolos: Path | None = None,
               margen_mm: float | None = MARGEN_POR_DEFECTO_MM, config_tablas=None) -> HojaArmada:
    """Compone la hoja como se captura (`plano_para_capturar`) en `carpeta`/hoja.pdf."""
    try:
        resultado = componer_plano(plano_para_capturar(plano), Path(carpeta) / "hoja.pdf", True,
                                   carpeta_simbolos=carpeta_simbolos, margen_mm=margen_mm,
                                   config_tablas=config_tablas, copias_localizacion=())
    except (PlanoNoComponible, PlanoInvalido, ValueError, OSError) as e:
        raise SimboloNoGuardado(f"No se pudo armar la hoja para capturarla: {e}") from None
    return HojaArmada(resultado.ruta_pdf, {d.id: d.ocupado for d in resultado.detalles})


class CacheHoja:
    """La ÚLTIMA hoja armada, para que varias capturas seguidas de la misma hoja no la armen otra
    vez (armar una hoja de verdad tarda segundos). Se reutiliza solo con la MISMA clave
    (`clave_hoja`): cualquier cambio del plano, de la biblioteca o de lo que la hoja lee la vuelve a
    armar. Una captura a la vez (`candado`)."""

    def __init__(self):
        self.candado = threading.RLock()
        self._clave: str | None = None
        self._carpeta: Path | None = None
        self._hoja: HojaArmada | None = None
        self.armadas = 0  # cuántas veces se armó (para las pruebas)

    def obtener(self, clave: str | None, armar: Callable[[Path], HojaArmada]) -> HojaArmada:
        with self.candado:
            if clave is not None and clave == self._clave and self._hoja.pdf.is_file():
                return self._hoja
            self.vaciar()
            carpeta = Path(tempfile.mkdtemp(prefix="componedor_hoja_"))
            try:
                hoja = armar(carpeta)
            except BaseException:
                shutil.rmtree(carpeta, ignore_errors=True)
                raise
            self._clave, self._carpeta, self._hoja = clave, carpeta, hoja
            self.armadas += 1
            return hoja

    def vaciar(self) -> None:
        with self.candado:
            if self._carpeta is not None:
                shutil.rmtree(self._carpeta, ignore_errors=True)
            self._clave = self._carpeta = self._hoja = None


def simbolos_marcados(valor) -> set[str]:
    """Los ids de símbolo que aparecen en `valor` (rótulo de la hoja y del proyecto): cada
    {"simbolo": "<id>", ...} a cualquier profundidad."""
    ids: set[str] = set()
    if isinstance(valor, dict):
        if isinstance(valor.get("simbolo"), str):
            ids.add(valor["simbolo"])
        for v in valor.values():
            ids |= simbolos_marcados(v)
    elif isinstance(valor, (list, tuple)):
        for v in valor:
            ids |= simbolos_marcados(v)
    return ids


def clave_hoja(texto: str, hoja, plano: Plano, carpeta_simbolos: Path | None, margen_mm,
               config_tablas=None) -> str:
    """Huella de todo lo que decide cómo sale la hoja armada: el plano entero (texto) y la hoja,
    el margen y la letra de las tablas, los símbolos de la biblioteca que la hoja tiene marcados
    (su entrada del índice y su PDF, por contenido: guardar otro símbolo no cambia la hoja) y lo
    que la hoja lee de disco: manifiestos de los detalles, formato (por contenido), plantilla y
    tablas de Excel (tamaño y fecha)."""
    h = hashlib.sha256()

    def parte(*valores) -> None:
        h.update(repr(valores).encode("utf-8") + b"\0")

    def contenido(ruta: Path | None) -> None:
        try:
            parte(str(ruta), hashlib.sha256(Path(ruta).read_bytes()).hexdigest())
        except (OSError, TypeError):
            parte(str(ruta), None)

    def estado(ruta: Path | None) -> None:
        try:
            st = Path(ruta).stat()
            parte(str(ruta), st.st_size, st.st_mtime_ns)
        except (OSError, TypeError):
            parte(str(ruta), None)

    parte(texto, hoja, margen_mm, repr(config_tablas))
    usados = sorted(simbolos_marcados((plano.rotulo, plano.rotulos_proyecto)))
    if carpeta_simbolos is not None and usados:
        indice = Path(carpeta_simbolos) / "indice.json"
        try:
            biblioteca = cargar_biblioteca(indice)
        except (BibliotecaInvalida, OSError, ValueError):
            contenido(indice)  # no se puede leer: la hoja tampoco se arma; cuenta el índice entero
        else:
            for ident in usados:
                s = biblioteca.simbolos.get(ident)
                parte(ident, repr(s))
                if s is not None:
                    contenido(s.ruta_pdf)
    for d in plano.detalles:
        contenido(d.manifiesto)
    contenido(plano.formato)
    estado(plano.plantilla)
    for t in plano.tablas:  # la misma búsqueda que al componer (una tabla guardada solo con su nombre)
        estado(ruta_tabla(t, config_tablas) if hasattr(t, "archivo") else None)
    for _, imagen in imagenes_de_hoja({"rotulo": plano.rotulo}):
        if isinstance(imagen, ImagenSp):  # de SharePoint: puede cambiar en la caché sin que cambie el plano
            estado(imagen.copia)
    return h.hexdigest()


def capturar_region(plano: Plano, rect_mm, casilla_mm: tuple[float, float], carpeta: Path | str, *,
                    carpeta_simbolos: Path | None = None,
                    margen_mm: float | None = MARGEN_POR_DEFECTO_MM, config_tablas=None,
                    origen: dict | None = None, cache: CacheHoja | None = None,
                    clave: str | None = None) -> CapturaHoja:
    """Arma la hoja `plano` sin ortofoto (o la toma de `cache` si su `clave` coincide) y deja lo
    que se ve en `rect_mm` como símbolo, ya verificado, en `carpeta`/simbolo.pdf (no toca la
    biblioteca). `casilla_mm`: la casilla útil (para la reducción y el aviso del texto). `origen`:
    lo que se suma al "origen" del índice (p. ej. el archivo y la hoja). Lanza SimboloNoGuardado."""
    carpeta = Path(carpeta)
    try:  # el mismo formato con que se compone
        formato = _formato(plano)
    except (PlanoNoComponible, ValueError, OSError) as e:
        raise SimboloNoGuardado(f"No se pudo leer el formato de la hoja: {e}") from None
    rect_mm = revisar_rect(rect_mm, formato)
    revisar_pendientes(plano, rect_mm)
    carpeta.mkdir(parents=True, exist_ok=True)
    propia = cache is None
    cache = cache or CacheHoja()
    try:
        with cache.candado, tempfile.TemporaryDirectory(prefix="componedor_captura_") as tmp:
            tmp = Path(tmp)
            hoja = cache.obtener(None if propia else clave, lambda c: armar_hoja(
                plano, c, carpeta_simbolos=carpeta_simbolos, margen_mm=margen_mm,
                config_tablas=config_tablas))
            ortofoto = _sobre_ortofoto(plano, formato.zonas[ZONA], hoja.ocupados, rect_mm)
            cortados, palabras = _aislar(hoja.pdf, rect_mm, formato.alto_mm, tmp / "solo.pdf")
            with pymupdf.open(tmp / "solo.pdf") as doc:
                dibujos = doc[0].get_drawings()
            if not dibujos:
                extra = (f" ({cortados} trazo(s) cortado(s) por el borde quedaron fuera)"
                         if cortados else "")
                raise SimboloNoGuardado(f"El rectángulo no tiene nada dibujado completo{extra}: "
                                        f"agrándelo para que abarque el símbolo entero.")
            destino = carpeta / "simbolo.pdf"
            tamano, trazos, margen, sobresale = armar_pdf_hoja(tmp / "solo.pdf", destino)
    finally:
        if propia:
            cache.vaciar()
    w, h = tamano
    ancho_c, alto_c = casilla_mm
    f = min(1.0, ancho_c / w if w > 0 else 1.0, alto_c / h if h > 0 else 1.0)
    with pymupdf.open(destino) as doc:
        texto = medir_texto(doc[0], {})
    if texto is not None and texto.altura_min_mm is not None:
        texto = TextoDelRecorte(texto.lineas, texto.altura_min_mm * f, [])
    datos_origen = {"clase": "hoja_region", **(origen or {}),
                    "rect_mm": [round(v, 3) for v in rect_mm]}
    preparado = SimboloPreparado(destino, 1.0, (round(w, 3), round(h, 3)), (ancho_c, alto_c),
                                 trazos, 1, datos_origen, texto, margen_mm=margen)
    return CapturaHoja(preparado, f, cortados, palabras, ortofoto, sobresale * f)


def armar_pdf_hoja(solo: Path, destino: Path) -> tuple[tuple[float, float], int, float, float]:
    """Copia lo que quedó en la hoja aislada (vector, tal cual) a una página del tamaño de sus
    TRAZOS más un margen y lo verifica. El tamaño del símbolo es el de sus trazos (así lo coloca y
    lo verifica `componer`); el texto que sobresale de ellos cabe en el margen (MARGEN_MM más lo
    que sobresale), para que no se pierda. Devuelve (tamaño en mm, trazos, margen en mm, lo que
    sobresale el texto en mm)."""
    with pymupdf.open(solo) as fuente:
        page = fuente[0]
        dibujos = page.get_drawings()
        palabras = page.get_text("words")
        caja = _caja_tinta(dibujos)
        todo = pymupdf.Rect(caja)
        for p in palabras:
            todo |= pymupdf.Rect(p[:4])
        sobresale = max(0.0, caja.x0 - todo.x0, caja.y0 - todo.y0, todo.x1 - caja.x1,
                        todo.y1 - caja.y1)
        margen = round(MARGEN_MM + sobresale / PT_POR_MM + 0.0005, 3)  # hacia arriba
        m = margen * PT_POR_MM
        clip = (caja + (-m, -m, m, m)) & page.rect
        dx, dy = clip.x0 - (caja.x0 - m), clip.y0 - (caja.y0 - m)
        with pymupdf.open() as nuevo:
            hoja = nuevo.new_page(width=caja.width + 2 * m, height=caja.height + 2 * m)
            hoja.show_pdf_page(pymupdf.Rect(dx, dy, dx + clip.width, dy + clip.height), fuente, 0,
                               clip=clip)
            nuevo.save(destino, garbage=4, deflate=True)
    tamano = (caja.width / PT_POR_MM, caja.height / PT_POR_MM)
    with pymupdf.open(destino) as doc:
        page = doc[0]
        quedan = page.get_drawings()
        problemas = []
        if len(quedan) != len(dibujos):
            problemas.append(f"tiene {len(quedan)} trazos y la región {len(dibujos)}")
        if len(page.get_text("words")) != len(palabras):
            problemas.append(f"tiene {len(page.get_text('words'))} palabras y la región {len(palabras)}")
        if page.get_images(full=True):
            problemas.append("tiene imágenes")
        revisar_fuentes(doc)
        if quedan:
            real = tuple(v / PT_POR_MM for v in _caja_tinta(quedan))
            esperada = (margen, margen, margen + tamano[0], margen + tamano[1])
            if any(abs(a - b) > TOL_MM for a, b in zip(real, esperada)):
                problemas.append(f"el dibujo quedó en {_mm(real)} y debía quedar en {_mm(esperada)} (mm)")
    if problemas:
        raise SimboloNoGuardado("El PDF del símbolo no pasó la verificación: "
                                + "; ".join(problemas) + ".")
    return tamano, len(quedan), margen, sobresale / PT_POR_MM


def _aislar(hoja: Path, rect_mm: RectMM, alto_mm: float, destino: Path) -> tuple[int, list[str]]:
    """Deja en `destino` la hoja con TODO lo de fuera de `rect_mm` borrado. Devuelve (trazos que
    el borde cortó, palabras que el borde cortó). Una imagen dentro: SimboloNoGuardado."""
    with pymupdf.open(hoja) as doc:
        page = doc[0]
        caja = rect_papel_a_pdf(rect_mm, alto_mm)
        imagenes = [rect_pdf_a_papel(pymupdf.Rect(i["bbox"]), alto_mm)
                    for i in page.get_image_info() if _se_cruzan_pt(pymupdf.Rect(i["bbox"]), caja)]
        if imagenes:
            donde = "; ".join("[" + ", ".join(f"{v:.1f}" for v in r) + "]" for r in imagenes[:3])
            raise SimboloNoGuardado(
                f"En el rectángulo hay {len(imagenes)} imagen(es) (firma, logo, localización…; "
                f"en mm: {donde}): un símbolo es solo vector. Dibuje el rectángulo sin ellas.")
        tocan = sum(1 for d in page.get_drawings() if _entra(d, caja))
        palabras = [p[4] for p in page.get_text("words")
                    if _se_cruzan_pt(pymupdf.Rect(p[:4]), caja)
                    and not _contiene(caja, pymupdf.Rect(p[:4]))]
        with _redactar(doc, caja) as redactada:
            solo = _reescribir(redactada, caja)
    try:
        quedan = len(solo[0].get_drawings())
        solo.save(destino, garbage=4, deflate=True)
    finally:
        solo.close()
    return max(0, tocan - quedan), palabras


LEJOS_PT = 1e5  # las franjas de redacción llegan hasta aquí: también lo que sale del papel


def _redactar(doc: pymupdf.Document, caja: pymupdf.Rect) -> pymupdf.Document:
    """Copia de la página con TODO lo de fuera de `caja` (pt) BORRADO: redacción de cuatro franjas
    que llegan mucho más allá del papel (el dibujo de una ventana puede salirse de la hoja, oculto
    por su recorte), quitando los trazos que las tocan, sus textos y sus imágenes. Como
    `simbolos._solo`, pero sin quedarse en el borde de la página."""
    ancho, alto = doc[0].rect.width, doc[0].rect.height
    nuevo = pymupdf.open()
    page = nuevo.new_page(width=ancho, height=alto)
    page.show_pdf_page(page.rect, doc, 0)
    g = LEJOS_PT
    for franja in (pymupdf.Rect(-g, -g, g, caja.y0), pymupdf.Rect(-g, caja.y1, g, g),
                   pymupdf.Rect(-g, caja.y0, caja.x0, caja.y1), pymupdf.Rect(caja.x1, caja.y0, g, caja.y1)):
        page.add_redact_annot(franja, fill=False)
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_REMOVE,
                          graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
                          text=pymupdf.PDF_REDACT_TEXT_REMOVE)
    limpio = pymupdf.open("pdf", nuevo.tobytes(garbage=4, deflate=True))
    nuevo.close()
    return limpio


def _reescribir(doc: pymupdf.Document, caja: pymupdf.Rect) -> pymupdf.Document:
    """La página redactada vuelta a escribir (vector, por el dispositivo PDF de MuPDF) desde su
    lista de visualización, limitada a `caja`: quita lo que la redacción no alcanza porque su caja
    está vacía (rellenos de área cero, invisibles) y lo que su recorte oculta del todo. Trazos,
    tipos de línea, transparencias, recortes y texto (también el invisible) quedan iguales."""
    buf = io.BytesIO()
    escritor = pymupdf.DocumentWriter(buf, "")
    dispositivo = escritor.begin_page(doc[0].rect)
    lista = mupdf.fz_new_display_list_from_page(doc[0].this)
    mupdf.fz_run_display_list(lista, dispositivo.this, mupdf.FzMatrix(),
                              mupdf.FzRect(caja.x0, caja.y0, caja.x1, caja.y1), mupdf.FzCookie())
    escritor.end_page()
    escritor.close()
    return pymupdf.open("pdf", buf.getvalue())


def _se_cruzan_pt(a: pymupdf.Rect, b: pymupdf.Rect) -> bool:
    """¿Se superponen? (pt). Una línea recta (ancho o alto 0) dentro de `b` cuenta; algo que solo
    toca el borde, no."""
    return (a.x0 < b.x1 - TOL_PT and b.x0 < a.x1 - TOL_PT and a.y0 < b.y1 - TOL_PT
            and b.y0 < a.y1 - TOL_PT)


# Los nombres de fuente que usa `componer` en la hoja. Al escribir texto, PyMuPDF reutiliza la
# fuente de la página que tenga el MISMO nombre de recurso, aunque esté dentro de un símbolo
# colocado (`Page.insert_font` mira `get_fonts`): un símbolo con «RotuloF» (la copia parcial de
# Arial de la hoja capturada) dejaría el rótulo de otra hoja con letras equivocadas. La reescritura
# (`_reescribir`) nombra las fuentes «F0», «F1»…; esto lo comprueba.
FUENTES_DE_COMPONER = frozenset({NOMBRE_EN_PDF, "helv", *NOMBRES_TABLAS.values()})


def revisar_fuentes(doc: pymupdf.Document) -> None:
    """SimboloNoGuardado si alguna fuente del símbolo se llama como una de `componer`."""
    choques = sorted({f[4] for f in doc[0].get_fonts(full=True)} & FUENTES_DE_COMPONER)
    if choques:
        raise SimboloNoGuardado(f"El PDF del símbolo trae fuentes con nombres que usa el rótulo "
                                f"({', '.join(choques)}): pondría letras equivocadas en la hoja.")


def _entra(d: dict, caja: pymupdf.Rect) -> bool:
    """¿Algo de este trazo se ve dentro de `caja`? Un relleno: si su caja la toca. Una línea: si
    alguno de sus segmentos pasa por dentro (un marco que rodea el rectángulo no entra, aunque su
    caja lo envuelva). Una curva, por su polígono de control (que la contiene)."""
    if not _se_cruzan_pt(d["rect"], caja):
        return False
    if d.get("fill") is not None:  # un relleno de área cero no se ve: no cuenta
        return d["rect"].width > TOL_PT and d["rect"].height > TOL_PT
    for item in d["items"]:
        tipo, *datos = item
        if tipo == "re":
            r = pymupdf.Rect(datos[0])
            puntos = [r.tl, r.tr, r.br, r.bl, r.tl]
        elif tipo == "qu":
            q = datos[0]
            puntos = [q.ul, q.ur, q.lr, q.ll, q.ul]
        else:  # "l" (2 puntos) o "c" (4 puntos)
            puntos = list(datos)
        if any(_segmento_entra(a, b, caja) for a, b in itertools.pairwise(puntos)):
            return True
    return False


def _segmento_entra(a, b, caja: pymupdf.Rect) -> bool:
    """¿El segmento a-b pasa por el interior de `caja`? (Liang-Barsky)."""
    x0, y0 = caja.x0 + TOL_PT, caja.y0 + TOL_PT
    x1, y1 = caja.x1 - TOL_PT, caja.y1 - TOL_PT
    dx, dy = b.x - a.x, b.y - a.y
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, a.x - x0), (dx, x1 - a.x), (-dy, a.y - y0), (dy, y1 - a.y)):
        if p == 0:
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def _contiene(caja: pymupdf.Rect, r: pymupdf.Rect) -> bool:
    return (r.x0 >= caja.x0 - TOL_PT and r.y0 >= caja.y0 - TOL_PT and r.x1 <= caja.x1 + TOL_PT
            and r.y1 <= caja.y1 + TOL_PT)


def resumen(c: CapturaHoja) -> dict:
    """Para el editor: tamaño, reducción a la casilla, trazos y avisos."""
    p = c.preparado
    return {"tamano_mm": list(p.tamano_mm), "casilla_mm": [round(v, 3) for v in p.casilla_mm],
            "reduccion": round(c.reduccion, 4), "trazos": p.trazos, "cortados": c.cortados,
            "palabras_cortadas": c.palabras_cortadas, "ortofoto": c.ortofoto,
            "texto": None if p.texto is None else {
                "aviso": p.texto.aviso(), "altura_min_mm": p.texto.altura_min_mm,
                "ilegible": p.texto.ilegible, "lineas": p.texto.lineas},
            "avisos": c.avisos()}

