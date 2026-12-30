"""«revisar-instalacion»: qué le falta a este equipo para abrir el editor y componer (solo lee).

Lo llama `Abrir editor.bat` antes de generar el editor. Cada línea es OK, AVISO (algo no va a
funcionar, pero el editor abre) o FALTA. Una FALTA que `bloquea` para el .bat (el editor no puede
abrir); la del Exportador Vectorial (F4: no está en el Python del Componedor o no es la versión fijada
en pyproject.toml) NO: el editor abre siempre y lo dice al exportar o al componer. Nunca crea, copia ni
borra nada: dice qué poner y dónde, porque lo que falta suele ser un archivo de ERCO que no va en git.
"""

import importlib.util
import json
import sys
from dataclasses import dataclass
from pathlib import Path

from componedor import exportador_instalado
from componedor.biblioteca_simbolos import ruta_pdf_simbolo
from componedor.configuracion import (
    ConfigInvalida,
    leer_config_editor,
    leer_config_exportador,
    leer_config_tablas,
    ruta_local,
)
from componedor.ctb_exportador import falta_ctb
from componedor.formato import FormatoInvalido, PlantillaNoEncontrada, cargar_formato
from componedor.trabajador import TrabajadorNoDisponible, resolver_comando

OK, AVISO, FALTA = "OK", "AVISO", "FALTA"
LEEME = "README.md"


@dataclass(frozen=True)
class Linea:
    nivel: str
    texto: str
    bloquea: bool = True  # una FALTA que no deja abrir el editor (la del Exportador, no)


def _rel(ruta: Path, base: Path) -> str:
    try:
        return str(ruta.resolve().relative_to(base.resolve()))
    except ValueError:
        return str(ruta)


def revisar(config: Path | str) -> list[Linea]:
    config = Path(config)
    base = config.parent
    lineas: list[Linea] = []

    def anotar(nivel: str, texto: str, bloquea: bool = True) -> None:
        lineas.append(Linea(nivel, texto, bloquea))

    def leeme(carpeta: Path) -> str:
        return f" Vea {_rel(carpeta / LEEME, base)}." if (carpeta / LEEME).is_file() else ""

    local = ruta_local(config)
    try:
        editor = leer_config_editor(config, verificar_rutas=False)
    except ConfigInvalida as e:
        anotar(FALTA, f"Configuración: {e}")
        return lineas
    anotar(OK, f"Configuración: {config.name}" + (f" y {local.name} (ajustes de este equipo)"
                                                  if local.is_file() else ""))

    # Lo que el editor exige: el formato con su plantilla y las carpetas de componedor.json.
    if not editor.formato.is_file():
        anotar(FALTA, f"Formato de la hoja: no existe {_rel(editor.formato, base)}.")
    else:
        try:
            formato = cargar_formato(editor.formato)
            anotar(OK, f"Formato y plantilla del rótulo: {_rel(editor.formato, base)}")
        except PlantillaNoEncontrada:
            plantilla = _plantilla_declarada(editor.formato)
            anotar(FALTA, f"Plantilla del rótulo: falta {_rel(plantilla, base)}. Viene en git: "
                          f"actualice el repositorio (git pull) o cópiela ahí." + leeme(plantilla.parent))
            formato = cargar_formato(editor.formato, usar_plantilla=False)
        except FormatoInvalido as e:
            anotar(FALTA, f"Formato de la hoja: {e}")
            formato = None
        if formato is not None and formato.rotulo is not None:
            if formato.rotulo.fuente is not None and not Path(formato.rotulo.fuente).is_file():
                anotar(AVISO, f"Fuente del rótulo: no está {formato.rotulo.fuente}. El editor abre, pero "
                              f"no mide los textos y componer no escribe el rótulo.")
    carpetas = [("Paquetes del exportador (editor.paquetes)", editor.paquetes),
                ("Notas típicas (editor.notas)", editor.notas),
                ("Personas y firmas (editor.firmas)", editor.firmas),
                ("Símbolos de convenciones (carpeta_simbolos)", editor.simbolos)]
    for nombre, carpeta in carpetas:
        if carpeta is None:
            continue
        if carpeta.is_dir():
            anotar(OK, f"{nombre}: {_rel(carpeta, base)}")
        else:
            anotar(FALTA, f"{nombre}: no existe la carpeta {_rel(carpeta, base)}. Créela (en git viene "
                          f"con su {LEEME}).")
    if editor.simbolos is not None and (editor.simbolos / "indice.json").is_file():
        _biblioteca(editor.simbolos, base, anotar, leeme)

    # Lo opcional: sin esto el editor abre, pero falta una función.
    if editor.carpeta_tablas is not None:
        if editor.carpeta_tablas.is_dir():
            anotar(OK, f"Tablas de Excel (carpeta_tablas): {_rel(editor.carpeta_tablas, base)}")
        else:
            anotar(AVISO, f"Tablas de Excel: no existe la carpeta {_rel(editor.carpeta_tablas, base)}: no habrá "
                          f"«Agregar tabla». Créela (en git viene con su {LEEME}).")
        try:
            faltan = [str(r) for _, r in leer_config_tablas(config).fuentes if not r.is_file()]
        except ConfigInvalida as e:
            faltan = []
            anotar(AVISO, f"Tablas de Excel: {e}")
        if faltan:
            anotar(AVISO, f"Letra de las tablas: falta {', '.join(faltan)} (Arial Narrow, viene con Office). Sin ella "
                          f"no se pueden poner tablas; indique otra en componedor.json (tablas.fuentes).")

    for libreria in ("msal", "truststore"):
        if importlib.util.find_spec(libreria) is None:
            anotar(AVISO, f"{libreria} no está instalado: no hay «Abrir» ni «Guardar» en SharePoint. "
                          "Instálelo con: pip install -e .")
    if importlib.util.find_spec("comtypes") is None:
        anotar(AVISO, "comtypes no está instalado: no se pueden poner tablas de Excel con imágenes o dibujos. "
                      "Instálelo con: pip install -e .")
    if importlib.util.find_spec("rasterio") is None:
        anotar(AVISO, "rasterio no está instalado: no hay ortofoto de fondo. Instálelo con: "
                      "pip install -e .")
    try:
        exportador = leer_config_exportador(config)
    except ConfigInvalida as e:
        anotar(AVISO, f"Exportador: {e}")
        exportador = None
    fijada = exportador_instalado.version_fijada()
    instalada = exportador_instalado.version_instalada()
    # OK solo si el Exportador está y es la versión fijada; si no, aviso (la línea «Exportador» dice qué hacer).
    anotar(OK if instalada and (fijada is None or instalada == fijada) else AVISO, f"Versiones: Componedor {exportador_instalado.version_componedor() or '(desconocida)'} · "
               f"Exportador Vectorial {instalada or '(no instalado)'} en este "
               f"Python (fijada en pyproject.toml: {fijada or '(sin fijar)'})")
    if exportador is None:
        anotar(AVISO, "Exportador: componedor.json no tiene la sección «exportador»: sin «Agregar "
                      "bloque» ni «Exportar».")
    elif exportador_instalado.es_interno(exportador.comando):
        motivo = exportador_instalado.motivo_no_disponible()
        if motivo:
            anotar(FALTA, f"Exportador: {motivo} El editor abre igual, pero sin él no se puede exportar "
                          f"ni componer planos con bloques sin exportar.", bloquea=False)
        else:
            anotar(OK, f"Exportador Vectorial {exportador_instalado.version_instalada()} en este Python "
                       f"({sys.executable})")
            _estilo_impresion(exportador, base, anotar)
    else:
        try:
            programa = resolver_comando(exportador.comando)[0]
            anotar(AVISO, f"Exportador: se usa otro, {programa} (exportador.comando), no el del "
                          f"Componedor; su versión no se revisa. Para usar el del Componedor, quite esa clave.")
        except TrabajadorNoDisponible:
            # Sin Exportador no se exporta: la CTB no hace falta todavía.
            anotar(AVISO, _sin_exportador(exportador.comando[0], local))
        else:
            _estilo_impresion(exportador, base, anotar)
    return lineas


def _estilo_impresion(exportador, base: Path, anotar) -> None:
    """La tabla de impresión (CTB) por defecto: si falta, el editor no se abre (FALTA)."""
    if exportador.estilo_impresion is None:
        anotar(OK, "Estilo de impresión: sin CTB (exportador.estilo_impresion: null)")
        return
    falta = falta_ctb(exportador.carpeta_ctb, exportador.estilo_impresion)
    if falta:
        anotar(FALTA, f"Estilo de impresión: {falta}")
    else:
        anotar(OK, f"Estilo de impresión: {exportador.estilo_impresion} en "
                   f"{_rel(exportador.carpeta_ctb, base)}")


def _parece_ruta(programa: str) -> bool:
    return "/" in programa or "\\" in programa or programa.lower().endswith(".exe")


def _encontrados(base: Path) -> list[Path]:
    """El cde-exporter.exe de las carpetas vecinas (donde se suele clonar el exportador)."""
    try:
        vecinas = sorted(d for d in base.resolve().parent.iterdir() if d.is_dir())[:200]
    except OSError:
        return []
    return [d / ".venv" / "Scripts" / "cde-exporter.exe" for d in vecinas
            if (d / ".venv" / "Scripts" / "cde-exporter.exe").is_file()]


def _sin_exportador(programa: str, local: Path) -> str:
    """El aviso de «no se encontró el exportador», con los pasos para conectarlo."""
    if _parece_ruta(programa):
        que = f"no existe «{programa}», la ruta configurada (exportador.comando)."
    else:
        que = f"no se encontró «{programa}» (no está en el PATH de Windows)."
    hallados = _encontrados(local.parent)
    if hallados:
        exe = hallados[0]
        paso1 = (f"1. Lo encontré en {exe}"
                 + (f" (y en {len(hallados) - 1} carpeta(s) más)" if len(hallados) > 1 else "") + ".")
    else:
        exe = Path("C:/ERCO/CDE_Extractor/.venv/Scripts/cde-exporter.exe")
        paso1 = ("1. Busque cde-exporter.exe: está en la carpeta del exportador, en .venv\\Scripts\\ "
                 "(por ejemplo C:\\ERCO\\CDE_Extractor\\.venv\\Scripts\\cde-exporter.exe). Si no está, "
                 "instale el exportador (docs/desarrollo.md del repositorio, punto 3).")
    contenido = {"comando": exe.as_posix()}
    return (f"Exportador: {que} Sin él no hay «Agregar bloque» ni «Exportar»; el resto del editor "
            f"funciona. Para conectarlo:\n"
            f"{paso1}\n"
            f"2. Cree (o abra) {local} y ponga (con / en las rutas; es de este equipo y no va a git):\n"
            f"   {json.dumps({'exportador': contenido}, ensure_ascii=False)}\n"
            f"3. Vuelva a abrir el editor con «Abrir editor.bat»: esta línea debe decir OK.")


def _plantilla_declarada(ruta_formato: Path) -> Path:
    datos = json.loads(ruta_formato.read_text(encoding="utf-8-sig"))
    return (ruta_formato.parent / datos["plantilla"]).resolve()


def _biblioteca(carpeta: Path, base: Path, anotar, leeme) -> None:
    indice = carpeta / "indice.json"
    try:
        datos = json.loads(indice.read_text(encoding="utf-8-sig"))
        ids = [s["id"] for s in datos.get("simbolos", []) if isinstance(s, dict) and isinstance(s.get("id"), str)]
    except (OSError, ValueError, AttributeError):
        anotar(AVISO, f"Símbolos: no se puede leer {_rel(indice, base)}.")
        return
    faltan = [i for i in ids if not ruta_pdf_simbolo(indice, i).is_file()]
    if not faltan:
        anotar(OK, f"Biblioteca de símbolos: {len(ids)} de {len(ids)}")
        return
    destino = ruta_pdf_simbolo(indice, faltan[0]).parent
    anotar(AVISO, f"Biblioteca de símbolos: faltan {len(faltan)} de {len(ids)} PDF en "
                  f"{_rel(destino, base)} (son de ERCO). Las líneas y rellenos funcionan; esos "
                  f"símbolos no." + leeme(destino))


def texto(lineas: list[Linea], config: Path) -> str:
    salida = [f"Revisión de la instalación ({config.name}):"]
    for x in lineas:
        primera, *resto = x.texto.split("\n")
        salida.append(f"  {x.nivel:<6} {primera}")
        salida += [f"         {r}" for r in resto]
    faltan = sum(x.nivel == FALTA and x.bloquea for x in lineas)
    sin_bloquear = sum(x.nivel == FALTA and not x.bloquea for x in lineas)
    avisos = sum(x.nivel == AVISO for x in lineas)
    if faltan:
        salida.append(f"Falta{'n' if faltan > 1 else ''} {faltan} cosa{'s' if faltan > 1 else ''}: el "
                      f"editor no puede abrir hasta resolverl{'as' if faltan > 1 else 'a'}.")
    elif sin_bloquear:
        salida.append("El editor abre, pero falta el Exportador Vectorial (vea FALTA arriba): sin él no se "
                      "puede exportar ni componer planos con bloques sin exportar.")
    elif avisos:
        salida.append(f"Todo listo para abrir el editor, con {avisos} aviso{'s' if avisos > 1 else ''}.")
    else:
        salida.append("Todo listo.")
    return "\n".join(salida)


def hay_faltas(lineas: list[Linea]) -> bool:
    """¿Alguna FALTA que no deja abrir el editor? (La del Exportador no cuenta: el editor abre igual.)"""
    return any(x.nivel == FALTA and x.bloquea for x in lineas)
