"""Plano versión 12 (archivos de SharePoint «sp:…») en el editor, en Node: leerlo y guardarlo sin perder
"sharepoint", "item", "quickxor" ni "modificado"; que Python lo lea igual; el aviso de un plano más nuevo.
Datos sintéticos."""

import json

from test_editor_bloques_js import SHA, entorno_editor  # noqa: F401 (fixture)
from test_editor_proyecto_js import RECT, _p

from componedor.cache_sharepoint import CacheSharePoint
from componedor.plano_proyecto import leer_proyecto

SP = {"drive": "b!bibliotecaSintetica", "carpeta": "01CARPETASINTETICA", "nombre": "Proyecto Sintético"}
QX = "AbCdEfGhIjKlMnOpQrStUvWxYz0="
DXF_SP = {"id": "d1", "archivo": "sp:00_bloques/PLANTA_EJEMPLO.dxf", "item": "01ITEMPLANTA", "sha256": SHA,
          "quickxor": QX, "modificado": "2026-12-10T08:15:00Z", "margen_mm": 5}
TABLA_SP = {"id": "T1", "archivo": "sp:02_Tablas/cantidades.xlsx", "item": "01ITEMTABLA", "sha256": "1" * 64,
            "quickxor": QX, "bytes": 1234, "modificado": "2026-12-10T08:15:00Z", "centro_mm": [450, 150],
            "ancho_mm": 150, "alto_mm": 40}
ZONA = {"dxf": "d1", "nombre": "Zona_01", "zona": RECT, "capas": None, "excluir": None, "escala": "1:20",
        "centro_mm": [342.55, 297.0], "tamano_m": [0.67, 0.65]}

LEER_Y_GUARDAR = """
  const l = P.leerProyecto(JSON.stringify(entrada.proyecto), entrada.datos);
  if (l.errores.length) return {errores: l.errores};
  const hojas = l.hojas.map((h) => ({nombre: h.nombre, colocaciones: h.resultado.colocaciones, tablas: h.tablas,
    extra: {original: h.resultado.original, rotulo: h.resultado.rotulo, copiado: h.resultado.copiado}}));
  const T = require(entrada.tablas);
  for (const h of hojas) h.tablas = (h.tablas || []).map(T.paraGuardar);
  return {errores: [], sharepoint: l.sharepoint,
    nombre: (l.hojas[0].resultado.colocaciones[0] || {bloque: {dxf: {}}}).bloque.dxf.nombre,
    texto: P.serializarProyecto(hojas, entrada.datos, {sharepoint: l.sharepoint})};"""


def _proyecto(datos, version=12, **extra):
    return {"version": version, "formato": datos["formato"], **extra,
            "hojas": [{"nombre": "Planta", "detalles": [], "zonas": [ZONA], "rotulo": {"titulo": "PLANTA"},
                       "tablas": [TABLA_SP]}]}


def _correr(proyecto, datos):
    import componedor
    tablas = str(__import__("pathlib").Path(componedor.__path__[0]) / "editor" / "editor_tablas.js")
    return _p(LEER_Y_GUARDAR, {"proyecto": proyecto, "datos": datos, "tablas": tablas})


def test_leer_y_guardar_la_v12_sin_perder_nada(entorno_editor, tmp_path):  # noqa: F811
    carpeta, datos = entorno_editor
    r = _correr(_proyecto(datos, sharepoint=SP, dxf=[DXF_SP]), datos)
    assert r["errores"] == [] and r["sharepoint"] == SP
    assert r["nombre"] == "PLANTA_EJEMPLO.dxf"  # el nombre que se muestra, sin «sp:»
    salida = json.loads(r["texto"])
    assert salida["version"] == 12 and salida["sharepoint"] == SP
    assert list(salida)[:3] == ["version", "formato", "sharepoint"]
    assert salida["dxf"] == [DXF_SP]
    assert salida["hojas"][0]["tablas"] == [TABLA_SP]
    # Python lo lee igual (cada «sp:», de la caché de este equipo).
    ruta = carpeta / "editor" / "obra.json"
    ruta.write_text(r["texto"], encoding="utf-8")
    cache = CacheSharePoint(tmp_path / "cache")
    p = leer_proyecto(ruta, cache)
    assert p.problemas == [] and [z.nombre for z in p.hojas[0].plano.borradores] == ["Zona_01"]
    assert p.hojas[0].plano.tablas[0].archivo == cache.ruta(SP["drive"], "01ITEMTABLA", "cantidades.xlsx")


def test_sin_archivos_sp_se_guarda_como_antes(entorno_editor):  # noqa: F811
    """Una copia de un plano v11 con "version": 12 y sin archivos «sp:»: al guardar vuelve a su versión."""
    _, datos = entorno_editor
    proyecto = _proyecto(datos, sharepoint=SP, dxf=[{"id": "d1", "archivo": "BLOQUES_prueba.dxf", "sha256": SHA,
                                                      "margen_mm": 5}])
    proyecto["hojas"][0]["tablas"] = [dict(TABLA_SP, archivo="tabla.xlsx")]
    for k in ("item", "quickxor", "bytes", "modificado"):
        del proyecto["hojas"][0]["tablas"][0][k]
    r = _correr(proyecto, datos)
    salida = json.loads(r["texto"])
    assert r["errores"] == [] and salida["version"] == 9 and "sharepoint" not in salida


def test_aviso_de_un_plano_mas_nuevo(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    r = _p("return P.leerProyecto(JSON.stringify(entrada.proyecto), entrada.datos);",
           {"proyecto": _proyecto(datos, version=13), "datos": datos})
    assert r["errores"] == [("Este plano es de una versión más nueva del Componedor (versión 13; este Componedor "
                             "entiende hasta la 12): actualícelo.")]
    assert _p("return [P.masNueva(12), P.masNueva(13) !== null, P.VERSIONES.includes(12)];", {}) == [None, True, True]


def test_las_claves_de_sharepoint_no_existen_antes_de_la_12(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    r = _p("return P.leerProyecto(JSON.stringify(entrada.proyecto), entrada.datos).errores;",
           {"proyecto": _proyecto(datos, version=11, sharepoint=SP, dxf=[DXF_SP]), "datos": datos})
    assert any("sharepoint: solo existe en la versión 12" in e for e in r)
    assert any("item: campo no reconocido (solo existe en la versión 12)" in e for e in r)


def test_un_sp_en_la_v11_se_rechaza(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    dxf = {"id": "d1", "archivo": "sp:P.dxf", "sha256": SHA, "margen_mm": 5}
    r = _p("return P.leerProyecto(JSON.stringify(entrada.proyecto), entrada.datos).errores;",
           {"proyecto": {"version": 11, "formato": datos["formato"], "dxf": [dxf],
                         "hojas": [{"nombre": "Planta", "detalles": [], "zonas": [ZONA]}]}, "datos": datos})
    assert any("«sp:» (SharePoint) solo existe en la versión 12" in e for e in r)


def test_un_sp_sin_item_se_rechaza(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    dxf = {k: v for k, v in DXF_SP.items() if k != "item"}
    r = _p("return P.leerProyecto(JSON.stringify(entrada.proyecto), entrada.datos).errores;",
           {"proyecto": _proyecto(datos, sharepoint=SP, dxf=[dxf]), "datos": datos})
    assert any("item: se esperaba el id del archivo en SharePoint" in e for e in r)


# --- R1b: referencias con su biblioteca y las migas del explorador -------------------------------------------

def _modulo(nombre):
    import componedor
    return str(__import__("pathlib").Path(componedor.__path__[0]) / "editor" / nombre)


def test_v12_con_biblioteca_por_referencia(entorno_editor, tmp_path):  # noqa: F811
    carpeta, datos = entorno_editor
    sp = SP
    dxf = {**DXF_SP, "archivo": "sp:Proyecto/00_bloques/PLANTA_EJEMPLO.dxf", "drive": "b!otraBiblioteca"}
    proyecto = _proyecto(datos, sharepoint=sp, dxf=[dxf])
    proyecto["hojas"][0]["tablas"] = [{**TABLA_SP, "drive": SP["drive"]}]
    r = _correr(proyecto, datos)
    salida = json.loads(r["texto"])
    assert r["errores"] == [] and salida["sharepoint"] == sp and salida["dxf"] == [dxf]
    assert salida["hojas"][0]["tablas"][0]["drive"] == SP["drive"]
    ruta = carpeta / "editor" / "obra.json"
    ruta.write_text(r["texto"], encoding="utf-8")
    assert leer_proyecto(ruta, CacheSharePoint(tmp_path / "cache")).problemas == []


def test_un_bloque_de_sharepoint_lleva_su_referencia_al_plano():
    r = _p("""const B = require(entrada.bloques);
      const catalogo = {dxf: {archivo_plano: "sp:Proyecto/00_bloques/P.dxf", nombre: "P.dxf", sha256: "a".repeat(64),
        bytes: 10, sp: {drive: "b!d", item: "01P", quickxor: "q", modificado: "2026-12-10T08:15:00Z", bytes: 10}},
        unidades: {nombre: "m"}, margen_mm: 5};
      const local = {dxf: {archivo_plano: "../bloques/P.dxf", nombre: "P.dxf", sha256: "a".repeat(64),
        sp: {drive: "b!d", item: "01P"}}, unidades: {nombre: "m"}, margen_mm: 5};
      const e = B.entradaDxf(catalogo);
      e.id = "d1";
      return [e, B.listaDxf([e])[0], B.entradaDxf(local)];""", {"bloques": _modulo("editor_bloques.js")})
    assert r[0]["drive"] == "b!d" and r[0]["item"] == "01P" and r[0]["quickxor"] == "q"
    assert r[1] == {"id": "d1", "archivo": "sp:Proyecto/00_bloques/P.dxf", "sha256": "a" * 64, "bytes": 10,
                    "unidades": "m", "margen_mm": 5, "drive": "b!d", "item": "01P",
                    "modificado": "2026-12-10T08:15:00Z", "quickxor": "q"}
    assert "item" not in r[2]  # una ruta local no lleva claves de SharePoint


def test_una_tabla_toma_o_suelta_su_referencia_de_sharepoint():
    r = _p("""const T = require(entrada.tablas);
      const sp = {drive: "b!d", item: "01T", quickxor: "q", bytes: 9, modificado: "2026-12-10T08:15:00Z"};
      const t = T.ponerSp({archivo: "sp:Proyecto/02_Tablas/c.xlsx"}, {sp});
      const despues = T.ponerSp(Object.assign({}, t, {archivo: "c.xlsx"}), {sp: null});
      return [t, despues];""", {"tablas": _modulo("editor_tablas.js")})
    assert r[0] == {"archivo": "sp:Proyecto/02_Tablas/c.xlsx", "drive": "b!d", "item": "01T", "quickxor": "q",
                    "bytes": 9, "modificado": "2026-12-10T08:15:00Z"}
    assert r[1] == {"archivo": "c.xlsx"}


def test_v12_sin_seccion_sharepoint_no_la_inventa(entorno_editor, tmp_path):  # noqa: F811
    """Las referencias «sp:» se bastan solas: el editor no rellena "sharepoint" si el plano no la traía."""
    carpeta, datos = entorno_editor
    dxf = {**DXF_SP, "archivo": "sp:Proyecto/00_bloques/PLANTA_EJEMPLO.dxf", "drive": SP["drive"]}
    proyecto = _proyecto(datos, dxf=[dxf])
    proyecto["hojas"][0]["tablas"] = [{**TABLA_SP, "drive": SP["drive"]}]
    r = _correr(proyecto, datos)
    salida = json.loads(r["texto"])
    assert r["errores"] == [] and salida["version"] == 12 and "sharepoint" not in salida
    ruta = carpeta / "editor" / "obra.json"
    ruta.write_text(r["texto"], encoding="utf-8")
    assert leer_proyecto(ruta, CacheSharePoint(tmp_path / "cache")).problemas == []


def test_las_migas_que_se_mandan_y_las_que_se_aceptan():
    r = _p("""const S = require(entrada.sp);
      const pila = [{clase: "sitios", texto: "Sitios", filtro: "x"}, {clase: "sitio", id: "h,1,2", texto: "Sitio"},
        {clase: "carpeta", drive: "b!d", item: null, texto: "Documentos"},
        {clase: "carpeta", drive: "b!d", item: "01B", texto: "00_bloques", extra: "no va"}];
      return [S.caminoDe(pila), S.caminoDe(pila.slice(0, 2)), S.caminoDe([pila[0]]),
        S.pilaDesde([{clase: "sitio", id: "h,1,2", texto: "Sitio"}]), S.pilaDesde([{clase: "x"}]), S.pilaDesde(null)];""",
           {"sp": _modulo("editor_sharepoint.js")})
    assert r[0] == [{"clase": "sitio", "id": "h,1,2", "texto": "Sitio"},
                    {"clase": "carpeta", "drive": "b!d", "item": None, "texto": "Documentos"},
                    {"clase": "carpeta", "drive": "b!d", "item": "01B", "texto": "00_bloques"}]
    assert r[1] is None and r[2] is None  # no terminan en una carpeta
    assert r[3] == [{"clase": "sitio", "id": "h,1,2", "texto": "Sitio"}] and r[4] == [] and r[5] == []


def test_un_bloque_sp_es_de_agregar_bloque_aunque_no_haya_carpeta_local():
    r = _p("""const A = require(entrada.a);
      return [A.esBloqueDeArchivo("sp:Proyecto/00_bloques/P.dxf", null, []), A.esBloqueDeArchivo("P.dxf", null, [])];""",
           {"a": _modulo("editor_bloque_archivo.js")})
    assert r == [True, False]
