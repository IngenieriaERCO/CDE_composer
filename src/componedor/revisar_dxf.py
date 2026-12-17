"""¿Cambió el DXF de algún detalle desde que se exportó? (F2, etapa 2). Solo LEE: no cambia el plano ni
vuelve a exportar nada; el editor lo avisa y el usuario decide.

De dónde salió cada detalle:

- exportado: su manifiesto (`source.dxf_name`, `source.dxf_sha256`, `source.dxf_bytes`); el DXF se busca
  en la carpeta de bloques por su nombre (si hay varios, el de la carpeta del paquete, como la nombra
  `BibliotecaBloques.nombre_carpeta`);
- pendiente (bloque o zona sin exportar): la entrada de la lista "dxf" del plano (`archivo`, `bytes`,
  `sha256`); el DXF es `archivo` (relativo a la carpeta del editor) o, si no está ahí, el de ese nombre
  en la carpeta de bloques.

La comparación, sin descargar nada que OneDrive tenga solo en la nube:

1. el tamaño (lo da el sistema sin abrir el archivo): si difiere, está **cambiado**;
2. si coincide y el archivo está en el disco, el SHA-256 (con caché por ruta, tamaño y fecha): si
   difiere, **cambiado**;
3. si el archivo está solo en la nube (atributos de Windows «recall on open / on data access» u
   «offline»), **no verificado**: abrirlo lo descargaría.

Copia bajada de SharePoint: «traer de SharePoint» dejaba el DXF en `<carpeta de bloques>/sharepoint/` y ahora en
la carpeta LOCAL del equipo (sharepoint_local.py); esa copia no cambia aunque cambie el original. Si el paquete salió de esa copia y la copia está igual, se comparan también
los DXF del mismo nombre (sin el « (2)» que agrega la descarga) de la carpeta de bloques que no son copias: si uno es
distinto, el detalle queda **cambiado**. Los homónimos de otras subcarpetas no se tocan (pueden ser otros
dibujos con el mismo nombre).

De SharePoint por Graph (F5, R1b-4): un DXF `sp:` (de la lista del plano, o el de un paquete cuyo SHA-256 es el de
una copia de la caché) se compara con lo que da Microsoft Graph HOY: su quickXorHash contra el que se guardó (el
del plano, o el que dio Graph al bajar esa copia), nunca uno calculado en este equipo; si Graph no lo da, tamaño
y fecha (`preparar_sharepoint.cambio`). Sin conexión: **no verificado**.

Igualar el tamaño no prueba que no cambió: por eso el SHA-256. La fecha de modificación no se guarda en
el plano (eso irá con el formato nuevo de F5): aquí solo sirve de llave de la caché.
"""

import hashlib
import json
import os
import re
import stat as stat_mod
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from componedor import preparar_sharepoint as ps
from componedor import sharepoint_local
from componedor.sharepoint_editor import SUBCARPETA as SUBCARPETA_SHAREPOINT

IGUAL, CAMBIADO, NO_VERIFICADO = "igual", "cambiado", "no_verificado"
# Atributos de un archivo de OneDrive (u otro proveedor de la nube) que no está en el disco.
_EN_LA_NUBE = (getattr(stat_mod, "FILE_ATTRIBUTE_OFFLINE", 0x1000)
               | getattr(stat_mod, "FILE_ATTRIBUTE_RECALL_ON_OPEN", 0x40000)
               | getattr(stat_mod, "FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS", 0x400000))
_SHA = set("0123456789abcdef")
_NUMERADO = re.compile(r" \(\d+\)$")  # «P (2).dxf»: la descarga no pisa un archivo distinto (sharepoint_editor)


def solo_en_la_nube(estado: os.stat_result) -> bool:
    """¿El archivo está solo en la nube? (leer su contenido lo descargaría). Fuera de Windows: no."""
    return bool(getattr(estado, "st_file_attributes", 0) & _EN_LA_NUBE)


class Huellas:
    """SHA-256 de archivos, con caché por ruta, tamaño y fecha (no se vuelve a leer lo que no cambió)."""

    def __init__(self):
        self._guardadas: dict[Path, tuple[tuple[int, int], str]] = {}

    def sha256(self, ruta: Path, estado: os.stat_result | None = None) -> str:
        estado = estado or ruta.stat()
        firma = (estado.st_size, estado.st_mtime_ns)
        guardada = self._guardadas.get(ruta)
        if guardada is None or guardada[0] != firma:
            with ruta.open("rb") as f:
                guardada = (firma, hashlib.file_digest(f, "sha256").hexdigest())
            self._guardadas[ruta] = guardada
        return guardada[1]


@dataclass
class Origen:
    """Un DXF del que salieron detalles: lo que se sabía de él al exportar (o al agregarlo)."""
    nombre: str
    sha256: str
    bytes: int | None
    archivo: Path | None = None  # donde dice el plano (solo los pendientes)
    carpeta_paquete: str | None = None  # la carpeta del paquete (para elegir entre homónimos)
    detalles: list[dict] = field(default_factory=list)  # [{hoja, nombre_hoja, id}]
    sin_verificar: str | None = None  # por qué no se puede ni empezar (p. ej. el paquete está en la nube)
    solo_nombre: bool = False  # el plano lo guardó solo por su nombre (bajado de SharePoint a este equipo)
    sp: dict | None = None  # de SharePoint por Graph: {drive, item, quickxor, bytes, modificado} (R1b-4)


def comparar(ruta: Path, bytes_esperado: int | None, sha_esperado: str,
             huella: Callable[[Path, os.stat_result], str]) -> tuple[str, str | None]:
    """(estado, motivo) de un archivo que existe, contra lo guardado."""
    try:
        estado = ruta.stat()
    except OSError as e:
        return NO_VERIFICADO, f"no se pudo leer «{ruta.name}» ({e.strerror or e})"
    if bytes_esperado is not None and estado.st_size != bytes_esperado:
        return CAMBIADO, f"el tamaño cambió ({bytes_esperado} → {estado.st_size} bytes)"
    if solo_en_la_nube(estado):
        return NO_VERIFICADO, (f"«{ruta.name}» está solo en la nube (OneDrive): no se descargó para "
                               "revisarlo")
    try:
        sha = huella(ruta, estado)
    except OSError as e:
        return NO_VERIFICADO, f"no se pudo leer «{ruta.name}» ({e.strerror or e})"
    if sha != sha_esperado:
        return CAMBIADO, "el contenido cambió (el SHA-256 es otro)"
    return IGUAL, None


def _hojas(datos: dict) -> list[tuple[int, str | None, dict]]:
    hojas = datos.get("hojas")
    if isinstance(hojas, list):
        return [(i, h.get("nombre") if isinstance(h.get("nombre"), str) else None, h)
                for i, h in enumerate(hojas) if isinstance(h, dict)]
    return [(0, None, datos)]


def _es_sha(valor) -> bool:
    return isinstance(valor, str) and len(valor) == 64 and set(valor) <= _SHA


NUBE = "nube"


def _leer_manifiesto(ruta: Path) -> dict | str | None:
    """El manifiesto; NUBE si está solo en la nube (no se descarga); None si no está o no se lee."""
    try:
        if not ruta.is_file():
            return None
        if solo_en_la_nube(ruta.stat()):
            return NUBE
        datos = json.loads(ruta.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return datos if isinstance(datos, dict) else None


def _texto(v) -> str | None:
    return v if isinstance(v, str) and v else None


def origenes(datos: dict, carpeta_editor: Path, cache_por_sha: Callable[[str], dict | None] | None = None
             ) -> list[Origen]:
    """Los DXF de donde salieron los detalles del plano (exportados y pendientes), cada uno con sus
    detalles. Las rutas del plano son relativas a la carpeta del editor. `cache_por_sha`: la entrada de la
    caché de SharePoint con ese SHA-256 (un paquete que salió de una copia de SharePoint)."""
    por_clave: dict[tuple, Origen] = {}
    lista_dxf = {d["id"]: d for d in datos.get("dxf", []) if isinstance(d, dict) and isinstance(d.get("id"), str)} \
        if isinstance(datos.get("dxf"), list) else {}
    # Los de SharePoint de la lista, por su SHA-256: a ellos van también sus detalles ya exportados.
    sp_por_sha = {d["sha256"]: d for d in lista_dxf.values() if _es_sha(d.get("sha256"))
                  and isinstance(d.get("archivo"), str) and d["archivo"].startswith("sp:")
                  and _texto(d.get("item")) and _texto(d.get("drive"))}

    def de_sharepoint(nombre, sha, sp, hoja, nombre_hoja, id_detalle):
        anotar(("sp", sp["drive"], sp["item"]), lambda: Origen(nombre, sha, sp.get("bytes"), sp=sp),
               hoja, nombre_hoja, id_detalle)

    def sp_de_lista(d) -> dict:
        tam = d.get("bytes") if isinstance(d.get("bytes"), int) and not isinstance(d.get("bytes"), bool) else None
        return {"drive": d["drive"], "item": d["item"], "quickxor": _texto(d.get("quickxor")), "bytes": tam,
                "modificado": _texto(d.get("modificado"))}

    def anotar(clave, crear, hoja, nombre_hoja, id_detalle):
        origen = por_clave.get(clave)
        if origen is None:
            origen = por_clave[clave] = crear()
        origen.detalles.append({"hoja": hoja, "nombre_hoja": nombre_hoja, "id": id_detalle})

    def de_la_lista(id_dxf, hoja, nombre_hoja, id_detalle):
        d = lista_dxf.get(id_dxf)
        if d is None or not _es_sha(d.get("sha256")) or not isinstance(d.get("archivo"), str):
            return
        if d["archivo"].startswith("sp:"):  # de SharePoint (versión 12): se revisa con Graph (F5, R1b-4)
            if _texto(d.get("drive")) and _texto(d.get("item")):
                de_sharepoint(Path(d["archivo"]).name, d["sha256"], sp_de_lista(d), hoja, nombre_hoja, id_detalle)
            return
        tam = d.get("bytes") if isinstance(d.get("bytes"), int) and not isinstance(d.get("bytes"), bool) else None
        anotar(("lista", d["sha256"], d["archivo"]),
               lambda: Origen(Path(d["archivo"].replace("\\", "/")).name, d["sha256"], tam,
                              archivo=carpeta_editor / d["archivo"],
                              solo_nombre=sharepoint_local.solo_nombre(d["archivo"])), hoja, nombre_hoja, id_detalle)

    for i, nombre_hoja, hoja in _hojas(datos):
        exportados = set()  # id de los detalles exportados de esta hoja
        for det in hoja.get("detalles", []) if isinstance(hoja.get("detalles"), list) else []:
            if not isinstance(det, dict) or not isinstance(det.get("id"), str):
                continue
            if isinstance(det.get("manifiesto"), str):
                exportados.add(det["id"])
                ruta = carpeta_editor / det["manifiesto"]
                m = _leer_manifiesto(ruta)
                if m == NUBE:
                    anotar(("nube", str(ruta)),
                           lambda r=ruta: Origen(f"paquete «{r.name}»", "", None, sin_verificar=(
                               f"su paquete («{r.name}») está solo en la nube (OneDrive): no se descargó "
                               "para saber de qué DXF salió")), i, nombre_hoja, det["id"])
                    continue
                fuente = m.get("source") if isinstance(m, dict) else None
                if not isinstance(fuente, dict) or not _es_sha(fuente.get("dxf_sha256")) \
                        or not isinstance(fuente.get("dxf_name"), str):
                    continue  # paquete viejo o sin datos de su DXF: no hay contra qué comparar
                tam = fuente.get("dxf_bytes")
                tam = tam if isinstance(tam, int) and not isinstance(tam, bool) else None
                sha = fuente["dxf_sha256"]
                if sha in sp_por_sha:  # salió de un DXF de SharePoint del plano
                    de_sharepoint(fuente["dxf_name"], sha, sp_de_lista(sp_por_sha[sha]), i, nombre_hoja, det["id"])
                    continue
                e = cache_por_sha(sha) if cache_por_sha else None
                if e and _texto(e.get("drive")) and _texto(e.get("item")):  # de una copia de la caché
                    de_sharepoint(fuente["dxf_name"], sha, {
                        "drive": e["drive"], "item": e["item"], "quickxor": _texto(e.get("quickxor")),
                        "bytes": e.get("bytes"), "modificado": _texto(e.get("modificado"))},
                        i, nombre_hoja, det["id"])
                    continue
                carpeta = ruta.parent.name
                anotar(("paquete", fuente["dxf_sha256"], fuente["dxf_name"].lower(), carpeta),
                       lambda f=fuente, t=tam, c=carpeta: Origen(f["dxf_name"], f["dxf_sha256"], t,
                                                                carpeta_paquete=c),
                       i, nombre_hoja, det["id"])
            elif isinstance(det.get("origen"), dict):  # bloque pendiente (versión 3)
                de_la_lista(det["origen"].get("dxf"), i, nombre_hoja, det["id"])
        # Zonas del proyecto (v8+). Una zona ya exportada sigue aquí como borrador (para volver a exportarla):
        # entonces manda su manifiesto, de arriba, y no se cuenta dos veces.
        for z in hoja.get("zonas", []) if isinstance(hoja.get("zonas"), list) else []:
            if isinstance(z, dict) and isinstance(z.get("nombre"), str) and z["nombre"] not in exportados:
                de_la_lista(z.get("dxf"), i, nombre_hoja, z["nombre"])
    if not isinstance(datos.get("hojas"), list):  # plano de una hoja (v6): las zonas van en "dxf"
        for d in lista_dxf.values():
            for z in d.get("zonas", []) if isinstance(d.get("zonas"), list) else []:
                if isinstance(z, dict) and isinstance(z.get("nombre"), str):
                    de_la_lista(d["id"], 0, None, z["nombre"])
    return list(por_clave.values())


class RevisorDxf:
    """Revisa los DXF de un plano. `carpeta_bloques`: la de «Agregar bloque» (o None);
    `nombre_carpeta`: el de BibliotecaBloques (la carpeta de paquetes de un DXF)."""

    def __init__(self, carpeta_editor: Path, carpeta_bloques: Path | None = None,
                 nombre_carpeta: Callable[[Path], str] | None = None, huellas: Huellas | None = None,
                 carpeta_local: Path | None = None, cache=None,
                 fichas_sp: Callable[[list[tuple[str, str]]], dict] | None = None):
        """`carpeta_local`: la de lo bajado de SharePoint en este equipo (sharepoint_local.py). `cache` (la de
        SharePoint) y `fichas_sp` (SharePointEditor.fichas_para_revisar): para los DXF `sp:` (R1b-4)."""
        self.carpeta_editor = Path(carpeta_editor)
        self.carpeta_bloques = Path(carpeta_bloques) if carpeta_bloques else None
        self.nombre_carpeta = nombre_carpeta
        self.huellas = huellas or Huellas()
        self.carpeta_local = Path(carpeta_local) if carpeta_local else None
        self.cache = cache
        self.fichas_sp = fichas_sp

    def _ubicar(self, origen: Origen, en_bloques: dict[str, list[Path]]) -> Path | None:
        if origen.archivo is not None and origen.archivo.is_file():
            return origen.archivo
        candidatos = en_bloques.get(origen.nombre.lower(), [])
        # Primero los de la carpeta local de SharePoint (lo bajado más reciente): un nombre solo en el plano
        # viene de ahí, y su paquete (sharepoint__<nombre>) se llama igual que el de la copia vieja.
        locales = [c for c in candidatos if sharepoint_local.dentro(c, self.carpeta_local)]
        if origen.solo_nombre and len(locales) == 1:
            return locales[0]
        candidatos = locales + [c for c in candidatos if c not in locales]
        if origen.carpeta_paquete and self.nombre_carpeta:
            for c in candidatos:
                try:
                    if self.nombre_carpeta(c) == origen.carpeta_paquete:
                        return c
                except ValueError:
                    continue
        return candidatos[0] if len(candidatos) == 1 else None

    def _fichas(self, de_sp: list[Origen]) -> dict:
        if not de_sp:
            return {}
        if self.fichas_sp is None:
            return {}
        return self.fichas_sp([(o.sp["drive"], o.sp["item"]) for o in de_sp])

    @staticmethod
    def _comparar_sp(origen: Origen, fichas: dict) -> tuple[str, str | None]:
        f = fichas.get((origen.sp["drive"], origen.sp["item"]))
        if f is None:
            return NO_VERIFICADO, f"«{origen.nombre}» es de SharePoint y este editor no puede consultarlo"
        if isinstance(f, str):
            return NO_VERIFICADO, f"no se pudo revisar «{origen.nombre}» en SharePoint: {f}"
        cambiado, motivo = ps.cambio(origen.sp.get("quickxor"), origen.sp.get("bytes"), origen.sp.get("modificado"), f)
        if cambiado is None:
            return NO_VERIFICADO, f"«{origen.nombre}»: {motivo}"
        return (CAMBIADO, motivo) if cambiado else (IGUAL, None)

    def _es_copia_sharepoint(self, ruta: Path) -> bool:
        """¿Es una copia bajada de SharePoint: la de antes (`<carpeta de bloques>/sharepoint/<archivo>`) o una
        de la carpeta local del equipo?"""
        if sharepoint_local.dentro(ruta, self.carpeta_local):
            return True
        if self.carpeta_bloques is None:
            return False
        carpeta = ruta.resolve().parent
        return carpeta.name.lower() == SUBCARPETA_SHAREPOINT and carpeta.parent == self.carpeta_bloques.resolve()

    def _donde(self, ruta: Path) -> str:
        """Cómo se nombra un DXF en los avisos: relativo a la carpeta de bloques, o «P.dxf (carpeta local de
        este equipo)» (sin la ruta local, que lleva al usuario de Windows)."""
        if self.carpeta_bloques is not None and sharepoint_local.dentro(ruta, self.carpeta_bloques):
            return str(Path(ruta).resolve().relative_to(self.carpeta_bloques.resolve()))
        return f"{Path(ruta).name} (carpeta local de este equipo)"

    def _comparar_originales(self, copia: Path, origen: Origen, en_bloques: dict[str, list[Path]]) -> tuple:
        """La copia de SharePoint no cambió: ¿y el DXF del mismo nombre fuera de `sharepoint/`? Cambiado si
        alguno es distinto; no verificado si alguno está solo en la nube; si no, igual."""
        base = _NUMERADO.sub("", copia.stem) + copia.suffix
        otros = [r for r in en_bloques.get(base.lower(), []) if not self._es_copia_sharepoint(r)]
        sin_verificar = None
        rel = self._donde
        for otro in otros:
            estado, motivo = comparar(otro, origen.bytes, origen.sha256, self.huellas.sha256)
            if estado == CAMBIADO:
                return CAMBIADO, (f"se exportó de la copia bajada de SharePoint («{rel(copia)}»), que no cambió; "
                                  f"«{rel(otro)}» de la carpeta de bloques es distinto")
            if estado == NO_VERIFICADO and sin_verificar is None:
                sin_verificar = (f"se exportó de la copia bajada de SharePoint («{rel(copia)}»), que no cambió; "
                                 f"no se pudo comparar «{rel(otro)}» de la carpeta de bloques: {motivo}")
        return (NO_VERIFICADO, sin_verificar) if sin_verificar else (IGUAL, None)

    def _en_bloques(self) -> dict[str, list[Path]]:
        """Los DXF de la carpeta de bloques por nombre (solo nombres y atributos: no se descarga nada)."""
        hallados: dict[str, list[Path]] = {}
        for carpeta in (self.carpeta_bloques, self.carpeta_local):  # la de bloques primero; luego la local
            if carpeta is None or not carpeta.is_dir():
                continue
            for ruta in sorted(carpeta.rglob("*")):
                if ruta.suffix.lower() == ".dxf" and ruta.is_file():
                    hallados.setdefault(ruta.name.lower(), []).append(ruta)
        return hallados

    def revisar(self, datos: dict) -> list[dict]:
        """[{dxf, estado, motivo, detalles: [{hoja, nombre_hoja, id}]}] de los DXF que cambiaron o que no
        se pudieron verificar (los iguales no van)."""
        en_bloques = None
        salida = []
        lista = origenes(datos, self.carpeta_editor, self.cache.por_sha256 if self.cache is not None else None)
        fichas = self._fichas([o for o in lista if o.sp])
        for origen in lista:
            if origen.sp:
                estado, motivo = self._comparar_sp(origen, fichas)
                if estado != IGUAL:
                    salida.append({"dxf": origen.nombre, "estado": estado, "motivo": motivo,
                                   "detalles": origen.detalles})
                continue
            if origen.sin_verificar:
                salida.append({"dxf": origen.nombre, "estado": NO_VERIFICADO, "motivo": origen.sin_verificar,
                               "detalles": origen.detalles})
                continue
            if origen.archivo is None or not origen.archivo.is_file():
                en_bloques = self._en_bloques() if en_bloques is None else en_bloques
            ruta = self._ubicar(origen, en_bloques or {})
            if ruta is None and origen.solo_nombre:
                estado, motivo = NO_VERIFICADO, sharepoint_local.no_esta(origen.nombre, punto=False)
            elif ruta is None:
                estado, motivo = NO_VERIFICADO, (f"no se encontró «{origen.nombre}» (ni donde dice el plano ni "
                                                 "en la carpeta de bloques)")
            else:
                estado, motivo = comparar(ruta, origen.bytes, origen.sha256, self.huellas.sha256)
                if estado == IGUAL and self._es_copia_sharepoint(ruta):
                    en_bloques = self._en_bloques() if en_bloques is None else en_bloques
                    estado, motivo = self._comparar_originales(ruta.resolve(), origen, en_bloques)
            if estado != IGUAL:
                salida.append({"dxf": origen.nombre, "estado": estado, "motivo": motivo,
                               "detalles": origen.detalles})
        return salida
