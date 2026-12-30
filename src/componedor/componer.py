"""Componer un plano con varios detalles a partir de un plano.json (subfase 3.1).

Pasos (si uno falla, no se genera el PDF):
  1. El plano ya viene leído y validado (`plano.leer_plano`).
  2. Formato y plantilla (la del plano.json si la trae; si no, la del formato).
  3. Cada detalle pasa por `importar_paquete` (la única puerta). Si hay rechazados, se
     listan TODOS y no se compone.
  4. Posiciones: la PÁGINA completa de cada detalle debe quedar dentro de `area_dibujo`
     (la misma regla estricta de `colocar`). El rótulo es inamovible: no se permite poner
     detalles sobre él ni sobre otras zonas.
  5. Traslapes entre detalles: advertencia, no error (páginas, o más grave, dibujos).
  6. Hoja base (`composicion.hoja_base`) y detalles en orden con `insertar_pagina`, sin
     reescalar y como vector.
  7. Se guarda en un archivo TEMPORAL junto a la salida y se verifica: el dibujo de cada
     detalle está donde dice el plano (±0,1 mm), el marco del rótulo no se movió y no hay
     imágenes nuevas. Solo entonces se renombra a la salida. Si algo falla, el temporal se
     borra.

Subfase 4.1 (si el formato trae la sección "rotulo"):
  - Rosa de los vientos (rosa.py): siempre se quita de la plantilla y, si es visible, se
    vuelve a dibujar en su sitio o donde diga el plano (completa dentro de `area_dibujo`).
    Las advertencias de "detalle sobre elemento" usan su posición nueva; oculta no avisa.
  - Rótulo (rotulo.py): los valores del plano, ESCALA y REV. calculadas; si un texto no cabe,
    error con el campo, el texto y las medidas.
  - Etiqueta "ESC: 1:N" junto a cada detalle (etiquetas_escala.py); si no cabe, advertencia.
  - Los textos se verifican en el PDF guardado (posición de cada línea ±0,1 mm).

Ortofoto (plano versión 4, `ortofoto_pdf`): detrás de los detalles, recortada a la página de
cada uno. Orden en la hoja: plantilla (y rosa, símbolos) → ortofoto → detalles → rótulo. Se usa
el original si existe y coincide con el plano; si no, la copia reducida de la carpeta del plano
(con aviso); si no hay ninguna, no se compone (`ortofoto_fuente`). En el PDF guardado se
verifica cada mosaico (JPEG, en su sitio ±0,1 mm) y que los detalles siguen siendo vectores. Con
el original, después se escribe (o se deja, si está al día) la copia reducida.

Versión 5: solo los detalles marcados llevan ortofoto. Con «extender» y UN solo detalle con
ortofoto, la foto cubre toda el área de dibujo (mismo mapeo CAD → papel de ese detalle) y los
detalles sin ortofoto llevan un fondo blanco del tamaño de su página. Con «cuadricula», la
cuadrícula de coordenadas (cuadricula.py) va sobre la foto y debajo de los detalles. La rosa
siempre queda encima de la foto (se vuelve a dibujar si la tapa). Orden: plantilla → ortofoto →
cuadrícula → rosa → fondos blancos → detalles → imagen de localización → textos.

Versión 10 (R4): en un detalle con ventana girada, la ortofoto y la cuadrícula giran con el dibujo y
se recortan al recuadro (ortofoto_girada.py, cuadricula_girada.py). «Extender» no vale con él: la
foto queda en su recuadro (con aviso). Un detalle con ventana y "cuadricula": true lleva la cuadrícula
de su hoja aunque no use la ortofoto (`_CuadriculaSola`): las mismas líneas y etiquetas, sin imágenes.

Versión 14 (pila_hoja.py): los detalles y las tablas de Excel van en UNA pila, de abajo hacia arriba (`plano.orden`);
sin ella, los detalles y encima las tablas. Rosas de 8 puntas, títulos y textos, siempre encima de la pila; la
ortofoto, la cuadrícula y los fondos blancos, siempre debajo. La verificación separa los trazos en ese mismo orden.

Imagen de localización (localizacion.py): un campo "imagen" del rótulo; el original si existe y
coincide (y deja la copia `<plano>_localizacion.<ext>`), si no la copia (con aviso); ajustada al
recuadro sin deformar, ~300 ppp, debajo de los textos del rótulo y verificada en el PDF.
"""

from contextlib import ExitStack
from dataclasses import dataclass, field, replace
from pathlib import Path

import pymupdf

from componedor.advertencias import (
    clave_sobre_elemento,
    clave_traslape_detalles,
    texto_advertencia,
)
from componedor.biblioteca_simbolos import con_carpeta_simbolos
from componedor.cad_a_papel import limites_dibujo_en_papel
from componedor.colocar import (
    DetalleInvalido,
    abrir_pdf,
    insertar_pagina,
    motivo_fuera_de_zona,
    posicion_centrada,
    tamano_visible_mm,
)
from componedor.composicion import MANTENER, hoja_base_con_rosa
from componedor.comprobacion_dibujo import (
    cortar_por_peso,
    es_fondo_blanco,
    limites_de_trazos,
    medir_limites_trazos,
    peso_trazos,
    recortar_a_zona,
    tiene_fondo_de_pagina,
)
from componedor.configuracion import ConfigOrtofoto, ConfigTablas
from componedor.cuadricula import InformeCuadricula
from componedor.cuadricula import armar as armar_cuadricula
from componedor.cuadricula import dibujar as dibujar_cuadricula
from componedor.cuadricula import verificar as verificar_cuadricula
from componedor.cuadricula_girada import armar_girada
from componedor.etiquetas_escala import CuadroPuesto, DetalleParaEtiqueta, colocar
from componedor.firmas import FirmaPedida, insertar_firmas, verificar_firmas
from componedor.formato import (
    EPS_MM,
    ElementoPlantilla,
    Formato,
    RectMM,
    cargar_formato,
)
from componedor.fuente import Fuente, FuenteInvalida, cargar_fuente
from componedor.hojas_proyecto import automaticos_de_lista, valores_automaticos
from componedor.importador import PaqueteAceptado, PaqueteRechazado, importar_paquete
from componedor.localizacion import ImagenLocalizacion, LocalizacionInvalida
from componedor.localizacion import insertar as insertar_localizacion
from componedor.localizacion import leer_valor as leer_localizacion
from componedor.localizacion import preparar as preparar_localizacion
from componedor.localizacion import verificar as verificar_localizacion
from componedor.maquetacion import TextoMaquetado
from componedor.muestras_leyenda import (
    ColocacionMuestra,
    dibujar_muestras,
    verificar_muestras,
)
from componedor.notas import NotasMaquetadas, verificar_notas
from componedor.ortofoto_copia import InformeCopia, carpeta_copia, escribir_copia
from componedor.ortofoto_fuente import (
    Eleccion,
    OrtofotoNoUsable,
    abrir_fuentes,
    datos_del_archivo,
    elegir,
)
from componedor.ortofoto_pdf import (
    DetalleOrtofoto,
    GiroOrtofoto,
    InformeOrtofoto,
    poner_ortofoto,
    verificar_ortofoto,
)
from componedor.ortofoto_render import abrir_fuente
from componedor.paquetes_faltantes import por_volver_a_exportar, texto_sin_paquete
from componedor.pila_hoja import DETALLE, TABLA, apilar
from componedor.plano import Plano
from componedor.plano_dxf import texto_pendientes
from componedor.plano_zonas import texto_zonas_sin_exportar
from componedor.plantilla import TOLERANCIA_MARCO_MM, InformePlantilla, buscar_marco
from componedor.recorte_detalle import (
    MARGEN_POR_DEFECTO_MM,
    posicion_centrada_recorte,
    recorte_pagina,
    recorte_ventana,
    visible_en_papel,
    zona_en_pagina,
)
from componedor.renombrar import reemplazar
from componedor.rosa import NOMBRE as ROSA
from componedor.rosa import (
    InformeRosa,
    RosaInvalida,
    elementos_visibles,
    motivo_fuera,
    rect_destino,
    redibujar_rosa,
    verificar_rosa,
)
from componedor.rosa_detalle import (
    GeometriaRosaInvalida,
    RosaColocada,
    caja_en_papel,
    cargar_geometria,
    colocar_rosas,
)
from componedor.rosa_pdf import (
    dibujar_rosa_detalle,
    peso_rosa_detalle,
    verificar_rosa_detalle,
)
from componedor.rotulo import RotuloInvalido, preparar_rotulo
from componedor.simbolos import (
    Biblioteca,
    ColocacionSimbolo,
    dibujar_simbolos,
    verificar_simbolos,
)
from componedor.tablas_con_excel import verificar_puesta
from componedor.tablas_hoja import TablaColocada, preparar_tablas
from componedor.tablas_pdf import verificar_tabla
from componedor.textos_pdf import corregir_tounicode, escribir_textos, verificar_textos
from componedor.titulos_pdf import dibujar_marcos, peso_marcos, verificar_marcos
from componedor.transformaciones import rect_papel_a_pdf
from componedor.unidades import mm_a_pt
from componedor.ventana_detalle import (
    angulo_papel,
    origen_pagina,
    pagina_a_papel,
    pagina_cubre_ventana,
    parte_en_blanco,
    recorte_en_pagina,
    region_sin_girar,
)
from componedor.ventana_pdf import insertar_girado, limites_por_puntos

ZONA = "area_dibujo"
TOL_VERIFICACION_MM = 0.1


class PlanoNoComponible(ValueError):
    """El plano es válido como archivo, pero no se puede componer (el mensaje dice por qué)."""


@dataclass(frozen=True)
class DetalleColocado:
    id: str
    prefijo: str  # del paquete
    # Lo que se ve del detalle en la hoja (mm de papel): su página recortada a su dibujo más el
    # margen (recorte_detalle.py). Es lo que debe quedar dentro del área de dibujo.
    ocupado: RectMM
    dibujo: RectMM  # page_bounds_mm trasladado a mm de papel
    tiene_fondo: bool = True  # paquete antiguo con fondo blanco de página (tapa lo de abajo)
    escala: float | None = None  # N de 1:N (manifiesto)
    # Zona de la máscara de recorte (manifiesto 1.5, pdf.drawing.mask) trasladada a mm de papel;
    # None sin máscara. get_drawings() no aplica la máscara: la verificación final recorta a esto.
    mascara: RectMM | None = None
    # Los trazos medidos en el PROPIO PDF del detalle, trasladados a su posición (mm de papel):
    # contra esto se verifica dónde quedó. No es la caja declarada (`dibujo`, page_bounds_mm),
    # que el exportador puede dar hasta 0,5 mm más grande que los trazos (la coherencia h lo
    # admite); así ±0,1 mm mide solo la colocación. None: el PDF no tiene trazos.
    trazos: RectMM | None = None
    # La PÁGINA entera del paquete en la hoja (mm de papel; `posicion_mm` es su esquina): con
    # ella se ubica el dibujo y se reconoce el fondo blanco. None: igual a `ocupado`.
    pagina: RectMM | None = None
    recorte: RectMM | None = None  # mm de la página del detalle (Y abajo); None: sin recorte
    margen_mm: float | None = None  # el margen con que se recortó
    # Ventana girada (versión 10, ventana_detalle.py): ángulo en radianes (antihorario positivo en
    # el papel) alrededor de `centro_giro`; `ocupado` es el recuadro y `pagina` la página sin girar.
    # `trazos` son entonces los PUNTOS de sus trazos ya girados (ventana_pdf.limites_por_puntos).
    giro: float = 0.0
    centro_giro: tuple[float, float] | None = None

    @property
    def pagina_completa(self) -> RectMM:
        return self.pagina if self.pagina is not None else self.ocupado


@dataclass
class ResultadoComposicion:
    ruta_pdf: Path
    plantilla: InformePlantilla | None
    detalles: list[DetalleColocado]
    advertencias: list[str] = field(default_factory=list)
    rosa: InformeRosa | None = None  # None: el formato no tiene rosa (o no tiene plantilla)
    rotulo: dict[str, str] = field(default_factory=dict)  # valor final de cada campo de texto
    etiquetas: list[str] = field(default_factory=list)  # ids de detalles con etiqueta ESC
    titulos: list[str] = field(default_factory=list)  # ids de detalles con cuadro de título
    notas: NotasMaquetadas | None = None  # cuántas notas, líneas y a qué altura (4.2a)
    simbolos: list[ColocacionSimbolo] = field(default_factory=list)  # convenciones (4.2b)
    muestras: list[ColocacionMuestra] = field(default_factory=list)  # línea y relleno (9a)
    firmas: list[FirmaPedida] = field(default_factory=list)  # firmas en imagen (4.2d)
    ortofoto: InformeOrtofoto | None = None  # plano versión 4
    copia: InformeCopia | None = None  # la copia reducida (si se compuso con el original)
    cuadriculas: list[InformeCuadricula] = field(default_factory=list)  # versión 5
    localizacion: ImagenLocalizacion | None = None  # la imagen de localización del rótulo
    extendida: bool = False  # versión 5: la ortofoto cubre toda el área de dibujo
    tablas: list = field(default_factory=list)  # versión 9: [(id, rect mm, letra mín. mm)]
    rosas: list = field(default_factory=list)  # versión 10: [(número, caja mm)] de las rosas de 8 puntas


@dataclass
class _Ortofoto:
    """Lo que hace falta para poner la ortofoto (plano versión 4)."""
    eleccion: Eleccion
    detalles: list[DetalleOrtofoto]
    config: ConfigOrtofoto
    opacidad: float
    intervalo_m: float | None = None  # None: sin cuadrícula
    obstaculos: list = field(default_factory=list)  # para las etiquetas: rosa, etiquetas ESC
    rosa: RectMM | None = None  # dónde quedó la rosa (se redibuja si la foto la tapa)
    fondos: list = field(default_factory=list)  # páginas de los detalles sin ortofoto (extendida)
    paginas: dict = field(default_factory=dict)  # id → página de cada detalle (obstáculos)
    extendida: bool = False  # «Extender a todo el layout» (un solo detalle con ortofoto)


@dataclass
class _CuadriculaSola:
    """Versión 10: la cuadrícula de los detalles con ventana y "cuadricula": true que no llevan la
    ortofoto. Solo líneas y etiquetas (no mete imágenes); mismas reglas que la de la ortofoto."""
    detalles: list[DetalleOrtofoto]  # solo su geometría (recuadro, matriz, giro)
    intervalo_m: float
    obstaculos: list = field(default_factory=list)
    paginas: dict = field(default_factory=dict)  # id → lo que ocupa cada detalle (obstáculos)


@dataclass
class _Textos:
    """Lo que se escribe en el rótulo (textos y símbolos de convenciones) y con qué fuente."""
    fuente: Fuente | None = None
    rotulo: list[TextoMaquetado] = field(default_factory=list)  # incluye notas y descripciones
    etiquetas: list[TextoMaquetado] = field(default_factory=list)
    notas: NotasMaquetadas | None = None
    simbolos: list[ColocacionSimbolo] = field(default_factory=list)
    biblioteca: Biblioteca | None = None
    firmas: list[FirmaPedida] = field(default_factory=list)
    muestras: list[ColocacionMuestra] = field(default_factory=list)  # línea y relleno (9a)
    cuadros: list[CuadroPuesto] = field(default_factory=list)  # cuadros de título (su marco)


def componer_plano(plano: Plano, salida: Path | str, sobrescribir: bool = False,
                   guias: bool = False, config_ortofoto: ConfigOrtofoto | None = None,
                   carpeta_simbolos: Path | None = None,
                   margen_mm: float | None = MARGEN_POR_DEFECTO_MM,
                   config_tablas: ConfigTablas | None = None,
                   copias_localizacion=None) -> ResultadoComposicion:
    """Compone `plano` en `salida`. Lanza `PlanoNoComponible` (o `FileExistsError`).
    config_ortofoto: ppp y calidad JPEG de la ortofoto (por defecto 300 y 85).
    carpeta_simbolos: la biblioteca de convenciones (`carpeta_simbolos` de componedor.json);
    None: la del formato. margen_mm: el borde que se deja alrededor del dibujo de cada detalle
    (`margen_detalle_mm` de componedor.json); un detalle puede traer el suyo. None: la página
    entera, sin recorte (como antes de la Fase 11). config_tablas: la letra y los separadores de
    las tablas de Excel (versión 9); None: Arial Narrow y «,» «.». copias_localizacion: None, la
    copia de la imagen de localización va junto al plano; si `plano.ruta` es temporal, dónde puede
    estar el plano de verdad (localizacion.preparar)."""
    salida = Path(salida)
    if salida.exists() and not sobrescribir:
        raise FileExistsError(
            f"El archivo '{salida}' ya existe. Use --sobrescribir para reemplazarlo.")

    formato = con_carpeta_simbolos(_formato(plano), carpeta_simbolos)
    if plano.pendientes:  # plano versión 3 con bloques de DXF sin exportar
        raise PlanoNoComponible(texto_pendientes(plano.pendientes, plano.dxf,
                                                 formato.zonas[ZONA], ZONA))
    if plano.borradores:  # plano versión 6 con zonas del Model Space sin exportar
        raise PlanoNoComponible(texto_zonas_sin_exportar(plano.borradores))
    faltan = por_volver_a_exportar(plano)  # proyecto v12 en otro equipo (F5): se vuelven a exportar en el editor
    if faltan:
        raise PlanoNoComponible(texto_sin_paquete(faltan))
    eleccion = None
    # Versión 5: solo los detalles marcados; versión 4: todos (plano.py ya lo migró así).
    usan_ortofoto = [d for d in plano.detalles if d.ortofoto]
    if plano.ortofoto is not None and usan_ortofoto:
        try:
            eleccion = elegir(plano.ortofoto, carpeta_copia(plano.ruta_copia))
        except OrtofotoNoUsable as e:
            raise PlanoNoComponible(f"No se compone el plano: {e}") from None
    destino_rosa = _destino_rosa(plano, formato)
    elementos = (list(formato.elementos_plantilla) if destino_rosa == MANTENER
                 else elementos_visibles(formato, destino_rosa))
    aceptados = _importar(plano)
    documentos: dict[Path, pymupdf.Document] = {}
    tablas: list[TablaColocada] = []
    try:
        colocados = _posiciones(plano, formato, aceptados, documentos, margen_mm)
        advertencias = (avisos_de_hoja(plano) + _traslapes(colocados)
                        + _sobre_elementos(colocados, elementos) + _avisos_ventanas(colocados))
        tablas, errores_tablas, avisos_tablas = preparar_tablas(
            plano, formato.zonas[ZONA], [(c.id, c.ocupado) for *_, c in colocados], config_tablas)
        if errores_tablas:
            raise PlanoNoComponible(f"No se compone el plano: {len(errores_tablas)} problema(s) con las tablas.\n"
                                    + "\n".join(f"- {e}" for e in errores_tablas))
        advertencias += avisos_tablas
        geo_rosas, rosas = _rosas(plano, formato)
        # Las etiquetas «ESC» y los cuadros de título esquivan las rosas de la hoja.
        textos, valores, avisos = _textos(plano, formato, colocados, elementos + [
            ElementoPlantilla(f"rosa_{r.indice + 1}", caja) for r, caja in rosas])
        advertencias += avisos
        localizacion = _localizacion(plano, formato, copias_localizacion)
        if localizacion is not None:
            advertencias += localizacion.avisos
        ortofoto = None
        solo_cuadricula = any(d.cuadricula for d in plano.detalles)
        if plano.ortofoto is not None and not usan_ortofoto and not solo_cuadricula:
            advertencias.append(f"El plano tiene la ortofoto «{plano.ortofoto.archivo.name}», "
                                f"pero ningún detalle la usa («Usar ortofoto» en el editor): "
                                f"sale sin ella.")
        if eleccion is not None:
            advertencias += eleccion.avisos
            ortofoto = _armar_ortofoto(plano, formato, colocados, eleccion,
                                       config_ortofoto or ConfigOrtofoto(), destino_rosa, textos,
                                       advertencias)
            # Las etiquetas de la cuadrícula esquivan las tablas (que tapan con su fondo blanco).
            ortofoto.obstaculos += [t.rect for t in tablas] + [caja for _, caja in rosas]
        sola = _armar_cuadricula_sola(plano, formato, colocados, eleccion is not None,
                                      config_ortofoto or ConfigOrtofoto(), destino_rosa, textos,
                                      advertencias)
        if sola is not None:
            sola.obstaculos += [t.rect for t in tablas] + [caja for _, caja in rosas]
        resultado = _componer_y_verificar(formato, colocados, salida, guias, destino_rosa,
                                          textos, ortofoto, localizacion, tablas, (geo_rosas, rosas),
                                          sola, plano.orden)
    finally:
        for doc in documentos.values():
            doc.close()
        for t in tablas:
            t.documento.close()
    if resultado.ortofoto is not None:
        advertencias += resultado.ortofoto.avisos
        resultado.extendida = ortofoto.extendida
    for c in resultado.cuadriculas:  # las de la ortofoto y las de los detalles sin foto
        advertencias += c.avisos
    if resultado.ortofoto is not None and eleccion.origen == "original":
        try:
            resultado.copia = _copia(plano, ortofoto)
        except (OSError, ValueError) as e:  # el PDF ya está: la copia no lo invalida
            advertencias.append(f"No se pudo escribir la copia reducida de la ortofoto en "
                                f"«{carpeta_copia(plano.ruta_copia)}»: {e}")
    resultado.advertencias = advertencias
    resultado.rotulo = valores
    resultado.etiquetas = [t.ruta.split(".", 1)[1] for t in textos.etiquetas
                           if t.ruta.startswith("etiqueta_escala.")]
    resultado.titulos = [c.id for c in textos.cuadros]
    resultado.notas = textos.notas
    resultado.simbolos = textos.simbolos
    resultado.muestras = textos.muestras
    resultado.firmas = textos.firmas
    return resultado


def _rosas(plano: Plano, formato: Formato) -> tuple[dict | None, list[tuple[RosaColocada, RectMM]]]:
    """Las rosas de 8 puntas de la hoja (versión 10): la geometría del formato y, por rosa, dónde va y lo
    que ocupa. Una rosa de un detalle gira con su ventana. Todas deben quedar dentro del área de dibujo."""
    if not plano.rosas:
        return None, []
    if formato.rosa_detalle is None:
        raise PlanoNoComponible("No se compone el plano: la hoja tiene «rosas», pero el formato no dice dónde "
                                "está su geometría (clave «rosa_detalle»).")
    try:
        geo = cargar_geometria(formato.rosa_detalle)
    except GeometriaRosaInvalida as e:
        raise PlanoNoComponible(f"No se compone el plano: {e}") from None
    giros = {d.id: d.ventana.giro_grados for d in plano.detalles if d.ventana is not None}
    errores, salida = [], []
    for r in colocar_rosas(plano.rosas, geo, giros):
        caja = caja_en_papel(geo, r)
        motivo = motivo_fuera_de_zona(caja, ZONA, formato.zonas[ZONA], que=f"La rosa {r.indice + 1}")
        if motivo:
            errores.append(motivo)
        salida.append((r, caja))
    if errores:
        raise PlanoNoComponible("No se compone el plano:\n" + "\n".join(f"- {e}" for e in errores))
    return geo, salida


def _localizacion(plano: Plano, formato: Formato, copias_de) -> ImagenLocalizacion | None:
    """La imagen de localización del rótulo (campo de tipo "imagen"), si el plano la tiene."""
    from componedor.rotulo_formato import CampoImagen

    if formato.rotulo is None or not isinstance(plano.rotulo, dict):
        return None
    for campo in formato.rotulo.campos.values():
        if not isinstance(campo, CampoImagen) or campo.nombre not in plano.rotulo:
            continue
        problemas: list[str] = []
        valor = leer_localizacion(plano.rotulo[campo.nombre], f"rotulo.{campo.nombre}",
                                  problemas)
        if valor is None:
            raise PlanoNoComponible("No se compone el plano:\n"
                                    + "\n".join(f"- {p}" for p in problemas))
        escala = plano.rotulo.get(campo.campo_escala) if campo.campo_escala else "-"
        vacia = escala is None or (isinstance(escala, str) and not escala.strip())
        try:
            return preparar_localizacion(campo, valor, plano.ruta, vacia, copias_de,
                                         [r.get(campo.nombre) for r in plano.rotulos_proyecto])
        except LocalizacionInvalida as e:
            raise PlanoNoComponible(f"No se compone el plano: {e}") from None
    return None


def _detalle_ortofoto(aceptado: PaqueteAceptado, colocado: DetalleColocado,
                      region: RectMM | None = None) -> DetalleOrtofoto:
    """La ortofoto va detrás de lo que se ve del detalle (el mismo recorte que su dibujo) o,
    extendida, de `region`; el mapeo CAD → papel es el de su página entera. Con ventana girada: la
    caja sin girar que cubre el recuadro, girada con el dibujo (nunca extendida)."""
    m = aceptado.manifiesto
    if colocado.giro:
        giro = GiroOrtofoto(colocado.giro, colocado.centro_giro, colocado.ocupado)
        return DetalleOrtofoto(colocado.id, colocado.pagina_completa, m.pdf.dibujo.matriz,
                               m.unidades.milimetros_por_unidad, colocado.tiene_fondo,
                               region_sin_girar(colocado.ocupado, colocado.centro_giro, colocado.giro), giro)
    return DetalleOrtofoto(colocado.id, colocado.pagina_completa, m.pdf.dibujo.matriz,
                           m.unidades.milimetros_por_unidad, colocado.tiene_fondo,
                           region if region is not None else colocado.ocupado)


def _armar_ortofoto(plano: Plano, formato: Formato, colocados: list[tuple], eleccion: Eleccion,
                    config: ConfigOrtofoto, destino_rosa, textos: "_Textos",
                    advertencias: list[str]) -> "_Ortofoto":
    """Qué detalles la llevan y dónde (su página o, extendida, el área de dibujo), la
    cuadrícula y los fondos blancos."""
    o = plano.ortofoto
    marcados = [(a, c) for d, a, _, c in colocados if d.ortofoto]
    extender = o.extender
    if extender and len(marcados) != 1:
        advertencias.append(f"«Extender a todo el layout» solo vale con UN detalle con ortofoto "
                            f"y hay {len(marcados)}: cada una va recortada a su página.")
        extender = False
    if extender and marcados[0][1].giro:
        advertencias.append(f"«Extender a todo el layout» no se puede con una ventana girada: la ortofoto de "
                            f"'{marcados[0][1].id}' queda dentro de su recuadro.")
        extender = False
    region = formato.zonas[ZONA] if extender else None
    rosa = destino_rosa if isinstance(destino_rosa, tuple) else None
    return _Ortofoto(eleccion, [_detalle_ortofoto(a, c, region) for a, c in marcados], config,
                     o.opacidad,
                     (o.intervalo_m or config.cuadricula_intervalo_m) if o.cuadricula else None,
                     _obstaculos_cuadricula(formato, rosa, textos), rosa,
                     [c.ocupado for d, _, _, c in colocados if not d.ortofoto] if extender else [],
                     {c.id: c.ocupado for *_, c in colocados}, extender)


def _obstaculos_cuadricula(formato: Formato, rosa: RectMM | None, textos: "_Textos") -> list:
    """Lo que las etiquetas de la cuadrícula esquivan: la rosa del rótulo, las etiquetas ESC (con la
    caja que se les reservó, la misma que usa el editor) y las zonas no editables del formato."""
    obstaculos = ([rosa] if rosa else []) + [t.celda_mm or t.rect() for t in textos.etiquetas]
    return obstaculos + [r for nombre, r in formato.zonas.items() if nombre != ZONA]


def cuadricula_de_hoja(plano: Plano) -> tuple[bool, float | None]:
    """(visible, intervalo_m) de la cuadrícula de la hoja: la suya (proyecto versión 8 en adelante) o,
    sin ella, la de la ortofoto; sin ninguna de las dos, apagada."""
    if plano.cuadricula_hoja is not None:
        return plano.cuadricula_hoja
    if plano.ortofoto is not None:
        return plano.ortofoto.cuadricula, plano.ortofoto.intervalo_m
    return False, None


def _armar_cuadricula_sola(plano: Plano, formato: Formato, colocados: list[tuple], con_foto: bool,
                           config: ConfigOrtofoto, destino_rosa, textos: "_Textos",
                           advertencias: list[str]) -> "_CuadriculaSola | None":
    """Los detalles con "cuadricula": true que no llevan la ortofoto (sin foto en el plano, o sin «Usar
    ortofoto»): su cuadrícula, con el intervalo de la hoja. None si no hay ninguno o está apagada."""
    sueltos = [(a, c) for d, a, _, c in colocados if d.cuadricula and not (con_foto and d.ortofoto)]
    if not sueltos:
        return None
    visible, intervalo = cuadricula_de_hoja(plano)
    if not visible:
        advertencias.append(f"{len(sueltos)} detalle(s) con «Cuadrícula» ({', '.join(c.id for _, c in sueltos)}), "
                            f"pero la cuadrícula de la hoja está apagada: salen sin ella.")
        return None
    rosa = destino_rosa if isinstance(destino_rosa, tuple) else None
    return _CuadriculaSola([_detalle_ortofoto(a, c) for a, c in sueltos],
                           intervalo or config.cuadricula_intervalo_m,
                           _obstaculos_cuadricula(formato, rosa, textos),
                           {c.id: c.ocupado for *_, c in colocados})


def _copia(plano: Plano, o: _Ortofoto) -> InformeCopia:
    """La copia reducida en la carpeta del plano (o la que ya estaba, si está al día)."""
    e = o.eleccion
    with abrir_fuente(e.original, e.crs_ortofoto) as fuente:
        return escribir_copia(carpeta_copia(plano.ruta_copia), datos_del_archivo(e.original),
                              o.detalles, fuente, e.crs_dibujo, o.config.ppp,
                              o.config.calidad_jpeg)


# --- 2. formato y plantilla ------------------------------------------------------------

def _formato(plano: Plano) -> Formato:
    if plano.plantilla is None:
        return cargar_formato(plano.formato)  # con la plantilla del formato, si la tiene
    if not plano.plantilla.is_file():
        raise PlanoNoComponible(f"plantilla: no se encontró el PDF '{plano.plantilla}'.")
    formato = cargar_formato(plano.formato, usar_plantilla=False)
    return replace(formato, plantilla=plano.plantilla)


def _destino_rosa(plano: Plano, formato: Formato) -> RectMM | None | str:
    """Dónde va la rosa: su rectángulo (mm de papel), None (oculta) o `MANTENER` si el formato
    no declara la rosa (entonces no se toca nada)."""
    elemento = formato.elemento(ROSA)
    if elemento is None:
        if plano.rosa is not None:
            raise PlanoNoComponible(
                f"rosa_vientos: el formato no declara el elemento '{ROSA}' en "
                f"elementos_plantilla; no hay rosa que mostrar, ocultar ni mover.")
        return MANTENER
    if plano.rosa is None:
        return elemento.rect
    if not plano.rosa.visible:
        return None
    destino = rect_destino(elemento.rect, plano.rosa.posicion_mm)
    motivo = motivo_fuera(destino, formato)
    if motivo:
        raise PlanoNoComponible(f"rosa_vientos.posicion_mm: {motivo} La rosa debe quedar "
                                f"completa dentro del área de dibujo.")
    return destino


# --- 3. importar todos los paquetes -----------------------------------------------------

def _importar(plano: Plano) -> dict[Path, PaqueteAceptado]:
    """Importa cada manifiesto una sola vez (el mismo paquete puede ir en varios detalles)."""
    aceptados: dict[Path, PaqueteAceptado] = {}
    rechazados: dict[Path, PaqueteRechazado] = {}
    for detalle in plano.detalles:
        clave = detalle.manifiesto.resolve()
        if clave in aceptados or clave in rechazados:
            continue
        try:
            aceptados[clave] = importar_paquete(detalle.manifiesto)
        except PaqueteRechazado as e:
            rechazados[clave] = e
    if rechazados:
        bloques = []
        for detalle in plano.detalles:
            error = rechazados.get(detalle.manifiesto.resolve())
            if error is not None:
                bloques.append(f"detalle '{detalle.id}' ({detalle.manifiesto}):\n"
                               + _sangrar(str(error)))
        n = len(bloques)
        raise PlanoNoComponible(
            f"No se compone el plano: {n} detalle(s) con paquete rechazado.\n"
            + "\n".join(bloques))
    return aceptados


# --- 4. posiciones dentro del área de dibujo ---------------------------------------------

def _posiciones(plano: Plano, formato: Formato, aceptados: dict[Path, PaqueteAceptado],
                documentos: dict[Path, pymupdf.Document],
                margen_mm: float | None = MARGEN_POR_DEFECTO_MM) -> list[tuple]:
    """(detalle, aceptado, documento, DetalleColocado) por detalle; junta TODOS los errores.
    Lo que debe caber en el área es lo que se ve: el dibujo más el margen (recorte_detalle)."""
    zona = formato.zonas[ZONA]
    con_foto = plano.ortofoto is not None
    colocados, errores, sin_dibujo = [], [], []
    con_fondo: dict[Path, bool] = {}  # por PDF: se mira una sola vez
    trazos_pdf: dict[Path, RectMM | None] = {}  # por PDF: sus trazos, en mm de su página
    for detalle in plano.detalles:
        aceptado = aceptados[detalle.manifiesto.resolve()]
        ruta_pdf = aceptado.paquete.ruta_pdf
        if ruta_pdf not in documentos:
            documentos[ruta_pdf] = abrir_pdf(ruta_pdf, "el detalle", DetalleInvalido)
            con_fondo[ruta_pdf] = tiene_fondo_de_pagina(documentos[ruta_pdf][0])
        doc = documentos[ruta_pdf]
        ancho, alto = tamano_visible_mm(doc[0])
        margen = detalle.margen_mm if detalle.margen_mm is not None else margen_mm
        limites = aceptado.manifiesto.pdf.dibujo.limites_pagina_mm
        if detalle.ventana is not None:
            colocado = _colocar_ventana(detalle, aceptado, doc, formato, con_fondo[ruta_pdf],
                                        trazos_pdf, errores, sin_dibujo)
            if colocado is not None:
                colocados.append((detalle, aceptado, doc, colocado))
            continue
        # Una página girada (nunca del Exportador) va entera: el recorte supone /Rotate 0.
        recorte = (recorte_pagina((ancho, alto), limites, margen)
                   if margen is not None and doc[0].rotation == 0 else None)
        if detalle.posicion_mm is not None:
            x, y = detalle.posicion_mm
        elif recorte is not None:
            x, y = posicion_centrada_recorte(recorte, alto, zona)
        else:
            x, y = posicion_centrada((ancho, alto), zona)
        # Un bloque con ortofoto se recorta también a su recuadro (la ventana exportada): puede ir
        # más allá del dibujo y ahí se ve la foto; sin salir del área (recorte_detalle.py).
        ventana = aceptado.manifiesto.pdf.dibujo.ventana_mm if con_foto and detalle.ortofoto else None
        if recorte is not None and ventana is not None:
            recorte = recorte_ventana((ancho, alto), limites, ventana, margen,
                                      zona_en_pagina(zona, alto, (x, y)))
        pagina = (x, y, x + ancho, y + alto)
        ocupado = visible_en_papel(recorte, alto, (x, y)) if recorte is not None else pagina
        motivo = motivo_fuera_de_zona(ocupado, ZONA, zona)
        if motivo:
            invadidas = [nombre for nombre, rect in formato.zonas.items()
                         if nombre != ZONA and _interseccion(ocupado, rect)]
            if invadidas:
                motivo += (f" Invade {', '.join(repr(n) for n in invadidas)}: el rótulo y las "
                           f"demás zonas no se pueden ocupar.")
            errores.append(f"detalle '{detalle.id}': {motivo}")
            continue
        dibujo = limites_dibujo_en_papel(limites, alto, (x, y))
        mascara = aceptado.manifiesto.pdf.dibujo.mascara_mm
        if ruta_pdf not in trazos_pdf:  # medidos una vez por PDF (sin fondo; con su máscara)
            trazos_pdf[ruta_pdf] = medir_limites_trazos(doc[0], mascara)
        trazos = trazos_pdf[ruta_pdf]
        colocados.append((detalle, aceptado, doc,
                          DetalleColocado(detalle.id, aceptado.paquete.prefijo, ocupado, dibujo,
                                          con_fondo[ruta_pdf],
                                          aceptado.manifiesto.escala.denominador,
                                          limites_dibujo_en_papel(mascara, alto, (x, y))
                                          if mascara is not None else None,
                                          limites_dibujo_en_papel(trazos, alto, (x, y))
                                          if trazos is not None else None,
                                          pagina, recorte,
                                          margen if recorte is not None else None)))
    partes = []
    if errores:
        partes.append(f"{len(errores)} detalle(s) fuera de '{ZONA}' "
                      f"({zona[0]:.1f}, {zona[1]:.1f}, {zona[2]:.1f}, {zona[3]:.1f} mm).\n"
                      + "\n".join(f"- {e}" for e in errores))
    if sin_dibujo:
        partes.append(f"{len(sin_dibujo)} detalle(s) con una ventana que no muestra NADA de su dibujo: el "
                      f"recuadro cae entero fuera de la página del paquete. Mueva el dibujo dentro del "
                      f"recuadro (pan, «centro_cad») o vuelva a exportar el paquete más grande.\n"
                      + "\n".join(f"- detalle '{i}'" for i in sin_dibujo))
    if partes:
        raise PlanoNoComponible("No se compone el plano: " + "\n".join(partes))
    return colocados


def _colocar_ventana(detalle, aceptado: PaqueteAceptado, doc: pymupdf.Document, formato: Formato,
                     con_fondo: bool, trazos_pdf: dict, errores: list[str],
                     sin_dibujo: list[str]) -> DetalleColocado | None:
    """Un detalle con ventana (versión 10): el recuadro es lo que ocupa; la página va con el pan y,
    sin giro, recortada al recuadro (así la ortofoto y la cuadrícula siguen igual); con giro, la
    pone `ventana_pdf`. Los problemas van a `errores` (y devuelve None); si el recuadro no muestra
    nada del dibujo, su id va a `sin_dibujo`. Si muestra una parte, se compone (lo demás en blanco)
    y `_avisos_ventanas` lo avisa."""
    v, zona = detalle.ventana, formato.zonas[ZONA]
    ancho, alto = tamano_visible_mm(doc[0])
    if doc[0].rotation != 0:
        errores.append(f"detalle '{detalle.id}': su página tiene /Rotate {doc[0].rotation}; una "
                       f"ventana necesita una página sin girar (las del Exportador)")
        return None
    dibujo = aceptado.manifiesto.pdf.dibujo
    x, y = origen_pagina(v, dibujo.matriz, alto)
    ocupado = v.rect
    motivo = motivo_fuera_de_zona(ocupado, ZONA, zona)
    if motivo:
        errores.append(f"detalle '{detalle.id}': el recuadro de su ventana: {motivo}")
        return None
    pagina = (x, y, x + ancho, y + alto)
    if not v.girada:
        recorte = recorte_en_pagina(v, (x, y), (ancho, alto))
        if recorte is None:
            sin_dibujo.append(detalle.id)
            return None
        mascara = dibujo.mascara_mm
        ruta_pdf = aceptado.paquete.ruta_pdf
        if ruta_pdf not in trazos_pdf:
            trazos_pdf[ruta_pdf] = medir_limites_trazos(doc[0], mascara)
        trazos = trazos_pdf[ruta_pdf]
        return DetalleColocado(detalle.id, aceptado.paquete.prefijo, ocupado, ocupado, con_fondo,
                               aceptado.manifiesto.escala.denominador,
                               limites_dibujo_en_papel(mascara, alto, (x, y))
                               if mascara is not None else None,
                               limites_dibujo_en_papel(trazos, alto, (x, y))
                               if trazos is not None else None,
                               pagina, recorte, None)
    if not pagina_cubre_ventana(v, (x, y), (ancho, alto)):
        sin_dibujo.append(detalle.id)
        return None
    trazos = limites_por_puntos(doc[0].get_drawings(), pagina_a_papel(v, (x, y), alto))
    return DetalleColocado(detalle.id, aceptado.paquete.prefijo, ocupado, ocupado, con_fondo,
                           aceptado.manifiesto.escala.denominador, None, trazos, pagina, None,
                           None, angulo_papel(v), v.centro_mm)


def _avisos_ventanas(colocados: list[tuple]) -> list[str]:
    """Las ventanas que piden dibujo que no está en el paquete: esa parte del recuadro sale en blanco (se
    compone igual; el editor avisa lo mismo)."""
    avisos = []
    for detalle, _, _, c in colocados:
        if detalle.ventana is None:
            continue
        x0, y0, x1, y1 = c.pagina
        blanco = parte_en_blanco(detalle.ventana, (x0, y0), (x1 - x0, y1 - y0))
        if blanco > 0:
            avisos.append(f"detalle '{detalle.id}': la ventana pide dibujo que no está en el paquete: "
                          f"~{blanco * 100:.1f} % del recuadro sale en blanco (mueva el pan o achique el "
                          f"recuadro; o vuelva a exportar el paquete más grande).")
    return avisos


# --- 5. traslapes (advertencias) ---------------------------------------------------------

def _traslapes(colocados: list[tuple]) -> list[str]:
    """Pares de detalles que se traslapan. Lo que tapa es el de encima (b, el que va
    después): si no tiene fondo, un traslape solo de páginas no avisa (advertencias.py)."""
    avisos = []
    for i, (_, _, _, a) in enumerate(colocados):
        for _, _, _, b in colocados[i + 1:]:
            dibujos = _interseccion(a.dibujo, b.dibujo)
            paginas = _interseccion(a.ocupado, b.ocupado)
            clave = clave_traslape_detalles(bool(dibujos), bool(paginas), b.tiene_fondo)
            if clave:
                avisos.append(texto_advertencia(clave, *(dibujos or paginas), a=a.id, b=b.id))
    return avisos


def _sobre_elementos(colocados: list[tuple], elementos: list[ElementoPlantilla]) -> list[str]:
    """Detalles que tapan elementos fijos de la plantilla dentro del área de dibujo (p. ej.
    la rosa de los vientos, en su posición final; oculta no está en la lista). Advertencia,
    no error: misma filosofía que los traslapes."""
    avisos = []
    for _, _, _, c in colocados:
        for elemento in elementos:
            dibujo = _interseccion(c.dibujo, elemento.rect)
            pagina = _interseccion(c.ocupado, elemento.rect)
            clave = clave_sobre_elemento(bool(dibujo), bool(pagina), c.tiene_fondo)
            if clave:
                avisos.append(texto_advertencia(clave, *(dibujo or pagina),
                                                a=c.id, elemento=elemento.nombre))
    return avisos


# --- 5b. textos: rótulo y etiquetas de escala ---------------------------------------------

def _textos(plano: Plano, formato: Formato, colocados: list[tuple],
            elementos: list[ElementoPlantilla]) -> tuple[_Textos, dict[str, str], list[str]]:
    """Maqueta el rótulo y las etiquetas "ESC: 1:N". Sin sección "rotulo" en el formato no se
    escribe nada. Devuelve (textos, valores finales del rótulo, advertencias)."""
    if formato.rotulo is None:
        return _Textos(), {}, []
    try:
        fuente = cargar_fuente(formato.rotulo.fuente)
    except FuenteInvalida as e:
        raise PlanoNoComponible(f"No se compone el plano: {e}") from e
    escalas = [c.escala for *_, c in colocados]
    try:
        rotulo = preparar_rotulo(formato.rotulo, _rotulo_con_automaticos(plano, formato), escalas,
                                 fuente, plano.carpeta)
    except RotuloInvalido as e:
        raise PlanoNoComponible(f"No se compone el plano. {e}") from e
    etiquetas, avisos, cuadros = colocar(
        [DetalleParaEtiqueta(c.id, c.dibujo, c.escala, detalle.etiqueta_escala, detalle.titulo)
         for detalle, _, _, c in colocados],
        formato.zonas[ZONA], [(e.nombre, e.rect) for e in elementos], fuente)
    return (_Textos(fuente, rotulo.textos, etiquetas, rotulo.notas, rotulo.simbolos,
                    rotulo.biblioteca, rotulo.firmas, rotulo.muestras, cuadros), rotulo.valores,
            rotulo.advertencias + avisos)


def _rotulo_con_automaticos(plano: Plano, formato: Formato) -> dict | None:
    """El rótulo del plano con los campos automáticos que no escribe (hoja, de, número de plano)
    llenos desde el índice de hojas del proyecto (hojas_proyecto.py). Sin índice: tal cual."""
    campos = {n: c.automatico for n, c in formato.rotulo.campos.items()
              if getattr(c, "automatico", None)}
    actual = plano.rotulo if isinstance(plano.rotulo, dict) else {}
    if plano.posicion is not None:  # una hoja de un proyecto versión 8: su lugar en la lista
        automaticos = automaticos_de_lista(list(plano.rotulos_proyecto), plano.posicion, campos,
                                           actual)
    else:
        automaticos = valores_automaticos(plano.ruta, campos, actual)
    if not automaticos:
        return plano.rotulo
    return {**actual, **automaticos}


def avisos_de_hoja(plano: Plano) -> list[str]:
    """Versión 7: hoja sin detalles, y campos del rótulo copiados de otra hoja sin revisar."""
    avisos = []
    if not plano.detalles:
        avisos.append("La hoja no tiene detalles: sale solo el rótulo.")
    for campo in plano.revisar:
        avisos.append(f"rotulo.{campo}: copiado de la hoja «{plano.copiado_de}» sin revisar: "
                      f"revíselo (el editor deja de avisar cuando se cambia).")
    return avisos


# --- 6 y 7. componer, guardar en temporal, verificar y renombrar -------------------------

def _componer_y_verificar(formato: Formato, colocados: list[tuple], salida: Path,
                          guias: bool, destino_rosa: RectMM | None | str = MANTENER,
                          textos: _Textos | None = None,
                          ortofoto: _Ortofoto | None = None,
                          localizacion: ImagenLocalizacion | None = None,
                          tablas: list[TablaColocada] = (),
                          rosas: tuple = (None, []),
                          cuadricula_sola: _CuadriculaSola | None = None,
                          orden: tuple = ()) -> ResultadoComposicion:
    textos = textos or _Textos()
    geo_rosas, rosas_hoja = rosas
    cajas_rosas: list[RectMM] = []
    trazos_rosas: list[int] = []
    informe_orto = None
    cuadriculas: list[InformeCuadricula] = []
    salida.parent.mkdir(parents=True, exist_ok=True)
    temporal = salida.with_name(f".{salida.name}.componiendo.pdf")
    try:
        try:
            doc, informe, informe_rosa = hoja_base_con_rosa(formato, guias, rosa=destino_rosa)
        except RosaInvalida as e:
            raise PlanoNoComponible(f"No se compone el plano: {e}") from e
        try:
            base = doc[0]
            trazos_base = peso_trazos(base.get_drawings())
            imagenes_base = len(base.get_image_info())
            if informe_rosa is not None:
                # La rosa se mide ANTES de poner los detalles: así nada de ellos se confunde
                # con sus trazos o sus letras.
                problemas = verificar_rosa(base, informe_rosa, formato, trazos_base)
                if problemas:
                    raise PlanoNoComponible(
                        "La verificación de la rosa de los vientos falló; no se generó el "
                        "plano:\n" + "\n".join(f"- {p}" for p in problemas))
            if textos.simbolos or textos.muestras:
                # Los símbolos y las muestras de convenciones son parte de la hoja base (van
                # antes que los detalles): así el conteo de trazos por detalle sigue separando.
                if textos.simbolos:
                    dibujar_simbolos(base, textos.simbolos, textos.biblioteca, formato.alto_mm)
                dibujar_muestras(base, textos.muestras, formato.alto_mm)
                trazos_base = peso_trazos(base.get_drawings())
                imagenes_base = len(base.get_image_info())
            if ortofoto is not None:
                # Detrás de los detalles: va antes que ellos en el contenido de la página.
                imagenes_antes = len(base.get_image_info())
                informe_orto = _poner_ortofoto(base, formato, ortofoto)
                cuadriculas = _cuadricula_rosa_y_fondos(base, formato, ortofoto, textos.fuente)
                # La rosa redibujada puede traer imágenes propias; los trazos de la cuadrícula,
                # la rosa y los fondos son parte de la hoja base (antes de los detalles).
                imagenes_base += (len(base.get_image_info()) - imagenes_antes
                                  - len(informe_orto.mosaicos))
                trazos_base = peso_trazos(base.get_drawings())
            if cuadricula_sola is not None:
                # Sin foto: solo trazos y etiquetas en la hoja base, debajo de los detalles.
                s = cuadricula_sola
                cuadriculas += _dibujar_cuadriculas(base, formato, s.detalles, s.intervalo_m, s.obstaculos,
                                                    s.paginas, textos.fuente)
                trazos_base = peso_trazos(base.get_drawings())
            # Detalles y tablas de Excel, en el orden de la pila (versión 14; antes, las tablas encima).
            pila = apilar(orden, [c.id for *_, c in colocados], [t.id for t in tablas])
            trazos_por_detalle = [0] * len(colocados)
            trazos_tablas = [0] * len(tablas)
            pesos: dict[int, int] = {}  # por documento: varias ventanas del mismo paquete, una vez
            for tipo, i in pila:
                if tipo == TABLA:
                    t = tablas[i]
                    trazos_tablas[i] = peso_trazos(t.documento[0].get_drawings())
                    base.show_pdf_page(rect_papel_a_pdf(t.rect, formato.alto_mm), t.documento, 0)
                    continue
                _, _, doc_detalle, colocado = colocados[i]
                if id(doc_detalle) not in pesos:
                    pesos[id(doc_detalle)] = peso_trazos(doc_detalle[0].get_drawings())
                trazos_por_detalle[i] = pesos[id(doc_detalle)]
                if colocado.giro:
                    x0, y0, x1, y1 = colocado.pagina_completa
                    insertar_girado(base, formato.alto_mm, doc_detalle, (x0, y0), (x1 - x0, y1 - y0),
                                    colocado.centro_giro, colocado.giro, colocado.ocupado)
                else:
                    insertar_pagina(base, formato, doc_detalle, 0, colocado.pagina_completa[:2],
                                    colocado.recorte)
            # Rosas de 8 puntas (versión 10): encima de detalles y tablas, debajo de títulos y textos.
            for r, _ in rosas_hoja:
                trazos_rosas.append(peso_rosa_detalle(geo_rosas, r, formato.ancho_mm, formato.alto_mm))
                cajas_rosas.append(dibujar_rosa_detalle(base, geo_rosas, r, formato.alto_mm))
            # Cuadros de título: el marco con fondo blanco, encima de detalles y tablas y debajo
            # de los textos (su nombre y su escala van con los demás textos).
            dibujar_marcos(base, textos.cuadros, formato.alto_mm)
            todos = textos.rotulo + textos.etiquetas
            if localizacion is not None:  # debajo de los textos del rótulo
                insertar_localizacion(base, formato.alto_mm, localizacion)
            escribir_textos(base, todos, textos.fuente, formato.alto_mm)
            etiquetas_cuadricula = "".join(e.texto for c in cuadriculas for e in c.etiquetas)
            if etiquetas_cuadricula and textos.fuente is not None:
                # Una sola fuente embebida para todo: su ToUnicode con lo de ambos.
                corregir_tounicode(base, "".join(l.texto for x in todos for l in x.lineas)
                                   + etiquetas_cuadricula, textos.fuente)
            insertar_firmas(base, textos.firmas, formato.alto_mm)  # PNG con máscara (SMask)
            # deflate_images: las firmas (insert_image) quedarían sin comprimir (~300 KB cada
            # una); se comprimen sin pérdida. Trazos y fuentes no se tocan.
            doc.save(temporal, deflate_images=True)
        finally:
            doc.close()

        problemas = _verificar(temporal, formato, informe, [c for *_, c in colocados],
                               trazos_base, trazos_por_detalle, imagenes_base, todos,
                               textos.notas, textos.simbolos, textos.firmas, informe_orto,
                               cuadriculas, localizacion, textos.muestras, list(tablas), trazos_tablas,
                               textos.cuadros, list(zip([r for r, _ in rosas_hoja], cajas_rosas)), trazos_rosas, pila)
        if problemas:
            raise PlanoNoComponible(
                "La verificación del PDF compuesto falló; no se generó el plano:\n"
                + "\n".join(f"- {p}" for p in problemas))
        reemplazar(temporal, salida)  # con reintentos ante un «Acceso denegado» momentáneo
    finally:
        if temporal.exists():
            temporal.unlink()  # cualquier falla: no queda un PDF a medias
    return ResultadoComposicion(salida, informe, [c for *_, c in colocados], rosa=informe_rosa,
                                ortofoto=informe_orto, cuadriculas=cuadriculas,
                                localizacion=localizacion,
                                tablas=[(t.id, t.rect, t.letra_min_mm) for t in tablas],
                                rosas=[(r.indice + 1, caja) for r, caja in rosas_hoja])


def _cuadricula_rosa_y_fondos(base: pymupdf.Page, formato: Formato, o: "_Ortofoto",
                              fuente: Fuente | None = None) -> list[InformeCuadricula]:
    """Sobre la ortofoto: la cuadrícula (también donde la foto no cubre), la rosa otra vez si la
    foto la tapa y, en modo extendido, el fondo blanco de cada detalle sin ortofoto."""
    cuadriculas = []
    if o.intervalo_m is not None:
        cuadriculas = _dibujar_cuadriculas(base, formato, o.detalles, o.intervalo_m, o.obstaculos, o.paginas,
                                           fuente)
    if o.rosa is not None and any(_interseccion(o.rosa, d.visible) for d in o.detalles):
        redibujar_rosa(base, formato, o.rosa)
    for pagina in o.fondos:
        base.draw_rect(rect_papel_a_pdf(pagina, formato.alto_mm), color=None, fill=(1, 1, 1),
                       width=0)
    return cuadriculas


def _dibujar_cuadriculas(base: pymupdf.Page, formato: Formato, detalles: list[DetalleOrtofoto],
                         intervalo_m: float, obstaculos: list, paginas: dict,
                         fuente: Fuente | None = None) -> list[InformeCuadricula]:
    """La cuadrícula de cada detalle (recta o girada con su ventana), dibujada en la hoja base. Sus
    etiquetas esquivan los obstáculos y lo que ocupan los demás detalles."""
    cuadriculas = []
    for d in detalles:
        otras = [r for ident, r in paginas.items() if ident != d.id]
        if d.giro is not None:
            c = armar_girada(d.id, d.giro.recuadro_mm, d.giro.centro_mm, d.giro.angulo, d.ocupado,
                             d.matriz, d.mm_por_unidad, intervalo_m, obstaculos + otras,
                             formato.marco, fuente)
        else:
            c = armar_cuadricula(d.id, d.recorte, d.ocupado, d.matriz, d.mm_por_unidad,
                                 intervalo_m, obstaculos + otras, formato.marco, fuente)
        dibujar_cuadricula(base, formato.alto_mm, c, fuente)
        cuadriculas.append(c)
    return cuadriculas


def _poner_ortofoto(base: pymupdf.Page, formato: Formato, o: _Ortofoto) -> InformeOrtofoto:
    e = o.eleccion
    try:
        with ExitStack() as pila:
            fuentes, avisos = pila.enter_context(abrir_fuentes(e, [d.id for d in o.detalles]))
            informe = poner_ortofoto(base, formato.alto_mm, o.detalles, fuentes, e.crs_dibujo,
                                     o.config.ppp, o.config.calidad_jpeg, o.opacidad)
    except (OSError, ValueError) as err:  # OrtofotoInvalida, RasterioIOError (es OSError)
        raise PlanoNoComponible(f"No se compone el plano: no se pudo leer la ortofoto: "
                                f"{err}") from None
    informe.avisos = avisos + informe.avisos
    informe.fuente = e.origen
    informe.archivo = str(e.original if e.origen == "original" else e.carpeta_copia)
    return informe


def _verificar(ruta: Path, formato: Formato, informe: InformePlantilla | None,
               colocados: list[DetalleColocado], trazos_base: int,
               trazos_por_detalle: list[int], imagenes_base: int,
               textos: list[TextoMaquetado] = (),
               notas: NotasMaquetadas | None = None,
               simbolos: list[ColocacionSimbolo] = (),
               firmas: list[FirmaPedida] = (),
               ortofoto: InformeOrtofoto | None = None,
               cuadriculas: list[InformeCuadricula] = (),
               localizacion: ImagenLocalizacion | None = None,
               muestras: list[ColocacionMuestra] = (), tablas: list[TablaColocada] = (),
               trazos_tablas: list[int] = (), cuadros: list[CuadroPuesto] = (),
               rosas: list[tuple] = (), trazos_rosas: list[int] = (),
               pila: list[tuple[str, int]] | None = None) -> list[str]:
    """Mide el PDF guardado. Devuelve la lista de problemas (vacía si todo está bien). `pila`: en qué orden se
    dibujaron detalles y tablas (pila_hoja.apilar); None: los detalles y luego las tablas."""
    if pila is None:
        pila = apilar((), [c.id for c in colocados], [t.id for t in tablas])
    with pymupdf.open(ruta) as final:
        page = final[0]
        # Una sola lectura de los trazos de la hoja guardada (no cambia mientras se verifica):
        # la usan los símbolos, las muestras, el reparto por detalle y el marco. NINGUNA
        # verificación debe modificar estos trazos compartidos (ni la lista ni sus dict).
        trazos = page.get_drawings()
        textos_mal = verificar_textos(page, list(textos), formato.alto_mm)
        if notas is not None:
            textos_mal += verificar_notas(page, notas, formato.alto_mm)
        textos_mal += verificar_simbolos(page, list(simbolos), formato.alto_mm, trazos)
        textos_mal += verificar_muestras(page, list(muestras), formato.alto_mm, trazos)
        textos_mal += verificar_firmas(page, list(firmas), formato.alto_mm)
        textos_mal += verificar_ortofoto(page, ortofoto, formato.alto_mm)
        textos_mal += verificar_cuadricula(page, list(cuadriculas), formato.alto_mm)
        textos_mal += verificar_localizacion(page, localizacion, formato.alto_mm)
        marcos = peso_marcos(list(cuadros))
        esperados = trazos_base + sum(trazos_por_detalle) + sum(trazos_tablas) + sum(trazos_rosas) + marcos
        # Por peso (relleno y borde por separado: comprobacion_dibujo.peso_trazo), así no
        # importa si get_drawings() junta un relleno y un borde del mismo camino al insertar.
        de_la_pila = [(trazos_tablas if tipo == TABLA else trazos_por_detalle)[i] for tipo, i in pila]
        grupos = cortar_por_peso(trazos, [trazos_base, *de_la_pila, *trazos_rosas]
                                 + ([marcos] if marcos else []))
        if grupos is None:
            # Los trazos de cada detalle se separan por su orden de dibujo; si el conteo no
            # cuadra no se puede saber cuáles son de quién: error, nunca verificación a ciegas.
            return [f"no se pudo separar el dibujo de cada detalle: la hoja tiene "
                    f"{peso_trazos(trazos)} trazos (relleno y borde por separado) y se esperaban "
                    f"{esperados} (hoja base {trazos_base} + detalles "
                    f"{' + '.join(map(str, trazos_por_detalle))} + tablas {sum(trazos_tablas)}"
                    + (f" + rosas {sum(trazos_rosas)}" if trazos_rosas else "")
                    + (f" + marcos de título {marcos}" if marcos else "") + ")"]
        propios_de = dict(zip(pila, grupos[1:]))  # los trazos de cada detalle y de cada tabla
        problemas = []
        if marcos:
            problemas += verificar_marcos(list(cuadros), grupos[-1], formato.alto_mm)
        for i, t in enumerate(tablas):
            problemas += _verificar_tabla(page, t, propios_de[TABLA, i], formato.alto_mm)
        for (rosa, caja), propios in zip(rosas, grupos[1 + len(pila):]):
            problemas += verificar_rosa_detalle(rosa, caja, propios, formato.alto_mm)
        for i, colocado in enumerate(colocados):
            propios = propios_de[DETALLE, i]
            if colocado.giro:
                problemas += _verificar_girado(colocado, propios, formato.alto_mm)
                continue
            # Su fondo blanco se reconoce por el TAMAÑO de la página (no por la posición
            # esperada): así, si el detalle quedó corrido, se mide su dibujo y no su fondo.
            # Con recorte, get_drawings() da los trazos sin recortar: la página entera.
            pagina = rect_papel_a_pdf(colocado.pagina_completa, formato.alto_mm)
            dibujados = [t for t in propios if not es_fondo_blanco(
                t, pymupdf.Rect(t["rect"].x0, t["rect"].y0, t["rect"].x0 + pagina.width,
                                t["rect"].y0 + pagina.height))]
            if colocado.mascara is not None:
                # Zona del Model Space: lo que cruza el borde está entero en el PDF y la máscara
                # lo oculta; se mide lo que se ve (en mm de la hoja con Y abajo, como los trazos).
                mx0, my0, mx1, my1 = colocado.mascara
                dibujados = recortar_a_zona(dibujados, (mx0, formato.alto_mm - my1,
                                                        mx1, formato.alto_mm - my0))
            limites = limites_de_trazos(dibujados)
            if limites is None or colocado.trazos is None:
                problemas.append(f"detalle '{colocado.id}': no tiene trazos que medir")
                continue
            # Contra los trazos del PROPIO PDF del detalle en su posición (no contra
            # page_bounds_mm): lo que se comprueba es que el detalle quedó donde dice el plano.
            medido = limites_dibujo_en_papel(limites, formato.alto_mm, (0.0, 0.0))
            diferencia = max(abs(a - b) for a, b in zip(medido, colocado.trazos))
            if diferencia > TOL_VERIFICACION_MM:
                problemas.append(
                    f"detalle '{colocado.id}': el dibujo quedó en {_rect(medido)} y, según el "
                    f"plano, debía quedar en {_rect(colocado.trazos)} (los trazos de su PDF en "
                    f"la posición del plano; diferencia máx. {diferencia:.3f} mm, tolerancia "
                    f"±{TOL_VERIFICACION_MM} mm)")

        tolerancia = TOLERANCIA_MARCO_MM if informe is not None else TOL_VERIFICACION_MM
        marco = buscar_marco(page, formato, trazos)
        if marco is None or max(abs(d) for d in marco[1]) > tolerancia:
            problemas.append(f"el marco del rótulo no está en {_rect(formato.marco)} "
                             f"(±{tolerancia} mm): el rótulo no debe moverse")
        # Exactamente las imágenes de la hoja base (el logo), una por firma pedida y una por
        # mosaico de la ortofoto: los detalles nunca traen imágenes nuevas (no se rasteriza).
        imagenes = len(page.get_image_info())
        mosaicos = len(ortofoto.mosaicos) if ortofoto is not None else 0
        de_tablas = sum(t.imagenes for t in tablas)  # las fotos de las tablas convertidas por Excel
        esperadas = imagenes_base + len(firmas) + mosaicos + (1 if localizacion else 0) + de_tablas
        if imagenes != esperadas:
            firmas_txt = f" + {len(firmas)} firma(s)" if firmas else ""
            orto_txt = f" + {mosaicos} mosaico(s) de la ortofoto" if mosaicos else ""
            if localizacion:
                orto_txt += " + 1 imagen de localización"
            if de_tablas:
                orto_txt += f" + {de_tablas} de las tablas de Excel"
            problemas.append(f"la hoja tiene {imagenes} imágenes y debía tener {esperadas} (hoja "
                             f"base {imagenes_base}{firmas_txt}{orto_txt}): no se debe "
                             f"rasterizar ningún detalle")
        problemas += textos_mal
    return problemas


def _verificar_girado(colocado: DetalleColocado, propios: list[dict], alto_hoja_mm: float) -> list[str]:
    """Un detalle en una ventana girada: los puntos de sus trazos (girados, sin recortar) donde
    los lleva la ventana (±0,1 mm)."""
    medido = limites_por_puntos(propios, lambda x, y: (x, alto_hoja_mm - y))
    if medido is None or colocado.trazos is None:
        return [f"detalle '{colocado.id}': no tiene trazos que medir"]
    diferencia = max(abs(a - b) for a, b in zip(medido, colocado.trazos))
    if diferencia <= TOL_VERIFICACION_MM:
        return []
    return [f"detalle '{colocado.id}' (ventana girada): sus trazos quedaron en {_rect(medido)} y, "
            f"según el plano, debían quedar en {_rect(colocado.trazos)} (diferencia máx. "
            f"{diferencia:.3f} mm, tolerancia ±{TOL_VERIFICACION_MM} mm)"]


def _verificar_tabla(page: pymupdf.Page, t: TablaColocada, trazos: list[dict], alto_hoja_mm: float) -> list[str]:
    """Una tabla en el PDF guardado: sus trazos dentro de su sitio (con el medio grosor de los
    bordes) y cada texto en su celda (tablas_pdf.verificar_tabla)."""
    problemas = []
    destino = rect_papel_a_pdf(t.rect, alto_hoja_mm)
    if t.maquetada is None:  # la convirtió Excel (tablas_con_excel.py)
        return verificar_puesta(page, t.documento, destino, trazos, t.id, mm_a_pt(TOL_VERIFICACION_MM))
    if trazos:
        caja = pymupdf.Rect(trazos[0]["rect"])
        for d in trazos[1:]:
            caja |= d["rect"]
        holgura = mm_a_pt(0.5 + TOL_VERIFICACION_MM)
        if (caja.x0 < destino.x0 - holgura or caja.y0 < destino.y0 - holgura
                or caja.x1 > destino.x1 + holgura or caja.y1 > destino.y1 + holgura):
            problemas.append(f"tabla '{t.id}': sus bordes y rellenos quedaron fuera de su sitio {_rect(t.rect)}")
    problemas += verificar_tabla(page, t.maquetada, (destino.x0, destino.y0), t.id)
    return problemas


def _interseccion(a: RectMM, b: RectMM) -> tuple[float, float] | None:
    """(ancho, alto) del traslape de dos rectángulos, o None si solo se tocan o no se cruzan."""
    ancho = min(a[2], b[2]) - max(a[0], b[0])
    alto = min(a[3], b[3]) - max(a[1], b[1])
    return (ancho, alto) if ancho > EPS_MM and alto > EPS_MM else None


def _sangrar(texto: str) -> str:
    return "\n".join(f"  {linea}" for linea in texto.splitlines())


def _rect(r: RectMM) -> str:
    return "X {:.2f} a {:.2f}, Y {:.2f} a {:.2f}".format(r[0], r[2], r[1], r[3])
