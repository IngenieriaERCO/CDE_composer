"""Un símbolo de convenciones recortado de una región de un DXF (etapa 4, subfase 1).

`recortar_simbolo` le pide al Exportador Vectorial (`cde-exporter cad extract-modelspace`) la
región `ventana` (coordenadas CAD) del Model Space y guarda lo que sale como un símbolo más de la
biblioteca versión 2 (`simbolos/biblioteca/<id>.pdf` + su entrada en `indice.json`). Es una foto
del momento: si el DXF cambia después, el símbolo no cambia.

- Vector siempre: lo que dibuja el Exportador se copia tal cual (`show_pdf_page`), sin raster.
- Escala exacta a la casilla: se exporta, se mide el dibujo y se vuelve a exportar a la escala
  que hace que el dibujo llene la casilla útil (ancho o alto) sin pasarse.
- Sin texto: el texto va en la columna de descripción, no dentro del símbolo. Las capas de
  texto se quitan con `excluir_capas`; la capa de texto invisible del PDF sirve de detector: si
  queda texto, el símbolo NO se guarda y el error dice qué textos y en qué capas. Si una capa
  tiene texto y también dibujo, se dice tal cual y se para (no se recortan trazos).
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

from componedor.biblioteca_simbolos import (
    _ID,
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
TEXTOS_EN_EL_ERROR = 12  # cuántos textos se nombran en el error (el resto se cuenta)


class SimboloNoGuardado(ValueError):
    """El recorte no se pudo guardar como símbolo; la biblioteca quedó como estaba."""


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

def capas_con_texto(manifiesto: dict) -> dict[str, list[str]]:
    """{capa con texto: tipos de lo OTRO que dibuja esa capa} según `entities.by_layer`."""
    filas = (manifiesto.get("entities") or {}).get("by_layer") or []
    texto, otros = {}, {}
    for f in filas:
        capa, tipo = str(f.get("layer")), str(f.get("entity_type", "")).upper()
        if tipo in TIPOS_TEXTO:
            texto.setdefault(capa, [])
        else:
            otros.setdefault(capa, []).append(f"{tipo} ×{f.get('count', '?')}")
    return {capa: otros.get(capa, []) for capa in sorted(texto)}


def _caja_tinta(dibujos: list[dict]) -> pymupdf.Rect:
    """La caja de los trazos (pt) con mínimos y máximos, como la mide `componer`. No con la unión de
    PyMuPDF (`Rect |=`): se salta los rectángulos vacíos, y una línea recta horizontal o vertical
    tiene alto o ancho 0."""
    return pymupdf.Rect(min(d["rect"].x0 for d in dibujos), min(d["rect"].y0 for d in dibujos),
                        max(d["rect"].x1 for d in dibujos), max(d["rect"].y1 for d in dibujos))


def revisar_exportado(pdf: Path, manifiesto: dict) -> pymupdf.Rect:
    """La caja del dibujo (pt, en la página del paquete) o SimboloNoGuardado si lo exportado no
    sirve como símbolo: texto, imágenes, máscara, entidades sin recortar, escala no garantizada,
    validación fallida o nada dibujado."""
    with pymupdf.open(pdf) as doc:
        page = doc[0]
        palabras = list(dict.fromkeys(p[4] for p in page.get_text("words")))  # sin repetir
        imagenes = len(page.get_images(full=True))
        dibujos = page.get_drawings()
    if palabras:
        raise SimboloNoGuardado(_error_texto(palabras, capas_con_texto(manifiesto)))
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
    return _caja_tinta(dibujos)


def _error_texto(palabras: list[str], capas: dict[str, list[str]]) -> str:
    nombrados = ", ".join(f"«{p}»" for p in palabras[:TEXTOS_EN_EL_ERROR])
    if len(palabras) > TEXTOS_EN_EL_ERROR:
        nombrados += f" y {len(palabras) - TEXTOS_EN_EL_ERROR} más"
    lineas = [(f"El recorte trae texto: {nombrados}. El texto va en la descripción, no dentro "
               f"del símbolo, así que el símbolo NO se guardó.")]
    if not capas:
        lineas.append("El manifiesto no dice en qué capa está ese texto; revise el DXF.")
        return "\n".join(lineas)
    lineas.append("Capas con texto en la región: " + ", ".join(capas) + ".")
    mixtas = {c: o for c, o in capas.items() if o}
    for capa, otros in mixtas.items():
        lineas.append(f"La capa «{capa}» tiene texto y TAMBIÉN dibujo ({', '.join(otros)}): "
                      f"si se excluye, se pierde ese dibujo. Este recorte no se puede guardar "
                      f"como símbolo así; separe el texto en otra capa en el DXF o elija otra "
                      f"región.")
    if not mixtas:
        lineas.append("Vuelva a recortar quitando esas capas: --excluir-capas "
                      + ",".join(capas))
    return "\n".join(lineas)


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
        if page.get_images(full=True) or page.get_text("words"):
            problemas.append("tiene imágenes o texto")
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


def _sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def _guardar(ruta_indice: Path, entradas: list[dict], entrada: dict, pdf_nuevo: Path,
             reemplazar: bool, para_borrar: Path | None) -> list[Path]:
    """Mueve lo viejo (si se reemplaza), pone el PDF nuevo y escribe el índice."""
    ident = entrada["id"]
    destino = ruta_pdf_simbolo(ruta_indice, ident)
    movidos = []
    existe = any(isinstance(e, dict) and e.get("id") == ident for e in entradas)
    if existe or destino.exists():
        if not reemplazar:  # ya se revisó antes de exportar; por si cambió mientras tanto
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
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(pdf_nuevo), destino)
    nuevas = [entrada if isinstance(e, dict) and e.get("id") == ident else e for e in entradas]
    if not existe:
        nuevas.append(entrada)
    escribir_indice_v2(ruta_indice, nuevas)
    return movidos


def _error_existe(ident: str) -> str:
    return (f"Ya hay un símbolo «{ident}» en la biblioteca: no se sobrescribe. Elija otro id o "
            f"pida reemplazarlo (--reemplazar; el viejo se mueve a _para_borrar).")


# --- todo junto -------------------------------------------------------------------------------

def recortar_simbolo(dxf: Path | str, ventana, ident: str, descripcion: str,
                     ruta_indice: Path | str, comando: tuple[str, ...],
                     casilla_mm: tuple[float, float], *, excluir_capas=(), capas=(),
                     estilo: EstiloImpresion | None = None, imprimir_transparencia: bool = True,
                     reemplazar: bool = False, para_borrar: Path | str | None = None,
                     fecha: str | None = None) -> InformeSimbolo:
    """Recorta `ventana` = (xmin, ymin, xmax, ymax) del Model Space de `dxf` y la guarda como el
    símbolo `ident` de la biblioteca de `ruta_indice`, ajustado a `casilla_mm` (ancho, alto)."""
    dxf, ruta_indice = Path(dxf), Path(ruta_indice)
    excluir_capas, capas = [c for c in excluir_capas if c], [c for c in capas if c]
    if not isinstance(ident, str) or not _ID.fullmatch(ident):
        raise SimboloNoGuardado(f"El id debe tener solo letras, números, «_» o «-» (es el nombre "
                                f"de su PDF); tiene {ident!r}.")
    if not dxf.is_file():
        raise SimboloNoGuardado(f"No se encontró el DXF '{dxf}'.")
    x0, y0, x1, y1 = (float(v) for v in ventana)
    if not (x1 > x0 and y1 > y0):
        raise SimboloNoGuardado("La región debe ser xmin ymin xmax ymax, con xmax > xmin y "
                                "ymax > ymin.")
    ancho_c, alto_c = casilla_mm
    if not (ancho_c > 0 and alto_c > 0):
        raise SimboloNoGuardado(f"La casilla útil debe medir más de 0 mm; mide {casilla_mm}.")
    entradas = leer_indice_crudo(ruta_indice)
    if not reemplazar and (any(isinstance(e, dict) and e.get("id") == ident for e in entradas)
                           or ruta_pdf_simbolo(ruta_indice, ident).exists()):
        raise SimboloNoGuardado(_error_existe(ident))

    with tempfile.TemporaryDirectory(prefix="componedor_simbolo_") as tmp:
        tmp = Path(tmp)
        # Primera escala: la región entera cabe en la casilla si el dibujo está en metros; luego
        # se corrige con lo que se midió (el dibujo cambia de tamaño en proporción a 1/N).
        n = max((x1 - x0) * 1000 / ancho_c, (y1 - y0) * 1000 / alto_c)
        for pasada in range(1, PASADAS_MAX + 1):
            pdf, manifiesto = _exportar(comando, dxf, (x0, y0, x1, y1), n, tmp / f"p{pasada}",
                                        capas, excluir_capas, estilo, imprimir_transparencia)
            caja = revisar_exportado(pdf, manifiesto)
            razon = max(caja.width / PT_POR_MM / ancho_c, caja.height / PT_POR_MM / alto_c)
            if abs(razon - 1) <= TOL_ESCALA:
                break
            n *= razon
        else:
            raise SimboloNoGuardado(f"No se llegó a la escala exacta en {PASADAS_MAX} "
                                    f"exportaciones (el dibujo llena {razon:.1%} de la casilla).")
        tamano, trazos = armar_pdf(pdf, caja, tmp / f"{ident}.pdf")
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
        entrada = entrada_v2(ident, descripcion, tamano, MARGEN_MM, trazos, 1, origen,
                             fecha or date.today().isoformat())
        movidos = _guardar(ruta_indice, entradas, entrada, tmp / f"{ident}.pdf", reemplazar,
                           Path(para_borrar) if para_borrar is not None else None)
    return InformeSimbolo(ident, ruta_pdf_simbolo(ruta_indice, ident), ruta_indice, n,
                          (round(tamano[0], 3), round(tamano[1], 3)), (ancho_c, alto_c), trazos,
                          pasada, movidos)


def texto_informe(informe: InformeSimbolo) -> str:
    """Resumen de `recortar-simbolo`."""
    w, h = informe.tamano_mm
    lineas = [f"Símbolo «{informe.ident}» guardado (vector, sin imágenes ni texto).",
              f"PDF: {informe.ruta_pdf}",
              f"Índice: {informe.ruta_indice}",
              (f"Escala {texto_escala(informe.denominador)}: el dibujo mide {w:.2f} × {h:.2f} mm "
               f"y la casilla útil {informe.casilla_mm[0]:.2f} × {informe.casilla_mm[1]:.2f} mm "
               f"({informe.pasadas} exportación{'' if informe.pasadas == 1 else 'es'}), "
               f"{informe.trazos} trazos.")]
    if informe.movidos:
        lineas.append("Lo viejo se MOVIÓ para borrar (bórrelo cuando lo confirme): "
                      + ", ".join(str(m) for m in informe.movidos))
    return "\n".join(lineas)


__all__ = ["InformeSimbolo", "SimboloNoGuardado", "casilla_util",
           "recortar_simbolo", "texto_informe"]
