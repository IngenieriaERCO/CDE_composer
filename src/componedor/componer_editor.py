"""«Componer PDF» desde el editor: el plano que hay en pantalla (guardado o no) a un PDF, como
`Componer.bat`, sin abrir nada aparte.

El editor manda el texto que escribiría «Guardar» (el plano.json entero). Aquí:

1. Se toma el candado de la carpeta de resultados (`candado_componer`): si `Componer.bat` (u otro
   editor) ya está componiendo ahí, se avisa y no se empieza. En este servidor, una a la vez.
2. Se lee el plano como lo lee «Sacar convención de la hoja»: un proyecto (versión 8 a 11) se
   escribe un momento en la carpeta del editor (sus rutas son relativas a ella) y se lee con
   `leer_proyecto`; una hoja sola, con `plano_de_texto`.
3. Si alguna hoja tiene bloques o zonas sin exportar, NO se compone: se dice cuáles, por hoja
   (código PENDIENTES), para que el editor ofrezca «Exportar todas».
4. Se compone con el motor de siempre, con los mismos argumentos que `componer --config`
   (`componer_archivo_proyecto` para el proyecto entero; `componer_plano` para una hoja), en un
   PDF temporal en una carpeta LOCAL del equipo (`temporal_local`: `%LOCALAPPDATA%/Componedor/temporal/`),
   nunca en resultados, que puede estar sincronizada con SharePoint/OneDrive. El motor no se toca: el
   PDF es el mismo que da `Componer.bat` con ese plano.
5. El PDF terminado pasa a `<resultados>/<nombre>.pdf` con `temporal_local.publicar` (el nombre final
   solo aparece con el PDF completo, también entre discos distintos). Nunca se pisa uno que ya existe: el nuevo lleva la
   fecha y la hora en el nombre (`<nombre>_AAAAMMDD-HHMMSS.pdf`) y el resultado lo dice. Si
   Windows no deja escribirlo (p. ej. abierto en Acrobat), la tarea falla con PDF_BLOQUEADO y el
   PDF ya compuesto se guarda: `renombrar` lo pone con otro nombre sin volver a componer.

Las tareas son las del canal (`canal_trabajador.Tarea`, la misma foto que sigue el editor), con
ids `c-1`, `c-2`…; no pasan por la cola del exportador. Cancelar: la composición no se puede
cortar a la mitad, así que se marca y, al terminar, el PDF temporal se descarta.

Otra carpeta de este equipo («Cambiar carpeta…»): la elige el cuadro de Windows que abre el SERVIDOR
(`dialogo_dxf.elegir_carpeta`) y aquí queda anotada con un id (`k-1`…); el editor solo manda ese id. El PDF se
compone igual en lo temporal local y pasa de una vez a esa carpeta, sin pisar. El candado sigue siendo el de
resultados. Si esa carpeta no deja guardar, el PDF ya compuesto puede quedar en resultados (`renombrar`).

El editor nunca manda rutas: solo el texto del plano, un nombre (se limpia: sin carpetas), el id de la carpeta y el
número de hoja. «Abrir PDF» y «Abrir carpeta» abren solo el PDF que hizo esta tarea.
"""

import itertools
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pymupdf

from componedor import temporal_local
from componedor.aplicacion_editor import TAMANO_MAXIMO_PLANO, ErrorAplicacion
from componedor.canal_trabajador import (
    CANCELADA,
    EN_CURSO,
    FALLIDA,
    FINALES,
    TERMINADA,
    Tarea,
)
from componedor.candado_componer import CandadoComponer
from componedor.carpeta_sincronizada import sincronizada
from componedor.componer import PlanoNoComponible, componer_plano
from componedor.componer_proyecto import ProyectoNoComponible, componer_archivo_proyecto
from componedor.dialogo_dxf import elegir_carpeta
from componedor.hojas_proyecto import nombre_valido
from componedor.plano import PlanoInvalido
from componedor.plano_proyecto import VERSIONES, ProyectoInvalido, leer_proyecto
from componedor.recorte_detalle import MARGEN_POR_DEFECTO_MM
from componedor.simbolo_dxf import SimboloNoGuardado
from componedor.simbolo_hoja import plano_de_texto

CARPETA_PLANOS = "planos"  # al lado de la del editor: un plano.json sirve igual en las dos
PREFIJO_TRABAJO = ".componiendo-"  # la copia del plano en la carpeta del editor (sus rutas son relativas a ella)
MAX_NOMBRE = 120
MAX_AVISOS_EDITOR, MAX_AVISO = 50, 500  # «avisos» del editor (decisión B de R1b)
PROHIBIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVADOS = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
              *(f"LPT{i}" for i in range(1, 10))}
MB = 1024 * 1024
MAX_RUTA = 259  # Windows: 260 caracteres con el final de la cadena
AVISO_SINCRONIZADA = ("Esta carpeta está sincronizada con OneDrive: el PDF también subirá a la nube (y a SharePoint, si "
                      "es de una biblioteca).")
SUFIJO_MAS_LARGO = len("_AAAAMMDD-HHMMSS_99.pdf")  # lo que puede agregar ruta_libre al nombre


def limpiar_nombre(nombre, ahora: time.struct_time | None = None) -> str:
    """El nombre del PDF sin extensión: el del plano sin «.json» / «.hojas.json» / «.pdf», sin
    carpetas ni caracteres que Windows no acepta. Vacío: «sin_nombre_AAAAMMDD»."""
    texto = nombre if isinstance(nombre, str) else ""
    texto = re.split(r"[\\/]", texto)[-1].strip()
    for fin in (".hojas.json", ".json", ".pdf"):
        if texto.lower().endswith(fin):
            texto = texto[: -len(fin)]
            break
    texto = PROHIBIDOS.sub("_", texto).strip(" .")[:MAX_NOMBRE].strip(" .")
    if not texto.strip("_"):
        return f"sin_nombre_{time.strftime('%Y%m%d', ahora or time.localtime())}"
    if texto.upper().split(".")[0] in RESERVADOS:
        texto = "_" + texto
    return texto


def ruta_libre(carpeta: Path, nombre: str, ahora: time.struct_time | None = None
               ) -> tuple[Path, bool]:
    """(ruta del PDF, ¿cambió el nombre?). Si `<nombre>.pdf` ya existe no se pisa: el nuevo va
    con la fecha y la hora (`<nombre>_AAAAMMDD-HHMMSS.pdf`, y `_2`, `_3`… si también existe)."""
    ruta = carpeta / f"{nombre}.pdf"
    if not ruta.exists():
        return ruta, False
    sello = time.strftime("%Y%m%d-%H%M%S", ahora or time.localtime())
    ruta = carpeta / f"{nombre}_{sello}.pdf"
    n = 2
    while ruta.exists():
        ruta = carpeta / f"{nombre}_{sello}_{n}.pdf"
        n += 1
    return ruta, True


def _abrir_con_windows(ruta: Path) -> None:  # pragma: no cover - abre el programa de Windows
    os.startfile(str(ruta))


def _mostrar_en_carpeta(ruta: Path) -> None:  # pragma: no cover - abre el Explorador
    subprocess.Popen(f'explorer /select,"{ruta}"')


class _Fallo(Exception):
    """Termina la tarea como fallida con su código (y datos para el editor)."""

    def __init__(self, codigo: str, mensaje: str, consejo: str | None = None, **extra):
        super().__init__(mensaje)
        self.error = {"codigo": codigo, "mensaje": mensaje, "consejo": consejo, **extra}


class ComposicionEditor:
    def __init__(self, carpeta_editor: Path | str, resultados: Path | str, formato: Path | str, *,
                 config_ortofoto=None, carpeta_simbolos: Path | None = None,
                 margen_mm: float | None = MARGEN_POR_DEFECTO_MM, config_tablas=None,
                 abrir_archivo: Callable[[Path], None] = _abrir_con_windows,
                 mostrar_en_carpeta: Callable[[Path], None] = _mostrar_en_carpeta,
                 elegir_carpeta: Callable[[Path | None], Path | None] = elegir_carpeta):
        self.carpeta_editor = Path(carpeta_editor)
        self.resultados = Path(resultados)
        self.formato = Path(formato)
        self.config_ortofoto = config_ortofoto
        self.carpeta_simbolos = carpeta_simbolos
        self.margen_mm = margen_mm
        self.config_tablas = config_tablas
        self._abrir_archivo = abrir_archivo
        self._mostrar_en_carpeta = mostrar_en_carpeta
        self._elegir_carpeta = elegir_carpeta
        self._dialogo = threading.Lock()  # un cuadro de carpeta a la vez
        self._carpetas: dict[str, Path] = {}  # id → otra carpeta de este equipo, elegida en el cuadro
        self._tareas: dict[str, Tarea] = {}
        self._ids = itertools.count(1)
        self._candado_hilos = threading.Lock()
        self._en_curso: str | None = None
        self._sin_guardar: dict[str, tuple[Path, dict]] = {}  # id → (PDF compuesto, resultado)
        self._pdf: dict[str, Path] = {}  # id → el PDF que hizo (para abrirlo)
        self._limpiar_restos()

    # --- API (la usa el servidor desde sus hilos) ---------------------------------------------

    def componer(self, texto, nombre=None, hoja=None, avisos=None, carpeta=None, archivo=None) -> dict:
        """Empieza a componer. {"tarea": foto}. 400 si el pedido no vale; 409 si ya se está
        componiendo (aquí, con Componer.bat u otro editor). `avisos`: textos del editor que van también al
        registro de la composición (p. ej. «se usó la versión actual de X», F5 R1b, decisión B). `carpeta`: el id que dio
        `cambiar_carpeta` (None: resultados). `archivo`: el nombre del plano.json abierto (sin carpetas; None si
        nunca se guardó), para buscar la copia de su imagen de localización."""
        if not isinstance(texto, str) or not texto.strip():
            raise ErrorAplicacion(400, "Falta el plano del editor.")
        if len(texto) > TAMANO_MAXIMO_PLANO:
            raise ErrorAplicacion(413, "El plano es demasiado grande para componerlo desde el editor.")
        if hoja is not None and not (isinstance(hoja, int) and not isinstance(hoja, bool) and hoja >= 0):
            raise ErrorAplicacion(400, "«hoja» debe ser el número de una hoja (0, 1, …) o null.")
        if avisos is None:
            avisos = []
        if not (isinstance(avisos, list) and len(avisos) <= MAX_AVISOS_EDITOR
                and all(isinstance(a, str) and a.strip() and len(a) <= MAX_AVISO for a in avisos)):
            raise ErrorAplicacion(400, f"«avisos» debe ser una lista de hasta {MAX_AVISOS_EDITOR} textos "
                                       f"(de hasta {MAX_AVISO} caracteres).")
        try:
            datos = json.loads(texto)
        except json.JSONDecodeError as e:
            raise ErrorAplicacion(400, f"El plano del editor no es un JSON válido: {e}.") from None
        if not isinstance(datos, dict):
            raise ErrorAplicacion(400, "El plano del editor debe ser un objeto JSON.")
        destino = self._carpeta(carpeta)
        limpio = self._revisar_largo(limpiar_nombre(nombre), destino)
        with self._candado_hilos:
            if self._en_curso is not None:
                actual = self._tareas[self._en_curso]
                raise ErrorAplicacion(409, f"Este editor ya está componiendo «{actual.datos['nombre']}». "
                                           f"Espere a que termine (o cancélelo).")
            candado = CandadoComponer(self.resultados)
            if not candado.tomar():
                raise ErrorAplicacion(409, candado.mensaje_ocupado())
            tarea = Tarea(f"c-{next(self._ids)}", "componer", "componer",
                          {"nombre": limpio, "hoja": hoja, "avisos": [a.strip() for a in avisos],
                           "carpeta": carpeta, "archivo": archivo if nombre_valido(archivo) else None})
            tarea.avance = {"stage": "revisar", "message": "Revisando el plano…"}
            self._tareas[tarea.id] = tarea
            self._en_curso = tarea.id
        threading.Thread(target=self._trabajar, args=(tarea, texto, datos, candado),
                         name=f"componer-{tarea.id}", daemon=True).start()
        return {"tarea": tarea.foto()}

    def foto(self, id_tarea: str) -> dict:
        return self._tarea(id_tarea).foto()

    def cancelar(self, id_tarea: str) -> dict:
        """La composición no se corta a la mitad: se marca y, al terminar, se descarta."""
        tarea = self._tarea(id_tarea)
        with self._candado_hilos:
            if tarea.estado not in FINALES:
                tarea.cancelando = True
                tarea.avance = {**tarea.avance, "message": "Cancelando: se descarta en cuanto termine lo "
                                "que está componiendo (no se puede cortar a la mitad)."}
            elif tarea.id in self._sin_guardar:  # compuesto pero sin guardar (PDF_BLOQUEADO)
                pdf, _ = self._sin_guardar.pop(tarea.id)
                shutil.rmtree(pdf.parent, ignore_errors=True)
                tarea.estado = CANCELADA
        return tarea.foto()

    # --- la carpeta de este equipo ---------------------------------------------------------------

    def _carpeta(self, ident) -> Path:
        """La carpeta de un id de `cambiar_carpeta`; None: resultados."""
        if ident is None:
            return self.resultados
        carpeta = self._carpetas.get(ident) if isinstance(ident, str) else None
        if carpeta is None:
            raise ErrorAplicacion(404, "Esa carpeta ya no se recuerda (se reinició el servidor): elíjala otra vez.")
        if not carpeta.is_dir():
            raise ErrorAplicacion(404, f"No se encuentra la carpeta «{carpeta}»: elija otra.")
        return carpeta

    @staticmethod
    def _ficha_carpeta(ident: str | None, carpeta: Path) -> dict:
        return {"id": ident, "texto": str(carpeta), "aviso": AVISO_SINCRONIZADA if sincronizada(carpeta) else None}

    def carpeta_por_defecto(self) -> dict:
        """La carpeta de resultados, para mostrarla: {id: None, texto, aviso (si la sincroniza OneDrive)}."""
        return self._ficha_carpeta(None, self.resultados.resolve())

    def cambiar_carpeta(self, actual=None) -> dict:
        """«Cambiar carpeta…»: abre el cuadro de Windows en la carpeta actual. {"carpeta": {id, texto, aviso}}, o
        {"carpeta": None} si se canceló."""
        if not self._dialogo.acquire(blocking=False):
            raise ErrorAplicacion(409, "Ya hay un cuadro abierto para elegir la carpeta.")
        try:
            inicial = self._carpetas.get(actual) if isinstance(actual, str) else None
            elegida = self._elegir_carpeta(inicial or self.resultados)
        except ValueError as e:
            raise ErrorAplicacion(400, str(e)) from None
        finally:
            self._dialogo.release()
        if elegida is None:
            return {"carpeta": None}
        elegida = Path(elegida).resolve()
        if elegida == self.resultados.resolve():
            return {"carpeta": self.carpeta_por_defecto()}
        with self._candado_hilos:
            ident = next((i for i, c in self._carpetas.items() if c == elegida), None)
            if ident is None:
                ident = f"k-{len(self._carpetas) + 1}"
                self._carpetas[ident] = elegida
        return {"carpeta": self._ficha_carpeta(ident, elegida)}

    def renombrar(self, id_tarea: str, nombre, en_resultados=False) -> dict:
        """PDF_BLOQUEADO: guarda el PDF ya compuesto con otro nombre (sin volver a componer). `en_resultados`: en la
        carpeta de resultados, cuando la que se eligió no deja guardar."""
        tarea = self._tarea(id_tarea)
        with self._candado_hilos:
            par = self._sin_guardar.get(tarea.id)
            if par is None:
                raise ErrorAplicacion(409, "Esa composición no tiene un PDF esperando nombre: vuelva a componer.")
            pdf, resultado = par
            try:
                destino = (self.resultados if en_resultados is True
                           else self._carpetas.get(tarea.datos["carpeta"], self.resultados))
                final = self._guardar(pdf, self._revisar_largo(limpiar_nombre(nombre), destino), resultado, destino)
            except _Fallo as f:
                tarea.error = f.error
                return tarea.foto()
            self._sin_guardar.pop(tarea.id)
            self._pdf[tarea.id] = final
            shutil.rmtree(pdf.parent, ignore_errors=True)
            tarea.estado, tarea.error, tarea.resultado = TERMINADA, None, resultado
        return tarea.foto()

    def revisar_nombre(self, nombre, carpeta=None) -> dict:
        """El cuadro del nombre de un plano sin guardar: {"nombre": el que tendrá el PDF, "maximo"}; 400 si
        no sirve (vacío o demasiado largo para su carpeta). No crea nada."""
        if not isinstance(nombre, str) or not nombre.strip():
            raise ErrorAplicacion(400, "Escriba un nombre para el PDF.")
        destino = self._carpeta(carpeta)
        return {"nombre": self._revisar_largo(limpiar_nombre(nombre), destino), "maximo": self.largo_maximo(destino)}

    def largo_maximo(self, carpeta: Path | None = None) -> int:
        """Cuántos caracteres puede tener el nombre del PDF para que la ruta completa, con la fecha y la
        hora que se agregan si ya existe uno, no pase de 260 (el límite de Windows)."""
        largo = len(str((carpeta or self.resultados).resolve())) + 1
        return max(0, min(MAX_NOMBRE, MAX_RUTA - largo - SUFIJO_MAS_LARGO))

    def _revisar_largo(self, limpio: str, carpeta: Path | None = None) -> str:
        maximo = self.largo_maximo(carpeta)
        if len(limpio) > maximo:
            cual = "la carpeta de resultados" if carpeta in (None, self.resultados) else "la carpeta elegida"
            raise ErrorAplicacion(400, f"El nombre «{limpio}» es demasiado largo para {cual}: "
                                       f"la ruta completa del PDF pasaría de 260 caracteres. Use como mucho "
                                       f"{maximo} caracteres.")
        return limpio

    def pdf_de(self, id_tarea) -> Path:
        """El PDF que hizo una composición de TODAS las hojas, para subirlo a SharePoint junto al plano (F5, R2b).
        El editor solo manda el id de la composición: nunca una ruta."""
        if not isinstance(id_tarea, str):
            raise ErrorAplicacion(400, "Falta la composición del PDF.")
        tarea = self._tarea(id_tarea)
        pdf = self._pdf.get(id_tarea)
        if pdf is None or tarea.datos.get("hoja") is not None:
            raise ErrorAplicacion(409, "Esa composición no dejó el PDF de todas las hojas: vuelva a componer.")
        if not pdf.is_file():
            raise ErrorAplicacion(404, f"El PDF «{pdf.name}» ya no está en «{pdf.parent}»: vuelva a componer.")
        return pdf

    def abrir(self, id_tarea: str, que) -> dict:
        """«Abrir PDF» (`que` = "pdf") o «Abrir carpeta» ("carpeta"): solo el PDF de esta tarea."""
        if que not in ("pdf", "carpeta"):
            raise ErrorAplicacion(400, "«que» debe ser «pdf» o «carpeta».")
        self._tarea(id_tarea)
        pdf = self._pdf.get(id_tarea)
        if pdf is None:
            raise ErrorAplicacion(409, "Esa composición no terminó con un PDF.")
        if not pdf.is_file():
            raise ErrorAplicacion(404, f"El PDF «{pdf.name}» ya no está en «{pdf.parent}».")
        try:
            (self._abrir_archivo if que == "pdf" else self._mostrar_en_carpeta)(pdf)
        except OSError as e:
            raise ErrorAplicacion(500, f"Windows no pudo abrirlo: {e}") from None
        return {"ok": True}

    def cerrar(self) -> None:
        """Al apagar el servidor: lo compuesto y sin guardar se descarta (es temporal)."""
        with self._candado_hilos:
            pares = list(self._sin_guardar.values())
            self._sin_guardar.clear()
        for pdf, _ in pares:
            shutil.rmtree(pdf.parent, ignore_errors=True)

    # --- el hilo ------------------------------------------------------------------------------

    def _tarea(self, id_tarea) -> Tarea:
        tarea = self._tareas.get(id_tarea) if isinstance(id_tarea, str) else None
        if tarea is None:
            raise ErrorAplicacion(404, "No existe esa composición.")
        return tarea

    def _avance(self, tarea: Tarea, etapa: str, mensaje: str, **extra) -> None:
        tarea.avance = {"stage": etapa, "message": mensaje, **extra}
        tarea.ultima_noticia = time.monotonic()

    def _trabajar(self, tarea: Tarea, texto: str, datos: dict, candado: CandadoComponer) -> None:
        tarea.estado = EN_CURSO
        nombre, hoja = tarea.datos["nombre"], tarea.datos["hoja"]
        temporal = self.carpeta_editor / f"{PREFIJO_TRABAJO}{tarea.id}.json"
        trabajo: Path | None = None
        guardar_trabajo = False
        try:
            base = temporal_local.carpeta_temporal()
            base.mkdir(parents=True, exist_ok=True)
            trabajo = Path(tempfile.mkdtemp(prefix=f"{temporal_local.PREFIJO}{tarea.id}-", dir=base))
            pdf = trabajo / f"{nombre}.pdf"
            if datos.get("version") in VERSIONES:
                temporal.write_text(texto, encoding="utf-8")
                resultado = self._componer_proyecto(tarea, temporal, hoja, pdf, nombre)
            else:
                resultado = self._componer_hoja(tarea, texto, None, pdf, [None])
            if tarea.cancelando:
                tarea.estado = CANCELADA
                return
            resultado["avisos"] = [{"hoja": None, "nombre_hoja": None, "texto": a}
                                   for a in tarea.datos["avisos"]] + resultado["avisos"]
            self._avance(tarea, "guardar", "Guardando el PDF…")
            try:
                final = self._guardar(pdf, nombre, resultado,
                                      self._carpetas.get(tarea.datos["carpeta"], self.resultados))
            except _Fallo as f:
                guardar_trabajo = True
                with self._candado_hilos:
                    self._sin_guardar[tarea.id] = (pdf, resultado)
                raise f from None
            self._pdf[tarea.id] = final
            tarea.resultado = resultado
            tarea.estado = TERMINADA
        except _Fallo as f:
            tarea.error = f.error
            tarea.estado = CANCELADA if tarea.cancelando and not guardar_trabajo else FALLIDA
        except Exception as e:  # noqa: BLE001 - la tarea falla con el mensaje; el servidor sigue
            tarea.error = {"codigo": "ERROR_INTERNO", "mensaje": f"Error inesperado al componer: {e!r}",
                           "consejo": None}
            tarea.estado = FALLIDA
        finally:
            temporal.unlink(missing_ok=True)
            if trabajo is not None and not guardar_trabajo:
                shutil.rmtree(trabajo, ignore_errors=True)
            candado.soltar()
            with self._candado_hilos:
                if self._en_curso == tarea.id:
                    self._en_curso = None
            tarea.ultima_noticia = time.monotonic()

    def _componer_proyecto(self, tarea: Tarea, temporal: Path, hoja, pdf: Path, nombre: str) -> dict:
        try:
            proyecto = leer_proyecto(temporal)
        except ProyectoInvalido as e:
            raise _Fallo("PLANO_INVALIDO", self._sin_temporal(str(e), temporal, nombre)) from None
        nombres = [h.nombre for h in proyecto.hojas]
        if hoja is not None:
            if hoja >= len(proyecto.hojas):
                raise _Fallo("PLANO_INVALIDO", f"La hoja {hoja + 1} no existe: el proyecto tiene "
                                               f"{len(proyecto.hojas)}.")
            return self._componer_hoja(tarea, temporal.read_text(encoding="utf-8"), hoja, pdf,
                                       nombres, leidas=proyecto.hojas)
        self._revisar(proyecto.hojas, range(len(proyecto.hojas)))
        total = len(proyecto.hojas)
        self._avance(tarea, "componer", f"Componiendo {total} hoja(s)…", hojas=total)
        try:
            r = componer_archivo_proyecto(temporal, pdf, True, self.config_ortofoto,
                                          self.carpeta_simbolos, self.margen_mm, self.formato,
                                          self.config_tablas, copias_localizacion=self._planos(tarea))
        except (ProyectoNoComponible, PlanoInvalido, PlanoNoComponible, ValueError, OSError) as e:
            raise _Fallo("NO_SE_COMPUSO", self._sin_temporal(str(e), temporal, nombre)) from None
        avisos = [{"hoja": h.numero - 1, "nombre_hoja": nombres[h.numero - 1], "texto": a}
                  for h in r.hojas for a in h.resultado.advertencias]
        return self._resumen(pdf, total, avisos)

    def _componer_hoja(self, tarea: Tarea, texto: str, hoja, pdf: Path, nombres: list,
                       leidas=None) -> dict:
        if leidas is not None:
            self._revisar(leidas, [hoja])
        try:
            plano = plano_de_texto(texto, hoja, self.carpeta_editor)
        except SimboloNoGuardado as e:
            raise _Fallo("PLANO_INVALIDO", str(e)) from None
        if leidas is None:  # una hoja suelta (versión 1 a 7): sus pendientes
            self._revisar_planos([(0, None, plano)])
        self._avance(tarea, "componer", "Componiendo la hoja…", hojas=1)
        try:
            r = componer_plano(replace(plano, formato=self.formato), pdf, True, False,
                               self.config_ortofoto, self.carpeta_simbolos, self.margen_mm,
                               self.config_tablas, copias_localizacion=self._planos(tarea))
        except (PlanoNoComponible, PlanoInvalido, ValueError, OSError) as e:
            raise _Fallo("NO_SE_COMPUSO", str(e)) from None
        indice = hoja if hoja is not None else None
        avisos = [{"hoja": indice, "nombre_hoja": nombres[hoja] if hoja is not None else None,
                   "texto": a} for a in r.advertencias]
        return self._resumen(pdf, 1, avisos)

    def _planos(self, tarea: Tarea) -> tuple[Path, ...]:
        """Dónde puede estar el plano abierto (el editor solo sabe su nombre): su carpeta o planos/, al
        lado. Ahí deja Componer.bat la copia de la imagen de localización."""
        archivo = tarea.datos["archivo"]
        if archivo is None:
            return ()
        return self.carpeta_editor / archivo, self.carpeta_editor.parent / CARPETA_PLANOS / archivo

    def _revisar(self, hojas, indices) -> None:
        """Problemas de lectura y pendientes de las hojas elegidas (antes de componer)."""
        total = len(hojas)
        problemas = [f"Hoja {i + 1} de {total} («{hojas[i].nombre}»): {p}" for i in indices
                     for p in hojas[i].problemas]
        if problemas:
            raise _Fallo("PLANO_INVALIDO", "No se compone: el plano tiene problemas.\n"
                         + "\n".join(f"- {p}" for p in problemas))
        self._revisar_planos([(i, hojas[i].nombre, hojas[i].plano) for i in indices])

    @staticmethod
    def _revisar_planos(hojas) -> None:
        """PENDIENTES si alguna hoja tiene bloques o zonas sin exportar: cuáles, por hoja."""
        pendientes = []
        for i, nombre, plano in hojas:
            bloques = [b.id for b in plano.pendientes] + [z.nombre for z in plano.borradores]
            if bloques:
                pendientes.append({"hoja": i, "nombre_hoja": nombre, "bloques": bloques})
        if pendientes:
            n = sum(len(p["bloques"]) for p in pendientes)
            lineas = [(f"Hoja {p['hoja'] + 1} («{p['nombre_hoja']}»): " if p["nombre_hoja"] else "")
                      + ", ".join(p["bloques"]) for p in pendientes]
            raise _Fallo("PENDIENTES", f"No se compone: hay {n} bloque(s) sin exportar.\n"
                         + "\n".join(f"- {linea}" for linea in lineas),
                         "Expórtelos («Exportar todas») y vuelva a pulsar «Componer PDF».",
                         pendientes=pendientes)

    @staticmethod
    def _sin_temporal(texto: str, temporal: Path, nombre: str) -> str:
        """Los mensajes del motor nombran el archivo temporal: se cambia por el nombre del plano."""
        return texto.replace(str(temporal), nombre).replace(temporal.name, nombre).replace(
            temporal.stem, nombre)

    @staticmethod
    def _resumen(pdf: Path, hojas: int, avisos: list) -> dict:
        with pymupdf.open(pdf) as doc:
            paginas = doc.page_count
        return {"hojas": hojas, "paginas": paginas, "mb": round(pdf.stat().st_size / MB, 2),
                "avisos": avisos}

    def _guardar(self, pdf: Path, nombre: str, resultado: dict, carpeta: Path) -> Path:
        """El PDF compuesto a `<carpeta>/<nombre>.pdf` (sin pisar). Completa `resultado`."""
        otra = carpeta != self.resultados
        final, cambiado = ruta_libre(carpeta, nombre)
        try:
            if not otra:  # la que eligió el usuario no se crea: si ya no está, se dice
                carpeta.mkdir(parents=True, exist_ok=True)
            for intento in range(5):
                try:
                    temporal_local.publicar(pdf, final)  # el nombre final aparece completo o no aparece
                    break
                except FileExistsError:  # apareció uno con ese nombre un instante antes: no se pisa
                    if intento == 4:
                        raise
                    final, cambiado = ruta_libre(carpeta, nombre)
        except OSError as e:
            raise _Fallo("PDF_BLOQUEADO",
                         f"No se pudo guardar «{final.name}» en «{carpeta}»: Windows no lo deja "
                         f"({e.strerror or e}). Puede estar abierto en Acrobat u otro programa, o la "
                         f"carpeta no permite escribir.",
                         "Cierre el PDF y pruebe con otro nombre: el plano ya está compuesto y no se "
                         "vuelve a componer.", nombre_propuesto=f"{nombre}_2", otra_carpeta=otra) from None
        resultado.update({"pdf": str(final), "archivo": final.name, "carpeta": str(carpeta), "otra_carpeta": otra,
                          "renombrado": cambiado, "pedido": f"{nombre}.pdf"})
        return final

    def _limpiar_restos(self) -> None:
        """Lo temporal que dejó un servidor que se cerró de golpe (solo si nadie compone ahora)."""
        temporal_local.limpiar_viejos(temporal_local.carpeta_temporal())
        if CandadoComponer(self.resultados).ocupado():
            return
        if self.carpeta_editor.is_dir():
            for resto in self.carpeta_editor.glob(f"{PREFIJO_TRABAJO}c-*.json"):
                resto.unlink(missing_ok=True)

