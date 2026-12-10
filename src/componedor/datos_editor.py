"""Datos e imágenes para el editor HTML de planos (subfase 3.2; el editor es la 3.3).

`preparar_editor` escribe en una carpeta:
  - editor_datos.json: hoja, zonas (solo `area_dibujo` editable), elementos fijos de la
    plantilla, detalles aceptados (con su miniatura) y rechazados (con sus motivos);
  - plantilla.png: la hoja base con el rótulo, SIN detalles y SIN la rosa de los vientos
    (subfase 4.1: la rosa se mueve, así que el editor la dibuja aparte);
  - plantilla.svg (4.3f): la misma hoja base en VECTOR (nítida a cualquier zoom); el editor.html
    la incrusta en lugar del PNG;
  - rosa.png: la rosa sola, transparente (si el formato tiene plantilla y declara la rosa);
  - miniaturas/<id>.png: una por detalle aceptado (transparente si el PDF no trae fondo de
    página; opaca si es un paquete antiguo con fondo blanco).
Estructura: docs/formato_editor_datos.md.

Las imágenes son SOLO para mostrar en el editor; el PDF final siempre lo genera `componer`,
vectorial, y `componer` revalida todo: estos datos nunca son la fuente de la verdad.
La aceptación de cada paquete sale de `inventario.construir_inventario` (que usa
`importador.evaluar_paquete`): aquí no se repite ninguna validación.
"""

import json
import os
from pathlib import Path

import pymupdf

from componedor.biblioteca_simbolos import con_carpeta_simbolos
from componedor.cad_a_papel import limites_dibujo_en_papel
from componedor.composicion import hoja_base_con_rosa
from componedor.comprobacion_dibujo import tiene_fondo_de_pagina
from componedor.datos_rotulo_editor import (
    catalogo_notas,
    definicion_editor,
    rutas_desde_el_plano,
    simbolos_editor,
    tabla_anchos,
)
from componedor.estilos_impresion import leer_estilo_del_manifiesto
from componedor.formato import Formato, cargar_formato
from componedor.fuente import FuenteInvalida, cargar_fuente
from componedor.inventario import ACEPTADO, EntradaInventario, construir_inventario
from componedor.proyecto import leer_proyecto
from componedor.recorte_detalle import MARGEN_POR_DEFECTO_MM
from componedor.rosa import NOMBRE as ROSA
from componedor.rosa import documento_rosa_sola
from componedor.rosa_detalle import cargar_geometria
from componedor.rotulo_formato import aviso_campos_retirados
from componedor.transformaciones import rect_papel_a_pdf

VERSION = 1
ZONA_EDITABLE = "area_dibujo"
ARCHIVO_DATOS = "editor_datos.json"
ARCHIVO_PLANTILLA = "plantilla.png"
ARCHIVO_PLANTILLA_SVG = "plantilla.svg"
ARCHIVO_ROSA = "rosa.png"
CARPETA_MINIATURAS = "miniaturas"
MAX_PX_HOJA = 1600
MAX_PX_MINIATURA = 1400  # nítida al acercar en el editor
MAX_PX_ROSA = 600


def construir_datos_editor(carpeta_paquetes: Path | str, ruta_formato: Path | str,
                           carpeta_salida: Path | str, carpeta_notas: Path | str | None = None,
                           ruta_proyecto: Path | str | None = None,
                           margen_detalle_mm: float = MARGEN_POR_DEFECTO_MM,
                           cache=None) -> tuple[dict, list[EntradaInventario]]:
    """Estructura de editor_datos.json (sin los tamaños en píxeles de las imágenes, que se
    agregan al generarlas) y las entradas del inventario. Las rutas van relativas a
    `carpeta_salida`, que es donde el editor guardará el plano.json. `carpeta_notas`: las
    notas típicas para el catálogo del rótulo (subfase 4.3a). `ruta_proyecto`: proyecto.json para prellenar un
    plano nuevo (4.3b; si no es válido, `ProyectoInvalido`). `margen_detalle_mm`: el borde
    que queda en la hoja alrededor del dibujo de cada detalle (recorte_detalle.py): con él se
    dice si «cabe»."""
    carpeta_salida = Path(carpeta_salida)
    formato = cargar_formato(ruta_formato)
    proyecto = leer_proyecto(ruta_proyecto, formato.rotulo) if ruta_proyecto is not None else None
    # Con subcarpetas: los paquetes que exporta el editor van en <paquetes>/dxf/<dxf>/ (etapa 3).
    # `cache` (cache_editor.CacheEditor): la coherencia de cada paquete sale de ahí si no cambió.
    entradas = construir_inventario(carpeta_paquetes, formato, ZONA_EDITABLE, recursivo=True,
                                    margen_hoja_mm=margen_detalle_mm,
                                    coherencia=cache.coherencia if cache is not None else None)

    detalles, rechazados, ids = [], [], set()
    for e in entradas:
        if e.estado != ACEPTADO:
            rechazados.append({
                "prefijo": e.prefijo,
                "manifiesto": _relativa(e.ruta_manifiesto, carpeta_salida),
                "motivos": list(e.motivos),
            })
            continue
        ident = _id_unico(e.prefijo, ids)
        ancho, alto = e.tamano_pagina_mm
        # page_bounds_mm (página, Y abajo) en papel relativo a la esquina inferior izquierda
        # de la página del detalle (Y arriba). La inversión de Y la hace transformaciones.py.
        dibujo = limites_dibujo_en_papel(e.limites_pagina_mm, alto, (0.0, 0.0))
        # La coherencia ya lo midió con la misma lectura de trazos; si no, se lee el PDF.
        tiene_fondo = e.tiene_fondo
        if tiene_fondo is None:
            with pymupdf.open(e.ruta_pdf) as doc:
                tiene_fondo = tiene_fondo_de_pagina(doc[0])
        detalles.append({
            "id": ident,
            "manifiesto": _relativa(e.ruta_manifiesto, carpeta_salida),
            "bloque": e.bloque,
            "escala": e.escala,
            "tamano_pagina_mm": [ancho, alto],
            "limites_dibujo_mm": list(dibujo),
            # Para la ortofoto (caja CAD de la página en la hoja): cad_to_page y mm por unidad.
            "cad_a_pagina": list(e.cad_a_pagina) if e.cad_a_pagina else None,
            "mm_por_unidad": e.mm_por_unidad,
            # El recuadro exportado (papel, como limites_dibujo_mm): con ortofoto se recorta a él.
            "ventana_mm": list(limites_dibujo_en_papel(e.ventana_pagina_mm, alto, (0.0, 0.0)))
            if e.ventana_pagina_mm else None,
            # Cabe lo que se verá: el dibujo más el margen (no la página con el margen de la
            # exportación). Un detalle puede llevar otro margen: el editor lo vuelve a medir.
            "cabe": bool(e.cabe),
            "tiene_fondo": tiene_fondo,
            "notas": list(e.notas),
            # Con qué estilo de impresión se exportó (CTB y transparencia, del manifiesto 1.4).
            "estilo": leer_estilo_del_manifiesto(e.ruta_manifiesto),
            "miniatura": {"archivo": f"{CARPETA_MINIATURAS}/{ident}.png"},
        })

    datos = {
        "version": VERSION,
        "formato": _relativa(Path(ruta_formato), carpeta_salida),
        "hoja": {"ancho_mm": formato.ancho_mm, "alto_mm": formato.alto_mm},
        # El marco: de él no salen las etiquetas de la cuadrícula de coordenadas.
        "marco_mm": list(formato.marco),
        "imagen_plantilla": {"archivo": ARCHIVO_PLANTILLA},
        "zonas": [{"nombre": nombre, "rect_mm": list(rect), "editable": nombre == ZONA_EDITABLE}
                  for nombre, rect in formato.zonas.items()],
        "elementos_plantilla": [{"nombre": el.nombre, "rect_mm": list(el.rect)}
                                for el in formato.elementos_plantilla],
        # Subfase 4.1 (aditivo): la rosa se puede mover u ocultar. rect_mm es su sitio original
        # en la plantilla; "imagen" solo si hay plantilla de donde sacarla.
        "rosa_vientos": _datos_rosa(formato),
        # R3 (aditivo): la geometría de las rosas de 8 puntas que se ponen en la hoja (formato →
        # "rosa_detalle"); null si el formato no la trae.
        "rosa_detalle": _geometria_rosa_detalle(formato),
        "detalles": detalles,
        "rechazados": rechazados,
        # El borde que se deja alrededor del dibujo de cada detalle (componedor.json →
        # margen_detalle_mm): la página del paquete se recorta a su dibujo más esto.
        "margen_detalle_mm": margen_detalle_mm,
        # Subfase 4.3a (aditivo): definición del rótulo, tabla de anchos de la fuente, catálogo
        # de notas y símbolos (los PNG se agregan en preparar_editor). Nunca firmas.
        "rotulo": _datos_rotulo(formato, carpeta_notas, proyecto, carpeta_salida),
    }
    return datos, entradas


def _datos_rotulo(formato: Formato, carpeta_notas,
                  proyecto: dict | None = None, carpeta_salida=None) -> dict | None:
    if formato.rotulo is None:
        return None
    avisos = []
    try:
        fuente = tabla_anchos(cargar_fuente(formato.rotulo.fuente))
    except FuenteInvalida as e:
        fuente = None
        avisos.append(f"fuente: {e}")
    aviso = aviso_campos_retirados(proyecto, formato.rotulo, "proyecto")  # proyecto.json viejo
    if aviso:
        avisos.append(aviso)
    notas = catalogo_notas(carpeta_notas) if carpeta_notas is not None else None
    if notas is not None and carpeta_salida is not None:
        # 4.3c: cómo nombra un plano.json (en la carpeta del editor) a cada .txt del catálogo.
        rutas_desde_el_plano(notas, carpeta_notas, carpeta_salida)
    return {"definicion": definicion_editor(formato.rotulo), "fuente": fuente,
            "notas": notas, "simbolos": [], "avisos": avisos,
            "proyecto": proyecto}


def _datos_rosa(formato: Formato) -> dict | None:
    elemento = formato.elemento(ROSA)
    if elemento is None:
        return None
    imagen = {"archivo": ARCHIVO_ROSA} if formato.plantilla is not None else None
    return {"nombre": ROSA, "rect_mm": list(elemento.rect), "imagen": imagen}


def _geometria_rosa_detalle(formato: Formato) -> dict | None:
    """La geometría de la rosa de 8 puntas para dibujarla en el editor (sin «origen» ni «descripcion»)."""
    if formato.rosa_detalle is None:
        return None
    geo = cargar_geometria(formato.rosa_detalle)
    return {k: geo[k] for k in ("lineas", "arcos", "rellenos", "letras", "caja", "diametro_por_defecto_mm",
                                "grosor_mm")}


def preparar_editor(carpeta_paquetes: Path | str, ruta_formato: Path | str,
                    carpeta_salida: Path | str, sobrescribir: bool = False,
                    max_px_hoja: int = MAX_PX_HOJA,
                    max_px_miniatura: int = MAX_PX_MINIATURA,
                    carpeta_notas: Path | str | None = None,
                    ruta_proyecto: Path | str | None = None,
                    carpeta_archivos: Path | str | None = None,
                    carpeta_simbolos: Path | str | None = None,
                    margen_detalle_mm: float = MARGEN_POR_DEFECTO_MM, cache=None) -> dict:
    """Escribe editor_datos.json, plantilla.png, plantilla.svg, rosa.png, miniaturas/<id>.png y
    simbolos/<id>.png en `carpeta_archivos` (por defecto, `carpeta_salida`).

    Las rutas de los datos (formato, manifiestos, notas) van siempre relativas a
    `carpeta_salida`, donde se guardará el plano.json. `generar_editor` pasa una carpeta
    temporal como `carpeta_archivos`: todo queda incrustado en editor.html y en la carpeta del
    editor no queda ningún subproducto.
    No pisa una carpeta de salida con contenido salvo con `sobrescribir`; en ese caso reemplaza
    solo lo que genera este comando (y borra las miniaturas viejas). Devuelve los datos escritos.
    `cache` (cache_editor.CacheEditor, opcional): coherencia y miniaturas de los paquetes que no
    cambiaron; el resultado es el mismo que sin ella.
    """
    carpeta_salida = Path(carpeta_salida)
    archivos = Path(carpeta_archivos) if carpeta_archivos is not None else carpeta_salida
    if carpeta_salida.exists() and not carpeta_salida.is_dir():
        raise FileExistsError(f"'{carpeta_salida}' existe y no es una carpeta.")
    # El README.md que trae la carpeta en git no cuenta como contenido.
    if (carpeta_salida.is_dir() and any(p.name != "README.md" for p in carpeta_salida.iterdir())
            and not sobrescribir):
        raise FileExistsError(
            f"La carpeta '{carpeta_salida}' ya tiene contenido. Use --sobrescribir para "
            f"reemplazar los datos del editor.")

    if cache is not None:
        cache.max_px = max_px_miniatura  # es parte de la clave de cada paquete
    datos, entradas = construir_datos_editor(carpeta_paquetes, ruta_formato, carpeta_salida,
                                             carpeta_notas, ruta_proyecto,
                                             margen_detalle_mm, cache=cache)
    formato = cargar_formato(ruta_formato)
    if datos["rotulo"] is not None:
        # carpeta_simbolos (componedor.json): la biblioteca de convenciones; si no, la del formato.
        con_biblioteca = con_carpeta_simbolos(formato, Path(carpeta_simbolos)
                                              if carpeta_simbolos is not None else None)
        simbolos, avisos = simbolos_editor(con_biblioteca.rotulo, archivos)
        datos["rotulo"]["simbolos"] = simbolos
        datos["rotulo"]["avisos"] += avisos

    miniaturas = archivos / CARPETA_MINIATURAS
    miniaturas.mkdir(parents=True, exist_ok=True)
    for vieja in miniaturas.glob("*.png"):
        vieja.unlink()

    datos["imagen_plantilla"].update(
        _png_plantilla(formato, archivos / ARCHIVO_PLANTILLA, max_px_hoja))
    datos["imagen_plantilla"]["svg"] = _svg_plantilla(formato, archivos / ARCHIVO_PLANTILLA_SVG)
    vieja_rosa = archivos / ARCHIVO_ROSA
    if vieja_rosa.exists():
        vieja_rosa.unlink()
    if datos["rosa_vientos"] is not None and datos["rosa_vientos"]["imagen"] is not None:
        datos["rosa_vientos"]["imagen"].update(_png_rosa(formato, vieja_rosa, MAX_PX_ROSA))
    aceptadas = [e for e in entradas if e.estado == ACEPTADO]
    for detalle, entrada in zip(datos["detalles"], aceptadas):
        def fabricar(entrada=entrada, detalle=detalle):
            return _png_detalle(entrada.ruta_pdf, archivos / detalle["miniatura"]["archivo"],
                                max_px_miniatura, transparente=not detalle["tiene_fondo"])
        detalle["miniatura"].update(fabricar() if cache is None else cache.miniatura(
            entrada.ruta_pdf, archivos / detalle["miniatura"]["archivo"], fabricar))

    (archivos / ARCHIVO_DATOS).write_text(
        json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return datos


def _png_plantilla(formato: Formato, ruta: Path, max_px: int) -> dict:
    """La hoja base (rótulo, sin detalles y sin la rosa: el editor la dibuja donde esté) como
    PNG, con su lado mayor en `max_px`. Se quita igual que en `componer` (rosa.py)."""
    doc, _, _ = hoja_base_con_rosa(formato, rosa=None)
    try:
        return _png(doc[0], ruta, max_px)
    finally:
        doc.close()


def _svg_plantilla(formato: Formato, ruta: Path) -> dict:
    """La misma hoja base que plantilla.png (sin detalles y sin la rosa), en SVG: trazos y
    textos como curvas (no depende de las fuentes del equipo). Solo para mostrar en el editor."""
    doc, _, _ = hoja_base_con_rosa(formato, rosa=None)
    try:
        ruta.write_text(doc[0].get_svg_image(text_as_path=True), encoding="utf-8", newline="\n")
    finally:
        doc.close()
    return {"archivo": ruta.name}


def _png_rosa(formato: Formato, ruta: Path, max_px: int) -> dict:
    """La rosa sola, transparente, recortada justo a su rectángulo (rect_mm)."""
    doc = documento_rosa_sola(formato)
    try:
        page = doc[0]
        recorte = rect_papel_a_pdf(formato.elemento(ROSA).rect, formato.alto_mm)
        zoom = max_px / max(recorte.width, recorte.height)
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=recorte, alpha=True)
        pixmap.save(ruta)
        return {"ancho_px": pixmap.width, "alto_px": pixmap.height}
    finally:
        doc.close()


def _png_detalle(ruta_pdf: Path, ruta: Path, max_px: int, transparente: bool) -> dict:
    """Miniatura del detalle: transparente si el PDF no trae fondo de página (se ve como en
    el PDF final, sin tapar lo de abajo); opaca si lo trae (paquete antiguo)."""
    with pymupdf.open(ruta_pdf) as doc:
        return _png(doc[0], ruta, max_px, transparente)


def _png(pagina: pymupdf.Page, ruta: Path, max_px: int, transparente: bool = False) -> dict:
    zoom = max_px / max(pagina.rect.width, pagina.rect.height)
    pixmap = pagina.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=transparente)
    pixmap.save(ruta)
    return {"ancho_px": pixmap.width, "alto_px": pixmap.height}


def _relativa(ruta: Path, carpeta: Path) -> str:
    """Ruta relativa a `carpeta`, con "/" (para el plano.json que escribirá el editor)."""
    try:
        return Path(os.path.relpath(Path(ruta).resolve(), Path(carpeta).resolve())).as_posix()
    except ValueError:  # otra unidad de disco en Windows: no hay ruta relativa
        return Path(ruta).resolve().as_posix()


def _id_unico(prefijo: str, usados: set[str]) -> str:
    ident, n = prefijo, 2
    while ident in usados:
        ident, n = f"{prefijo}_{n}", n + 1
    usados.add(ident)
    return ident
