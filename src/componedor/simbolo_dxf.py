"""Un símbolo de convenciones recortado de una región de un DXF (etapa 4, subfase 1).

`recortar_simbolo` le pide al Exportador Vectorial (`cde-exporter cad extract-modelspace`) la
región `ventana` (coordenadas CAD) del Model Space y guarda lo que sale como un símbolo más de la
biblioteca versión 2 (`simbolos/biblioteca/<id>.pdf` + su entrada en `indice.json`). Es una foto
del momento: si el DXF cambia después, el símbolo no cambia.

- Vector siempre: lo que dibuja el Exportador se copia tal cual (`show_pdf_page`), sin raster.
- Escala exacta a la casilla: se exporta, se mide el dibujo y se vuelve a exportar a la escala
  que hace que el dibujo llene la casilla útil (ancho o alto) sin pasarse.
- Literal, como una captura: el texto del recorte entra al símbolo tal cual, como trazos (así lo
  dibuja el Exportador; la capa de texto invisible del paquete también se copia). Quitar capas
  con `excluir_capas` es VOLUNTARIO. Si hay texto, se avisa (sin bloquear) la altura aproximada
  de la letra más pequeña en mm de papel a la escala final, y si queda por debajo de
  LETRA_MINIMA_MM («texto probablemente ilegible»). La altura sale de la capa de texto invisible:
  el Exportador escribe cada línea en Helvetica con tamaño = altura de mayúscula / 0,718
  (`HELVETICA_CAP_HEIGHT` de `cde_exporter`), así que altura ≈ tamaño × 0,718. Sin esa capa no
  se puede medir y se dice.
- Siguen prohibidos: imágenes, máscara, entidades sin recortar en el borde, escala no
  garantizada, validación fallida y región vacía.
- Recto: sin giro en esta subfase.
- Un id que ya existe es un error, salvo `reemplazar=True`: el PDF viejo y una copia del índice
  se MUEVEN a `_para_borrar/simbolos_<fecha>/` (no se borra nada).

El DXF solo se lee (el Exportador trabaja sobre una copia).
"""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import pymupdf

from componedor import exportador_instalado
from componedor.biblioteca_simbolos import (
    _ID,
    CARPETA_PDF,
    VERSION,
    entrada_v2,
    escribir_indice_v2,
    ruta_pdf_simbolo,
)
from componedor.estilos_impresion import EstiloImpresion
from componedor.formato import Formato
from componedor.rotulo_formato import CampoConvenciones
from componedor.simbolos import MARGEN_MM, TOL_MM

PT_POR_MM = 72 / 25.4
PASADAS_MAX = 4  # exportaciones como mucho para llegar a la escala exacta
TOL_ESCALA = 0.002  # el dibujo llena la casilla con 0,2 % de diferencia como mucho
TIPOS_TEXTO = ("TEXT", "MTEXT", "ATTRIB", "ATTDEF", "DIMENSION", "ARC_DIMENSION",
               "LARGE_RADIAL_DIMENSION", "MULTILEADER", "MLEADER", "ACAD_TABLE", "TOLERANCE")
LETRA_MINIMA_MM = 0.8  # por debajo, «texto probablemente ilegible» (aviso, no bloqueo)
CAP_HELVETICA = 0.718  # la del Exportador en su capa de texto invisible (HELVETICA_CAP_HEIGHT)


class SimboloNoGuardado(ValueError):
    """El recorte no se pudo guardar como símbolo; la biblioteca quedó como estaba."""


@dataclass(frozen=True)
class TextoDelRecorte:
    """El texto que trae el recorte (entra al símbolo tal cual): solo para avisar."""
    lineas: int  # líneas de texto halladas en la capa de texto invisible
    altura_min_mm: float | None  # la letra más pequeña (altura de mayúscula, mm de papel); None: no se pudo medir
    capas: list[str]  # capas con texto según el manifiesto
    motivo: str = ""  # por qué no se pudo medir

    @property
    def ilegible(self) -> bool:
        return self.altura_min_mm is not None and self.altura_min_mm < LETRA_MINIMA_MM

    def aviso(self) -> str:
        if self.altura_min_mm is None:
            return (f"El recorte trae texto (capas: {', '.join(self.capas) or '?'}), pero no se pudo "
                    f"medir el tamaño de la letra: {self.motivo}.")
        h = self.altura_min_mm
        medida = f"{h:.2f}" if h >= 0.1 else f"{h:.3f}"  # una letra diminuta no se redondea a 0,01
        texto = (f"El recorte trae texto: la letra más pequeña mide unos {medida} mm de alto en "
                 f"el papel").replace(".", ",")
        if self.ilegible:
            texto += f" (menos de {LETRA_MINIMA_MM:g} mm: texto probablemente ilegible)".replace(".", ",")
        return texto + "."


@dataclass(frozen=True)
class SimboloPreparado:
    """Un símbolo recortado y verificado, todavía sin guardar en la biblioteca."""
    pdf: Path  # el PDF del símbolo (en una carpeta de trabajo)
    denominador: float  # escala 1:N final
    tamano_mm: tuple[float, float]  # el dibujo, sin margen
    casilla_mm: tuple[float, float]
    trazos: int
    pasadas: int
    origen: dict  # lo que va en "origen" del índice
    texto: TextoDelRecorte | None = None  # None: el recorte no trae texto
    capas: list[dict] = field(default_factory=list)  # [{nombre, texto: bool}] de la región
    margen_mm: float = MARGEN_MM  # alrededor del dibujo en su página (más si el texto sobresale)


@dataclass(frozen=True)
class InformeSimbolo:
    ident: str
    ruta_pdf: Path
    ruta_indice: Path
    denominador: float  # escala 1:N final
    tamano_mm: tuple[float, float]  # el dibujo, sin margen
    casilla_mm: tuple[float, float]  # la casilla útil a la que se ajustó
    trazos: int
    pasadas: int  # exportaciones hechas
    movidos: list[Path] = field(default_factory=list)  # a _para_borrar (al reemplazar)
    texto: TextoDelRecorte | None = None


# --- la casilla -------------------------------------------------------------------------------

def casilla_util(formato: Formato) -> tuple[float, float]:
    """(ancho, alto) en mm donde cabe un símbolo en CUALQUIER casilla de Convenciones: la más
    angosta y la más baja, menos el relleno del rótulo a cada lado (como `colocar_simbolo`)."""
    rotulo = formato.rotulo
    campo = next((c for c in (rotulo.campos.values() if rotulo else [])
                  if isinstance(c, CampoConvenciones)), None)
    if campo is None or not campo.simbolos:
        raise SimboloNoGuardado("El formato no tiene casillas de Convenciones: no se sabe a qué "
                                "tamaño ajustar el símbolo.")
    r = rotulo.relleno_mm
    ancho = min(c.rect[2] - c.rect[0] for c in campo.simbolos) - 2 * r
    alto = min(c.rect[3] - c.rect[1] for c in campo.simbolos) - 2 * r
    return ancho, alto


# --- exportar -----------------------------------------------------------------------------------

def texto_escala(n: float) -> str:
    """«1:N» con hasta 4 decimales (sin ceros de sobra)."""
    texto = f"{n:.4f}".rstrip("0").rstrip(".")
    return f"1:{texto}"


def _exportar(comando: tuple[str, ...], dxf: Path, ventana, denominador: float, prefijo: Path,
              capas, excluir_capas, estilo: EstiloImpresion | None,
              imprimir_transparencia: bool) -> tuple[Path, dict]:
    """Un paquete del Exportador de la región (PDF y manifiesto ya leído)."""
    if exportador_instalado.es_interno(comando):  # el del mismo Python: si falta, decirlo claro
        motivo = exportador_instalado.motivo_no_disponible()
        if motivo:
            raise SimboloNoGuardado(motivo)
    args = [*comando, "cad", "extract-modelspace", str(dxf), "--output-prefix", str(prefijo),
            "--window", *(repr(float(v)) for v in ventana), "--scale", texto_escala(denominador),
            "--margin-mm", repr(MARGEN_MM), "--plot-style",
            str(estilo.ruta) if estilo is not None else "ninguna", "--overwrite"]
    if capas:
        args += ["--layers", ",".join(capas)]
    if excluir_capas:
        args += ["--exclude-layers", ",".join(excluir_capas)]
    if not imprimir_transparencia:
        args.append("--no-print-transparency")
    entorno = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    try:
        hecho = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", env=entorno, check=False)
    except OSError as e:
        raise SimboloNoGuardado(f"No se pudo lanzar el Exportador ({comando[0]}): {e}") from e
    pdf, manifiesto = prefijo.with_suffix(".pdf"), prefijo.with_suffix(".manifest.json")
    if hecho.returncode != 0 or not pdf.is_file() or not manifiesto.is_file():
        cola = "\n".join((hecho.stderr or hecho.stdout or "").strip().splitlines()[-8:])
        raise SimboloNoGuardado(f"El Exportador no pudo recortar la región (código "
                                f"{hecho.returncode}):\n{cola}")
    return pdf, json.loads(manifiesto.read_text(encoding="utf-8"))


# --- revisar lo exportado ---------------------------------------------------------------------

def capas_de_la_region(manifiesto: dict) -> list[dict]:
    """[{nombre, texto}] de las capas que dibuja el recorte (`entities.by_layer`), por nombre."""
    filas = (manifiesto.get("entities") or {}).get("by_layer") or []
    capas: dict[str, bool] = {}
    for f in filas:
        capa = str(f.get("layer"))
        capas[capa] = capas.get(capa, False) or str(f.get("entity_type", "")).upper() in TIPOS_TEXTO
    return [{"nombre": c, "texto": capas[c]} for c in sorted(capas)]


def medir_texto(page: pymupdf.Page, manifiesto: dict) -> TextoDelRecorte | None:
    """El texto del recorte y su letra más pequeña (mm de papel), de la capa de texto invisible
    del paquete. None si no hay texto."""
    capas = [c["nombre"] for c in capas_de_la_region(manifiesto) if c["texto"]]
    alturas = []
    for bloque in page.get_text("rawdict")["blocks"]:
        for linea in bloque.get("lines", []):
            for span in linea["spans"]:
                if "".join(ch["c"] for ch in span["chars"]).strip() and span["size"] > 0:
                    alturas.append(span["size"] * CAP_HELVETICA / PT_POR_MM)
    if alturas:
        return TextoDelRecorte(len(alturas), min(alturas), capas)
    if capas:
        return TextoDelRecorte(0, None, capas, "el PDF no trae la capa de texto invisible")
    return None


def _caja_tinta(dibujos: list[dict]) -> pymupdf.Rect:
    """La caja de los trazos (pt) con mínimos y máximos, como la mide `componer`. No con la unión de
    PyMuPDF (`Rect |=`): se salta los rectángulos vacíos, y una línea recta horizontal o vertical
    tiene alto o ancho 0."""
    return pymupdf.Rect(min(d["rect"].x0 for d in dibujos), min(d["rect"].y0 for d in dibujos),
                        max(d["rect"].x1 for d in dibujos), max(d["rect"].y1 for d in dibujos))


def revisar_exportado(pdf: Path, manifiesto: dict) -> tuple[pymupdf.Rect, TextoDelRecorte | None]:
    """(caja del dibujo en pt de la página del paquete, el texto que trae) o SimboloNoGuardado si
    lo exportado no sirve como símbolo: imágenes, máscara, entidades sin recortar, escala no
    garantizada, validación fallida o nada dibujado. El texto NO bloquea: entra tal cual."""
    with pymupdf.open(pdf) as doc:
        page = doc[0]
        imagenes = len(page.get_images(full=True))
        dibujos = page.get_drawings()
        texto = medir_texto(page, manifiesto)
    problemas = []
    if imagenes:
        problemas.append(f"trae {imagenes} imagen(es): un símbolo es solo vector")
    dibujo = (manifiesto.get("pdf") or {}).get("drawing") or {}
    if dibujo.get("mask"):
        problemas.append("lleva una máscara (el Exportador no pudo recortar algo en el borde de "
                         "la región y lo tapó)")
    clip = (manifiesto.get("selection") or {}).get("clip") or {}
    if clip.get("not_clipped"):
        problemas.append(f"{len(clip['not_clipped'])} entidad(es) no se pudieron recortar en el "
                         f"borde de la región")
    if not (manifiesto.get("scale") or {}).get("physical_scale_guaranteed", False):
        problemas.append("el Exportador no garantiza la escala física")
    validacion = (manifiesto.get("validation") or {}).get("status", "")
    criticos = ((manifiesto.get("notices") or {}).get("counts") or {}).get("critical", 0)
    if str(validacion).startswith("fail") or criticos:
        problemas.append(f"la validación del Exportador no pasó ({validacion}, {criticos} "
                         f"aviso(s) crítico(s))")
    if not dibujos:
        problemas.append("la región no tiene nada dibujado")
    if problemas:
        raise SimboloNoGuardado("El recorte no se guardó como símbolo: "
                                + "; ".join(problemas) + ".")
    return _caja_tinta(dibujos), texto


# --- el PDF del símbolo -----------------------------------------------------------------------

def armar_pdf(pdf_paquete: Path, caja_pt: pymupdf.Rect, destino: Path) -> tuple[tuple[float, float], int]:
    """Copia el dibujo del paquete (vector, tal cual) a una página del tamaño del dibujo más
    MARGEN_MM por lado y lo verifica. Devuelve (tamano_mm del dibujo, trazos)."""
    m = MARGEN_MM * PT_POR_MM
    with pymupdf.open(pdf_paquete) as fuente:
        n_fuente = len(fuente[0].get_drawings())
        clip = (caja_pt + (-m, -m, m, m)) & fuente[0].rect
        ancho, alto = caja_pt.width + 2 * m, caja_pt.height + 2 * m
        dx, dy = clip.x0 - (caja_pt.x0 - m), clip.y0 - (caja_pt.y0 - m)
        with pymupdf.open() as nuevo:
            page = nuevo.new_page(width=ancho, height=alto)
            page.show_pdf_page(pymupdf.Rect(dx, dy, dx + clip.width, dy + clip.height),
                               fuente, 0, clip=clip)
            nuevo.save(destino, garbage=4, deflate=True)
    tamano = (caja_pt.width / PT_POR_MM, caja_pt.height / PT_POR_MM)
    with pymupdf.open(destino) as doc:
        page = doc[0]
        dibujos = page.get_drawings()
        problemas = []
        if len(dibujos) != n_fuente:
            problemas.append(f"tiene {len(dibujos)} trazos y el recorte {n_fuente}")
        if page.get_images(full=True):
            problemas.append("tiene imágenes")
        if dibujos:
            caja = _caja_tinta(dibujos)
            esperada = (MARGEN_MM, MARGEN_MM, MARGEN_MM + tamano[0], MARGEN_MM + tamano[1])
            real = tuple(v / PT_POR_MM for v in caja)
            if any(abs(a - b) > TOL_MM for a, b in zip(real, esperada)):
                problemas.append(f"el dibujo quedó en {_mm(real)} y debía quedar en "
                                 f"{_mm(esperada)} (mm)")
    if problemas:
        raise SimboloNoGuardado("El PDF del símbolo no pasó la verificación: "
                                + "; ".join(problemas) + ".")
    return tamano, len(dibujos)


def _mm(caja) -> str:
    return "[" + ", ".join(f"{v:.2f}" for v in caja) + "]"


# --- la biblioteca ----------------------------------------------------------------------------

def leer_indice_crudo(ruta_indice: Path) -> list[dict]:
    """Los símbolos del índice versión 2 tal cual (lista vacía si el índice no existe)."""
    if not ruta_indice.is_file():
        return []
    try:
        datos = json.loads(ruta_indice.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SimboloNoGuardado(f"No se pudo leer el índice '{ruta_indice}': {e}") from e
    if not isinstance(datos, dict) or datos.get("version") != VERSION:
        raise SimboloNoGuardado(f"El índice '{ruta_indice}' no es de la versión {VERSION}; pase "
                                f"primero la biblioteca con «migrar-simbolos».")
    lista = datos.get("simbolos")
    if not isinstance(lista, list):
        raise SimboloNoGuardado(f"El índice '{ruta_indice}' no tiene la lista «simbolos».")
    return lista


def id_existe(ruta_indice: Path | str, ident: str) -> bool:
    """¿Ya hay un símbolo con ese id (en el índice o su PDF en la carpeta)?"""
    ruta_indice = Path(ruta_indice)
    return (any(isinstance(e, dict) and e.get("id") == ident for e in leer_indice_crudo(ruta_indice))
            or ruta_pdf_simbolo(ruta_indice, ident).exists())


def revisar_id(ident) -> str:
    if not isinstance(ident, str) or not _ID.fullmatch(ident):
        raise SimboloNoGuardado(f"El id debe tener solo letras, números, «_» o «-» (es el nombre "
                                f"de su PDF); tiene {ident!r}.")
    return ident


def _sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def _error_existe(ident: str) -> str:
    return (f"Ya hay un símbolo «{ident}» en la biblioteca: no se sobrescribe. Elija otro id o "
            f"pida reemplazarlo (--reemplazar; el viejo se mueve a _para_borrar).")


def preparar_biblioteca_prueba(carpeta: Path | str, indice_real: Path | str) -> bool:
    """Una biblioteca de PRUEBA en `carpeta`: si todavía no tiene indice.json, se COPIA la real
    (índice y PDF; la real no se toca), para empezar igual que ella. True si la copió."""
    carpeta, indice_real = Path(carpeta), Path(indice_real)
    if (carpeta / "indice.json").exists():
        return False
    carpeta.mkdir(parents=True, exist_ok=True)
    if not indice_real.is_file():
        escribir_indice_v2(carpeta / "indice.json", [])
        return True
    pdfs = indice_real.parent / CARPETA_PDF
    if pdfs.is_dir():
        shutil.copytree(pdfs, carpeta / CARPETA_PDF, dirs_exist_ok=True)
    shutil.copy2(indice_real, carpeta / "indice.json")
    return True


# --- recortar (sin guardar) y guardar ----------------------------------------------------------

def preparar_simbolo(dxf: Path | str, ventana, comando: tuple[str, ...],
                     casilla_mm: tuple[float, float], carpeta: Path | str, *, excluir_capas=(),
                     capas=(), estilo: EstiloImpresion | None = None,
                     imprimir_transparencia: bool = True) -> SimboloPreparado:
    """Recorta `ventana` = (xmin, ymin, xmax, ymax) del Model Space de `dxf` a la escala que
    llena `casilla_mm` y deja el PDF del símbolo, ya verificado, en `carpeta`/simbolo.pdf. No
    toca la biblioteca."""
    dxf, carpeta = Path(dxf), Path(carpeta)
    excluir_capas, capas = [c for c in excluir_capas if c], [c for c in capas if c]
    if not dxf.is_file():
        raise SimboloNoGuardado(f"No se encontró el DXF '{dxf}'.")
    x0, y0, x1, y1 = (float(v) for v in ventana)
    if not (x1 > x0 and y1 > y0):
        raise SimboloNoGuardado("La región debe ser xmin ymin xmax ymax, con xmax > xmin y "
                                "ymax > ymin.")
    ancho_c, alto_c = casilla_mm
    if not (ancho_c > 0 and alto_c > 0):
        raise SimboloNoGuardado(f"La casilla útil debe medir más de 0 mm; mide {casilla_mm}.")
    carpeta.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="componedor_simbolo_") as tmp:
        tmp = Path(tmp)
        # Primera escala: la región entera cabe en la casilla si el dibujo está en metros; luego
        # se corrige con lo que se midió (el dibujo cambia de tamaño en proporción a 1/N).
        n = max((x1 - x0) * 1000 / ancho_c, (y1 - y0) * 1000 / alto_c)
        for pasada in range(1, PASADAS_MAX + 1):
            pdf, manifiesto = _exportar(comando, dxf, (x0, y0, x1, y1), n, tmp / f"p{pasada}",
                                        capas, excluir_capas, estilo, imprimir_transparencia)
            caja, texto = revisar_exportado(pdf, manifiesto)
            razon = max(caja.width / PT_POR_MM / ancho_c, caja.height / PT_POR_MM / alto_c)
            if abs(razon - 1) <= TOL_ESCALA:
                break
            n *= razon
        else:
            raise SimboloNoGuardado(f"No se llegó a la escala exacta en {PASADAS_MAX} "
                                    f"exportaciones (el dibujo llena {razon:.1%} de la casilla).")
        destino = carpeta / "simbolo.pdf"
        tamano, trazos = armar_pdf(pdf, caja, destino)
    if tamano[0] > ancho_c + TOL_MM or tamano[1] > alto_c + TOL_MM:
        raise SimboloNoGuardado(f"El símbolo mide {tamano[0]:.2f} × {tamano[1]:.2f} mm y la "
                                f"casilla {ancho_c:.2f} × {alto_c:.2f} mm.")
    estilo_usado = (manifiesto.get("options") or {}).get("plot_style") or {}
    origen = {"clase": "dxf_zona", "dxf": dxf.name, "sha256": _sha256(dxf),
              "ventana_cad": [x0, y0, x1, y1], "escala": texto_escala(n)}
    if capas:
        origen["capas"] = capas
    if excluir_capas:
        origen["excluir_capas"] = excluir_capas
    origen["ctb"] = estilo_usado.get("name")
    origen["ctb_sha256"] = estilo_usado.get("sha256")
    origen["imprimir_transparencia"] = imprimir_transparencia
    capas_region = capas_de_la_region(manifiesto)
    return SimboloPreparado(destino, n, (round(tamano[0], 3), round(tamano[1], 3)),
                            (ancho_c, alto_c), trazos, pasada, origen, texto, capas_region)


def guardar_simbolo(preparado: SimboloPreparado, ident: str, descripcion: str,
                    ruta_indice: Path | str, *, reemplazar: bool = False,
                    para_borrar: Path | str | None = None,
                    fecha: str | None = None) -> InformeSimbolo:
    """Pone el símbolo preparado en la biblioteca (`simbolos/biblioteca/<id>.pdf` + su entrada
    en el índice). Un id que ya existe es error salvo `reemplazar`: entonces el PDF viejo y una
    copia del índice se MUEVEN a `para_borrar`/simbolos_<fecha-hora>/. El PDF preparado se
    MUEVE a la biblioteca."""
    ruta_indice = Path(ruta_indice)
    revisar_id(ident)
    if not isinstance(descripcion, str):
        raise SimboloNoGuardado("La descripción debe ser un texto.")
    if not preparado.pdf.is_file():
        raise SimboloNoGuardado("El símbolo preparado ya no está: vuelva a recortarlo.")
    entradas = leer_indice_crudo(ruta_indice)
    destino = ruta_pdf_simbolo(ruta_indice, ident)
    existe = any(isinstance(e, dict) and e.get("id") == ident for e in entradas)
    movidos = []
    if existe or destino.exists():
        if not reemplazar:
            raise SimboloNoGuardado(_error_existe(ident))
        if para_borrar is None:
            raise SimboloNoGuardado("Para reemplazar un símbolo hace falta la carpeta para borrar.")
        carpeta = Path(para_borrar) / f"simbolos_{datetime.now():%Y%m%d-%H%M%S}"
        carpeta.mkdir(parents=True, exist_ok=True)
        if ruta_indice.is_file():
            shutil.copy2(ruta_indice, carpeta / ruta_indice.name)
            movidos.append(carpeta / ruta_indice.name)
        if destino.exists():
            shutil.move(str(destino), carpeta / destino.name)
            movidos.append(carpeta / destino.name)
    entrada = entrada_v2(ident, descripcion, preparado.tamano_mm, preparado.margen_mm, preparado.trazos, 1,
                         preparado.origen, fecha or date.today().isoformat())
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(preparado.pdf), destino)
    nuevas = [entrada if isinstance(e, dict) and e.get("id") == ident else e for e in entradas]
    if not existe:
        nuevas.append(entrada)
    escribir_indice_v2(ruta_indice, nuevas)
    return InformeSimbolo(ident, destino, ruta_indice, preparado.denominador, preparado.tamano_mm,
                          preparado.casilla_mm, preparado.trazos, preparado.pasadas, movidos,
                          preparado.texto)


def recortar_simbolo(dxf: Path | str, ventana, ident: str, descripcion: str,
                     ruta_indice: Path | str, comando: tuple[str, ...],
                     casilla_mm: tuple[float, float], *, excluir_capas=(), capas=(),
                     estilo: EstiloImpresion | None = None, imprimir_transparencia: bool = True,
                     reemplazar: bool = False, para_borrar: Path | str | None = None,
                     fecha: str | None = None) -> InformeSimbolo:
    """`preparar_simbolo` y `guardar_simbolo` juntos (la orden `recortar-simbolo`). El id se
    revisa antes de exportar: si ya existe y no se pide reemplazar, no se exporta nada."""
    revisar_id(ident)
    if not reemplazar and id_existe(ruta_indice, ident):
        raise SimboloNoGuardado(_error_existe(ident))
    with tempfile.TemporaryDirectory(prefix="componedor_simbolo_") as tmp:
        preparado = preparar_simbolo(dxf, ventana, comando, casilla_mm, tmp,
                                     excluir_capas=excluir_capas, capas=capas, estilo=estilo,
                                     imprimir_transparencia=imprimir_transparencia)
        return guardar_simbolo(preparado, ident, descripcion, ruta_indice, reemplazar=reemplazar,
                               para_borrar=para_borrar, fecha=fecha)


def texto_informe(informe: InformeSimbolo) -> str:
    """Resumen de `recortar-simbolo`."""
    w, h = informe.tamano_mm
    lineas = [f"Símbolo «{informe.ident}» guardado (vector, sin imágenes).",
              f"PDF: {informe.ruta_pdf}",
              f"Índice: {informe.ruta_indice}",
              (f"Escala {texto_escala(informe.denominador)}: el dibujo mide {w:.2f} × {h:.2f} mm "
               f"y la casilla útil {informe.casilla_mm[0]:.2f} × {informe.casilla_mm[1]:.2f} mm "
               f"({informe.pasadas} exportación{'' if informe.pasadas == 1 else 'es'}), "
               f"{informe.trazos} trazos.")]
    if informe.texto is not None:
        lineas.append("Aviso: " + informe.texto.aviso())
    if informe.movidos:
        lineas.append("Lo viejo se MOVIÓ para borrar (bórrelo cuando lo confirme): "
                      + ", ".join(str(m) for m in informe.movidos))
    return "\n".join(lineas)


__all__ = ["InformeSimbolo", "SimboloNoGuardado", "SimboloPreparado", "casilla_util",
           "guardar_simbolo", "id_existe", "preparar_biblioteca_prueba", "preparar_simbolo",
           "recortar_simbolo", "texto_informe"]
