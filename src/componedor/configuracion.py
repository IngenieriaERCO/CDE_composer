"""Archivo de configuración `componedor.json`: generar siempre el mismo editor y componer
siempre con el mismo formato, sin escribir rutas en la línea de comandos.

Esquema (versión 1):

    {
      "version": 1,
      "formato": "formatos/A1_ERCO.json",      (obligatorio: el de la hoja, para los dos)
      "carpeta_simbolos": "simbolos",          (opcional: carpeta de la biblioteca de símbolos
                                                de convenciones, con su indice.json y
                                                biblioteca/<id>.pdf; para los dos. Sin ella,
                                                la del formato)
      "margen_detalle_mm": 1,                  (opcional: borde blanco que se deja alrededor
                                                del dibujo de cada detalle en la hoja, de 0 a
                                                50 mm; la página del paquete se recorta a su
                                                dibujo más esto. Para los dos; 1. Un detalle
                                                puede llevar otro en el plano.json)
      "carpeta_bloques": "data/input/bloques", (opcional: un DXF por bloque, «Agregar bloque»;
                                                se crea al usarla)
      "carpeta_tablas": "data/input/tablas",   (opcional: los Excel de «Agregar tabla»; el cuadro no
                                                ofrece los que empiezan por «000_»)
      "tablas": {"separador_decimal": ",",     (opcional: cómo se escriben los números de las tablas
                 "separador_miles": ".",        y su letra, Arial Narrow; normal, negrita, cursiva
                 "fuentes": {"normal": "C:/Windows/Fonts/ARIALN.TTF", ...}}   y negrita_cursiva)
      "titulos": {"correcciones":              (opcional: palabras que se corrigen en el nombre
                  {"CIMENTACION": "CIMENTACIÓN"}}  que se propone a cada cuadro de título)
      "modelspace": false,                     (opcional: false apaga «Cargar DXF» en la barra
                                                y la lista de bloques del DXF; true)
      "editor": {
        "paquetes": "data/input",              (obligatorio: carpeta con los paquetes)
        "salida":   "editor",                  (obligatorio: carpeta del editor; se crea)
        "notas":    "notas",                   (opcional: catálogo de notas típicas)
        "firmas":   "firmas",                  (opcional: carpeta de firmas por persona)
        "proyecto": null                       (opcional: proyecto.json para prellenar)
      },
      "componer": {
        "resultados": "resultados"             (obligatorio: carpeta de los PDF; se crea)
      },
      "exportador": {                          (opcional: «Cargar DXF» del editor con servidor)
        "comando": "C:/.../cde-exporter.exe",  (opcional, solo en componedor.local.json: otro
                                                Exportador, texto o lista [programa, args…]; sin
                                                la clave, el instalado en el mismo Python:
                                                python -P -m cde_exporter.cli, vendor/README.md)
        "trabajo": "data/cache_exportador",    (obligatorio: carpeta del trabajador; se crea)
        "margen_mm": 5,                        (opcional: margen de página al exportar; 5)
        "cache_previas_mb": 500,               (opcional: tope de la caché de vistas previas
                                                del trabajador, --preview-cache-mb; sin la
                                                clave, el del trabajador: 500)
        "paquetes": "data/input/dxf",          (opcional: dónde «Exportar» publica los
                                                paquetes, en <paquetes>/<dxf>/; ese valor)
        "para_borrar": "_para_borrar",         (opcional: adónde se MUEVEN los paquetes viejos
                                                que se reemplazan; ese valor)
        "anonimos_min_entidades": 100,         (opcional: los bloques anónimos *U que dibujan
                                                al menos esas entidades visibles se ofrecen
                                                en «Anónimos (opcionales)» de la carpeta; va
                                                en load como anonymous_min_entities; 100)
        "carpeta_ctb": "C:/ERCO/mis_ctb",      (opcional: carpeta de las tablas de estilos
                                                de impresión .ctb que ofrece el editor al
                                                exportar; sin ella, la del Exportador
                                                instalado, cde_exporter/cad/ctb, que trae
                                                CTB_ERCO_V2.ctb)
        "estilo_impresion": "CTB_ERCO_V2.ctb", (opcional: la tabla elegida al abrir el editor,
                                                por NOMBRE, de esa carpeta; sin la clave,
                                                CTB_ERCO_V2.ctb, la oficial de ERCO; null: sin
                                                CTB)
        "imprimir_transparencia": false        (opcional: con false no se dibujan los rellenos
                                                con transparencia del 80 % o más; true)
      },
      "ortofoto": {                            (opcional: la ortofoto de fondo en el PDF)
        "ppp": 300,                            (opcional: resolución con que se pone en el PDF,
                                                en píxeles por pulgada de papel; de 72 a 1200;
                                                300)
        "calidad_jpeg": 85,                    (opcional: calidad JPEG de 1 a 100; 85)
        "cuadricula_intervalo_m": 50           (opcional: intervalo de la cuadrícula de
                                                coordenadas, en m, si el plano no dice otro; 50)
      }
    }

Ajustes de UN equipo: `componedor.local.json`, al lado (fuera de git). Tiene la misma forma, solo
con lo que cambia en este equipo (p. ej. {"exportador": {"carpeta_ctb": "C:/ERCO/mis_ctb"}}), y se mezcla encima de componedor.json clave por clave. Sus rutas
relativas también se toman desde esa carpeta.

Cada comando lee solo su sección (`leer_config_editor`, `leer_config_componer`,
`leer_config_exportador`, `leer_config_ortofoto`) y el formato.
Las rutas relativas se toman desde la carpeta donde está el archivo de configuración (no desde
donde se ejecuta el comando), así los accesos directos funcionan desde cualquier lado. Una
opción opcional en null (o ausente) no se usa. A diferencia del manifiesto del exportador, aquí
una clave desconocida es error: el archivo lo escribe una persona y una clave mal escrita
(«nota» en vez de «notas») pasaría inadvertida. Se reportan todos los problemas juntos.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from componedor.ctb_exportador import CTB_POR_DEFECTO, carpeta_ctb_del_exportador
from componedor.estilos_impresion import nombre_valido
from componedor.exportador_instalado import comando_interno
from componedor.recorte_detalle import (
    MARGEN_MAXIMO_MM,
    MARGEN_POR_DEFECTO_MM,
    margen_valido,
)

VERSION = 1
CLAVES_GENERALES = ("version", "formato", "carpeta_simbolos", "margen_detalle_mm",
                    "carpeta_bloques", "carpeta_tablas", "tablas", "titulos", "modelspace",
                    "editor", "componer", "exportador", "ortofoto", "sharepoint")
# Por sección: (obligatorias, opcionales, {clave: "carpeta" | "archivo"} de las que deben existir).
SECCIONES = {
    "editor": (("paquetes", "salida"), ("notas", "firmas", "proyecto"),
               {"paquetes": "carpeta", "notas": "carpeta", "firmas": "carpeta",
                "proyecto": "archivo"}),
    "componer": (("resultados",), (), {}),
}


class ConfigInvalida(ValueError):
    """El archivo de configuración no se puede usar (mensaje en español para el usuario)."""


@dataclass(frozen=True)
class ConfigEditor:
    paquetes: Path
    formato: Path
    salida: Path
    notas: Path | None = None
    firmas: Path | None = None
    proyecto: Path | None = None
    simbolos: Path | None = None  # carpeta_simbolos (None: la biblioteca del formato)
    margen_detalle_mm: float = MARGEN_POR_DEFECTO_MM  # recorte de cada detalle en la hoja
    carpeta_bloques: Path | None = None  # «Agregar bloque»: un DXF por bloque (None: sin botón)
    modelspace: bool = True  # False: sin «Cargar DXF» en la barra ni la lista de bloques
    carpeta_tablas: Path | None = None  # «Agregar tabla»: los Excel (None: sin botón)


@dataclass(frozen=True)
class ConfigComponer:
    formato: Path
    resultados: Path
    simbolos: Path | None = None  # carpeta_simbolos (None: la biblioteca del formato)
    margen_detalle_mm: float = MARGEN_POR_DEFECTO_MM  # recorte de cada detalle en la hoja


@dataclass(frozen=True)
class ConfigExportador:
    """Cómo lanzar el trabajador del Exportador Vectorial (`cde-exporter worker`)."""
    comando: tuple[str, ...]  # programa y argumentos previos a "worker" (sin la clave: comando_interno())
    trabajo: Path  # carpeta del trabajador (--work-dir) y de los registros
    margen_mm: float = 5.0
    cache_previas_mb: int | None = None  # --preview-cache-mb; None: el del trabajador
    paquetes: Path | None = None  # «Exportar»: <paquetes>/<dxf>/ (None: no se puede exportar)
    para_borrar: Path | None = None  # adónde se mueven los paquetes viejos
    anonimos_min_entidades: int = 100  # load: anonymous_min_entities
    carpeta_ctb: Path | None = None  # tablas .ctb que ofrece el editor (sin la clave: las del Exportador)
    estilo_impresion: str | None = None  # la elegida (nombre); None: sin CTB. leer_config_exportador pone V2
    imprimir_transparencia: bool = True  # por defecto (print_transparency)

    def opciones_trabajador(self) -> tuple[str, ...]:
        """Lo que va después de `worker --work-dir <trabajo>`."""
        if self.cache_previas_mb is None:
            return ()
        return ("--preview-cache-mb", str(self.cache_previas_mb))


@dataclass(frozen=True)
class ConfigOrtofoto:
    """Cómo va la ortofoto en el PDF (la usa componer, etapa 2)."""
    ppp: int = 300
    calidad_jpeg: int = 85
    cuadricula_intervalo_m: float = 50.0


CLAVES_EXPORTADOR = ("comando", "trabajo", "margen_mm", "cache_previas_mb", "paquetes",
                     "para_borrar", "anonimos_min_entidades", "carpeta_ctb", "estilo_impresion",
                     "imprimir_transparencia")
PAQUETES_POR_DEFECTO = "data/input/dxf"
PARA_BORRAR_POR_DEFECTO = "_para_borrar"
MARGEN_MM_POR_DEFECTO = 5.0
ANONIMOS_MIN_POR_DEFECTO = 100
CLAVES_ORTOFOTO = ("ppp", "calidad_jpeg", "cuadricula_intervalo_m")
PPP_LIMITES = (72, 1200)


def leer_config_editor(ruta: Path | str, verificar_rutas: bool = True) -> ConfigEditor:
    """Formato y sección "editor", con las rutas resueltas. Con `verificar_rutas`, comprueba
    que formato y proyecto sean archivos y paquetes, notas y firmas, carpetas."""
    ruta = Path(ruta)
    seccion = _leer_seccion(ruta, "editor", verificar_rutas)
    datos, problemas = _leer_json(ruta), []
    # La carpeta de bloques no tiene que existir todavía: se crea al usarla.
    bloques = _ruta(datos.get("carpeta_bloques"), "carpeta_bloques", False, ruta.parent, problemas)
    tablas = _ruta(datos.get("carpeta_tablas"), "carpeta_tablas", False, ruta.parent, problemas)
    modelspace = datos.get("modelspace", True)
    if not isinstance(modelspace, bool):
        problemas.append("modelspace: se esperaba true o false.")
    if problemas:
        raise ConfigInvalida(f"El archivo de configuración '{ruta}' tiene "
                             f"{len(problemas)} problema(s):\n"
                             + "\n".join(f"- {p}" for p in problemas))
    return ConfigEditor(**seccion, carpeta_bloques=bloques, modelspace=modelspace, carpeta_tablas=tablas)


def leer_config_componer(ruta: Path | str, verificar_rutas: bool = True) -> ConfigComponer:
    """Formato y sección "componer" (la carpeta de resultados se crea si falta)."""
    return ConfigComponer(**_leer_seccion(ruta, "componer", verificar_rutas))


def leer_config_exportador(ruta: Path | str) -> ConfigExportador | None:
    """La sección "exportador", o None si el archivo no la tiene (el editor funciona igual,
    sin «Cargar DXF»). La carpeta de trabajo no tiene que existir: se crea al usarla."""
    ruta = Path(ruta)
    datos = _leer_json(ruta)
    seccion = datos.get("exportador")
    if seccion is None:
        return None
    problemas = []
    if not isinstance(seccion, dict):
        raise ConfigInvalida(f"'{ruta}': \"exportador\" debe ser un objeto con "
                             f"{', '.join(CLAVES_EXPORTADOR)}.")
    for clave in sorted(set(seccion) - set(CLAVES_EXPORTADOR)):
        problemas.append(f"exportador.{clave}: clave desconocida (se admiten "
                         f"{', '.join(CLAVES_EXPORTADOR)}).")
    comando = seccion.get("comando")
    if comando is None:  # el Exportador del mismo Python (F4: dependencia fija, pyproject.toml)
        comando = comando_interno()
    elif isinstance(comando, str) and comando.strip():
        comando = (comando,)
    elif (isinstance(comando, list) and comando
          and all(isinstance(c, str) and c.strip() for c in comando)):
        comando = tuple(comando)
    else:
        problemas.append("exportador.comando: se esperaba el comando (texto, p. ej. "
                         "\"cde-exporter\") o una lista de textos no vacíos.")
        comando = None
    trabajo = _ruta(seccion.get("trabajo"), "exportador.trabajo", True, ruta.parent, problemas)
    margen = seccion.get("margen_mm", MARGEN_MM_POR_DEFECTO)
    if isinstance(margen, bool) or not isinstance(margen, (int, float)) or not margen >= 0:
        problemas.append("exportador.margen_mm: se esperaba un número ≥ 0 (mm).")
    cache = seccion.get("cache_previas_mb")
    if cache is not None and (isinstance(cache, bool) or not isinstance(cache, int) or cache < 1):
        problemas.append("exportador.cache_previas_mb: se esperaba un entero ≥ 1 (MB) o null.")
    paquetes = _ruta(seccion.get("paquetes", PAQUETES_POR_DEFECTO), "exportador.paquetes", True,
                     ruta.parent, problemas)
    para_borrar = _ruta(seccion.get("para_borrar", PARA_BORRAR_POR_DEFECTO),
                        "exportador.para_borrar", True, ruta.parent, problemas)
    anonimos = seccion.get("anonimos_min_entidades", ANONIMOS_MIN_POR_DEFECTO)
    if isinstance(anonimos, bool) or not isinstance(anonimos, int) or anonimos < 1:
        problemas.append("exportador.anonimos_min_entidades: se esperaba un entero ≥ 1 (entidades "
                         "visibles que debe dibujar un bloque anónimo para ofrecerlo).")
    carpeta_ctb = _ruta(seccion.get("carpeta_ctb"), "exportador.carpeta_ctb", False, ruta.parent,
                        problemas)
    if seccion.get("carpeta_ctb") is None and comando:
        carpeta_ctb = carpeta_ctb_del_exportador(comando)  # la que trae el Exportador (V2)
    estilo = seccion.get("estilo_impresion", CTB_POR_DEFECTO)
    if estilo is not None and not nombre_valido(estilo):
        problemas.append("exportador.estilo_impresion: se esperaba el NOMBRE de una tabla .ctb "
                         f"(sin carpetas, p. ej. \"{CTB_POR_DEFECTO}\") o null (sin CTB).")
    transparencia = seccion.get("imprimir_transparencia", True)
    if not isinstance(transparencia, bool):
        problemas.append("exportador.imprimir_transparencia: se esperaba true o false.")
    if problemas:
        raise ConfigInvalida(f"El archivo de configuración '{ruta}' tiene "
                             f"{len(problemas)} problema(s):\n"
                             + "\n".join(f"- {p}" for p in problemas))
    return ConfigExportador(comando, trabajo, float(margen), cache, paquetes, para_borrar,
                            anonimos, carpeta_ctb, estilo, transparencia)


FUENTES_TABLAS = {"normal": "C:/Windows/Fonts/ARIALN.TTF", "negrita": "C:/Windows/Fonts/ARIALNB.TTF",
                  "cursiva": "C:/Windows/Fonts/ARIALNI.TTF", "negrita_cursiva": "C:/Windows/Fonts/ARIALNBI.TTF"}


@dataclass(frozen=True)
class ConfigTablas:
    """Cómo se escriben las tablas de Excel en el plano (la letra y los separadores)."""
    fuentes: tuple[tuple[str, Path], ...] = tuple((k, Path(v)) for k, v in FUENTES_TABLAS.items())
    separador_decimal: str = ","
    separador_miles: str = "."
    # Dónde buscar una tabla que el plano guardó solo con su nombre (bajada de SharePoint): la carpeta
    # de tablas de componedor.json (después se busca en la carpeta local, sharepoint_local.py).
    carpetas: tuple[Path, ...] = ()

    def fuente(self, estilo: str) -> Path:
        return dict(self.fuentes)[estilo]


def leer_config_tablas(ruta: Path | str | None) -> ConfigTablas:
    """La sección "tablas" (opcional: sin ella, Arial Narrow de Windows y «,» y «.»)."""
    if ruta is None:
        return ConfigTablas()
    ruta = Path(ruta)
    datos = _leer_json(ruta)
    seccion = datos.get("tablas")
    carpeta = datos.get("carpeta_tablas")
    carpetas = (ruta.parent / carpeta,) if isinstance(carpeta, str) and carpeta.strip() else ()
    if seccion is None:
        return ConfigTablas(carpetas=carpetas)
    problemas = []
    if not isinstance(seccion, dict):
        raise ConfigInvalida(f"'{ruta}': \"tablas\" debe ser un objeto con separador_decimal, "
                             f"separador_miles y fuentes.")
    for clave in sorted(set(seccion) - {"separador_decimal", "separador_miles", "fuentes"}):
        problemas.append(f"tablas.{clave}: clave desconocida (se admiten separador_decimal, "
                         f"separador_miles y fuentes).")
    decimal = seccion.get("separador_decimal", ",")
    miles = seccion.get("separador_miles", ".")
    for nombre, valor in (("separador_decimal", decimal), ("separador_miles", miles)):
        if not isinstance(valor, str) or len(valor) > 1:
            problemas.append(f"tablas.{nombre}: se esperaba un carácter (p. ej. \",\" o \".\") o \"\".")
    if isinstance(decimal, str) and decimal and decimal == miles:
        problemas.append("tablas: el separador decimal y el de miles no pueden ser el mismo.")
    fuentes = dict(FUENTES_TABLAS)
    dadas = seccion.get("fuentes", {})
    if not isinstance(dadas, dict):
        problemas.append("tablas.fuentes: se esperaba {\"normal\", \"negrita\", \"cursiva\", \"negrita_cursiva\"}.")
        dadas = {}
    for clave, valor in dadas.items():
        if clave not in FUENTES_TABLAS:
            problemas.append(f"tablas.fuentes.{clave}: clave desconocida (se admiten {', '.join(FUENTES_TABLAS)}).")
        elif not isinstance(valor, str) or not valor.strip():
            problemas.append(f"tablas.fuentes.{clave}: se esperaba la ruta de un .ttf.")
        else:
            fuentes[clave] = str(ruta.parent / valor)
    if problemas:
        raise ConfigInvalida(f"El archivo de configuración '{ruta}' tiene {len(problemas)} problema(s):\n"
                             + "\n".join(f"- {p}" for p in problemas))
    return ConfigTablas(tuple((k, Path(v)) for k, v in fuentes.items()), decimal, miles, carpetas)


def leer_config_titulos(ruta: Path | str | None) -> dict[str, str]:
    """Las correcciones de la sección "titulos" (palabra sin tilde → con tilde, en mayúsculas), que
    se aplican al nombre que se propone a un cuadro de título. Sin la sección: ninguna."""
    if ruta is None:
        return {}
    ruta = Path(ruta)
    seccion = _leer_json(ruta).get("titulos")
    if seccion is None:
        return {}
    problemas = []
    if not isinstance(seccion, dict):
        problemas.append("titulos: se esperaba {\"correcciones\": {\"CIMENTACION\": \"CIMENTACIÓN\", ...}}.")
        seccion = {}
    for clave in sorted(set(seccion) - {"correcciones"}):
        problemas.append(f"titulos.{clave}: clave desconocida (se admite correcciones).")
    correcciones = seccion.get("correcciones", {})
    if not isinstance(correcciones, dict):
        problemas.append("titulos.correcciones: se esperaba {\"PALABRA\": \"PALABRA CON TILDE\", ...}.")
        correcciones = {}
    for clave, valor in correcciones.items():
        if (not isinstance(valor, str) or not clave.strip() or not valor.strip()
                or len(clave.split()) != 1 or len(valor.split()) != 1):
            problemas.append(f"titulos.correcciones.{clave}: se esperaba una palabra (sin espacios) "
                             f"en cada lado.")
    if problemas:
        raise ConfigInvalida(f"El archivo de configuración '{ruta}' tiene {len(problemas)} problema(s):\n"
                             + "\n".join(f"- {p}" for p in problemas))
    return {k.strip().upper(): v.strip().upper() for k, v in correcciones.items()}


def leer_config_ortofoto(ruta: Path | str) -> ConfigOrtofoto:
    """La sección "ortofoto" (opcional: sin ella, 300 ppp y calidad JPEG 85)."""
    ruta = Path(ruta)
    seccion = _leer_json(ruta).get("ortofoto")
    if seccion is None:
        return ConfigOrtofoto()
    if not isinstance(seccion, dict):
        raise ConfigInvalida(f"'{ruta}': \"ortofoto\" debe ser un objeto con "
                             f"{', '.join(CLAVES_ORTOFOTO)}.")
    problemas = [f"ortofoto.{clave}: clave desconocida (se admiten "
                 f"{', '.join(CLAVES_ORTOFOTO)})." for clave in sorted(set(seccion) - set(CLAVES_ORTOFOTO))]
    ppp = seccion.get("ppp", ConfigOrtofoto.ppp)
    if (isinstance(ppp, bool) or not isinstance(ppp, int)
            or not PPP_LIMITES[0] <= ppp <= PPP_LIMITES[1]):
        problemas.append(f"ortofoto.ppp: se esperaba un entero de {PPP_LIMITES[0]} a "
                         f"{PPP_LIMITES[1]} (píxeles por pulgada de papel).")
    calidad = seccion.get("calidad_jpeg", ConfigOrtofoto.calidad_jpeg)
    if isinstance(calidad, bool) or not isinstance(calidad, int) or not 1 <= calidad <= 100:
        problemas.append("ortofoto.calidad_jpeg: se esperaba un entero de 1 a 100.")
    intervalo = seccion.get("cuadricula_intervalo_m", ConfigOrtofoto.cuadricula_intervalo_m)
    if (isinstance(intervalo, bool) or not isinstance(intervalo, (int, float))
            or not 0 < intervalo <= 100000):
        problemas.append("ortofoto.cuadricula_intervalo_m: se esperaba un número de m > 0.")
    if problemas:
        raise ConfigInvalida(f"El archivo de configuración '{ruta}' tiene "
                             f"{len(problemas)} problema(s):\n"
                             + "\n".join(f"- {p}" for p in problemas))
    return ConfigOrtofoto(ppp, calidad, float(intervalo))


def _texto_margen() -> str:
    return (f"margen_detalle_mm: se esperaba un número de 0 a {MARGEN_MAXIMO_MM:g} (mm de borde "
            f"blanco alrededor del dibujo de cada detalle).")


def _leer_seccion(ruta: Path | str, nombre: str, verificar_rutas: bool) -> dict:
    ruta = Path(ruta)
    datos = _leer_json(ruta)
    obligatorias, opcionales, tipos = SECCIONES[nombre]
    problemas = [f"{clave}: clave desconocida (se admiten {', '.join(CLAVES_GENERALES)})."
                 for clave in sorted(set(datos) - set(CLAVES_GENERALES))]
    base = ruta.parent
    rutas = {"formato": _ruta(datos.get("formato"), "formato", True, base, problemas),
             "simbolos": _ruta(datos.get("carpeta_simbolos"), "carpeta_simbolos", False, base,
                               problemas)}
    margen = datos.get("margen_detalle_mm", MARGEN_POR_DEFECTO_MM)
    if not margen_valido(margen):
        problemas.append(_texto_margen())
    else:
        rutas["margen_detalle_mm"] = float(margen)
    seccion = datos.get(nombre)
    if not isinstance(seccion, dict):
        problemas.append(f'falta la sección "{nombre}" (un objeto con '
                         f"{', '.join(obligatorias)}).")
        seccion = None
    else:
        for clave in sorted(set(seccion) - set(obligatorias) - set(opcionales)):
            problemas.append(f"{nombre}.{clave}: clave desconocida (se admiten "
                             f"{', '.join(obligatorias + opcionales)}).")
        for clave in obligatorias + opcionales:
            rutas[clave] = _ruta(seccion.get(clave), f"{nombre}.{clave}", clave in obligatorias,
                                 base, problemas)
    if verificar_rutas:
        for clave, tipo in {"formato": "archivo", "simbolos": "carpeta", **tipos}.items():
            r = rutas.get(clave)
            if r is None:
                continue
            if not (r.is_dir() if tipo == "carpeta" else r.is_file()):
                donde = {"formato": "formato", "simbolos": "carpeta_simbolos"}.get(
                    clave, f"{nombre}.{clave}")
                articulo = "la" if tipo == "carpeta" else "el"
                problemas.append(f"{donde}: no existe {articulo} {tipo} '{r}'.")
    if problemas:
        raise ConfigInvalida(f"El archivo de configuración '{ruta}' tiene "
                             f"{len(problemas)} problema(s):\n"
                             + "\n".join(f"- {p}" for p in problemas))
    return rutas


def ruta_local(ruta: Path | str) -> Path:
    """componedor.json → componedor.local.json (los ajustes de este equipo)."""
    ruta = Path(ruta)
    return ruta.with_name(f"{ruta.stem}.local{ruta.suffix}")


def _mezclar(base: dict, encima: dict) -> dict:
    """`encima` sobre `base`, clave por clave (los objetos se mezclan; lo demás se reemplaza)."""
    salida = dict(base)
    for clave, valor in encima.items():
        if isinstance(valor, dict) and isinstance(salida.get(clave), dict):
            salida[clave] = _mezclar(salida[clave], valor)
        else:
            salida[clave] = valor
    return salida


def _leer_json(ruta: Path) -> dict:
    datos = _leer_un_json(ruta)
    local = ruta_local(ruta)
    if local.is_file():
        encima = _leer_un_json(local, exigir_version=False)
        if "version" in encima and encima["version"] != VERSION:
            raise ConfigInvalida(f"'{local}': version debe ser {VERSION} o no estar "
                                 f"(se encontró {encima['version']!r}).")
        datos = _mezclar(datos, encima)
    return datos


def _leer_un_json(ruta: Path, exigir_version: bool = True) -> dict:
    if not ruta.is_file():
        raise ConfigInvalida(f"No se encontró el archivo de configuración '{ruta}'.")
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise ConfigInvalida(f"'{ruta}' no es un JSON válido (línea {e.lineno}, columna "
                             f"{e.colno}): {e.msg}.") from None
    if not isinstance(datos, dict):
        raise ConfigInvalida(f"'{ruta}': se esperaba un objeto JSON {{...}}.")
    if exigir_version and datos.get("version") != VERSION:
        raise ConfigInvalida(f"'{ruta}': version debe ser {VERSION} "
                             f"(se encontró {datos.get('version')!r}).")
    return datos


def _ruta(valor, donde: str, obligatoria: bool, base: Path, problemas: list[str]) -> Path | None:
    if valor is None:
        if obligatoria:
            problemas.append(f"{donde}: es obligatorio.")
        return None
    if not isinstance(valor, str) or not valor.strip():
        problemas.append(f"{donde}: se esperaba una ruta (texto no vacío).")
        return None
    return base / valor
