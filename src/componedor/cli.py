"""Interfaz de línea de comandos: python -m componedor.cli <subcomando> ..."""

import argparse
import os
import shutil
import sys
import webbrowser
from dataclasses import dataclass, replace
from pathlib import Path

import pymupdf

from componedor.aplicacion_editor import AplicacionEditor
from componedor.biblioteca_simbolos import InformeMigracion, migrar_v1
from componedor.cache_editor import (
    CARPETA_CACHE,
    VARIABLE_SIN_CACHE,
    CacheEditor,
    cache_apagada_por_entorno,
)
from componedor.cad_a_papel import limites_dibujo_en_papel, origen_para_ancla
from componedor.coherencia import verificar_paquete
from componedor.colocar import (
    DetalleInvalido,
    abrir_pdf,
    colocar_detalle,
    tamano_visible_mm,
)
from componedor.comando_referencia import ejecutar_referencia
from componedor.componer import ResultadoComposicion, componer_plano
from componedor.componer_proyecto import (
    ResultadoProyecto,
    componer_archivo_proyecto,
    componer_proyecto,
    es_indice,
    nombre_proyecto,
)
from componedor.composicion import hoja_base
from componedor.candado_componer import CandadoComponer
from componedor.componer_editor import ComposicionEditor
from componedor.configuracion import (
    ConfigEditor,
    leer_config_componer,
    leer_config_editor,
    leer_config_exportador,
    leer_config_ortofoto,
    leer_config_tablas,
    leer_config_titulos,
)
from componedor.ctb_exportador import falta_ctb
from componedor.datos_editor import (
    ARCHIVO_DATOS,
    ARCHIVO_PLANTILLA,
    CARPETA_MINIATURAS,
    ZONA_EDITABLE,
    preparar_editor,
)
from componedor.editor_html import ARCHIVO_HTML, datos_incrustados, generar_editor
from componedor.elementos_plantilla import (
    Candidato,
    detectar_elementos,
    pdf_verificacion,
)
from componedor.estilos_impresion import elegir as elegir_estilo
from componedor.formato import Formato, RectMM, cargar_formato
from componedor.graph_configuracion import leer_config_graph_opcional
from componedor.hoja import ORIENTACIONES, crear_hoja
from componedor.importador import importar_paquete
from componedor.informe import resultado_final
from componedor.instalacion import hay_faltas
from componedor.instalacion import revisar as revisar_instalacion
from componedor.instalacion import texto as texto_instalacion
from componedor.inventario import RECHAZADO, EntradaInventario, construir_inventario
from componedor.manifiesto import Manifiesto, leer_manifiesto
from componedor.paquete import (
    COMPLETO,
    INCOMPLETO,
    INVALIDO,
    SUFIJO_MANIFIESTO,
    Paquete,
    localizar_con_sueltos,
    paquete_de_manifiesto,
)
from componedor.plano import Plano, leer_plano
from componedor.plano_proyecto import es_proyecto
from componedor.plantilla import (
    TOLERANCIA_MARCO_MM,
    TOLERANCIA_TAMANO_MM,
    InformePlantilla,
)
from componedor.plantilla_v3 import DESTINO as PLANTILLA_V3
from componedor.plantilla_v3 import ORIGEN as PLANTILLA_V2
from componedor.plantilla_v3 import crear_plantilla_v3
from componedor.plantilla_v3 import texto_informe as texto_informe_v3
from componedor.recorte_detalle import MARGEN_POR_DEFECTO_MM
from componedor.rosa_dxf import FUENTE_ROSA, convertir_archivo
from componedor.rotulo_formato import CampoConvenciones
from componedor.servidor import ServidorEditor
from componedor.sharepoint_editor import SharePointEditor
from componedor.simbolo_dxf import (
    casilla_util,
    preparar_biblioteca_prueba,
    recortar_simbolo,
)
from componedor.simbolo_dxf import texto_informe as texto_simbolo
from componedor.simbolos import InformeExtraccion, extraer_simbolos
from componedor.tablas_con_excel import tabla_de_excel
from componedor.tablas_dibujos import aviso_fuera, dentro_y_fuera
from componedor.tablas_excel import leer_tabla, texto_tabla
from componedor.tablas_pdf import cargar_fuentes, maquetar_tabla, tabla_a_pdf
from componedor.trabajador import TrabajadorNoDisponible, resolver_comando
from componedor.transformaciones import PuntoMM
from componedor.unidades import pt_a_mm
from componedor.validacion import Comprobacion, ResultadoVerificacion


def _exigir_que_no_exista(salida: Path, sobrescribir: bool) -> None:
    if salida.exists() and not sobrescribir:
        raise FileExistsError(
            f"El archivo '{salida}' ya existe. Use --sobrescribir para reemplazarlo."
        )


def hoja_vacia(orientacion: str, salida: Path, sobrescribir: bool = False) -> tuple[float, float]:
    """Guarda una hoja A1 vacía en `salida` y devuelve su tamaño (ancho, alto) en mm."""
    _exigir_que_no_exista(salida, sobrescribir)
    doc = crear_hoja(orientacion)
    salida.parent.mkdir(parents=True, exist_ok=True)
    rect = doc[0].rect
    doc.save(salida)
    doc.close()
    return pt_a_mm(rect.width), pt_a_mm(rect.height)


def _guardar(doc: pymupdf.Document, salida: Path) -> None:
    salida.parent.mkdir(parents=True, exist_ok=True)
    doc.save(salida)
    doc.close()


def texto_donde_guardar(carpeta: Path) -> str:
    """Dónde guardar el plano.json y cómo componerlo, al generar el editor en `carpeta`: la ruta, desde la carpeta
    actual (completa solo si el editor está fuera de ella)."""
    ruta = carpeta.resolve()
    if ruta.is_relative_to(Path.cwd()):
        ruta = ruta.relative_to(Path.cwd())
    return (f"Guarde el plano.json en la carpeta {carpeta.name}\\ o en planos\\ del Componedor: desde otra carpeta, "
            f"Componer.bat puede no encontrar sus archivos.\n"
            f"Luego: python -m componedor.cli componer \"{ruta / 'plano.json'}\" --salida \"{ruta / 'plano.pdf'}\"")


def hoja_formato(ruta_formato: Path, salida: Path, guias: bool = False,
                 sobrescribir: bool = False, usar_plantilla: bool = True,
                 ) -> tuple[Formato, InformePlantilla | None]:
    """Guarda en `salida` la hoja del formato: plantilla o marco, y guías si se piden."""
    _exigir_que_no_exista(salida, sobrescribir)
    formato = cargar_formato(ruta_formato, usar_plantilla)
    doc, informe = hoja_base(formato, guias)
    _guardar(doc, salida)
    return formato, informe


@dataclass(frozen=True)
class ResultadoColocar:
    ocupado: RectMM  # rectángulo de la página del detalle en la hoja, mm de papel
    plantilla: InformePlantilla | None
    dibujo_en_papel: RectMM | None = None  # page_bounds_mm en mm de papel (con manifiesto)
    coherencia: ResultadoVerificacion | None = None  # con manifiesto: verificación del paquete


def _texto_falla(c: Comprobacion) -> str:
    return f"{c.nombre}: {c.detalle or f'esperado {c.esperado}, medido {c.medido}'}"


def hoja_con_detalle(ruta_formato: Path, ruta_detalle: Path, salida: Path,
                     posicion_mm: tuple[float, float] | None = None, zona: str = "area_dibujo",
                     guias: bool = False, sobrescribir: bool = False,
                     usar_plantilla: bool = True, ruta_manifiesto: Path | None = None,
                     ancla: tuple[PuntoMM, PuntoMM] | None = None) -> ResultadoColocar:
    """Guarda en `salida` la hoja del formato con el detalle encima, sin escalar.

    `posicion_mm` None centra el detalle en la zona. `ancla` = (punto CAD, punto de papel
    en mm) reemplaza a `posicion_mm` y requiere `ruta_manifiesto` (matriz cad_to_page).
    Si algo falla, lanza el error antes de crear el archivo.
    """
    _exigir_que_no_exista(salida, sobrescribir)
    if ancla is not None and ruta_manifiesto is None:
        raise ValueError("Para usar un ancla CAD hace falta el manifiesto del detalle.")
    formato = cargar_formato(ruta_formato, usar_plantilla)
    manifiesto = coherencia = None
    if ruta_manifiesto is not None:
        aceptado = importar_paquete(ruta_manifiesto, pdf_esperado=ruta_detalle)
        manifiesto, coherencia = aceptado.manifiesto, aceptado.coherencia

    detalle = abrir_pdf(ruta_detalle, "el detalle", DetalleInvalido)
    try:
        # Alto real de la página que se coloca (coherente con page_size_mm ±0,1 mm).
        alto = tamano_visible_mm(detalle[0])[1]
        if ancla is not None:
            punto_cad, punto_papel = ancla
            posicion_mm = origen_para_ancla(punto_cad, punto_papel,
                                            manifiesto.pdf.dibujo.matriz, alto)
        doc, informe = hoja_base(formato, guias)
        ocupado = colocar_detalle(doc[0], formato, detalle, posicion_mm, zona=zona)
        _guardar(doc, salida)
    finally:
        detalle.close()

    dibujo = (limites_dibujo_en_papel(manifiesto.pdf.dibujo.limites_pagina_mm, alto, ocupado[:2])
              if manifiesto else None)
    return ResultadoColocar(ocupado, informe, dibujo, coherencia)


def opciones_editor(args) -> tuple[ConfigEditor | None, str | None]:
    """Rutas del subcomando `editor`: del archivo --config o de la línea de comandos, nunca
    mezcladas. Devuelve (opciones, None) o (None, mensaje de error de uso)."""
    a_mano = {"carpeta": args.carpeta, "--formato": args.formato, "--salida": args.salida,
              "--notas": args.notas, "--proyecto": args.proyecto}
    if args.config is not None:
        repetidas = [nombre for nombre, valor in a_mano.items() if valor is not None]
        if repetidas:
            return None, (f"con --config las rutas salen del archivo; quite {', '.join(repetidas)} "
                          f"o no use --config.")
        config = leer_config_editor(args.config)  # ConfigInvalida es ValueError
        return replace(config, simbolos=carpeta_simbolos_efectiva(config.simbolos,
                                                                  config.formato)), None
    faltan = [n for n in ("carpeta", "--formato", "--salida") if a_mano[n] is None]
    if faltan:
        return None, (f"falta {', '.join(faltan)} (o use --config componedor.json).")
    return ConfigEditor(args.carpeta, args.formato, args.salida, args.notas,
                        proyecto=args.proyecto), None


CODIGO_AVISOS = 3  # componer --codigo-avisos: PDF generado, con advertencias


def opciones_componer(args, plano: Plano) -> tuple[Plano, Path | None, str | None]:
    """Plano y salida de `componer`. Con --config: el formato del archivo (avisa si el plano
    indicaba otro) y el PDF en <resultados>/<nombre del plano>.pdf. Sin --config: --salida."""
    if args.config is None:
        if args.salida is None:
            return plano, None, "falta --salida (o use --config componedor.json)."
        return plano, args.salida, None
    if args.salida is not None:
        return plano, None, ("con --config el PDF va a la carpeta de resultados del archivo; "
                             "quite --salida o no use --config.")
    config = leer_config_componer(args.config)  # ConfigInvalida es ValueError
    print(f"Configuración: {args.config.resolve()}")
    if plano.formato.resolve() != config.formato.resolve():
        print(f"Aviso: el plano indica el formato '{plano.formato}'; se usa el de la "
              f"configuración, '{config.formato}'.")
    config.resultados.mkdir(parents=True, exist_ok=True)
    return (replace(plano, formato=config.formato),
            config.resultados / f"{args.plano.stem}.pdf", None)


def componer_proyecto_cli(args) -> ResultadoProyecto | None:
    """`componer <proyecto>.hojas.json` o `componer <proyecto versión 8>.json`: con --config, el
    formato y la carpeta de resultados del archivo (PDF <resultados>/<proyecto>_proyecto.pdf con
    un índice, <resultados>/<archivo>.pdf con un proyecto versión 8); sin --config, --salida."""
    indice = es_indice(args.plano)
    if args.config is None:
        if args.salida is None:
            print("Error: falta --salida (o use --config componedor.json).", file=sys.stderr)
            return None
        salida, formato, simbolos, margen = args.salida, None, None, MARGEN_POR_DEFECTO_MM
    else:
        if args.salida is not None:
            print("Error: con --config el PDF va a la carpeta de resultados del archivo; quite "
                  "--salida o no use --config.", file=sys.stderr)
            return None
        config = leer_config_componer(args.config)  # ConfigInvalida es ValueError
        print(f"Configuración: {args.config.resolve()}")
        config.resultados.mkdir(parents=True, exist_ok=True)
        salida = (config.resultados / f"{nombre_proyecto(args.plano)}_proyecto.pdf" if indice
                  else config.resultados / f"{args.plano.stem}.pdf")
        formato, margen = config.formato, config.margen_detalle_mm
        simbolos = carpeta_simbolos_efectiva(config.simbolos, config.formato)
    componer_todo = componer_proyecto if indice else componer_archivo_proyecto
    return componer_todo(args.plano, salida, args.sobrescribir,
                         leer_config_ortofoto(args.config) if args.config else None,
                         simbolos, margen, formato, leer_config_tablas(args.config))


def texto_proyecto(r: ResultadoProyecto) -> str:
    """Resumen de `componer` con un índice: cada hoja, los avisos (con su hoja) y el total."""
    total = len(r.hojas)
    lineas = [f"Proyecto: {r.indice} ({total} hoja(s))", ""]
    for h in r.hojas:
        rot = h.resultado.rotulo
        numero = rot.get("no_plano") or "sin número"
        tablas = len(h.resultado.tablas)
        lineas.append(f"  Hoja {h.numero} de {total}: {h.archivo} · {len(h.resultado.detalles)} "
                      f"detalle(s)" + (f" · {tablas} tabla(s)" if tablas else "") + f" · No. PLANO {numero} · "
                      f"HOJA {rot.get('hoja', '-')} DE {rot.get('de', '-')}")
    avisos = r.advertencias
    if avisos:
        lineas += ["", f"Advertencias ({len(avisos)}):"] + [f"  - {a}" for a in avisos]
    else:
        lineas += ["", "Advertencias: ninguna."]
    con_avisos = sum(1 for h in r.hojas if h.resultado.advertencias)
    lineas += ["", (f"{total} hoja(s), {total} página(s); {con_avisos} con advertencias. Cada hoja "
                    f"se verificó como siempre, y el PDF del proyecto tiene una página por hoja, en "
                    f"el orden del proyecto, igual a la de su hoja."),
               f"PDF: {r.ruta_pdf}"]
    return "\n".join(lineas)


def _validar_opciones_colocar(args) -> str | None:
    """Mensaje de error si la combinación de opciones de `colocar` no es válida."""
    modos = [nombre for nombre, activo in (("--posicion", args.posicion is not None),
                                           ("--centrar", args.centrar),
                                           ("--ancla-cad", args.ancla_cad is not None))
             if activo]
    if len(modos) > 1:
        return f"Las opciones {' y '.join(modos)} son excluyentes: use solo una."
    if args.ancla_papel is not None and args.ancla_cad is None:
        return "--ancla-papel va junto con --ancla-cad."
    if args.ancla_cad is not None and args.ancla_papel is None:
        return "--ancla-cad requiere --ancla-papel X Y (dónde debe caer ese punto, mm de papel)."
    if args.ancla_cad is not None and args.manifiesto is None:
        return "--ancla-cad requiere --manifiesto (de ahí sale la matriz cad_to_page)."
    if not modos:
        return ("Indique dónde colocar el detalle: --posicion X Y, --centrar, o --ancla-cad X Y "
                "con --ancla-papel X Y.")
    return None


def texto_informe_plantilla(informe: InformePlantilla | None) -> str:
    if informe is None:
        return "Plantilla: no se usa (sin rótulo; se dibujó el marco del formato)."
    ancho, alto = informe.tamano_mm
    dx, dy = informe.diferencia_tamano_mm
    xmin, ymin, xmax, ymax = informe.marco_leido
    return (
        f"Plantilla: {informe.ruta} ({ancho:.2f} x {alto:.2f} mm; diferencia con la hoja "
        f"{dx:+.2f} x {dy:+.2f} mm, tolerancia ±{TOLERANCIA_TAMANO_MM} mm)\n"
        f"Marco del rótulo leído: X {xmin:.2f} a {xmax:.2f}, Y {ymin:.2f} a {ymax:.2f} mm "
        f"(diferencia máx. con el formato {informe.diferencia_marco_max_mm:.2f} mm, "
        f"tolerancia ±{TOLERANCIA_MARCO_MM} mm): coincide"
    )


def texto_verificacion_colocar(coherencia: ResultadoVerificacion) -> str:
    dif = coherencia.datos.get("diferencia_trazos_mm")
    return ("Paquete verificado: completo, integridad OK y coherencia OK "
            f"(trazos del PDF vs page_bounds_mm: diferencia máx. {dif:.3f} mm)")


def resumen_manifiesto(m: Manifiesto) -> str:
    """Resumen legible de un manifiesto ya validado."""
    ancho, alto = m.pdf.tamano_pagina_mm
    e_ancho, e_alto = m.pdf.tamano_esperado_mm
    x0, y0, x1, y1 = m.pdf.dibujo.limites_pagina_mm
    margen = "no indicado" if m.pdf.margen_mm is None else f"{m.pdf.margen_mm:g} mm"
    return "\n".join([
        f"Manifiesto: {m.ruta}",
        f"  Documento: {m.tipo_documento}, esquema {m.version_esquema}, modelo {m.version_modelo}",
        f"  Bloque: {m.bloque or '(no indicado)'}",
        f"  Escala: 1:{m.escala.denominador:g} ({m.escala.factor_mm_por_unidad_cad:g} mm de papel "
        f"por unidad CAD; {m.unidades.milimetros_por_unidad:g} mm reales por unidad CAD); "
        f"escala física garantizada: {'sí' if m.escala.fisica_garantizada else 'no'}",
        f"  PDF: {m.pdf.nombre_archivo}, {m.pdf.paginas} página(s), {m.pdf.bytes} bytes",
        f"  Tamaño de página: {ancho:.2f} x {alto:.2f} mm (esperado {e_ancho:.2f} x "
        f"{e_alto:.2f} mm, margen {margen})",
        f"  Dibujo en la página (page_bounds_mm): X {x0:.2f} a {x1:.2f}, Y {y0:.2f} a {y1:.2f}",
        f"  Estado de validación del exportador: {m.estado_validacion}",
        "Estructura del manifiesto: válida",
    ])


def texto_paquetes(paquetes: list[Paquete], carpeta: Path, recursivo: bool,
                   verificaciones: list[tuple[ResultadoVerificacion, ResultadoVerificacion]]
                   | None = None, sueltos: list[Path] = ()) -> str:
    """Tabla de paquetes (prefijo, estado, bloque, escala, página[, integridad, coherencia])
    y sus problemas.

    `verificaciones` (opción --verificar): (integridad, coherencia) en el mismo orden que
    `paquetes`. `sueltos`: PDF ignorados (sin manifiesto ni TXT), línea informativa al final.
    """
    donde = f"'{carpeta}'" + (" y sus subcarpetas" if recursivo else "")
    linea_sueltos = []
    if sueltos:
        nombres = ", ".join(r.relative_to(carpeta).as_posix() for r in sueltos)
        linea_sueltos = [f"PDF sin paquete (ignorados): {len(sueltos)} — {nombres}"]
    if not paquetes:
        return "\n".join([f"No se encontraron paquetes (<prefijo>{SUFIJO_MANIFIESTO}) en "
                          f"{donde}.", *(["", *linea_sueltos] if linea_sueltos else [])])

    def nombre(p: Paquete) -> str:
        relativa = p.carpeta.relative_to(carpeta)
        return p.prefijo if relativa == Path(".") else f"{relativa.as_posix()}/{p.prefijo}"

    filas = []
    for i, p in enumerate(paquetes):
        m = p.manifiesto
        filas.append((
            nombre(p), p.estado,
            (m.bloque or "-") if m else "-",
            f"1:{m.escala.denominador:g}" if m else "-",
            "{:.2f} x {:.2f}".format(*m.pdf.tamano_pagina_mm) if m else "-",
            *([r.etiqueta for r in verificaciones[i]] if verificaciones is not None else []),
        ))
    titulos = ("Prefijo", "Estado", "Bloque", "Escala", "Página (mm)",
               *(["Integridad", "Coherencia"] if verificaciones is not None else []))
    anchos = [max(len(str(f[i])) for f in [titulos, *filas]) for i in range(len(titulos))]
    linea = lambda f: "  ".join(str(v).ljust(a) for v, a in zip(f, anchos)).rstrip()  # noqa: E731
    lineas = [f"Paquetes en {donde}:", "", linea(titulos), "  ".join("-" * a for a in anchos)]
    lineas += [linea(f) for f in filas]

    con_problemas = [p for p in paquetes if p.problemas]
    if con_problemas:
        lineas += ["", "Problemas:"]
        for p in con_problemas:
            lineas.append(f"  {nombre(p)} ({p.estado}):")
            lineas += [f"    - {problema}" for problema in p.problemas]

    resumen = ""
    for indice, titulo in ((0, "integridad"), (1, "coherencia")):
        if verificaciones is None:
            break
        fallan = [(p, v[indice]) for p, v in zip(paquetes, verificaciones)
                  if v[indice].verificable and not v[indice].pasa]
        if fallan:
            lineas += ["", f"Problemas de {titulo}:"]
            for p, r in fallan:
                lineas.append(f"  {nombre(p)}:")
                lineas += [f"    - {_texto_falla(c)}" for c in r.fallas]
        ok = sum(1 for v in verificaciones if v[indice].etiqueta == "OK")
        resumen += f" {titulo.capitalize()}: {ok} OK, {len(fallan)} con falla."

    cuenta = {e: sum(1 for p in paquetes if p.estado == e) for e in (COMPLETO, INCOMPLETO, INVALIDO)}
    resumen = (f"{len(paquetes)} paquete(s): {cuenta[COMPLETO]} completo(s), "
               f"{cuenta[INCOMPLETO]} incompleto(s), {cuenta[INVALIDO]} inválido(s)." + resumen)
    lineas += ["", resumen, *linea_sueltos]
    return "\n".join(lineas)


def texto_verificar_paquete(paquete: Paquete,
                            verificacion: tuple[ResultadoVerificacion, ResultadoVerificacion]
                            ) -> str:
    """Todas las comprobaciones de integridad y coherencia de un paquete, y el resultado."""
    lineas = [f"Paquete: {paquete.prefijo} ({paquete.carpeta})", f"Estado: {paquete.estado}"]
    lineas += [f"  - {problema}" for problema in paquete.problemas]
    comprobaciones = []
    for titulo, r in zip(("INTEGRIDAD", "COHERENCIA"), verificacion):
        lineas += ["", f"== {titulo} =="]
        if not r.verificable:
            lineas.append(f"  ({r.motivo})")
            continue
        for c in r.comprobaciones:
            lineas.append(f"  [{'PASA' if c.pasa else 'FALLA'}] {c.nombre}")
            lineas.append(f"      esperado:   {c.esperado}")
            lineas.append(f"      medido:     {c.medido}")
            lineas.append(f"      tolerancia: {c.tolerancia}")
            if c.detalle:
                lineas.append(f"      detalle:    {c.detalle}")
        comprobaciones += r.comprobaciones
    if paquete.estado != COMPLETO:
        lineas += ["", f"RESULTADO: FALLA (paquete {paquete.estado}: no verificable)"]
    else:
        # Si la integridad falla, la coherencia queda sin verificar: cuentan las de integridad.
        lineas += ["", resultado_final(comprobaciones)]
    return "\n".join(lineas)


def texto_inventario(entradas: list[EntradaInventario], carpeta: Path, recursivo: bool,
                     zona: str | None) -> str:
    """Tabla del inventario, motivos de rechazo, notas y resumen. `zona` None: sin formato."""
    donde = f"'{carpeta}'" + (" y sus subcarpetas" if recursivo else "")
    if not entradas:
        return f"No se encontraron paquetes (<prefijo>{SUFIJO_MANIFIESTO}) en {donde}."

    def nombre(e: EntradaInventario) -> str:
        relativa = e.carpeta.relative_to(carpeta)
        return e.prefijo if relativa == Path(".") else f"{relativa.as_posix()}/{e.prefijo}"

    def tam(t) -> str:
        return "-" if t is None else f"{t[0]:.2f} x {t[1]:.2f}"

    titulos = ["Prefijo", "Bloque", "Escala", "Dibujo (mm)", "Página (mm)", "Estado"]
    if zona is not None:
        titulos.append("Cabe")
    filas = []
    for e in entradas:
        fila = [nombre(e), e.bloque or "-", f"1:{e.escala:g}" if e.escala else "-",
                tam(e.tamano_dibujo_mm), tam(e.tamano_pagina_mm), e.estado]
        if zona is not None:
            fila.append({True: "sí", False: "no", None: "-"}[e.cabe])
        filas.append(fila)
    anchos = [max(len(str(f[i])) for f in [titulos, *filas]) for i in range(len(titulos))]
    linea = lambda f: "  ".join(str(v).ljust(a) for v, a in zip(f, anchos)).rstrip()  # noqa: E731
    lineas = [f"Inventario de {donde}:", "", linea(titulos), "  ".join("-" * a for a in anchos)]
    lineas += [linea(f) for f in filas]

    rechazados = [e for e in entradas if e.estado == RECHAZADO]
    if rechazados:
        lineas += ["", "Motivos de rechazo:"]
        for e in rechazados:
            lineas.append(f"  {nombre(e)}:")
            lineas += [f"    - {motivo}" for motivo in e.motivos]
    con_notas = [e for e in entradas if e.notas]
    if con_notas:
        lineas += ["", "Notas:"]
        for e in con_notas:
            lineas.append(f"  {nombre(e)}:")
            lineas += [f"    - {nota}" for nota in e.notas]

    resumen = (f"{len(entradas)} detalle(s): {len(entradas) - len(rechazados)} aceptado(s), "
               f"{len(rechazados)} rechazado(s)")
    if zona is not None:
        resumen += f", {sum(1 for e in entradas if e.cabe is False)} no caben en {zona}"
    lineas += ["", resumen + "."]
    return "\n".join(lineas)


def texto_ortofoto(r: ResultadoComposicion) -> list[str]:
    """Las líneas de la ortofoto en el resumen de `componer` (nada si el plano no tiene)."""
    o = r.ortofoto
    if o is None:
        return []
    de = "la copia reducida" if o.fuente == "copia" else "el original"
    lineas = ["", (f"Ortofoto ({de}: {o.archivo}): {len(o.mosaicos)} mosaico(s) JPEG a "
                   f"{o.ppp} ppp, calidad {o.calidad_jpeg}, opacidad {o.opacidad * 100:.0f} %, "
                   f"{o.bytes_jpeg / 1024 / 1024:.1f} MB.")]
    for ident, cobertura in o.cobertura.items():
        ancho, alto = o.px[ident]
        lineas.append(f"  {ident}: {ancho} × {alto} px, cubre el {cobertura * 100:.0f} % de lo "
                      f"que se ve del detalle")
    if r.extendida:
        lineas.append("  Extendida a toda el área de dibujo (los detalles sin ortofoto, con fondo "
                      "blanco).")
    for c in r.cuadriculas:
        lineas.append(f"  Cuadrícula de {c.detalle}: cada {c.intervalo_m:g} m, {len(c.este)} "
                      f"línea(s) de Este y {len(c.norte)} de Norte, {len(c.etiquetas)} "
                      f"etiqueta(s)" + (f" ({c.omitidas} omitida(s))" if c.omitidas else "") + ".")
    if r.copia is not None:
        estado = "escrita" if r.copia.escrita else "ya estaba al día"
        lineas.append(f"  Copia reducida {estado}: {r.copia.carpeta} ({r.copia.archivos} "
                      f"archivo(s), {r.copia.bytes / 1024 / 1024:.1f} MB).")
    return lineas


def texto_composicion(plano_ruta: Path, r: ResultadoComposicion) -> str:
    """Resumen de `componer`: detalles y su posición final, advertencias y ruta del PDF."""
    lineas = [f"Plano: {plano_ruta} ({len(r.detalles)} detalle(s))",
              texto_informe_plantilla(r.plantilla), "",
              "Detalles (en orden de apilado: el último queda encima):"]
    for c in r.detalles:
        x0, y0, x1, y1 = c.pagina_completa
        lineas.append(f"  {c.id}: paquete {c.prefijo}, esquina inferior izquierda "
                      f"({x0:.2f}, {y0:.2f}) mm; página X {x0:.2f} a {x1:.2f}, "
                      f"Y {y0:.2f} a {y1:.2f}")
        if c.recorte is not None:
            v = c.ocupado
            lineas.append(f"    se ve X {v[0]:.2f} a {v[2]:.2f}, Y {v[1]:.2f} a {v[3]:.2f} "
                          f"({v[2] - v[0]:.1f} × {v[3] - v[1]:.1f} mm: el dibujo y "
                          f"{c.margen_mm:g} mm de margen)")
    lineas += texto_rosa_y_rotulo(r)
    lineas += texto_ortofoto(r)
    if r.tablas:
        lineas += ["", f"Tablas de Excel ({len(r.tablas)}):"]
        for ident, (x0, y0, x1, y1), letra in r.tablas:
            lineas.append(f"  {ident}: X {x0:.1f} a {x1:.1f}, Y {y0:.1f} a {y1:.1f} mm ({x1 - x0:.1f} × "
                          f"{y1 - y0:.1f} mm)" + (f"; letra más chica {letra:.2f} mm" if letra else ""))
    if r.localizacion is not None:
        loc = r.localizacion
        de = {"copia": "la copia", "sharepoint": "de SharePoint"}.get(loc.origen, "el original")
        reducida = (f", reducida de {loc.px_original[0]} × {loc.px_original[1]} px"
                    if loc.px != loc.px_original else "")
        lineas += ["", (f"Imagen de localización ({de}: {loc.archivo.name}): "
                        f"{loc.formato.upper()} de {loc.px[0]} × {loc.px[1]} px{reducida}, a "
                        f"{loc.ppp:.0f} ppp, en X {loc.destino[0]:.1f} a {loc.destino[2]:.1f}, "
                        f"Y {loc.destino[1]:.1f} a {loc.destino[3]:.1f} mm.")]
    if r.advertencias:
        lineas += ["", f"Advertencias ({len(r.advertencias)}):"]
        lineas += [f"  - {a}" for a in r.advertencias]
    else:
        lineas += ["", "Advertencias: ninguna (sin traslapes entre detalles)."]
    extras = []
    if r.firmas:
        extras.append(f"las {len(r.firmas)} firma(s)")
    if r.ortofoto is not None and r.ortofoto.mosaicos:
        extras.append(f"los {len(r.ortofoto.mosaicos)} mosaico(s) de la ortofoto")
    if r.localizacion is not None:
        extras.append("la imagen de localización")
    imagenes = (f"no hay más imágenes que las de la plantilla y {' y '.join([', '.join(extras[:-1]), extras[-1]] if len(extras) > 1 else extras)} (los "
                f"detalles siguen siendo vectores)" if extras else "no hay imágenes nuevas")
    verificado = ("el dibujo de cada detalle está donde dice el plano (±0,1 mm), el marco del "
                  f"rótulo no se movió y {imagenes}")
    if r.rosa is not None:
        verificado += "; la rosa quedó donde se pidió (±0,1 mm)"
    if r.rotulo or r.etiquetas:
        verificado += "; cada texto está en su sitio (±0,1 mm) y dentro de su celda"
    if r.simbolos:
        verificado += ("; cada símbolo de convenciones tiene sus trazos y está donde debía en su "
                       "casilla (±0,1 mm)")
    if r.muestras:
        verificado += ("; cada muestra de línea o relleno de las convenciones está en su casilla "
                       "(±0,1 mm) con su color, grosor, trazo y opacidad")
    if r.ortofoto is not None and r.ortofoto.mosaicos:
        verificado += "; cada mosaico de la ortofoto es JPEG y está en su sitio (±0,1 mm)"
    if r.localizacion is not None:
        verificado += ("; la imagen de localización está en su recuadro (±0,1 mm) con los píxeles "
                       "esperados" + (" y sigue siendo el JPEG original" if r.localizacion.formato
                                      == "jpeg" else ""))
    if r.firmas:
        verificado += ("; cada firma en imagen está dentro de su caja en la columna FIRMA sin "
                       "pisar el encabezado (±0,1 mm), con su máscara de transparencia y es la "
                       "del archivo leído")
    lineas += ["", f"Verificación: {verificado}.", f"PDF: {r.ruta_pdf}"]
    return "\n".join(lineas)


def texto_rosa_y_rotulo(r: ResultadoComposicion) -> list[str]:
    """Líneas del resumen sobre la rosa, el rótulo y las etiquetas de escala (subfase 4.1)."""
    lineas = []
    if r.rosa is not None:
        if r.rosa.destino is None:
            estado = "oculta"
        elif r.rosa.destino == r.rosa.original:
            estado = "en su sitio"
        else:
            estado = (f"movida: esquina inferior izquierda ({r.rosa.destino[0]:.2f}, "
                      f"{r.rosa.destino[1]:.2f}) mm")
        lineas += ["", f"Rosa de los vientos: {estado}."]
    if r.rotulo:
        llenos = sum(1 for v in r.rotulo.values() if v)
        lineas += ["", f"Rótulo: {llenos} campo(s) de texto con valor; ESCALA "
                       f"{r.rotulo.get('escala') or '(vacía)'}, REV. {r.rotulo.get('rev') or '(vacía)'}."]
    if r.notas is not None and r.notas.textos:
        reducida = (f" (pedida {r.notas.reducido_desde:.1f} mm)"
                    if r.notas.reducido_desde is not None else "")
        lineas.append(f"Notas: {len(r.notas.textos)} nota(s) en {r.notas.lineas} línea(s), "
                      f"a {r.notas.altura_mm:.1f} mm{reducida}.")
    if r.simbolos:
        reducidos = [s for s in r.simbolos if s.escala < 1]
        detalle = (" (" + ", ".join(f"{s.simbolo.id} al {s.escala * 100:.1f} %" for s in reducidos)
                   + ")" if reducidos else "")
        lineas.append(f"Convenciones: {len(r.simbolos)} símbolo(s): "
                      f"{len(r.simbolos) - len(reducidos)} a escala 1:1, {len(reducidos)} "
                      f"reducido(s){detalle}.")
    if r.muestras:
        n_lineas = sum(m.muestra.tipo == "linea" for m in r.muestras)
        lineas.append(f"Convenciones: {n_lineas} línea(s) y {len(r.muestras) - n_lineas} "
                      f"relleno(s) dibujados como vector.")
    if r.firmas:
        lineas.append(f"Firmas en imagen: {len(r.firmas)} ("
                      + ", ".join(f"{f.ruta_celda}: {f.id} al {f.escala * 100:.0f} % de su tamaño "
                                  f"a 300 ppp" for f in r.firmas) + ").")
    if r.rotulo or r.etiquetas:
        ids = ", ".join(r.etiquetas) if r.etiquetas else "ninguno"
        lineas.append(f"Etiquetas \"ESC: 1:N\": {len(r.etiquetas)} ({ids}).")
    if r.titulos:
        lineas.append(f"Cuadros de título: {len(r.titulos)} ({', '.join(r.titulos)}).")
    return lineas


def _indice_del_formato(formato: Formato) -> Path:
    for campo in (formato.rotulo.campos.values() if formato.rotulo else []):
        if isinstance(campo, CampoConvenciones):
            return campo.biblioteca
    raise ValueError("El formato no tiene un campo de tipo \"convenciones\"; indique --indice.")


def opciones_migrar(args) -> tuple[Path, Path]:
    """(índice, carpeta para borrar) de `migrar-simbolos`."""
    if args.config is not None:
        if args.indice is not None:
            raise ValueError("con --config el índice sale del archivo; quite --indice.")
        config = leer_config_componer(args.config)
        indice = (config.simbolos / "indice.json" if config.simbolos is not None
                  else _indice_del_formato(cargar_formato(config.formato, usar_plantilla=False)))
        return indice, args.para_borrar or args.config.parent / "_para_borrar"
    if args.indice is None:
        raise ValueError("indique --config componedor.json o --indice.")
    return args.indice, args.para_borrar or args.indice.resolve().parent.parent / "_para_borrar"


ENTORNO_SIMBOLOS_PRUEBA = "COMPONEDOR_SIMBOLOS_PRUEBA"


def carpeta_simbolos_efectiva(configurada: Path | None, ruta_formato: Path) -> Path | None:
    """La carpeta de la biblioteca de símbolos: la de componedor.json (None = la del formato) o,
    si la variable de entorno COMPONEDOR_SIMBOLOS_PRUEBA dice una carpeta, esa biblioteca de
    PRUEBA. La primera vez se llena con una copia de la real (que no se toca)."""
    prueba = os.environ.get(ENTORNO_SIMBOLOS_PRUEBA, "").strip()
    if not prueba:
        return configurada
    carpeta = Path(prueba).resolve()
    real = (configurada / "indice.json" if configurada is not None
            else _indice_del_formato(cargar_formato(ruta_formato, usar_plantilla=False)))
    if preparar_biblioteca_prueba(carpeta, real):
        print(f"Biblioteca de símbolos de PRUEBA creada en {carpeta} (copia de {real.parent}).")
    print(f"Biblioteca de símbolos de PRUEBA ({ENTORNO_SIMBOLOS_PRUEBA}): {carpeta}")
    return carpeta


def simbolos_del_servidor(carpeta: Path | None, formato: Formato) -> dict | None:
    """Lo que necesita el servidor para recortar símbolos (None si el formato no tiene
    casillas de Convenciones)."""
    try:
        indice = carpeta / "indice.json" if carpeta is not None else _indice_del_formato(formato)
        casilla = casilla_util(formato)
    except ValueError:
        return None
    return {"indice": indice, "casilla_mm": casilla,
            "de_prueba": bool(os.environ.get(ENTORNO_SIMBOLOS_PRUEBA, "").strip())}


def _exportador_disponible(exportador) -> bool:
    try:
        resolver_comando(exportador.comando)
    except TrabajadorNoDisponible:
        return False
    return True


def recortar_simbolo_cli(args):
    """`recortar-simbolo`: todo sale de componedor.json salvo lo que se da en la línea."""
    config = leer_config_componer(args.config)
    exportador = leer_config_exportador(args.config)
    if exportador is None:
        raise ValueError(f"'{args.config}' no tiene la sección \"exportador\": no se sabe cómo "
                         f"lanzar el Exportador Vectorial.")
    formato = cargar_formato(config.formato, usar_plantilla=False)
    indice = args.indice or (config.simbolos / "indice.json" if config.simbolos is not None
                             else _indice_del_formato(formato))
    estilo = elegir_estilo(exportador.carpeta_ctb, exportador.estilo_impresion)
    return recortar_simbolo(
        args.dxf, args.ventana, args.ident, args.descripcion, indice, exportador.comando,
        casilla_util(formato), excluir_capas=_lista_capas(args.excluir_capas),
        capas=_lista_capas(args.capas), estilo=estilo,
        imprimir_transparencia=exportador.imprimir_transparencia, reemplazar=args.reemplazar,
        para_borrar=args.para_borrar or args.config.parent / "_para_borrar")


def _lista_capas(texto: str) -> list[str]:
    return [c.strip() for c in texto.split(",") if c.strip()]


def texto_migracion(informe: InformeMigracion) -> str:
    """Resumen de `migrar-simbolos`."""
    return "\n".join([
        f"Biblioteca de símbolos pasada a la versión 2: {len(informe.ids)} símbolo(s).",
        f"Índice: {informe.ruta_indice}",
        f"PDF de cada símbolo: {informe.carpeta_pdf}",
        "Verificación: cada PDF nuevo es la misma página de antes, con los mismos trazos en el "
        "mismo lugar; ningún dibujo cambió.",
        "Movidos para borrar (bórrelos cuando lo confirme): "
        + ", ".join(str(m) for m in informe.movidos)])


def texto_extraccion(informe: InformeExtraccion) -> str:
    """Resumen de `extraer-simbolos`."""
    kb = sum(s.ruta_pdf.stat().st_size for s in informe.simbolos) / 1024
    lineas = [f"Biblioteca de símbolos (versión 2): {informe.ruta_pdf} ({kb:.1f} KB, "
              f"{len(informe.simbolos)} símbolo(s), un PDF por símbolo)",
              f"Índice: {informe.ruta_indice}", ""]
    for k, s in enumerate(informe.simbolos, start=1):
        ancho, alto = s.tamano_mm
        lineas.append(f"  {k:2d}. {s.id:<26} casilla {s.casilla_origen:2d}  "
                      f"{ancho:6.2f} x {alto:5.2f} mm  {s.trazos:4d} trazo(s)  "
                      f"«{s.descripcion}»")
    if informe.omitidas:
        lineas += ["", "Casillas con dibujo que no están en el índice (no se copiaron): "
                       + ", ".join(map(str, informe.omitidas))]
    lineas += ["", "Verificación: cada símbolo de la biblioteca tiene los mismos trazos que en el "
                   "plano y la misma caja (±0,1 mm); todo es vector.",
               "Los PDF de los símbolos (simbolos/biblioteca/*.pdf) salen de un plano de ERCO: no "
               "se versionan; el índice sí."]
    return "\n".join(lineas)


def texto_preparar_editor(datos: dict, salida: Path) -> str:
    detalles, rechazados = datos["detalles"], datos["rechazados"]
    caben = sum(1 for d in detalles if d["cabe"])
    lineas = [f"Datos del editor en '{salida}':",
              f"  {ARCHIVO_DATOS}, {ARCHIVO_PLANTILLA} "
              f"({datos['imagen_plantilla']['ancho_px']} x {datos['imagen_plantilla']['alto_px']} px)"
              f" y {len(detalles)} miniatura(s) en {CARPETA_MINIATURAS}/",
              f"  Elementos fijos de la plantilla: {len(datos['elementos_plantilla'])}", ""]
    for d in detalles:
        lineas.append(f"  {d['id']}: 1:{d['escala']:g}, página {d['tamano_pagina_mm'][0]:.2f} x "
                      f"{d['tamano_pagina_mm'][1]:.2f} mm, "
                      f"{'cabe' if d['cabe'] else 'NO cabe'} en {ZONA_EDITABLE}")
    for r in rechazados:
        lineas.append(f"  {r['prefijo']}: rechazado ({len(r['motivos'])} motivo(s))")
    lineas += ["", f"{len(detalles)} aceptado(s), {len(rechazados)} rechazado(s), {caben} "
                   f"cabrían en {ZONA_EDITABLE}."]
    lineas += texto_rotulo_editor(datos)
    return "\n".join(lineas)


def texto_rotulo_editor(datos: dict) -> list[str]:
    """Qué trae el editor del rótulo (subfase 4.3a): notas típicas, símbolos y avisos."""
    rotulo = datos.get("rotulo")
    if not rotulo:
        return []
    lineas = [""]
    notas = rotulo.get("notas")
    if notas is None:
        lineas.append("Rótulo: sin catálogo de notas típicas (use --notas <carpeta>).")
    else:
        archivos = [a for g in notas["grupos"] for a in g["archivos"]]
        total = sum(len(a["notas"]) for a in archivos)
        vinetas = sum(len(n["vinetas"]) for a in archivos for n in a["notas"])
        lineas.append(f"Rótulo: {total} nota(s) típica(s) ({vinetas} viñeta(s)) en "
                      f"{len(archivos)} archivo(s) y {len(notas['grupos'])} grupo(s): "
                      + ", ".join(g["titulo"] for g in notas["grupos"]) + ".")
        for a in archivos:
            for problema in a["problemas"]:
                lineas.append(f"  - Problema: {problema}")  # ya empieza con el archivo
            for aviso in a["avisos"]:
                lineas.append(f"  - {aviso}")
        for aviso in notas["avisos"]:
            lineas.append(f"  - {aviso}")
    lineas.append(f"Símbolos de convenciones: {len(rotulo['simbolos'])} (PNG a 20 px/mm, solo para "
                  f"mostrar). Firmas en imagen: no se incrustan.")
    proyecto = rotulo.get("proyecto")
    if proyecto is not None:
        prellena = [c for c in ("disenador", "revisor", "prefijo_no_plano") if c in proyecto]
        prellena += [f"firmas.{f}" for f in proyecto.get("firmas", {})]
        lineas.append(f"Proyecto{' «' + proyecto['nombre'] + '»' if proyecto.get('nombre') else ''}"
                      f": prellena un plano nuevo con {', '.join(prellena) or 'nada'}.")
    for aviso in rotulo["avisos"]:
        lineas.append(f"  - {aviso}")
    return lineas


def texto_candidatos(candidatos: list[Candidato], salida: Path) -> str:
    """Candidatos a elementos de la plantilla y el bloque JSON listo para revisar."""
    if not candidatos:
        return (f"No se encontraron elementos de la plantilla dentro del área de dibujo.\n"
                f"PDF de verificación: {salida}")
    lineas = [f"Elementos de la plantilla dentro del área de dibujo ({len(candidatos)}):"]
    for i, c in enumerate(candidatos, start=1):
        contenido = [f"{c.trazos} trazo(s)"]
        if c.imagenes:
            contenido.append(f"{c.imagenes} imagen(es)")
        if c.textos:
            contenido.append("texto: " + " | ".join(c.textos))
        lineas.append(f"  {i}: X {c.rect[0]:.2f} a {c.rect[2]:.2f}, Y {c.rect[1]:.2f} a "
                      f"{c.rect[3]:.2f} mm ({c.rect[2] - c.rect[0]:.2f} x "
                      f"{c.rect[3] - c.rect[1]:.2f}); {', '.join(contenido)}")
    lineas += ["", "Para el formato (ponga un nombre a cada uno, después de revisar el PDF):",
               '"elementos_plantilla": [']
    filas = [f'  {{"nombre": "elemento_{i}", "rect_mm": [{c.rect[0]:.2f}, {c.rect[1]:.2f}, '
             f'{c.rect[2]:.2f}, {c.rect[3]:.2f}]}}' for i, c in enumerate(candidatos, start=1)]
    lineas += [",\n".join(filas), "]", "", f"PDF de verificación: {salida}"]
    return "\n".join(lineas)


def tabla_zonas(formato: Formato) -> str:
    """Tabla de texto con hoja, marco y cada zona: coordenadas y tamaño en mm."""
    filas = [("hoja", formato.hoja), ("marco", formato.marco), *formato.zonas.items()]
    lineas = [
        f"{'Elemento':<14}{'X min':>8}{'Y min':>8}{'X max':>8}{'Y max':>8}   Tamaño (mm)",
        "-" * 70,
    ]
    for nombre, (xmin, ymin, xmax, ymax) in filas:
        lineas.append(
            f"{nombre:<14}{xmin:>8.1f}{ymin:>8.1f}{xmax:>8.1f}{ymax:>8.1f}"
            f"   {xmax - xmin:.1f} x {ymax - ymin:.1f}"
        )
    return "\n".join(lineas)


INACTIVIDAD_MIN = 30.0


def preparar_servidor(args) -> ServidorEditor:
    """El servidor del editor según componedor.json (sin arrancarlo todavía)."""
    config = leer_config_editor(args.config)
    ruta_html = config.salida / ARCHIVO_HTML
    if not ruta_html.is_file():
        raise ValueError(f"No existe {ruta_html}: genere primero el editor "
                         f"(«Abrir editor.bat» lo hace, o el subcomando editor --config).")
    formato = cargar_formato(config.formato, usar_plantilla=False)
    exportador = leer_config_exportador(args.config)
    if exportador is not None and _exportador_disponible(exportador):
        # Sin la tabla de impresión elegida no se exporta bien: se para aquí, con qué falta y dónde.
        # Sin el Exportador no: el editor abre igual y lo dice al exportar (F4).
        falta = falta_ctb(exportador.carpeta_ctb, exportador.estilo_impresion)
        if falta:
            raise ValueError(falta)
    sharepoint = SharePointEditor(leer_config_graph_opcional(args.config), {
        "bloque": config.carpeta_bloques, "tabla": config.carpeta_tablas,
        "ortofoto": config.paquetes / "ortofotos"})
    try:  # sin la sección «componer», el editor funciona igual y el botón pide usar Componer.bat
        componer = leer_config_componer(args.config)
    except ValueError:
        componer = None
    app = AplicacionEditor(ruta_html, formato.zonas[ZONA_EDITABLE], exportador, sharepoint=sharepoint,
                           intervalo_cuadricula_m=leer_config_ortofoto(
                               args.config).cuadricula_intervalo_m,
                           margen_hoja_mm=config.margen_detalle_mm,
                           carpeta_bloques=config.carpeta_bloques,
                           modelspace=config.modelspace, firmas=config.firmas,
                           carpeta_tablas=config.carpeta_tablas,
                           config_tablas=leer_config_tablas(args.config),
                           simbolos=simbolos_del_servidor(
                               carpeta_simbolos_efectiva(config.simbolos, config.formato), formato))
    # «Componer PDF»: con los mismos datos que `componer --config` (formato, resultados, símbolos,
    # margen, ortofoto y tablas): el PDF es el mismo que da Componer.bat.
    if componer is not None:
        app.componer = ComposicionEditor(
            ruta_html.parent, componer.resultados, componer.formato,
            config_ortofoto=leer_config_ortofoto(args.config),
            carpeta_simbolos=carpeta_simbolos_efectiva(componer.simbolos, componer.formato),
            margen_mm=componer.margen_detalle_mm, config_tablas=leer_config_tablas(args.config))
    registro = exportador.trabajo / "servidor.log" if exportador else None
    return ServidorEditor(app, args.puerto, registro=registro)


def correr_servidor(args) -> int:
    servidor = preparar_servidor(args)
    servidor.iniciar()
    motivo = servidor.app.motivo_sin_exportador()
    print(f"Editor con servidor local: {servidor.url}")
    print("«Cargar DXF»: " + ("disponible." if motivo is None else f"no disponible. {motivo}"))
    print("No cierre esta ventana mientras use el editor: al cerrarla se apaga el servidor "
          "(y el trabajador del exportador). Ctrl+C también lo apaga.")
    if not args.no_abrir:
        webbrowser.open(servidor.url)
    inactividad = args.inactividad_min * 60 if args.inactividad_min > 0 else None
    try:
        motivo_fin = servidor.esperar(inactividad)
    except KeyboardInterrupt:
        motivo_fin = "detenido"
    finally:
        servidor.detener()
        servidor.app.cerrar()
    if motivo_fin == "inactividad":
        print(f"Servidor apagado: {args.inactividad_min:g} min sin señal del editor.")
    else:
        print("Servidor apagado.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="componedor", description="Componedor de planos PDF.")
    sub = parser.add_subparsers(dest="subcomando", required=True)

    p_hoja = sub.add_parser("hoja-vacia", help="Crea una hoja A1 vacía en PDF.")
    p_hoja.add_argument("--orientacion", default="horizontal",
                        help=f"{' o '.join(ORIENTACIONES)}: horizontal (841 x 594 mm), "
                             "vertical (594 x 841 mm).")
    p_hoja.add_argument("--salida", type=Path, required=True, help="Ruta del PDF a crear.")
    p_hoja.add_argument("--sobrescribir", action="store_true",
                        help="Reemplaza el archivo de salida si ya existe.")

    p_formato = sub.add_parser("hoja-formato", help="Crea una hoja con el marco de un formato.")
    p_formato.add_argument("--formato", type=Path, required=True,
                           help="Archivo JSON del formato (p. ej. formatos/A1_ERCO.json).")
    p_formato.add_argument("--salida", type=Path, required=True, help="Ruta del PDF a crear.")
    p_formato.add_argument("--guias", action="store_true",
                           help="Dibuja las zonas como guías discontinuas con su nombre.")
    p_formato.add_argument("--sobrescribir", action="store_true",
                           help="Reemplaza el archivo de salida si ya existe.")
    p_formato.add_argument("--sin-plantilla", action="store_true",
                           help="No usa la plantilla del rótulo aunque el formato la tenga.")

    p_colocar = sub.add_parser("colocar",
                               help="Coloca un detalle PDF (ya a escala) en una zona de la hoja.")
    p_colocar.add_argument("--formato", type=Path, required=True,
                           help="Archivo JSON del formato (p. ej. formatos/A1_ERCO.json).")
    p_colocar.add_argument("--detalle", type=Path, required=True,
                           help="PDF del detalle, ya a escala física (se coloca sin escalar).")
    p_colocar.add_argument("--salida", type=Path, required=True, help="Ruta del PDF a crear.")
    # Las combinaciones se validan en _validar_opciones_colocar (mensajes en español).
    p_colocar.add_argument("--posicion", type=float, nargs=2, metavar=("X", "Y"),
                           help="Esquina inferior izquierda del detalle en mm de papel.")
    p_colocar.add_argument("--centrar", action="store_true",
                           help="Centra el detalle en la zona.")
    p_colocar.add_argument("--manifiesto", type=Path,
                           help="Manifiesto JSON del detalle (matriz cad_to_page, page_bounds_mm).")
    p_colocar.add_argument("--ancla-cad", type=float, nargs=2, metavar=("X", "Y"),
                           help="Punto en coordenadas CAD (unidades del dibujo). "
                                "Requiere --ancla-papel y --manifiesto.")
    p_colocar.add_argument("--ancla-papel", type=float, nargs=2, metavar=("X", "Y"),
                           help="Dónde debe caer el punto --ancla-cad, en mm de papel.")
    p_colocar.add_argument("--zona", default="area_dibujo",
                           help="Zona destino del formato (por defecto area_dibujo).")
    p_colocar.add_argument("--guias", action="store_true",
                           help="Dibuja las zonas como guías discontinuas con su nombre.")
    p_colocar.add_argument("--sobrescribir", action="store_true",
                           help="Reemplaza el archivo de salida si ya existe.")
    p_colocar.add_argument("--sin-plantilla", action="store_true",
                           help="No usa la plantilla del rótulo aunque el formato la tenga.")

    p_ref = sub.add_parser("referencia",
                           help="Compone un detalle de medidas conocidas, mide el PDF e informa.")
    p_ref.add_argument("--formato", type=Path, required=True,
                       help="Archivo JSON del formato (p. ej. formatos/A1_ERCO.json).")
    p_ref.add_argument("--salida", type=Path, required=True,
                       help="PDF a crear; el informe se guarda junto con extensión .txt.")
    p_ref.add_argument("--sin-plantilla", action="store_true",
                       help="No usa la plantilla del rótulo aunque el formato la tenga.")
    p_ref.add_argument("--sobrescribir", action="store_true",
                       help="Reemplaza el PDF y el TXT si ya existen.")
    p_ref.add_argument("--detalle", type=Path,
                       help="Opcional: PDF de un detalle real para comparar con su manifiesto.")
    p_ref.add_argument("--manifiesto", type=Path,
                       help="Manifiesto del --detalle (van juntos).")

    p_man = sub.add_parser("leer-manifiesto",
                           help="Lee un manifiesto del exportador y muestra un resumen.")
    p_man.add_argument("ruta", type=Path, help="Archivo <prefijo>.manifest.json.")

    p_paq = sub.add_parser("paquetes",
                           help="Localiza los paquetes del exportador en una carpeta.")
    p_paq.add_argument("carpeta", type=Path, help="Carpeta con <prefijo>.manifest.json y PDF.")
    p_paq.add_argument("--recursivo", action="store_true", help="Busca también en subcarpetas.")
    p_paq.add_argument("--verificar", action="store_true",
                       help="Verifica integridad (bytes, SHA-256, abre, 1 página) y coherencia "
                            "(geometría del manifiesto contra el PDF).")

    p_ver = sub.add_parser("verificar-paquete",
                           help="Muestra todas las comprobaciones de integridad y coherencia.")
    p_ver.add_argument("manifiesto", type=Path, help="Archivo <prefijo>.manifest.json.")

    p_html = sub.add_parser("editor",
                            help="Genera el editor HTML de planos (un solo archivo, sin servidor).")
    p_html.add_argument("carpeta", type=Path, nargs="?",
                        help="Carpeta con los paquetes del exportador (sin --config).")
    p_html.add_argument("--config", type=Path,
                        help="componedor.json con todas las rutas del editor (paquetes, formato, "
                             "salida, notas, firmas, proyecto); no se combina con ellas.")
    p_html.add_argument("--formato", type=Path,
                        help="Formato de hoja (p. ej. formatos/A1_ERCO.json).")
    p_html.add_argument("--salida", type=Path,
                        help="Carpeta del editor: editor.html, datos e imágenes (y ahí va el "
                             "plano.json).")
    p_html.add_argument("--notas", type=Path,
                        help="Carpeta con las notas típicas (.txt, una nota por línea; cada "
                             "subcarpeta es un grupo del catálogo).")
    p_html.add_argument("--proyecto", type=Path,
                        help="proyecto.json con los datos que se repiten (diseñador, revisor, "
                             "firmas, prefijo del No. PLANO) para prellenar un plano nuevo.")
    p_html.add_argument("--sobrescribir", action="store_true",
                        help="Reemplaza lo que genera el editor si la carpeta ya tiene contenido.")
    p_html.add_argument("--sin-cache", action="store_true",
                        help="Con --config: no usa la caché del editor (data/cache_editor); lo "
                             f"recalcula todo. También con la variable {VARIABLE_SIN_CACHE}=1.")

    p_rev = sub.add_parser("revisar-instalacion",
                           help="Dice qué le falta a este equipo para abrir el editor y componer "
                                "(solo lee; lo usa Abrir editor.bat).")
    p_rev.add_argument("--config", type=Path, default=Path("componedor.json"),
                       help="componedor.json (por defecto, el de la carpeta actual).")

    p_srv = sub.add_parser("servidor",
                           help="Abre el editor con un servidor local (solo 127.0.0.1) para "
                                "«Cargar DXF» con el trabajador del exportador.")
    p_srv.add_argument("--config", type=Path, required=True,
                       help="componedor.json (editor.html de editor.salida, formato y sección "
                            "exportador).")
    p_srv.add_argument("--puerto", type=int, default=0,
                       help="Puerto local (0: el que elija el sistema).")
    p_srv.add_argument("--no-abrir", action="store_true",
                       help="No abre el navegador (solo muestra la dirección).")
    p_srv.add_argument("--inactividad-min", type=float, default=INACTIVIDAD_MIN,
                       help=f"Se apaga solo tras estos minutos sin señal del editor "
                            f"(por defecto {INACTIVIDAD_MIN:g}; 0: nunca).")

    p_ed = sub.add_parser("preparar-editor",
                          help="Prepara los datos e imágenes del editor de planos.")
    p_ed.add_argument("carpeta", type=Path, help="Carpeta con los paquetes del exportador.")
    p_ed.add_argument("--formato", type=Path, required=True,
                      help="Formato de hoja (p. ej. formatos/A1_ERCO.json).")
    p_ed.add_argument("--salida", type=Path, required=True,
                      help="Carpeta donde escribir editor_datos.json, plantilla.png y miniaturas/.")
    p_ed.add_argument("--notas", type=Path,
                      help="Carpeta con las notas típicas (.txt; cada subcarpeta es un grupo).")
    p_ed.add_argument("--proyecto", type=Path, help="proyecto.json para prellenar un plano nuevo.")
    p_ed.add_argument("--sobrescribir", action="store_true",
                      help="Reemplaza los datos del editor si la carpeta ya tiene contenido.")

    p_v3 = sub.add_parser("crear-plantilla-v3",
                          help="Crea plantillas/rotulo_A1_ERCO_v3.pdf desde la v2 (sin tocarla): "
                               "quita la fila DISEÑADOR | REVISOR y centra el logo.")
    p_v3.add_argument("--origen", type=Path, default=PLANTILLA_V2,
                      help=f"Plantilla v2 (por defecto {PLANTILLA_V2.as_posix()}).")
    p_v3.add_argument("--salida", type=Path, default=PLANTILLA_V3,
                      help=f"Plantilla v3 a crear (por defecto {PLANTILLA_V3.as_posix()}).")
    p_v3.add_argument("--sobrescribir", action="store_true",
                      help="Reemplaza la salida si ya existe.")

    p_det = sub.add_parser("detectar-elementos",
                           help="Mide los elementos fijos de la plantilla dentro del área de "
                                "dibujo y genera un PDF de verificación.")
    p_det.add_argument("--formato", type=Path, required=True,
                       help="Formato con plantilla (p. ej. formatos/A1_ERCO.json).")
    p_det.add_argument("--salida", type=Path, required=True,
                       help="PDF de verificación a crear.")
    p_det.add_argument("--sobrescribir", action="store_true",
                       help="Reemplaza el archivo de salida si ya existe.")

    p_mig = sub.add_parser("migrar-simbolos",
                           help="Pasa la biblioteca de símbolos de la versión 1 (un PDF con una "
                                "página por símbolo) a la versión 2 (un PDF por símbolo), sin "
                                "cambiar ningún dibujo.")
    p_mig.add_argument("--config", type=Path,
                       help="componedor.json: la biblioteca de carpeta_simbolos (o la del formato) "
                            "y _para_borrar junto al archivo.")
    p_mig.add_argument("--indice", type=Path, help="indice.json versión 1 (sin --config).")
    p_mig.add_argument("--para-borrar", type=Path,
                       help="Adónde se MUEVE el PDF viejo (por defecto, _para_borrar junto a "
                            "componedor.json o dos carpetas arriba del índice).")

    p_sim = sub.add_parser("extraer-simbolos",
                           help="Arma la biblioteca de símbolos de convenciones (vector) a "
                                "partir de la leyenda de un plano real.")
    p_sim.add_argument("plano", type=Path, help="PDF del plano con la leyenda CONVENCIONES.")
    p_sim.add_argument("--formato", type=Path, default=Path("formatos/A1_ERCO.json"),
                       help="Formato con la rejilla de convenciones (por defecto "
                            "formatos/A1_ERCO.json).")
    p_sim.add_argument("--pagina", type=int, default=1,
                       help="Página del plano con la leyenda (desde 1; por defecto 1).")
    p_sim.add_argument("--indice", type=Path,
                       help="indice.json a escribir (por defecto, la biblioteca del formato).")

    p_rec = sub.add_parser("recortar-simbolo",
                           help="Recorta una región de un DXF (con el Exportador Vectorial) y la "
                                "guarda como símbolo de convenciones: literal, como una captura "
                                "(vector, con su texto), ajustado a la casilla.")
    p_rec.add_argument("dxf", type=Path, help="DXF de donde sale el símbolo (solo se lee).")
    p_rec.add_argument("--ventana", type=float, nargs=4, required=True,
                       metavar=("XMIN", "YMIN", "XMAX", "YMAX"),
                       help="Región del Model Space, en coordenadas CAD.")
    p_rec.add_argument("--id", required=True, dest="ident",
                       help="Id del símbolo (letras, números, «_» o «-»; nombre de su PDF).")
    p_rec.add_argument("--descripcion", required=True,
                       help="Texto de la columna de descripción.")
    p_rec.add_argument("--excluir-capas", default="",
                       help="Opcional: capas que no se dibujan (separadas por comas), p. ej. las "
                            "de texto. Sin esto, el recorte entra tal cual, con su texto.")
    p_rec.add_argument("--capas", default="",
                       help="Solo estas capas (separadas por comas; por defecto, todas).")
    p_rec.add_argument("--reemplazar", action="store_true",
                       help="Si el id ya existe, lo reemplaza (el viejo se MUEVE a _para_borrar).")
    p_rec.add_argument("--config", type=Path, default=Path("componedor.json"),
                       help="componedor.json: formato, biblioteca, Exportador y tabla .ctb "
                            "(por defecto componedor.json).")
    p_rec.add_argument("--indice", type=Path,
                       help="indice.json a usar en vez del de --config (p. ej. para probar).")
    p_rec.add_argument("--para-borrar", type=Path,
                       help="Adónde se mueve lo viejo al reemplazar (por defecto, _para_borrar "
                            "junto a componedor.json).")

    p_comp = sub.add_parser("componer",
                            help="Compone un plano con varios detalles a partir de un plano.json.")
    p_comp.add_argument("plano", type=Path, help="Archivo plano.json (ver docs/formato_plano.md).")
    p_comp.add_argument("--salida", type=Path,
                        help="Ruta del PDF a crear (sin --config, obligatoria).")
    p_comp.add_argument("--config", type=Path,
                        help="componedor.json: compone con SU formato (aunque el plano diga otro) "
                             "y deja el PDF en <resultados>/<nombre del plano>.pdf; no se combina "
                             "con --salida.")
    p_comp.add_argument("--sobrescribir", action="store_true",
                        help="Reemplaza el archivo de salida si ya existe.")
    p_comp.add_argument("--guias", action="store_true",
                        help="Dibuja las zonas como guías discontinuas con su nombre.")
    p_comp.add_argument("--codigo-avisos", action="store_true",
                        help=f"Termina con código {CODIGO_AVISOS} si el PDF se generó pero con "
                             f"advertencias (para los accesos directos).")

    p_lt = sub.add_parser("leer-tabla",
                          help="Lee una tabla de Excel como la pondría en el plano: rango, tamaño, celdas y avisos.")
    p_lt.add_argument("excel", type=Path, help="El .xlsx.")
    p_lt.add_argument("--hoja", help="La hoja (por defecto, la primera visible).")
    p_lt.add_argument("--rango", help="El rango, p. ej. A1:H13 (por defecto, el que tiene datos).")
    p_lt.add_argument("--config", type=Path, help="componedor.json (separadores de los números).")
    p_tp = sub.add_parser("tabla-pdf", help="Dibuja una tabla de Excel en un PDF (como saldrá en el plano).")
    p_tp.add_argument("excel", type=Path, help="El .xlsx.")
    p_tp.add_argument("--salida", type=Path, required=True, help="El PDF que se escribe.")
    p_tp.add_argument("--ancho-mm", type=float, help="Ancho en la hoja (por defecto, el del Excel al 100 %%).")
    p_tp.add_argument("--hoja", help="La hoja (por defecto, la primera visible).")
    p_tp.add_argument("--rango", help="El rango, p. ej. A1:H13.")
    p_tp.add_argument("--config", type=Path, help="componedor.json (letra y separadores).")
    p_tp.add_argument("--con-excel", action="store_true",
                      help="Que la convierta el Excel instalado, con sus imágenes y dibujos (al 100 %%).")
    p_tp.add_argument("--sobrescribir", action="store_true", help="Reemplaza el PDF si ya existe.")

    p_rosa = sub.add_parser("convertir-rosa",
                            help="Convierte el DXF de la rosa de 8 puntas a su geometría en JSON (formatos/).")
    p_rosa.add_argument("dxf", type=Path, help="El DXF de la rosa (p. ej. data/input/ROSA_VIENTOS.dxf).")
    p_rosa.add_argument("--salida", type=Path, required=True, help="El JSON que se escribe (formatos/rosa_8_puntas.json).")
    p_rosa.add_argument("--fuente", type=Path, default=Path(FUENTE_ROSA),
                        help=f"La fuente de las letras N, S, E, W (por defecto {FUENTE_ROSA}).")
    p_rosa.add_argument("--sobrescribir", action="store_true", help="Reemplaza el JSON si ya existe.")

    p_inv = sub.add_parser("inventario",
                           help="Inventario de detalles: aceptados, rechazados y si caben.")
    p_inv.add_argument("carpeta", type=Path, help="Carpeta con los paquetes del exportador.")
    p_inv.add_argument("--recursivo", action="store_true", help="Busca también en subcarpetas.")
    p_inv.add_argument("--formato", type=Path,
                       help="Formato de hoja (p. ej. formatos/A1_ERCO.json): agrega «Cabe».")
    p_inv.add_argument("--zona", default="area_dibujo",
                       help="Zona del formato para «Cabe» (por defecto area_dibujo).")

    p_graph = sub.add_parser("probar-graph",
                             help="Inicia sesión en Microsoft y lista una carpeta de SharePoint.")
    p_graph.add_argument("url", help="URL del sitio o de la carpeta (copiada del navegador).")
    p_graph.add_argument("--config", type=Path, default=Path("componedor.json"),
                         help="componedor.json con la sección «sharepoint» (por defecto, el de la carpeta).")

    p_diag = sub.add_parser("diagnostico-sharepoint",
                            help="Solo lectura: ¿el quickXor que calcula el Componedor coincide con el de "
                                 "SharePoint? Baja unos archivos pequeños a la caché de este equipo.")
    p_diag.add_argument("url", help="Enlace de una carpeta o de un archivo de SharePoint (copiado del navegador).")
    p_diag.add_argument("--config", type=Path, default=Path("componedor.json"),
                        help="componedor.json con la sección «sharepoint» (por defecto, el de la carpeta).")
    p_diag.add_argument("--max", type=int, default=3,
                        help="Cuántos archivos revisar, los más pequeños (de 1 a 20; por defecto 3).")

    args = parser.parse_args(argv)
    candado = candado_de_componer(args)
    if candado is False:
        return 2
    try:
        return _ejecutar(args)
    finally:
        if candado is not None:
            candado.soltar()


def candado_de_componer(args) -> CandadoComponer | bool | None:
    """`componer --config`: una composición a la vez en la carpeta de resultados (también contra
    el botón «Componer PDF» del editor). El candado tomado; False si otro está componiendo (ya
    se dijo); None si no hace falta (otro subcomando, sin --config o configuración que no se lee:
    el error lo da `componer`)."""
    if args.subcomando != "componer" or args.config is None or args.salida is not None:
        return None  # con --salida y --config, `componer` da el error (sin crear nada)
    try:
        resultados = leer_config_componer(args.config).resultados
    except (OSError, ValueError):
        return None
    candado = CandadoComponer(resultados)
    if not candado.tomar():
        print(f"Error: {candado.mensaje_ocupado()}", file=sys.stderr)
        return False
    return candado


def _ejecutar(args) -> int:
    try:
        if args.subcomando == "probar-graph":
            from componedor.graph_prueba import ejecutar_probar_graph
            return ejecutar_probar_graph(args.url, args.config)
        if args.subcomando == "diagnostico-sharepoint":
            from componedor.diagnostico_sharepoint import ejecutar_diagnostico
            return ejecutar_diagnostico(args.url, args.config, args.max)
        if args.subcomando == "hoja-vacia":
            ancho, alto = hoja_vacia(args.orientacion, args.salida, args.sobrescribir)
            print(f"Hoja creada: {args.salida}")
            print(f"Tamaño de la página: {ancho:.1f} x {alto:.1f} mm ({args.orientacion})")
        elif args.subcomando == "hoja-formato":
            formato, informe = hoja_formato(args.formato, args.salida, args.guias,
                                            args.sobrescribir, not args.sin_plantilla)
            print(f"Hoja creada: {args.salida} (formato {formato.nombre})")
            print(texto_informe_plantilla(informe))
            print(tabla_zonas(formato))
        elif args.subcomando == "colocar":
            error = _validar_opciones_colocar(args)
            if error:
                print(f"Error: {error}", file=sys.stderr)
                return 2
            posicion = tuple(args.posicion) if args.posicion else None
            ancla = (tuple(args.ancla_cad), tuple(args.ancla_papel)) if args.ancla_cad else None
            r = hoja_con_detalle(
                args.formato, args.detalle, args.salida, posicion, args.zona,
                args.guias, args.sobrescribir, not args.sin_plantilla,
                args.manifiesto, ancla,
            )
            xmin, ymin, xmax, ymax = r.ocupado
            print(f"Hoja creada: {args.salida}")
            print(texto_informe_plantilla(r.plantilla))
            if ancla:
                print(f"Ancla: punto CAD ({ancla[0][0]}, {ancla[0][1]}) -> papel "
                      f"({ancla[1][0]:.2f}, {ancla[1][1]:.2f}) mm")
            print(f"Tamaño del detalle: {xmax - xmin:.1f} x {ymax - ymin:.1f} mm")
            print(f"Rectángulo ocupado (mm): X {xmin:.2f} a {xmax:.2f}, Y {ymin:.2f} a {ymax:.2f}"
                  f" (zona {args.zona})")
            if r.dibujo_en_papel:
                dx0, dy0, dx1, dy1 = r.dibujo_en_papel
                print(f"Rectángulo del dibujo (page_bounds_mm en papel): X {dx0:.2f} a {dx1:.2f}, "
                      f"Y {dy0:.2f} a {dy1:.2f}")
            if r.coherencia is not None:
                print(texto_verificacion_colocar(r.coherencia))
        elif args.subcomando == "referencia":
            if (args.detalle is None) != (args.manifiesto is None):
                print("Error: --detalle y --manifiesto van juntos.", file=sys.stderr)
                return 2
            r = ejecutar_referencia(args.formato, args.salida, not args.sin_plantilla,
                                    args.sobrescribir, args.detalle, args.manifiesto)
            print(r.texto, end="")
            print(f"PDF: {r.ruta_pdf}\nInforme: {r.ruta_txt}")
            return 0 if r.pasa else 1
        elif args.subcomando == "leer-manifiesto":
            print(resumen_manifiesto(leer_manifiesto(args.ruta)))
        elif args.subcomando == "paquetes":
            paquetes, sueltos = localizar_con_sueltos(args.carpeta, args.recursivo)
            verificaciones = ([verificar_paquete(p) for p in paquetes] if args.verificar
                              else None)
            print(texto_paquetes(paquetes, args.carpeta, args.recursivo, verificaciones, sueltos))
            todos_completos = all(p.estado == COMPLETO for p in paquetes)
            sin_fallas = all(r.pasa or not r.verificable
                             for v in verificaciones or [] for r in v)
            return 0 if todos_completos and sin_fallas else 1
        elif args.subcomando == "editor":
            opciones, error = opciones_editor(args)
            if error:
                print(f"Error: {error}", file=sys.stderr)
                return 2
            if args.config is not None:
                print(f"Configuración: {args.config.resolve()}")
            # Caché por paquete (coherencia y miniatura): solo con --config, en data/cache_editor.
            cache = None
            if args.config is not None and not (args.sin_cache or cache_apagada_por_entorno()):
                cache = CacheEditor(args.config.resolve().parent / CARPETA_CACHE)
            ruta_html = generar_editor(opciones.paquetes, opciones.formato, opciones.salida,
                                       args.sobrescribir, carpeta_notas=opciones.notas,
                                       ruta_proyecto=opciones.proyecto,
                                       carpeta_simbolos=opciones.simbolos,
                                       margen_detalle_mm=opciones.margen_detalle_mm,
                                       carpeta_bloques=opciones.carpeta_bloques,
                                       modelspace=opciones.modelspace,
                                       correcciones_titulos=leer_config_titulos(args.config),
                                       cache=cache)
            if cache is not None:
                aviso = cache.guardar()
                de_cache, recalculados = cache.resumen()
                print(f"Caché del editor: {de_cache} paquete(s) de la caché, "
                      f"{recalculados} recalculado(s).")
                if aviso:
                    print(aviso)
            elif args.config is not None:
                print("Caché del editor: apagada (se recalculó todo).")
            carpeta = ruta_html.parent.resolve()
            print(f"Editor generado: {ruta_html.resolve()} "
                  f"({ruta_html.stat().st_size / 1024:.0f} KB)")
            datos_html = datos_incrustados(ruta_html.read_text(encoding="utf-8"))
            for linea in texto_rotulo_editor(datos_html)[1:]:
                print(linea)
            print("Ábralo con doble clic (Edge o Chrome); no necesita servidor ni internet.")
            print(texto_donde_guardar(carpeta))
        elif args.subcomando == "revisar-instalacion":
            lineas = revisar_instalacion(args.config)
            print(texto_instalacion(lineas, args.config))
            return 1 if hay_faltas(lineas) else 0
        elif args.subcomando == "servidor":
            return correr_servidor(args)
        elif args.subcomando == "preparar-editor":
            datos = preparar_editor(args.carpeta, args.formato, args.salida, args.sobrescribir,
                                    carpeta_notas=args.notas,
                                    ruta_proyecto=args.proyecto)
            print(texto_preparar_editor(datos, args.salida))
        elif args.subcomando == "crear-plantilla-v3":
            informe = crear_plantilla_v3(args.origen, args.salida, args.sobrescribir)
            print(texto_informe_v3(informe, args.origen))
        elif args.subcomando == "detectar-elementos":
            _exigir_que_no_exista(args.salida, args.sobrescribir)
            formato = cargar_formato(args.formato)
            candidatos = detectar_elementos(formato)
            pdf_verificacion(formato, candidatos, args.salida)
            print(texto_candidatos(candidatos, args.salida))
        elif args.subcomando == "migrar-simbolos":
            indice, para_borrar = opciones_migrar(args)
            print(texto_migracion(migrar_v1(indice, para_borrar)))
        elif args.subcomando == "extraer-simbolos":
            formato = cargar_formato(args.formato, usar_plantilla=False)
            indice = args.indice or _indice_del_formato(formato)
            informe = extraer_simbolos(args.plano, formato, indice, args.pagina)
            print(texto_extraccion(informe))
        elif args.subcomando == "recortar-simbolo":
            print(texto_simbolo(recortar_simbolo_cli(args)))
        elif args.subcomando == "componer" and (es_indice(args.plano) or es_proyecto(args.plano)):
            # Un proyecto (índice .hojas.json o un archivo versión 8): todas sus hojas en UN PDF.
            resultado = componer_proyecto_cli(args)
            if resultado is None:
                return 2
            print(texto_proyecto(resultado))
            if args.codigo_avisos and resultado.advertencias:
                return CODIGO_AVISOS
        elif args.subcomando == "componer":
            plano = leer_plano(args.plano)
            plano, salida, error = opciones_componer(args, plano)
            if error:
                print(f"Error: {error}", file=sys.stderr)
                return 2
            config_orto = leer_config_ortofoto(args.config) if args.config else None
            config = leer_config_componer(args.config) if args.config else None
            resultado = componer_plano(plano, salida, args.sobrescribir, args.guias,
                                       config_orto,
                                       carpeta_simbolos_efectiva(config.simbolos, config.formato)
                                       if config else None,
                                       config.margen_detalle_mm if config
                                       else MARGEN_POR_DEFECTO_MM, leer_config_tablas(args.config))
            print(texto_composicion(args.plano, resultado))
            if args.codigo_avisos and resultado.advertencias:
                return CODIGO_AVISOS
        elif args.subcomando == "leer-tabla":
            config = leer_config_tablas(args.config)
            print(texto_tabla(leer_tabla(args.excel, args.hoja, args.rango, config.separador_decimal,
                                         config.separador_miles)))
        elif args.subcomando == "tabla-pdf":
            _exigir_que_no_exista(args.salida, args.sobrescribir)
            config = leer_config_tablas(args.config)
            tabla = leer_tabla(args.excel, args.hoja, args.rango, config.separador_decimal, config.separador_miles)
            if args.con_excel:
                x = tabla_de_excel(args.excel, tabla.hoja, tabla.rango)
                args.salida.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(x.pdf, args.salida)
                print(f"Tabla «{tabla.nombre}» ({tabla.rango}), {'convertida ahora' if x.convertida else 'ya guardada'}: "
                      f"{pt_a_mm(x.ancho_pt):.1f} × {pt_a_mm(x.alto_pt):.1f} mm → {args.salida}")
                return 0
            fuentes = cargar_fuentes(config)
            m = maquetar_tabla(tabla, args.ancho_mm, fuentes)
            args.salida.parent.mkdir(parents=True, exist_ok=True)
            with tabla_a_pdf(m, fuentes) as doc:
                doc.save(args.salida)
            print(f"Tabla «{tabla.nombre}» ({tabla.rango}): {m.ancho_mm:.1f} × {m.alto_mm:.1f} mm, letra más chica "
                  f"{m.letra_min_mm or 0:.2f} mm → {args.salida}")
            dentro, fuera = dentro_y_fuera(args.excel, tabla.hoja, tabla.rango)
            faltan = [f"Trae {len(dentro)} imagen(es) o dibujo(s) que aquí no salen: use --con-excel."] if dentro else []
            for a in m.avisos + faltan + aviso_fuera(fuera, tabla.rango):
                print(f"  Aviso: {a}")
        elif args.subcomando == "convertir-rosa":
            _exigir_que_no_exista(args.salida, args.sobrescribir)
            geo = convertir_archivo(args.dxf, args.salida, args.fuente)
            print(f"Rosa convertida: {len(geo['lineas'])} líneas, {len(geo['arcos'])} arcos, "
                  f"{len(geo['rellenos'])} rellenos y {len(geo['letras'])} letras (enderezada "
                  f"{geo['origen']['enderezada_grados']:+.4f}°; diámetro por defecto "
                  f"{geo['diametro_por_defecto_mm']:g} mm) → {args.salida}")
        elif args.subcomando == "inventario":
            formato = (cargar_formato(args.formato, usar_plantilla=False)
                       if args.formato else None)
            entradas = construir_inventario(args.carpeta, formato, args.zona, args.recursivo)
            print(texto_inventario(entradas, args.carpeta, args.recursivo,
                                   args.zona if formato else None))
            return 1 if any(e.estado == RECHAZADO for e in entradas) else 0
        elif args.subcomando == "verificar-paquete":
            paquete = paquete_de_manifiesto(args.manifiesto)
            verificacion = verificar_paquete(paquete)
            print(texto_verificar_paquete(paquete, verificacion))
            return 0 if paquete.estado == COMPLETO and all(r.pasa for r in verificacion) else 1
    # FormatoInvalido, DetalleInvalido, PlantillaInvalida y ManifiestoInvalido son ValueError.
    except (FileExistsError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
