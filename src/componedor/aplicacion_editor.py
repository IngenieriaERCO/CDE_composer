"""Lo que el servidor del editor sabe hacer, sin nada de HTTP (lo prueba pytest directo).

Etapa 1: «Cargar DXF». El servidor abre el cuadro nativo, valida la ruta, pide `load` al
trabajador por el canal y convierte la respuesta en la carpeta de bloques (`bloques_dxf`).

Etapa 2: vista previa de un bloque (`preview`, solo capas visibles). El editor pide la de un
`ref` de la carpeta actual; el servidor la encola (dos pedidos del mismo bloque son una sola
tarea), comprueba la respuesta (`previa_dxf`) y entrega el PNG por su tarea, solo si está
dentro de la carpeta de vistas previas del trabajador. «Volver a cargar» repite `load` con la
ruta que el servidor ya conoce (si el DXF cambió o el trabajador se reinició).

Etapa 3: «Exportar». Cada bloque es UN pedido `export` con un solo trabajo (se cancela o se
detiene por separado). Antes de pedirlo: si el paquete ya está publicado y es el de este bloque,
se usa (caché). El trabajador publica en una carpeta de preparación: solo si el paquete nuevo
se publicó y pasó la verificación (`exportar_dxf.verificar`), el viejo se mueve a
`_para_borrar/` y el nuevo pasa a su lugar; si se cancela o falla, el viejo queda donde estaba.
Después se calcula su posición por el centro CAD. «Detener a la
fuerza» cierra el trabajador sin esperar (`Canal.detener`).

Zonas del Model Space (protocolo 1.1, previa_zona.py): `pedir_previa_zona` encola un
`preview` con `zone`/`view` en lugar del handle: todo el Model Space (con sus grupos), un grupo
o el rectángulo del usuario, con el filtro de capas y la escala para el tamaño en la hoja. El PNG
se entrega igual que el de un bloque. Si el trabajador habla la 1.0, error 409 claro.

Vista previa preparada (protocolo 1.2, preparacion_previa.py): `load` lleva `prepare_preview`
con la CTB y la transparencia que eligió el editor (las que usará en las vistas), así el
trabajador empieza a preparar desde la carga; sus eventos (avance, lista, falló) se guardan por
sesión y `estado()` los da en `dxf.preparacion` (None con un trabajador 1.0/1.1).

Estilo de impresión (estilos_impresion.py): `estilos()` da la lista de tablas .ctb de
`exportador.carpeta_ctb` y los valores por defecto. El editor manda en cada vista previa y
exportación `estilo: {"ctb": <nombre de la lista> | null, "transparencia": bool}` (sin él, los
de componedor.json); la ruta de la tabla la pone el servidor.

«Agregar bloque» (bloque_archivo.py): cada DXF de `carpeta_bloques` es un dibujo completo. Se
abre en un turno (`load`, vista de todo el dibujo y `texts`) y desde ahí es una zona de su
tamaño: las vistas previas y la exportación de zona llevan su `sha256`. El trabajador tiene un
solo DXF a la vez: cada pedido, en su turno, carga el que le toca si hay otro (`_turno`).

Símbolo de Convenciones sacado de la hoja («Sacar convención de la hoja»): `capturar_simbolo_hoja`
arma la hoja como está (sin ortofoto; la última armada se guarda mientras el plano no cambie) y
recorta lo que se ve en un rectángulo (`simbolo_hoja.capturar_region`), con su vista previa y sus
avisos; `guardar_simbolo` lo pone en la biblioteca (si el id existe, primero lo dice; con
`reemplazar` el viejo va a _para_borrar). Lo preparado y no guardado son archivos temporales
propios: se borran.

Datos: aquí no pasa nada de `firmas/` (el editor ya trae solo los nombres) y la única ruta que
se carga es la que eligió el cuadro; el editor nunca manda rutas.
"""

import itertools
import json
import shutil
import tempfile
import threading
import time
from types import SimpleNamespace
from collections.abc import Callable
from pathlib import Path
from typing import ClassVar

from componedor import estilos_impresion as impresion
from componedor.bloque_archivo import (
    MAX_AMPLIACIONES,
    BibliotecaBloques,
    BloqueInvalido,
    avisos_de_caja,
    caja_con_tinta,
    vista_ampliada,
    zona_completa,
    zona_que_cabe,
)
from componedor.bloques_dxf import catalogo_dxf, pagina_mm
from componedor import notas_archivo, sharepoint_local
from componedor.revisar_dxf import RevisorDxf
from componedor.canal_trabajador import (
    EN_COLA,
    EN_CURSO,
    FINALES,
    Canal,
    FalloDeTarea,
    Tarea,
)
from componedor.colocar import exceso_de_tamano
from componedor.configuracion import ConfigExportador
from componedor.detalle_exportado import detalle_para_editor, ruta_para_el_editor
from componedor.dialogo_dxf import DxfInvalido, elegir_dxf, validar_dxf
from componedor.exportar_dxf import (
    PaqueteNoValido,
    Pedido,
    carpeta_de_preparacion,
    carpeta_del_dxf,
    de_la_cache,
    instalar,
    limpiar_preparacion,
    nombre_del_paquete,
    posicion_por_centro,
    verificar,
)
from componedor.exportar_zona import (
    leer_zona,
    nombre_de_zona,
    nombre_libre,
    pagina_de_zona,
    trabajo_de_zona,
)
from componedor.formato import RectMM
from componedor.importador import importar_paquete
from componedor.inventario import ESCALA_MAXIMA
from componedor.firmas import personas_firmas
from componedor.localizacion_editor import LocalizacionEditor
from componedor.notas_editor import NotasEditor
from componedor.matriculas import leer_matricula
from componedor.mensajes_trabajador import para_el_usuario
from componedor.ortofoto_editor import OrtofotoEditor
from componedor.ortofotos_recordadas import ARCHIVO_RECORDADAS
from componedor.preparacion_previa import PREPARANDO, PreparacionPrevia, pedido_preparar
from componedor.previa_dxf import (
    CARPETA_PREVIAS,
    leer_previa,
    pedido_previa,
    png_dentro,
)
from componedor.previa_zona import (
    PedidoZonaInvalido,
    escala,
    leer_previa_zona,
    pedido_previa_zona,
)
from componedor.datos_rotulo_editor import data_url_png, png_simbolo, simbolos_con_imagen
from componedor.recorte_detalle import MARGEN_POR_DEFECTO_MM
from componedor.simbolo_dxf import (
    SimboloNoGuardado,
    guardar_simbolo,
    id_existe,
    revisar_id,
)
from componedor.simbolo_hoja import CacheHoja, capturar_region, clave_hoja, plano_de_texto
from componedor.simbolo_hoja import resumen as resumen_captura
from componedor.simbolos import BibliotecaInvalida
from componedor.textos_zona import leer_textos, pedido_textos
from componedor.trabajador import (
    ARCHIVO_REGISTRO,
    ErrorTrabajador,
    Trabajador,
    TrabajadorNoDisponible,
    admite_textos,
    admite_zonas,
    resolver_comando,
)
from componedor.ventana_detalle import envolvente_cad, leer_ventana
from componedor.graph_cliente import ErrorGraph
from componedor.graph_sharepoint import validar_id
from componedor.sharepoint_editor import SharePointEditor

ESPERA_PREPARADA_S = 60.0  # por la vista preparada de un bloque (son archivos pequeños)
SIN_SECCION = ("componedor.json no tiene la sección «exportador»: el editor funciona, pero sin "
               "«Cargar DXF».")


def firma_archivo(ruta: Path) -> tuple[int, int] | None:
    """(bytes, fecha de modificación en ns), lo que mira el trabajador para DXF_CHANGED."""
    try:
        estado = Path(ruta).stat()
    except OSError:
        return None
    return estado.st_size, estado.st_mtime_ns


class ErrorAplicacion(Exception):
    """Un pedido del editor que no se puede atender (código HTTP y mensaje en español)."""

    def __init__(self, estado_http: int, mensaje: str):
        super().__init__(mensaje)
        self.estado_http = estado_http
        self.mensaje = mensaje


TAMANO_MAXIMO_PLANO = 20 * 1024 * 1024  # el plano que manda el editor (como planos_editor)


class AplicacionEditor:
    def __init__(self, ruta_html: Path, zona: RectMM, config: ConfigExportador | None,
                 elegir: Callable[[Path | None], Path | None] = elegir_dxf,
                 fabrica: Callable[[], Trabajador] | None = None,
                 elegir_ortofoto: Callable[[Path | None], Path | None] | None = None,
                 intervalo_cuadricula_m: float = 50.0,
                 elegir_localizacion: Callable[[Path | None], Path | None] | None = None,
                 margen_hoja_mm: float = MARGEN_POR_DEFECTO_MM,
                 carpeta_bloques: Path | None = None, modelspace: bool = True,
                 firmas: Path | None = None, carpeta_tablas: Path | None = None,
                 config_tablas=None, simbolos: dict | None = None, sharepoint=None,
                 elegir_notas: Callable[[Path | None], Path | None] | None = None):
        self.ruta_html = Path(ruta_html)
        # «Abrir» y «Guardar» en SharePoint (sharepoint_editor.py); sin configurar: no disponible.
        self.sharepoint = sharepoint or SharePointEditor(None)
        # Biblioteca de símbolos de convenciones: {"indice": Path, "casilla_mm": (ancho, alto),
        # "de_prueba": bool}. None: no se pueden recortar símbolos.
        self.simbolos = simbolos
        self._simbolos_preparados: dict[str, tuple] = {}  # token → (SimboloPreparado, carpeta)
        self._n_simbolo = itertools.count(1)
        self.hoja_armada = CacheHoja()  # «Sacar convención de la hoja»: la última hoja armada
        # «Componer PDF» (componer_editor.ComposicionEditor): lo pone el servidor con componedor.json;
        # None: el botón avisa que use Componer.bat.
        self.componer = None
        # El borde que se deja en la hoja alrededor del dibujo de cada detalle (el paquete trae
        # el de la exportación, más ancho, y componer recorta): con él se mide si «cabe».
        self.margen_hoja_mm = margen_hoja_mm
        # «Cargar imagen de localización» (rótulo): tampoco usa el trabajador.
        self.localizacion = (LocalizacionEditor(self.ruta_html.parent, elegir_localizacion, self.sharepoint.cache)
                             if elegir_localizacion
                             else LocalizacionEditor(self.ruta_html.parent, cache=self.sharepoint.cache))
        # «Cargar notas de un archivo»: un .txt que se copia al plano como texto.
        self.notas = NotasEditor(elegir_notas) if elegir_notas else NotasEditor()
        # «Cargar ortofoto» no usa el trabajador: funciona aunque falte la sección exportador.
        # Las fotos ya elegidas se recuerdan en la carpeta de trabajo (fuera de git).
        recordadas = config.trabajo / ARCHIVO_RECORDADAS if config else None
        self.ortofoto = (OrtofotoEditor(self.ruta_html.parent, elegir_ortofoto,
                                        intervalo_cuadricula_m, recordadas)
                         if elegir_ortofoto else OrtofotoEditor(
                             self.ruta_html.parent, intervalo_m=intervalo_cuadricula_m,
                             recordadas=recordadas))
        self.zona = zona
        # «Nueva hoja a partir de esta» y el selector de hojas: los plano.json de su carpeta.
        from componedor.planos_editor import (
            PlanosEditor,  # aquí: planos_editor importa este módulo
        )
        self.planos = PlanosEditor(self.ruta_html.parent)
        # «Agregar tabla» (tablas de Excel): tampoco usa el trabajador.
        from componedor.tablas_editor import TablasEditor  # aquí: tablas_editor importa este módulo
        self.tablas = TablasEditor(carpeta_tablas, self.ruta_html.parent, config_tablas, cache=self.sharepoint.cache)
        self.config_tablas = config_tablas  # también para armar la hoja al capturar un símbolo
        self.config = config
        self._elegir = elegir
        self._fabrica = fabrica or (
            (lambda: Trabajador(config.comando, config.trabajo,
                                opciones=config.opciones_trabajador())) if config else None)
        self.canal: Canal | None = None
        self.preparacion = PreparacionPrevia()  # la vista previa preparada (protocolo 1.2)
        self.dxf: dict | None = None  # la carpeta del último DXF cargado
        self._generacion_dxf: int | None = None
        self._tarea_carga: str | None = None
        self._ruta_dxf: Path | None = None  # la del último DXF elegido (para «Volver a cargar»)
        self._previas: dict[str, Path] = {}  # tarea de vista previa terminada → su PNG
        # (sesión, ref, estilo) o (sesión, "zona", pedido) → tarea en cola o en curso
        self._previa_por_ref: dict[tuple[str, ...], str] = {}
        self._candado = threading.RLock()  # exportar_zona elige el nombre y encola sin soltarlo
        self._exportacion: dict[tuple[str, str, float], str] = {}  # (sha, handle, N) → tarea
        self._zonas_en_curso: dict[tuple[str, str], str] = {}  # (carpeta, nombre generado) → tarea
        self._exportados: dict[str, dict] = {}  # manifiesto (para el editor) → entrada de catálogo
        self._firma_dxf: tuple[int, int] | None = None  # (bytes, fecha) del DXF al cargarlo (§9)
        self._preparaciones: dict[str, Path] = {}  # tarea de exportar → su carpeta de preparación
        self._n_preparacion = itertools.count(1)
        self.carpeta_inicial: Path | None = None
        self.ultimo_latido = time.monotonic()
        self._dialogo = threading.Lock()
        # «Agregar bloque»: un DXF por bloque. El trabajador tiene UN DXF a la vez: cada pedido
        # carga en su turno el que le toca (`_asegurar_sesion`).
        # Lo bajado de SharePoint: la caché (F5, R1b; el plano lo nombra con «sp:») y la carpeta LOCAL de antes
        # (sharepoint_local.py), que los planos viejos todavía nombran: también se abre de ahí.
        local = sharepoint_local.carpeta_local("bloque")
        self.biblioteca = (BibliotecaBloques(carpeta_bloques, extras=(
            (local, sharepoint_local.SUBCARPETA_VIEJA), (self.sharepoint.cache.base, "sp")))
                           if carpeta_bloques else None)
        # F2, etapa 2: ¿cambió el DXF de algún detalle desde que se exportó? (solo lee)
        self.revisor_dxf = RevisorDxf(self.ruta_html.parent,
                                      self.biblioteca.carpeta if self.biblioteca else None,
                                      self.biblioteca.nombre_carpeta if self.biblioteca else None,
                                      carpeta_local=local, cache=self.sharepoint.cache,
                                      fichas_sp=self.sharepoint.fichas_para_revisar)
        self.modelspace = modelspace
        self.firmas = Path(firmas) if firmas else None  # una carpeta por persona (Fase 14)
        self._bloques: dict[str, dict] = {}  # sha256 → su registro (`_al_abrir_bloque`)
        # Lo que tiene cargado el trabajador: (generación, sha256, sesión, prepare_preview).
        self._en_trabajador: tuple[int, str, str, dict | None] | None = None

    # --- exportador ----------------------------------------------------------------------------

    def motivo_sin_exportador(self) -> str | None:
        """None si «Cargar DXF» se puede usar; si no, por qué (para el editor)."""
        if self.config is None:
            return SIN_SECCION
        try:
            resolver_comando(self.config.comando)
        except TrabajadorNoDisponible as e:
            return str(e)
        return None

    def _asegurar_canal(self) -> Canal:
        if self.canal is None:
            self.canal = Canal(self._fabrica, al_evento=self.preparacion.al_evento)
        return self.canal

    # --- pedidos del editor --------------------------------------------------------------------

    def estado(self) -> dict:
        motivo = self.motivo_sin_exportador()
        trabajador = self.canal.estado() if self.canal else None
        dxf = None
        if self.dxf is not None:
            activa = (trabajador is not None
                      and trabajador["generacion"] == self._generacion_dxf)
            dxf = {**self.dxf, "sesion_activa": activa,
                   "preparacion": self.preparacion.estado(self.dxf.get("sesion")) if activa else None}
        tarea = self.canal.tarea(self._tarea_carga) if self.canal and self._tarea_carga else None
        return {"servidor": True,
                "exportador": {"disponible": motivo is None, "mensaje": motivo,
                               "trabajador": trabajador},
                "bloques": {"disponible": self.biblioteca is not None and motivo is None,
                            "carpeta": str(self.biblioteca.carpeta) if self.biblioteca else None},
                "modelspace": self.modelspace,
                "tablas": {"disponible": self.tablas.carpeta is not None},
                "dxf": dxf, "tarea": tarea.foto() if tarea else None,
                "ortofoto": self.ortofoto.estado(), "localizacion": self.localizacion.estado()}

    def elegir_y_cargar(self, estilo=None) -> dict:
        """Abre el cuadro; si se elige un DXF, encola su carga. {"elegido", "tarea"}.
        `estilo`: el del editor ({ctb, transparencia}), para preparar la vista previa con él."""
        motivo = self.motivo_sin_exportador()
        if motivo is not None:
            raise ErrorAplicacion(409, motivo)
        preparar = self._preparar(estilo)
        actual = self.canal.tarea(self._tarea_carga) if self.canal and self._tarea_carga else None
        if actual is not None and actual.estado in (EN_COLA, EN_CURSO):
            raise ErrorAplicacion(409, "Ya se está cargando un DXF: espere o cancélelo.")
        if not self._dialogo.acquire(blocking=False):
            raise ErrorAplicacion(409, "Ya hay un cuadro abierto para elegir el DXF.")
        try:
            ruta = self._elegir(self.carpeta_inicial)
            if ruta is not None:
                ruta = validar_dxf(ruta)
        except DxfInvalido as e:
            raise ErrorAplicacion(400, str(e)) from None
        finally:
            self._dialogo.release()
        if ruta is None:
            return {"elegido": None, "tarea": None}
        self.carpeta_inicial = ruta.parent
        return {"elegido": ruta.name, "tarea": self._cargar(ruta, preparar)}

    def recargar(self, estilo=None) -> dict:
        """«Volver a cargar»: `load` otra vez con la ruta del último DXF elegido."""
        motivo = self.motivo_sin_exportador()
        if motivo is not None:
            raise ErrorAplicacion(409, motivo)
        preparar = self._preparar(estilo)
        if self._ruta_dxf is None:
            raise ErrorAplicacion(409, "Todavía no se cargó ningún DXF: use «Cargar DXF».")
        actual = self.canal.tarea(self._tarea_carga) if self.canal and self._tarea_carga else None
        if actual is not None and actual.estado in (EN_COLA, EN_CURSO):
            raise ErrorAplicacion(409, "Ya se está cargando un DXF: espere o cancélelo.")
        try:
            ruta = validar_dxf(self._ruta_dxf)
        except DxfInvalido as e:
            raise ErrorAplicacion(400, str(e)) from None
        return {"elegido": ruta.name, "tarea": self._cargar(ruta, preparar)}

    def _preparar(self, estilo) -> dict | None:
        """`prepare_preview` de `load` con el estilo del editor (sin él, el de componedor.json).
        Un trabajador 1.0/1.1 lo ignora (campos desconocidos, §2.1).

        Preparar es una ayuda: si el estilo POR DEFECTO de componedor.json no sirve (la CTB no
        está), se carga igual, sin `prepare_preview` (el aviso sale al pedir una vista o al
        exportar, como antes). Un estilo mandado por el editor que no vale sí es un 400."""
        try:
            tabla, transparencia = self._estilo(estilo)
        except ErrorAplicacion:
            if estilo is not None:
                raise
            return None
        return pedido_preparar(tabla.ruta if tabla else None, transparencia)

    def _cargar(self, ruta: Path, preparar: dict | None = None) -> dict:
        """Encola `load` (las vistas previas que esperaban turno ya no sirven: se cancelan)."""
        canal = self._asegurar_canal()
        with self._candado:
            pendientes = list(self._previa_por_ref.values())
            self._previa_por_ref.clear()
        for id_tarea in pendientes:
            canal.cancelar(id_tarea)
        self._ruta_dxf = ruta
        firma = firma_archivo(ruta)  # antes de que el trabajador lo lea
        tarea = canal.encolar(
            "cargar_dxf", "load",
            # Sin tabla de capas: la carpeta no la usa todavía (ahorra 1–2 s en bloques grandes).
            # Los anónimos *U se ofrecen desde ese número de entidades visibles (el umbral lo
            # manda el Componedor; se configura en componedor.json).
            {"dxf": str(ruta), "units": None, "margin_mm": self.config.margen_mm,
             "include_layers": False,
             "anonymous_min_entities": self.config.anonimos_min_entidades,
             **({"prepare_preview": preparar} if preparar is not None else {})},
            procesar=lambda data, t: self._al_cargar(data, t, ruta, firma, preparar),
            preparar=self._olvidar_sesion)
        self._tarea_carga = tarea.id
        return tarea.foto()

    def _al_cargar(self, data: dict, tarea: Tarea, ruta: Path,
                   firma: tuple[int, int] | None = None, preparar: dict | None = None) -> dict:
        catalogo = catalogo_dxf(data, self.zona,  # RespuestaInvalida es ValueError
                                anonimos_min=self.config.anonimos_min_entidades,
                                margen_hoja_mm=self.margen_hoja_mm)
        catalogo["dxf"]["archivo_plano"] = self.archivo_para_plano(ruta)
        self.dxf, self._generacion_dxf = catalogo, tarea.generacion
        self.preparacion.al_cargar(catalogo.get("sesion"), data.get("preview_preparation"))
        self._firma_dxf = firma
        self._en_trabajador = (tarea.generacion, catalogo["dxf"]["sha256"], catalogo["sesion"],
                               preparar)
        return catalogo

    # --- un DXF a la vez en el trabajador: por turnos -----------------------------------------

    def _olvidar_sesion(self, _pedir, tarea: Tarea) -> dict:
        """Antes de un `load`: el trabajador suelta lo que tenía aunque la carga falle."""
        self._en_trabajador = None
        return tarea.datos

    def _cargar_en_turno(self, ruta: Path, preparar: dict | None, pedir) -> dict:
        self._en_trabajador = None
        data = pedir("load", {
            "dxf": str(ruta), "units": None, "margin_mm": self.config.margen_mm,
            "include_layers": False,
            "anonymous_min_entities": self.config.anonimos_min_entidades,
            "prepare_preview": preparar if preparar is not None else False})
        dxf = data.get("dxf") if isinstance(data.get("dxf"), dict) else {}
        if not (isinstance(data.get("session"), str) and isinstance(dxf.get("sha256"), str)):
            raise ValueError("la respuesta de «load» no trae «session» y «dxf.sha256»")
        self._en_trabajador = (self.canal.generacion, dxf["sha256"], data["session"], preparar)
        self.preparacion.al_cargar(data["session"], data.get("preview_preparation"))
        return data

    def _asegurar_sesion(self, sha256: str, ruta: Path, firma, pedir,
                         preparar: dict | None = None) -> str:
        """La sesión del DXF en el trabajador; si tiene otro cargado, carga este en el turno.
        `preparar`: hace falta su vista previa preparada con ese estilo (None: da igual)."""
        viva = self._en_trabajador
        if (viva is not None and viva[0] == self.canal.generacion and viva[1] == sha256
                and (preparar is None or viva[3] == preparar)):
            return viva[2]
        if firma_archivo(ruta) == firma:
            self._cargar_en_turno(ruta, preparar, pedir)
            if self._en_trabajador[1] == sha256:
                return self._en_trabajador[2]
        raise FalloDeTarea("DXF_CHANGED", f"«{ruta.name}» cambió en el disco desde que se abrió.",
                           "Vuelva a abrirlo.")

    def _esperar_preparada(self, sesion: str, tarea: Tarea) -> None:
        """Espera la vista previa preparada (trae el texto real). Si falla o tarda demasiado, la
        vista sale igual, con los textos como cajas."""
        limite = time.monotonic() + ESPERA_PREPARADA_S
        while time.monotonic() < limite and self.canal.generacion == tarea.generacion:
            e = self.preparacion.estado(sesion)
            if e is None or e["estado"] != PREPARANDO:
                return
            if tarea.cancelando:
                raise ErrorTrabajador("CANCELLED", "Cancelado.")
            time.sleep(0.05)

    def _turno(self, reg: dict, datos: dict, preparar: dict | None = None):
        """El `preparar` de un pedido de ese DXF: asegura su sesión y la pone en los datos."""
        def al_turno(pedir, tarea: Tarea) -> dict:
            sha = reg["dxf"]["sha256"]
            sesion = self._asegurar_sesion(sha, reg["ruta"], reg["firma"], pedir, preparar)
            if preparar is not None:
                self._esperar_preparada(sesion, tarea)
            if self.dxf is not None and self.dxf["dxf"]["sha256"] == sha:
                self.dxf = {**self.dxf, "sesion": sesion}
            return {**datos, "session": sesion}
        return al_turno

    def _registro_viejo(self, dxf: dict) -> dict:
        """El registro del DXF de «Cargar DXF» (como el de un bloque), con lo de este momento."""
        return {**dxf, "ruta": self._ruta_dxf, "firma": self._firma_dxf}

    # --- «Agregar bloque»: un DXF por bloque ----------------------------------------------------

    def elegir_bloque(self, estilo=None) -> dict:
        """Abre el cuadro en la carpeta de bloques y encola abrir el elegido.
        {"elegido", "tarea"}. Solo archivos de la carpeta o de sus subcarpetas."""
        biblioteca = self._exigir_biblioteca()
        preparar = self._preparar(estilo)
        if not self._dialogo.acquire(blocking=False):
            raise ErrorAplicacion(409, "Ya hay un cuadro abierto para elegir el DXF.")
        try:
            biblioteca.carpeta.mkdir(parents=True, exist_ok=True)
            ruta = self._elegir(biblioteca.carpeta)
            if ruta is not None:
                ruta = biblioteca.validar(ruta)
        except (DxfInvalido, BloqueInvalido) as e:
            raise ErrorAplicacion(400, str(e)) from None
        finally:
            self._dialogo.release()
        if ruta is None:
            return {"elegido": None, "tarea": None}
        return {"elegido": ruta.name, "tarea": self._abrir_bloque(ruta, preparar)}

    # --- lo que se trae de SharePoint ------------------------------------------------------

    def traer_de_sharepoint(self, drive, item, tipo, estilo=None, camino=None) -> dict:
        """Descarga el archivo y lo entrega a la función que corresponde. {"descarga": id}. `camino`: las migas
        del explorador hasta su carpeta (se recuerda dónde volver a abrir)."""
        preparar = None
        if tipo == "bloque":
            self._exigir_biblioteca()  # sin Exportador no se baja nada
            preparar = self._preparar(estilo)

        def al_terminar(ruta: Path) -> dict:
            if tipo == "bloque":
                ruta = self.biblioteca.validar(ruta)
                return {"elegido": ruta.name, "tarea": self._abrir_bloque(ruta, preparar)}
            if tipo == "tabla":
                # De la caché (F5, R1b): «sp:<ruta en la biblioteca>», nunca la ruta de este equipo.
                ref = self.sharepoint.cache.referencia(ruta)
                if ref is None:
                    raise ErrorAplicacion(500, f"«{ruta.name}» se bajó, pero no se sabe su ruta en SharePoint.")
                return {"archivo": ref["archivo"]}
            if tipo == "imagen":
                try:
                    return self.localizacion.revisar_nueva_sp(ruta)
                except ValueError as e:
                    raise ErrorAplicacion(400, str(e)) from None
            if tipo == "notas":  # solo su texto: el plano no guarda de dónde vino
                ref = self.sharepoint.cache.referencia(ruta) or {}
                try:
                    return notas_archivo.leer(ruta, str(ref.get("archivo", ruta.name)).rsplit("/", 1)[-1])
                except ValueError as e:
                    raise ErrorAplicacion(400, str(e)) from None
            return self.ortofoto.usar_archivo(ruta)

        return self.sharepoint.traer(drive, item, tipo, al_terminar, camino)

    def subir_pdf_a_sharepoint(self, tarea, drive, carpeta, nombre, item=None, etag=None, reemplazar=False) -> dict:
        """El PDF de una composición de este editor («Componer PDF», por su id) a SharePoint, junto al plano (F5, R2b).
        {"subida": id}. El navegador nunca manda la ruta del PDF."""
        if self.componer is None:
            raise ErrorAplicacion(409, "«Componer PDF» no está disponible: no hay PDF para subir.")
        return self.sharepoint.subir_pdf(self.componer.pdf_de(tarea), drive, carpeta, nombre, item, etag, reemplazar)

    def revisar_dxf(self, texto) -> dict:
        """«DXF cambiado» (F2, etapa 2): el plano del editor (texto) → {"dxf": [{dxf, estado («cambiado» o
        «no_verificado»), motivo, detalles: [{hoja, nombre_hoja, id}]}]}. Solo lee: no descarga lo que
        está solo en la nube, no cambia el plano ni exporta."""
        if not isinstance(texto, str) or not texto.strip():
            raise ErrorAplicacion(400, "Falta el plano del editor.")
        if len(texto) > TAMANO_MAXIMO_PLANO:
            raise ErrorAplicacion(413, "El plano es demasiado grande para revisarlo.")
        try:
            datos = json.loads(texto)
        except json.JSONDecodeError as e:
            raise ErrorAplicacion(400, f"El plano del editor no es un JSON válido: {e}.") from None
        if not isinstance(datos, dict):
            raise ErrorAplicacion(400, "El plano del editor debe ser un objeto JSON.")
        return {"dxf": self.revisor_dxf.revisar(datos)}

    def abrir_bloque(self, sha256, estilo=None, actual=None) -> dict:
        """Abre un bloque de un plano guardado, por su SHA-256. {"tarea"}; 404 si ningún archivo
        de la carpeta lo tiene. `actual` = {"drive", "item"} (F5, R1b, decisión B): el usuario eligió «Usar la
        versión actual» de un DXF de SharePoint que cambió: se abre la copia de la caché, sea cual sea su SHA."""
        biblioteca = self._exigir_biblioteca()
        if actual is not None:
            return {"tarea": self._abrir_bloque(self._version_actual(biblioteca, actual), self._preparar(estilo))}
        if not isinstance(sha256, str) or not sha256:
            raise ErrorAplicacion(400, "Falta «sha256».")
        preparar = self._preparar(estilo)
        ruta = biblioteca.buscar(sha256)
        if ruta is None:
            raise ErrorAplicacion(404, "El DXF de este bloque ya no está en la carpeta de bloques, "
                                       "o cambió desde que se agregó: quítelo y agréguelo otra vez.")
        return {"tarea": self._abrir_bloque(ruta, preparar)}

    def _version_actual(self, biblioteca: BibliotecaBloques, actual) -> Path:
        """La copia de la caché de un DXF de SharePoint (por su biblioteca y su id)."""
        if not isinstance(actual, dict) or set(actual) != {"drive", "item"}:
            raise ErrorAplicacion(400, "«actual» debe ser {\"drive\", \"item\"} (ids de Microsoft Graph).")
        try:
            validar_id(actual["drive"], "biblioteca")
            validar_id(actual["item"], "archivo")
        except ErrorGraph as e:
            raise ErrorAplicacion(400, str(e)) from None
        ruta = self.sharepoint.cache.en_cache(actual["drive"], actual["item"])
        if ruta is None:
            raise ErrorAplicacion(404, "Ese DXF no está en este equipo: conéctese a SharePoint una vez para bajarlo.")
        return biblioteca.validar(ruta)

    def _exigir_biblioteca(self) -> BibliotecaBloques:
        motivo = self.motivo_sin_exportador()
        if motivo is None and self.biblioteca is None:
            motivo = "componedor.json no dice dónde están los bloques (carpeta_bloques)."
        if motivo is not None:
            raise ErrorAplicacion(409, motivo)
        return self.biblioteca

    def _abrir_bloque(self, ruta: Path, preparar: dict | None) -> dict:
        """Encola, en un solo turno: `load`, la vista de todo el dibujo (su caja) y `texts` (la
        escala escrita). Foto de la tarea."""
        canal, hallado = self._asegurar_canal(), {}
        # Sin estilo que preparar, la caja se mide sin CTB (dicho: si no, el Exportador pone la suya).
        dibujar = preparar if preparar is not None else pedido_preparar(None, True)

        def al_turno(pedir, tarea: Tarea) -> dict:
            firma = firma_archivo(ruta)
            data = self._cargar_en_turno(ruta, preparar, pedir)
            catalogo = catalogo_dxf(data, self.zona, margen_hoja_mm=self.margen_hoja_mm)
            if not admite_textos(canal.listo):
                raise FalloDeTarea("PROTOCOLO", "El Exportador Vectorial instalado es muy viejo "
                                   "para «Agregar bloque» (hace falta el protocolo 1.3).",
                                   "Actualícelo.")
            unidades = catalogo["unidades"]
            if not (unidades["verificadas"] and unidades["mm_por_unidad"]):
                raise FalloDeTarea("SIN_UNIDADES", f"«{ruta.name}» no tiene unidades: no se sabe "
                                   f"su tamaño en la hoja.", "Póngalas en AutoCAD (UNITS: metros) "
                                   "y guárdelo de nuevo.")
            self._esperar_preparada(catalogo["sesion"], tarea)
            respuesta = pedir("preview", {**pedido_previa_zona(catalogo["sesion"]), **dibujar})
            if respuesta.get("bounds") is None:
                raise FalloDeTarea("VACIO", f"«{ruta.name}» no tiene nada visible en el Model "
                                   f"Space.", "Revíselo en AutoCAD (capas apagadas o congeladas).")
            previa = leer_previa_zona(respuesta, self.carpeta_previas)
            caja = [*previa["caja_cad"]["min"], *previa["caja_cad"]["max"]]
            caja = self._caja_dibujada(catalogo["sesion"], caja, dibujar, pedir)
            try:
                zona = zona_completa(caja)
            except BloqueInvalido as e:
                raise FalloDeTarea("VACIO", f"«{ruta.name}»: {e}") from None
            hallado.update(catalogo=catalogo, firma=firma, zona=zona, caja=caja,
                           avisos=avisos_de_caja(caja, previa["grupos"], previa["filas_capas"],
                                                 previa["entidades"]["sin_caja"]))
            return pedido_textos(catalogo["sesion"], zona)

        return canal.encolar("bloque", "texts", {}, preparar=al_turno,
                             procesar=lambda data, t: self._al_abrir_bloque(data, ruta, hallado)
                             ).foto()

    def _caja_dibujada(self, sesion: str, caja: list[float], dibujar: dict, pedir
                       ) -> list[float]:
        """La caja del bloque hasta donde llega la tinta de verdad (los textos largos se salen
        de su caja estimada). Ver bloque_archivo.caja_con_tinta."""
        for _ in range(MAX_AMPLIACIONES):
            previa = leer_previa_zona(
                pedir("preview", {**pedido_previa_zona(sesion, vista=vista_ampliada(caja)),
                                  **dibujar}), self.carpeta_previas)
            caja, toca = caja_con_tinta(previa["png"], previa["cad_a_px"], caja)
            if not toca:
                break
        return caja

    def _al_abrir_bloque(self, data: dict, ruta: Path, hallado: dict) -> dict:
        """Guarda el registro del bloque. {catalogo, nombre, zona, tamano_m, textos, avisos, caja_completa,
        tinta}: `caja_completa` es el bloque entero con su holgura (lo más que se puede ver al ajustar
        el recuadro) y `tinta`, hasta donde llega el dibujo (para avisar si el recuadro lo corta)."""
        catalogo = hallado["catalogo"]
        # Lo mismo que da «Cargar DXF», sin la lista de bloques internos: aquí no se usan.
        ligero = {k: catalogo[k] for k in ("sesion", "unidades", "margen_mm", "escalas", "avisos")}
        ligero["dxf"] = {**catalogo["dxf"], "archivo_plano": self.archivo_para_plano(ruta)}
        ref = self.sharepoint.cache.referencia(ruta)
        if ref is not None:  # de SharePoint (F5, R1b): lo que el plano guarda además de «sp:…»
            ligero["dxf"]["sp"] = {k: v for k, v in ref.items() if k != "archivo"}
        ligero["sesion_activa"] = True
        self._bloques[ligero["dxf"]["sha256"]] = {
            **ligero, "ruta": ruta, "firma": hallado["firma"],
            "carpeta": self.biblioteca.nombre_carpeta(ruta)}
        c, mm, textos = hallado["caja"], ligero["unidades"]["mm_por_unidad"], leer_textos(data)
        # La escala del dibujo (la única, o la que más se repite): a esa debe caber si se puede.
        escalas = [e for e in textos["candidatos"] if e["n"] > 1]
        n = max(escalas, key=lambda e: e["veces"])["n"] if escalas else None
        x0, y0, x1, y1 = zona = hallado["zona"] if n is None else zona_que_cabe(
            c, lambda z: exceso_de_tamano(pagina_de_zona(z, mm, n, self.margen_hoja_mm),
                                          self.zona) == (0.0, 0.0))
        k = mm / 1000
        return {"catalogo": ligero, "nombre": ruta.stem, "zona": zona,
                "tamano_m": [(x1 - x0) * k, (y1 - y0) * k],
                # Sin la holgura: lo que mide el dibujo (para mostrarlo).
                "dibujo_m": [(c[2] - c[0]) * k, (c[3] - c[1]) * k], "textos": textos,
                "avisos": hallado["avisos"], "caja_completa": list(hallado["zona"]), "tinta": list(c)}

    def _registro_bloque(self, sha256) -> dict:
        reg = self._bloques.get(sha256) if isinstance(sha256, str) else None
        if reg is None:
            raise ErrorAplicacion(404, "Ese bloque no está abierto en este servidor.")
        return reg

    def archivo_para_plano(self, ruta: Path) -> str:
        """Ruta del DXF para el plano.json: relativa a la carpeta del editor (los planos van
        ahí o en planos/, al mismo nivel), con «/»; absoluta si está en otro disco. Si es de la
        carpeta local de SharePoint, SOLO el nombre (la ruta local llevaría al usuario de Windows):
        al reabrir se busca por su SHA-256. Si es de la caché de SharePoint (F5, R1b): «sp:<ruta en la
        biblioteca>»."""
        ref = self.sharepoint.cache.referencia(ruta)
        if ref is not None:
            return ref["archivo"]
        return sharepoint_local.para_plano(ruta, self.ruta_html.parent, "bloque")

    # --- estilo de impresión (CTB y transparencia) ------------------------------------------

    def estilos(self) -> dict:
        """Lo que ofrece el selector del editor: {estilos: [{nombre, sha256, descripcion}],
        por_defecto: {ctb, transparencia}, aviso}. Nunca rutas."""
        carpeta = self.config.carpeta_ctb if self.config else None
        lista = impresion.listar(carpeta)
        defecto = self.config.estilo_impresion if self.config else None
        transparencia = self.config.imprimir_transparencia if self.config else True
        aviso = None
        if carpeta is None:
            aviso = ("No se encontró la carpeta de tablas del Exportador (cde_exporter/cad/ctb) "
                     "ni hay exportador.carpeta_ctb en componedor.json: solo «sin CTB».")
        elif not carpeta.is_dir():
            aviso = f"No existe la carpeta de tablas de estilos «{carpeta}»: solo «sin CTB»."
        elif not lista:
            aviso = f"La carpeta de tablas de estilos «{carpeta}» no tiene ninguna .ctb."
        elegida = next((e for e in lista if defecto and e.nombre.lower() == defecto.lower()), None)
        if defecto is not None and elegida is None and aviso is None:
            aviso = (f"La tabla por defecto «{defecto}» (componedor.json) no está en la carpeta "
                     f"de tablas: se empieza con «sin CTB».")
        return {"estilos": [e.para_el_editor() for e in lista],
                "por_defecto": {"ctb": elegida.nombre if elegida else None,
                                "transparencia": transparencia},
                "aviso": aviso}

    def _estilo(self, valor) -> tuple[impresion.EstiloImpresion | None, bool]:
        """(tabla o None, imprimir transparencia) del pedido; sin `estilo`, los de
        componedor.json. Solo nombres de la lista (ErrorAplicacion 400 si no)."""
        carpeta = self.config.carpeta_ctb if self.config else None
        if valor is None:
            defecto = self.config.estilo_impresion if self.config else None
            transparencia = self.config.imprimir_transparencia if self.config else True
            try:
                return impresion.elegir(carpeta, defecto), transparencia
            except impresion.EstiloInvalido as e:
                raise ErrorAplicacion(409, f"{e} Revise exportador.estilo_impresion en "
                                           f"componedor.json.") from None
        if not (isinstance(valor, dict) and set(valor) <= {"ctb", "transparencia"}
                and isinstance(valor.get("transparencia", True), bool)):
            raise ErrorAplicacion(400, "«estilo» debe ser {\"ctb\": <nombre de la tabla> o "
                                       "null, \"transparencia\": true o false}.")
        try:
            return impresion.elegir(carpeta, valor.get("ctb")), valor.get("transparencia", True)
        except impresion.EstiloInvalido as e:
            raise ErrorAplicacion(400, str(e)) from None

    # --- vista previa (etapa 2) ----------------------------------------------------------------

    @property
    def carpeta_previas(self) -> Path | None:
        return self.config.trabajo / CARPETA_PREVIAS if self.config else None

    def pedir_previa(self, ref, estilo=None) -> dict:
        """Encola `preview` de un bloque de la carpeta actual. {"tarea": foto}. Si ya hay una
        tarea en cola o en curso para ese bloque en esta sesión, devuelve esa. Una terminada no
        se reutiliza: el trabajador la devuelve de su caché enseguida y, de paso, comprueba que
        el DXF no cambió en el disco (DXF_CHANGED)."""
        if not isinstance(ref, str) or not ref:
            raise ErrorAplicacion(400, "Falta «ref» (el bloque de la carpeta del DXF).")
        tabla, transparencia = self._estilo(estilo)
        dxf = self._dxf_activo()
        bloque = next((b for b in dxf["bloques"] if b["ref"] == ref), None)
        if bloque is None:
            raise ErrorAplicacion(404, f"El bloque «{ref}» no está en la carpeta del DXF "
                                       f"cargado.")
        clave = (dxf["sesion"], ref, impresion.marca(tabla.sha256 if tabla else None,
                                                   transparencia))
        with self._candado:
            previa = self.canal.tarea(self._previa_por_ref.get(clave, ""))
            if previa is not None and previa.estado in (EN_COLA, EN_CURSO):
                return {"tarea": previa.foto()}
            tarea = self.canal.encolar(
                "previa", "preview", {**pedido_previa(dxf["sesion"], bloque["handle"]),
                                      **impresion.opciones(tabla, transparencia)},
                procesar=lambda data, t: self._al_previar(data, t, ref),
                preparar=self._turno(self._registro_viejo(dxf),
                                     {**pedido_previa(dxf["sesion"], bloque["handle"]),
                                      **impresion.opciones(tabla, transparencia)}))
            self._previa_por_ref[clave] = tarea.id
        return {"tarea": tarea.foto()}

    def _dxf_activo(self) -> dict:
        """La carpeta del DXF cargado, si su sesión sigue viva en el trabajador (si no, 409)."""
        dxf = self.estado()["dxf"]
        if dxf is None:
            raise ErrorAplicacion(409, "Todavía no se cargó ningún DXF: use «Cargar DXF».")
        if not dxf["sesion_activa"]:
            raise ErrorAplicacion(409, "El trabajador se reinició desde que se cargó el DXF: "
                                       "vuelva a cargarlo («Volver a cargar»).")
        return dxf

    def pedir_previa_zona(self, zona=None, vista=None, capas=None, excluir=None,
                          escala=None, estilo=None, sha256=None) -> dict:
        """Encola `preview` de una zona del Model Space (§4.1). {"tarea": foto}. `sha256`: de un
        bloque abierto con «Agregar bloque»; sin él, del DXF de «Cargar DXF».

        Sin `zona` ni `vista`: todo el Model Space, con sus grupos. Dos pedidos iguales
        mientras el primero está en cola o en curso son una sola tarea."""
        tabla, transparencia = self._estilo(estilo)
        dxf = self._dxf_activo() if sha256 is None else self._registro_bloque(sha256)
        if sha256 is None and not admite_zonas(self.canal.listo):
            version = (self.canal.listo or {}).get("protocol_version")
            raise ErrorAplicacion(409, f"El Exportador Vectorial instalado habla el protocolo "
                                       f"{version} y no sabe de zonas del Model Space (hace "
                                       f"falta el 1.1): actualícelo.")
        try:
            datos = pedido_previa_zona(dxf["sesion"], zona, vista, capas, excluir, escala)
        except PedidoZonaInvalido as e:
            raise ErrorAplicacion(400, str(e)) from None
        datos.update(impresion.opciones(tabla, transparencia))
        # Un bloque espera su vista preparada (trae el texto real); el DXF grande, no.
        turno = (self._turno(self._registro_viejo(dxf), datos) if sha256 is None
                 else self._turno(dxf, datos, pedido_preparar(tabla.ruta if tabla else None,
                                                              transparencia)))
        clave = (sha256 or dxf["sesion"], "zona", json.dumps(datos, sort_keys=True))
        with self._candado:
            previa = self.canal.tarea(self._previa_por_ref.get(clave, ""))
            if previa is not None and previa.estado in (EN_COLA, EN_CURSO):
                return {"tarea": previa.foto()}
            tarea = self.canal.encolar("previa_zona", "preview", datos,
                                       procesar=self._al_previar_zona, preparar=turno)
            self._previa_por_ref[clave] = tarea.id
        return {"tarea": tarea.foto()}

    def _al_previar_zona(self, data: dict, tarea: Tarea) -> dict:
        previa = leer_previa_zona(data, self.carpeta_previas)  # PreviaInvalida es ValueError
        self._previas[tarea.id] = previa.pop("png")
        return {**previa, "url": f"/api/previas/{tarea.id}"}

    def _al_previar(self, data: dict, tarea: Tarea, ref: str) -> dict:
        previa = leer_previa(data, self.carpeta_previas)  # PreviaInvalida es ValueError
        self._previas[tarea.id] = previa.pop("png")
        return {**previa, "ref": ref, "url": f"/api/previas/{tarea.id}"}

    def png_previa(self, id_tarea: str) -> bytes:
        """Los bytes del PNG de una vista previa terminada (solo de la carpeta de previas)."""
        png = self._previas.get(id_tarea)
        if png is None:
            raise ErrorAplicacion(404, f"No hay vista previa «{id_tarea}».")
        try:
            return png_dentro(str(png), self.carpeta_previas).read_bytes()
        except (ValueError, OSError):
            raise ErrorAplicacion(404, "La imagen de la vista previa ya no está (la caché del "
                                       "trabajador la borró): pídala de nuevo.") from None

    # --- exportar (etapa 3) ---------------------------------------------------------------------

    MAX_BLOQUES = 200
    OPCIONES_EXPORT: ClassVar[dict] = {"solids": "footprint", "omit_unsupported": True, "overwrite": False,
                       "write_summary": False}  # las recomendadas por el contrato (§5)

    def exportar(self, bloques, estilo=None) -> dict:
        """Un pedido `export` (un trabajo) por bloque. bloques: [{id, handle, sha256, escala,
        centro_mm}] del plano; estilo: {ctb, transparencia} (sin él, el de componedor.json).
        {"tareas": [foto, …]} en el mismo orden."""
        if self.config is None or self.config.paquetes is None:
            raise ErrorAplicacion(409, SIN_SECCION)
        if not isinstance(bloques, list) or not bloques or len(bloques) > self.MAX_BLOQUES:
            raise ErrorAplicacion(400, f"Se esperaba la lista «bloques» (de 1 a "
                                       f"{self.MAX_BLOQUES}).")
        dxf = self._dxf_para_exportar()
        tabla, transparencia = self._estilo(estilo)
        pedidos = [self._leer_bloque(b, dxf) for b in bloques]  # todo validado antes de encolar
        carpeta = carpeta_del_dxf(self.config.paquetes, dxf["dxf"]["nombre"])
        carpeta.mkdir(parents=True, exist_ok=True)
        return {"tareas": [self._exportar_uno(p, dxf, carpeta, tabla, transparencia)
                           for p in pedidos]}

    def _dxf_para_exportar(self) -> dict:
        """La carpeta del DXF cargado, si se puede exportar de él (si no, 409)."""
        if self.config is None or self.config.paquetes is None:
            raise ErrorAplicacion(409, SIN_SECCION)
        dxf = self._dxf_activo()
        if self._ruta_dxf is not None and firma_archivo(self._ruta_dxf) != self._firma_dxf:
            # La misma regla del trabajador (§9), también para lo que sale de la caché.
            raise ErrorAplicacion(409, "El DXF cambió en el disco desde que se cargó: vuelva a "
                                       "cargarlo («Volver a cargar») y exporte de nuevo.")
        return dxf

    def _bloque_para_exportar(self, sha256) -> dict:
        if self.config is None or self.config.paquetes is None:
            raise ErrorAplicacion(409, SIN_SECCION)
        reg = self._registro_bloque(sha256)
        if firma_archivo(reg["ruta"]) != reg["firma"]:
            raise ErrorAplicacion(400, f"«{reg['dxf']['nombre']}» cambió en el disco desde que se "
                                       f"agregó: quítelo de la hoja y agréguelo otra vez.")
        return reg

    def _leer_bloque(self, b, dxf: dict) -> dict:
        if not isinstance(b, dict):
            raise ErrorAplicacion(400, "Cada bloque debe ser un objeto.")
        ident = b.get("id")
        n, centro = b.get("escala"), b.get("centro_mm")
        if not (isinstance(ident, str) and ident and isinstance(n, (int, float))
                and not isinstance(n, bool) and n == int(n) and 1 <= n <= ESCALA_MAXIMA
                and isinstance(centro, list)
                and len(centro) == 2 and all(isinstance(v, (int, float)) for v in centro)):
            raise ErrorAplicacion(400, "Cada bloque lleva id, handle, sha256, escala (entero de 1 "
                                       "a 100000) y centro_mm.")
        if b.get("sha256") != dxf["dxf"]["sha256"]:
            raise ErrorAplicacion(409, f"'{ident}' es de otro DXF (o de otra versión de este): "
                                       f"cargue ese DXF para exportarlo.")
        bloque = next((x for x in dxf["bloques"] if x["handle"] == b.get("handle")), None)
        if bloque is None:
            raise ErrorAplicacion(404, f"'{ident}': el bloque (handle {b.get('handle')}) no está "
                                       f"en el DXF cargado.")
        if bloque["tamano_m"] is None or bloque["caja_cad"] is None:
            raise ErrorAplicacion(409, f"'{ident}': sin unidades verificadas o sin caja: no se "
                                       f"puede exportar.")
        pagina = pagina_mm(bloque["tamano_m"], n, dxf["margen_mm"])
        dx, dy = exceso_de_tamano(pagina_mm(bloque["tamano_m"], n, self.margen_hoja_mm), self.zona)
        if dx or dy:
            raise ErrorAplicacion(400, f"'{ident}' no cabe en el área de dibujo a 1:{n:g} "
                                       f"(sobran {dx:.1f} × {dy:.1f} mm): cambie la escala.")
        caja = bloque["caja_cad"]
        return {"id": ident, "bloque": bloque, "n": float(n), "centro": tuple(centro),
                "pagina": pagina, "handle": bloque["handle"],
                "centro_cad": ((caja["min"][0] + caja["max"][0]) / 2,
                               (caja["min"][1] + caja["max"][1]) / 2)}

    def _exportar_uno(self, p: dict, dxf: dict, carpeta, tabla=None,
                      transparencia: bool = True) -> dict:
        b, n = p["bloque"], p["n"]
        sha_ctb = tabla.sha256 if tabla else None
        marca = impresion.marca(sha_ctb, transparencia)
        paquete = nombre_del_paquete(b["archivo"] or b["nombre"], n, marca)
        pedido = Pedido(dxf["dxf"]["sha256"], b["handle"], n, dxf["margen_mm"],
                        tuple(p["pagina"]), b["caja_exacta"], sha_ctb, transparencia)
        # Por el handle solo (no el ref, que en un *U cambia entre sesiones).
        trabajo = {"job": "j1", "handle": b["handle"], "scale": f"1:{n:g}", "package": paquete}
        return self._encolar_export((pedido.sha256, pedido.handle, n, marca), p, pedido, trabajo,
                                    paquete, dxf, carpeta, tabla, transparencia)

    def _encolar_export(self, clave: tuple, p: dict, pedido: Pedido, trabajo: dict, paquete: str,
                        dxf: dict, carpeta: Path, tabla, transparencia: bool) -> dict:
        """Lo común a un bloque y a una zona: la caché, la carpeta de preparación y un pedido
        `export` con un trabajo. Foto de la tarea."""
        with self._candado:
            vivo = self.canal.tarea(self._exportacion.get(clave, "")) if self.canal else None
            if vivo is not None and vivo.estado in (EN_COLA, EN_CURSO):
                return vivo.foto()  # el mismo paquete ya se está exportando
            manifiesto = de_la_cache(carpeta, paquete, pedido)
            if manifiesto is not None:
                resultado = self._resultado(manifiesto, p, importar_paquete(manifiesto),
                                            en_cache=True, movidos=[])
                return self._asegurar_canal().terminada_sin_trabajador("exportar", resultado).foto()
            # El viejo (si hay) no se toca todavía: el nuevo se publica aparte.
            preparacion = carpeta_de_preparacion(carpeta, str(next(self._n_preparacion)))
            datos = {"session": dxf["sesion"], "output_dir": str(preparacion.resolve()),
                     "jobs": [trabajo],
                     "options": {**self.OPCIONES_EXPORT,
                                 **impresion.opciones(tabla, transparencia)}}
            tarea = self._asegurar_canal().encolar(
                "exportar", "export", datos,
                procesar=lambda data, t: self._al_exportar(data, t, p, pedido, carpeta,
                                                           preparacion, paquete),
                preparar=self._turno(dxf if "ruta" in dxf else self._registro_viejo(dxf), datos))
            self._exportacion[clave] = tarea.id
            self._preparaciones[tarea.id] = preparacion
        return tarea.foto()

    def _al_exportar(self, data: dict, tarea: Tarea, p: dict, pedido: Pedido, carpeta: Path,
                     preparacion: Path, paquete: str) -> dict:
        trabajos = data.get("jobs") if isinstance(data, dict) else None
        if not (isinstance(trabajos, list) and len(trabajos) == 1
                and isinstance(trabajos[0], dict)):
            raise ValueError("la respuesta de «export» no trae un trabajo")
        t = trabajos[0]
        if t.get("status") != "published":
            error = t.get("error") if isinstance(t.get("error"), dict) else {}
            u = para_el_usuario("exportar", str(error.get("code") or "EXPORT_FAILED"),
                                str(error.get("message") or t.get("status")), None,
                                error.get("details"), self.config.trabajo / ARCHIVO_REGISTRO)
            raise FalloDeTarea(u["codigo"], f"'{p['id']}': {u['mensaje']}", u["consejo"],
                               u["detalle"], u["registro"])
        manifiesto = (t.get("package") or {}).get("manifest")
        if not isinstance(manifiesto, str):
            raise ValueError("el trabajo publicado no trae «package.manifest»")  # noqa: TRY004
        tarea.avance = {"percent": 100.0, "stage": "verificar",
                        "message": "Verificando el paquete (integridad y coherencia)…"}
        try:
            verificar(manifiesto, pedido)  # en la preparación: el viejo sigue en su lugar
        except PaqueteNoValido as e:
            raise FalloDeTarea("PAQUETE_NO_VALIDO",
                               f"El paquete de '{p['id']}' no pasó la verificación: {e}",
                               "No se usa (va a _para_borrar) y el paquete anterior, si había, "
                               "queda donde estaba. Vuelva a exportarlo; si se repite, avise al "
                               "Exportador Vectorial.") from None
        # Publicado y verificado: recién ahora el viejo a _para_borrar y el nuevo a su lugar.
        manifiesto, movidos = instalar(preparacion, carpeta, paquete, self.config.paquetes,
                                       self.config.para_borrar)
        self._preparaciones.pop(tarea.id, None)
        aceptado = importar_paquete(manifiesto)
        return self._resultado(manifiesto, p, aceptado, en_cache=False, movidos=movidos,
                               avisos=[str(n.get("message")) for n in t.get("notices") or []
                                       if isinstance(n, dict) and n.get("message")])

    def _resultado(self, manifiesto, p: dict, aceptado, en_cache: bool, movidos: list,
                   avisos: list | None = None) -> dict:
        """Lo que el editor necesita para cambiar el bloque por un detalle normal."""
        centro_cad = p["centro_cad"]
        carpeta_editor = self.ruta_html.parent
        prefijo = aceptado.paquete.prefijo
        posicion = posicion_por_centro(manifiesto, centro_cad, p["centro"])
        detalle = detalle_para_editor(aceptado, prefijo, carpeta_editor, self.zona,
                                      margen_hoja_mm=self.margen_hoja_mm)
        self._exportados[detalle["manifiesto"]] = detalle
        return {
            **p.get("extra", {}),
            "id": p["id"], "handle": p["handle"], "escala": p["n"],
            "paquete": prefijo,
            "manifiesto": detalle["manifiesto"],
            "estilo": detalle["estilo"],
            "posicion_mm": list(posicion),
            # Esquina = centro − esto: sirve para cualquier copia del bloque a esta escala.
            "desde_centro_mm": [p["centro"][0] - posicion[0], p["centro"][1] - posicion[1]],
            "detalle": detalle,
            "en_cache": en_cache,
            "movidos": [ruta_para_el_editor(m, carpeta_editor) for m in movidos],
            "avisos": avisos or [],
        }

    # --- exportar una zona del Model Space (Fase 10c) -------------------------------------------

    def exportar_zona(self, zona=None, capas=None, excluir=None, escala=None, nombre=None,
                      centro_mm=None, estilo=None, sha256=None, ventana=None) -> dict:
        """Un pedido `export` con un trabajo de zona (§5.4). {"tarea": foto}. `sha256`: de un
        bloque abierto con «Agregar bloque»; sin él, del DXF de «Cargar DXF».

        `ventana` (proyecto versión 11): la del bloque con pan y giro. Lo que debe caber en el área
        es su recuadro, no la página del paquete. Sin `zona` (un pendiente), se exporta la
        envolvente recta de su recuadro (`ventana_detalle.envolvente_cad`); con `zona` (volver a
        exportar uno ya exportado), esa zona.

        `nombre` vacío: el primer `Zona_NN` libre en la carpeta del DXF (el resultado lo
        devuelve con `nombre_generado: true`, para guardarlo con la zona). `centro_mm`: dónde
        queda el centro de la zona en la hoja (por defecto, el centro del área de dibujo)."""
        dxf = (self._dxf_para_exportar() if sha256 is None
               else self._bloque_para_exportar(sha256))
        if sha256 is None and not admite_zonas(self.canal.listo):
            version = (self.canal.listo or {}).get("protocol_version")
            raise ErrorAplicacion(409, f"El Exportador Vectorial instalado habla el protocolo "
                                       f"{version} y no sabe exportar zonas del Model Space "
                                       f"(hace falta el 1.1): actualícelo.")
        v = None
        if ventana is not None:
            problemas: list[str] = []
            v = leer_ventana(ventana, "ventana", problemas)
            if v is None:
                raise ErrorAplicacion(400, "; ".join(problemas))
            if zona is None:
                zona = self._envolvente(dxf, v, escala)
        try:
            z = leer_zona(zona, capas, excluir, escala)
            base = nombre_de_zona(nombre)
        except PedidoZonaInvalido as e:
            raise ErrorAplicacion(400, str(e)) from None
        if centro_mm is None:
            x0, y0, x1, y1 = self.zona
            centro_mm = [(x0 + x1) / 2, (y0 + y1) / 2]
        if not (isinstance(centro_mm, list) and len(centro_mm) == 2
                and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                        for v in centro_mm)):
            raise ErrorAplicacion(400, "«centro_mm» debe ser [x, y] en mm de la hoja.")
        unidades = dxf.get("unidades") or {}
        mm = unidades.get("mm_por_unidad")
        if not (unidades.get("verificadas") and mm):
            raise ErrorAplicacion(409, "El DXF no tiene unidades verificadas: no se puede saber "
                                       "el tamaño de la zona en la hoja.")
        n = z["n"]
        pagina = pagina_de_zona(z["zona"], mm, n, dxf["margen_mm"])
        if v is not None:  # con ventana, lo que se ve es su recuadro (la página puede ser mayor)
            dx, dy = exceso_de_tamano(v.tamano_mm, self.zona)
            if dx or dy:
                raise ErrorAplicacion(400, f"El recuadro de la ventana no cabe en el área de dibujo "
                                           f"(sobran {dx:.1f} × {dy:.1f} mm): achíquelo.")
        else:
            dx, dy = exceso_de_tamano(pagina_de_zona(z["zona"], mm, n, self.margen_hoja_mm), self.zona)
            if dx or dy:
                raise ErrorAplicacion(400, f"La zona no cabe en el área de dibujo a 1:{n} (sobran "
                                           f"{dx:.1f} × {dy:.1f} mm): cambie la escala o achíquela.")
        tabla, transparencia = self._estilo(estilo)
        sha_ctb = tabla.sha256 if tabla else None
        marca = impresion.marca(sha_ctb, transparencia)
        # Un bloque, con su subcarpeta en el nombre (ver BibliotecaBloques.nombre_carpeta).
        carpeta = carpeta_del_dxf(self.config.paquetes, dxf["carpeta"] + ".dxf"
                                  if "carpeta" in dxf else dxf["dxf"]["nombre"])
        carpeta.mkdir(parents=True, exist_ok=True)
        with self._candado:  # elegir el nombre libre y reservarlo, sin que otro pedido se cruce
            generado = base is None
            if generado:
                reservados = [nombre for (c, nombre), id_tarea in self._zonas_en_curso.items()
                              if c == str(carpeta) and self._en_curso(id_tarea)]
                try:
                    base = nombre_libre(carpeta, reservados)
                except PedidoZonaInvalido as e:
                    raise ErrorAplicacion(400, str(e)) from None
            paquete = nombre_del_paquete(base, n, marca)
            pedido = Pedido(dxf["dxf"]["sha256"], "", float(n), dxf["margen_mm"], pagina, True,
                            sha_ctb, transparencia, zona=tuple(z["zona"]),
                            capas=tuple(z["capas"]), excluir=tuple(z["excluir"]))
            x0, y0, x1, y1 = z["zona"]
            p = {"id": base, "n": float(n), "centro": tuple(centro_mm), "pagina": pagina,
                 "handle": None, "centro_cad": ((x0 + x1) / 2, (y0 + y1) / 2),
                 "extra": {"tipo": "zona", "nombre": base, "nombre_generado": generado,
                           "zona": z["zona"], "capas": z["capas"], "excluir": z["excluir"]}}
            clave = ("zona", pedido.sha256, paquete, pedido.zona, pedido.capas, pedido.excluir)
            foto = self._encolar_export(clave, p, pedido, trabajo_de_zona(z, paquete), paquete,
                                        dxf, carpeta, tabla, transparencia)
            if generado:
                self._zonas_en_curso[(str(carpeta), base.lower())] = foto["id"]
        return {"tarea": foto}

    @staticmethod
    def _envolvente(dxf: dict, v, n) -> list[float]:
        """La zona de un pendiente con ventana: la envolvente de su recuadro a 1:N. Sin escala o sin
        unidades verificadas, los mismos errores que exportar_zona."""
        try:
            n = escala(n)
        except PedidoZonaInvalido as e:
            raise ErrorAplicacion(400, str(e)) from None
        if n is None:
            raise ErrorAplicacion(400, "Falta «escala» (el N de 1:N).")
        unidades = dxf.get("unidades") or {}
        if not (unidades.get("verificadas") and unidades.get("mm_por_unidad")):
            raise ErrorAplicacion(409, "El DXF no tiene unidades verificadas: no se puede saber "
                                       "el tamaño de la zona en la hoja.")
        return list(envolvente_cad(v, unidades["mm_por_unidad"] / n))

    def _en_curso(self, id_tarea: str) -> bool:
        t = self.canal.tarea(id_tarea) if self.canal else None
        return t is not None and t.estado in (EN_COLA, EN_CURSO)

    def exportados(self) -> dict:
        """Los paquetes exportados en esta sesión del servidor (entradas de catálogo), para el
        editor que se recarga: así los reconoce al abrir un plano sin regenerar editor.html."""
        return {"detalles": list(self._exportados.values())}

    # --- personas del rótulo (Fase 14) ----------------------------------------------------------

    def personas(self) -> dict:
        """{"personas": [{"nombre", "firma"}], "avisos"}: las carpetas de firmas/, al momento."""
        if self.firmas is None:
            return {"personas": [], "avisos": ["componedor.json no dice dónde está la carpeta de "
                                               "firmas (editor.firmas)."]}
        try:
            personas, avisos = personas_firmas(self.firmas)
        except OSError as e:
            raise ErrorAplicacion(409, f"No se puede leer la carpeta de firmas: {e}") from None
        return {"personas": personas, "avisos": avisos}

    def matricula(self, nombre) -> dict:
        """{"matricula", "problema"} de firmas/<nombre>/matricula.txt (sin archivo, los dos null)."""
        if self.firmas is None:
            raise ErrorAplicacion(409, "componedor.json no dice dónde está la carpeta de firmas.")
        matricula, problema = leer_matricula(self.firmas, nombre)
        return {"matricula": matricula, "problema": problema}

    def detener(self) -> dict:
        """«Detener a la fuerza»: cierra el trabajador sin esperar la cancelación."""
        return {"detenido": self.canal.detener() if self.canal is not None else False}

    def tarea(self, id_tarea: str) -> dict:
        t = self.canal.tarea(id_tarea) if self.canal else None
        if t is None:
            raise ErrorAplicacion(404, f"No existe la tarea «{id_tarea}».")
        self.limpiar_preparaciones()
        return t.foto()

    def limpiar_preparaciones(self, todas: bool = False) -> None:
        """Las carpetas de preparación de exportaciones que terminaron sin instalarse (canceladas
        o fallidas): lo que haya publicado se mueve a _para_borrar; el paquete viejo no se toca."""
        for id_tarea, preparacion in list(self._preparaciones.items()):
            t = self.canal.tarea(id_tarea) if self.canal else None
            if todas or t is None or t.estado in FINALES:
                # El editor pregunta por varias tareas a la vez: cada carpeta la limpia uno solo.
                if self._preparaciones.pop(id_tarea, None) is not None:
                    limpiar_preparacion(preparacion, self.config.paquetes, self.config.para_borrar)

    def cancelar(self, id_tarea: str) -> dict:
        if self.canal is None or self.canal.tarea(id_tarea) is None:
            raise ErrorAplicacion(404, f"No existe la tarea «{id_tarea}».")
        return {"cancelando": self.canal.cancelar(id_tarea)}

    def reiniciar(self) -> dict:
        if self.canal is not None:
            self.canal.reiniciar()
        return {"reiniciado": True}

    def latido(self) -> dict:
        self.ultimo_latido = time.monotonic()
        return {"ok": True}

    # --- símbolo de Convenciones sacado de la hoja ---------------------------------------------

    def _exigir_simbolos(self) -> dict:
        if self.simbolos is None:
            raise ErrorAplicacion(409, "El editor no sabe dónde está la biblioteca de símbolos "
                                       "(el formato no tiene casillas de Convenciones).")
        return self.simbolos

    def biblioteca_simbolos(self) -> dict:
        """{simbolos: [como los trae el editor, con su PNG], de_prueba, carpeta}."""
        sim = self._exigir_simbolos()
        try:
            lista = simbolos_con_imagen(sim["indice"])
        except BibliotecaInvalida as e:
            raise ErrorAplicacion(409, str(e)) from None
        return {"simbolos": lista, "de_prueba": bool(sim.get("de_prueba")),
                "carpeta": str(Path(sim["indice"]).parent)}

    def _registrar_preparado(self, prep, carpeta: Path) -> dict:
        """Guarda el símbolo preparado (uno solo a la vez: el anterior se descarta) y da
        {token, previa: {data_url, ancho_px, alto_px}}."""
        pix = png_simbolo(SimpleNamespace(ruta_pdf=prep.pdf, pagina=1, opacidad=1.0))
        with self._candado:
            self._descartar_simbolos()
            token = f"s-{next(self._n_simbolo)}"
            self._simbolos_preparados[token] = (prep, carpeta)
        return {"token": token, "previa": {"data_url": data_url_png(pix), "ancho_px": pix.width,
                                           "alto_px": pix.height}}

    def capturar_simbolo_hoja(self, texto, hoja, rect, archivo=None) -> dict:
        """«Sacar convención de la hoja»: lo que se ve en `rect` ([x0, y0, x1, y1], mm de la hoja)
        de la hoja `hoja` (0, 1, …) del plano `texto` (el JSON entero del editor), como símbolo sin
        guardar. {"preparado": {token, previa, tamano_mm, casilla_mm, reduccion, trazos,
        cortados, palabras_cortadas, ortofoto, texto, avisos}}. Lo que no sirve (imagen dentro,
        bloque pendiente, nada completo…): error 422 con el mensaje."""
        sim = self._exigir_simbolos()
        if not isinstance(texto, str) or len(texto) > TAMANO_MAXIMO_PLANO:
            raise ErrorAplicacion(400, "Falta el plano del editor.")
        origen = {k: v for k, v in (("plano", archivo), ("hoja", hoja))
                  if isinstance(v, (str, int)) and not isinstance(v, bool)}
        carpeta = Path(tempfile.mkdtemp(prefix="componedor_simbolo_"))
        biblioteca = Path(sim["indice"]).parent
        try:
            plano = plano_de_texto(texto, hoja, self.ruta_html.parent)
            # La última hoja armada se reutiliza mientras no cambie nada (clave por contenido).
            clave = clave_hoja(texto, hoja, plano, biblioteca, self.margen_hoja_mm, self.config_tablas)
            captura = capturar_region(plano, rect, sim["casilla_mm"], carpeta,
                                      carpeta_simbolos=biblioteca, margen_mm=self.margen_hoja_mm,
                                      config_tablas=self.config_tablas, origen=origen,
                                      cache=self.hoja_armada, clave=clave)
        except SimboloNoGuardado as e:
            shutil.rmtree(carpeta, ignore_errors=True)
            raise ErrorAplicacion(422, str(e)) from None
        return {"preparado": {**self._registrar_preparado(captura.preparado, carpeta),
                              **resumen_captura(captura)}}

    def guardar_simbolo(self, token, ident, descripcion, reemplazar=False) -> dict:
        """Pone en la biblioteca el símbolo preparado. Si el id ya existe y no se pide
        `reemplazar`: {"existe": true, "mensaje"} sin tocar nada. Si no: {"simbolo": como lo
        trae el editor, "movidos": [nombres de lo que se movió a _para_borrar]}."""
        sim = self._exigir_simbolos()
        with self._candado:
            par = self._simbolos_preparados.get(token) if isinstance(token, str) else None
        if par is None:
            raise ErrorAplicacion(404, "Ese símbolo preparado ya no está: vuelva a recortarlo.")
        if not isinstance(descripcion, str) or not descripcion.strip():
            raise ErrorAplicacion(400, "Escriba la descripción (el texto que va junto al símbolo).")
        try:
            revisar_id(ident)
            if reemplazar is not True and id_existe(sim["indice"], ident):
                return {"existe": True, "mensaje": f"Ya hay un símbolo «{ident}» en la biblioteca. "
                                                   f"¿Reemplazarlo? El viejo se mueve a _para_borrar."}
            para_borrar = self.config.para_borrar if self.config else None
            informe = guardar_simbolo(par[0], ident, descripcion.strip(), sim["indice"],
                                      reemplazar=reemplazar is True, para_borrar=para_borrar)
        except SimboloNoGuardado as e:
            raise ErrorAplicacion(422, str(e)) from None
        with self._candado:
            self._simbolos_preparados.pop(token, None)
        shutil.rmtree(par[1], ignore_errors=True)
        try:
            simbolo = next(s for s in simbolos_con_imagen(sim["indice"]) if s["id"] == ident)
        except (BibliotecaInvalida, StopIteration) as e:
            raise ErrorAplicacion(500, f"El símbolo se guardó, pero no se pudo leer la biblioteca: "
                                       f"{e}") from None
        return {"simbolo": simbolo, "movidos": [str(m) for m in informe.movidos],
                "pdf": str(informe.ruta_pdf)}

    def _descartar_simbolos(self) -> None:
        """Borra lo preparado y no guardado (archivos temporales propios)."""
        with self._candado:
            pares = list(self._simbolos_preparados.values())
            self._simbolos_preparados.clear()
        for _, carpeta in pares:
            shutil.rmtree(carpeta, ignore_errors=True)

    def cerrar(self) -> None:
        self.tablas.cerrar()
        if self.componer is not None:
            self.componer.cerrar()
        self._descartar_simbolos()
        self.hoja_armada.vaciar()
        if self.canal is not None:
            self.canal.cerrar()
        if self._preparaciones:
            self.limpiar_preparaciones(todas=True)
