"""La pila de detalles y tablas en el editor (editor_pila.js y editor_proyecto.js, plano versión 14), en Node: qué va
encima de qué al agregar, quitar, exportar, renombrar y duplicar; y leer y guardar «orden». Datos inventados."""

import json
import re
from pathlib import Path

import pytest
from test_editor_bloques_js import SHA, entorno_editor  # noqa: F401 (fixture)
from test_editor_grupos_js import _funcion, _ui
from test_editor_preparar_js import CARPETA_JS, con_node, js
from test_editor_proyecto_js import _p

from componedor.editor_html import MARCADORES
from componedor.pila_hoja import leer_orden
from componedor.plano_proyecto import leer_proyecto

pytestmark = con_node
TABLAS_JS = str(CARPETA_JS / "editor_tablas.js")
CORTO = "const corto = (o) => o.map((e) => e.tipo[0] + ':' + e.id).join(' ');"
IMAGEN = {"archivo": "sp:loc.png", "drive": "b!bibliotecaSintetica", "item": "01ITEMIMAGEN"}


def pila(codigo):
    return js(CORTO + codigo, "editor_pila.js")


def _orden(texto):
    """«t:T1 d:a» → la lista del plano."""
    return [{"tipo": {"t": "tabla", "d": "detalle"}[k[0]], "id": k[2:]} for k in texto.split()]


# --- la regla --------------------------------------------------------------------------------------

@pytest.mark.parametrize("orden, detalles, tablas, queda", [
    ("", ["a", "b"], ["T1"], "d:a d:b t:T1"),                      # como siempre: las tablas encima
    ("t:T1 d:a", ["a", "b"], ["T1"], "t:T1 d:a d:b"),              # un detalle nuevo: encima de los detalles…
    ("d:a t:T1", ["a", "b"], ["T1"], "d:a d:b t:T1"),              # …y debajo de la tabla que ya los tapaba
    ("t:T1", ["a"], ["T1"], "d:a t:T1"),                           # el primer detalle: debajo de la tabla
    ("t:T1 d:a", ["a"], ["T1", "T2"], "t:T1 d:a t:T2"),            # una tabla nueva: encima de todo
    ("t:T1 d:a t:T2 d:b", ["b"], ["T1"], "t:T1 d:b"),              # sale lo que se quitó
    ("t:a d:a t:a", ["a"], ["a"], "t:a d:a"),                      # el mismo id en una tabla y un detalle
])
def test_la_pila_se_pone_al_dia(orden, detalles, tablas, queda):
    r = pila(f"return corto(P.completar({json.dumps(_orden(orden))}, {json.dumps(detalles)}, {json.dumps(tablas)}));")
    assert r == queda


def test_traer_al_frente_enviar_atras_y_renombrar():
    r = pila(f"""const p = {json.dumps(_orden('d:a d:b t:T1'))};
      return [corto(P.mover(p, "detalle", "a", 1)), corto(P.mover(p, "tabla", "T1", -1)), corto(p),
        corto(P.renombrar(P.mover(p, "tabla", "T1", -1), new Map([["b", "b_2"], ["T1", "no"]])))];""")
    assert r == ["d:b t:T1 d:a", "t:T1 d:a d:b", "d:a d:b t:T1", "t:T1 d:a d:b_2"]


def test_cuando_hace_falta_la_14():
    casos = ["", "d:a", "t:T1", "d:a d:b t:T1 t:T2", "t:T1 d:a", "d:a t:T1 d:b"]
    assert pila(f"return {json.dumps([_orden(c) for c in casos])}.map(P.tablaDebajo);") == [False] * 4 + [True] * 2


def test_elementos_y_ordenar():
    r = pila(f"""const p = {json.dumps(_orden('t:a d:b d:a'))}, d = [{{id: "a", n: 1}}, {{id: "b", n: 2}}], t = [{{id: "a", n: 3}}];
      return [P.elementos(p, d, t).map((e) => e.objeto.n), P.ordenar(p, "detalle", [...d, {{id: "x", n: 9}}]).map((x) => x.n)];""")
    assert r == [[3, 2, 1], [2, 1, 9]]


@pytest.mark.parametrize("orden", ["a", [{"tipo": "rosa", "id": "a"}], [{"tipo": "tabla", "id": "a", "z": 1}],
                                   _orden("t:x"), _orden("d:a d:a"), _orden("d:a"), _orden("t:T1 d:a")])
def test_leer_igual_que_componer(orden):
    r = pila(f"return P.leer({json.dumps(orden)}, ['a'], ['T1']);")
    problemas = []
    leido = leer_orden(orden, ["a"], ["T1"], problemas)
    assert [e.rstrip(".") for e in r["errores"]] == [p.rstrip(".") for p in problemas]
    assert [(e["tipo"], e["id"]) for e in r["orden"]] == list(leido)


# --- leer y guardar el plano ----------------------------------------------------------------------

CORRER = CORTO + """
  const T = require(entrada.tablas), PL = require(entrada.pila);
  const l = P.leerProyecto(JSON.stringify(entrada.proyecto), entrada.datos);
  if (l.errores.length) return {errores: l.errores};
  const hojas = l.hojas.map((h) => ({nombre: h.nombre, colocaciones: h.resultado.colocaciones, tablas: h.tablas, orden: h.orden,
    extra: {original: h.resultado.original, rotulo: h.resultado.rotulo, ausentes: h.resultado.ausentes}}));
  const guardar = (comun) => JSON.parse(P.serializarProyecto(hojas.map((h) => Object.assign({}, h, {tablas: h.tablas.map(T.paraGuardar)})),
    entrada.datos, Object.assign({sharepoint: l.sharepoint}, comun)));
  const h = hojas[0];
  const resultado = (() => { ENTRE })();
  return Object.assign({errores: [], plano: guardar(), colocaciones: h.colocaciones.map((c) => c.id), tablas: h.tablas.map((t) => t.id),
    orden: corto(h.orden)}, resultado);"""


def _correr(proyecto, datos, entre="return {};"):
    return _p(CORRER.replace("ENTRE", entre), {"proyecto": proyecto, "datos": datos, "tablas": TABLAS_JS,
                                               "pila": str(CARPETA_JS / "editor_pila.js")})


def _tabla(ident, **extra):
    return {"id": ident, "archivo": f"../tablas/{ident}.xlsx", "centro_mm": [300, 200], "ancho_mm": 60, **extra}


def _proyecto(datos, orden=None, version=14, tablas=("T1",), **hoja):
    d = {"manifiesto": datos["detalles"][0]["manifiesto"], "posicion_mm": [30, 40]}
    zona = {"dxf": "d1", "nombre": "Zona_A", "zona": [0, 0, 4, 2], "capas": None, "excluir": None, "escala": "1:20",
            "centro_mm": [300, 200], "tamano_m": [4, 2]}
    h = {"nombre": "H1", "detalles": [{"id": "a", **d}, {"id": "b", **d}], "zonas": [zona],
         "tablas": [_tabla(t) for t in tablas], **hoja}
    if orden:
        h["orden"] = _orden(orden)
    return {"version": version, "formato": datos["formato"],
            "dxf": [{"id": "d1", "archivo": "bloques/A.dxf", "sha256": SHA, "margen_mm": 5}], "hojas": [h]}


def test_abrir_y_guardar_una_14_da_lo_mismo(entorno_editor):  # noqa: F811
    carpeta, datos = entorno_editor
    r = _correr(_proyecto(datos, "d:Zona_A t:T1 d:b d:a"), datos)
    assert r["errores"] == [] and r["plano"]["version"] == 14
    assert r["plano"]["hojas"][0]["orden"] == _orden("d:Zona_A t:T1 d:b d:a")
    assert r["colocaciones"] == ["Zona_A", "b", "a"]  # el bloque sin exportar vuelve a su lugar, debajo de los demás
    assert "sharepoint" not in r["plano"]
    # Lo que guarda el editor lo lee componer con la misma pila.
    ruta = carpeta / "editor" / "obra.json"
    ruta.write_text(json.dumps(r["plano"]), encoding="utf-8")
    (hoja,) = leer_proyecto(ruta).hojas
    assert hoja.problemas == [] and hoja.plano.orden == tuple((e["tipo"], e["id"]) for e in _orden("d:Zona_A t:T1 d:b d:a"))


def test_solo_sube_a_la_14_si_una_tabla_queda_debajo(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    r = _correr(_proyecto(datos, version=9), datos)
    assert r["plano"]["version"] == 9 and "orden" not in r["plano"]["hojas"][0]
    baja = "h.orden = PL.mover(PL.completar([], ['a', 'b', 'Zona_A'], ['T1']), 'tabla', 'T1', -1); return {};"
    r = _correr(_proyecto(datos, version=9), datos, baja)
    assert r["plano"]["version"] == 14 and r["plano"]["hojas"][0]["orden"] == _orden("t:T1 d:a d:b d:Zona_A")
    # Y vuelve a la de siempre si la tabla vuelve arriba.
    r = _correr(_proyecto(datos, "t:T1 d:a d:b d:Zona_A"), datos, "h.orden = PL.mover(h.orden, 'tabla', 'T1', 1); return {};")
    assert r["plano"]["version"] == 9 and "orden" not in r["plano"]["hojas"][0]


def test_solo_la_hoja_que_lo_necesita_lleva_su_orden(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    p = _proyecto(datos, "t:T1 d:a d:b d:Zona_A")
    p["hojas"].append({"nombre": "H2", "detalles": [], "tablas": [_tabla("T9")]})
    r = _correr(p, datos)
    assert r["plano"]["version"] == 14 and ["orden" in h for h in r["plano"]["hojas"]] == [True, False]


def test_la_14_con_archivos_de_sharepoint(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    p = _proyecto(datos, "t:T1 d:a d:b d:Zona_A", rotulo={"titulo": "PLANTA", "localizacion_imagen": IMAGEN})
    p["sharepoint"] = {"drive": "b!bibliotecaSintetica", "carpeta": "c_1", "nombre": "Proyecto Sintético"}
    r = _correr(p, datos)
    assert r["errores"] == [] and r["plano"]["version"] == 14 and r["plano"]["sharepoint"] == p["sharepoint"]
    assert r["plano"]["hojas"][0]["rotulo"]["localizacion_imagen"] == IMAGEN
    r = _correr(p, datos, "h.orden = PL.mover(h.orden, 'tabla', 'T1', 1); return {};")
    assert r["plano"]["version"] == 13  # sin la tabla debajo, la de la imagen


def test_lo_que_no_vale_al_abrir(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    r = _correr(_proyecto(datos, "t:T1 d:a d:b d:Zona_A", version=13), datos)
    assert any("«orden» solo existe en la versión 14" in e for e in r["errores"])
    r = _correr(_proyecto(datos, "t:T1 d:a"), datos)
    assert any("falta detalle 'b'" in e for e in r["errores"]) and any("falta detalle 'Zona_A'" in e for e in r["errores"])
    p = _proyecto(datos, "t:T1 d:a d:b d:Zona_A")
    p["hojas"][0]["detalles"][1]["manifiesto"] = "../input/no_esta.manifest.json"
    r = _correr(p, datos)  # sin nada de SharePoint: un paquete que falta es un error, como en la 11
    assert any("no está en el catálogo" in e for e in r["errores"])


def test_exportar_un_bloque_no_lo_mueve(entorno_editor):  # noqa: F811
    """Como `aplicarExportado`: el borrador se cambia por su detalle con el mismo id. En el archivo pasa de «zonas» a
    «detalles» (con su origen) y sigue en el mismo lugar de la pila, también al volver a abrirlo."""
    _, datos = entorno_editor
    exportar = """const i = h.colocaciones.findIndex((c) => c.id === "Zona_A"), c = h.colocaciones[i];
      h.colocaciones[i] = {id: c.id, detalle: entrada.datos.detalles[0], pos: [30, 40],
        zona: Object.assign({nombre: "Zona_A", tamano_m: [4, 2], dxf: c.bloque.dxf}, c.bloque.zona)}; return {};"""
    r = _correr(_proyecto(datos, "d:a d:Zona_A t:T1 d:b"), datos, exportar)
    hoja = r["plano"]["hojas"][0]
    assert hoja["orden"] == _orden("d:a d:Zona_A t:T1 d:b")
    assert [d["id"] for d in hoja["detalles"]] == ["a", "Zona_A", "b"] and hoja["detalles"][1]["origen"] == {"zona": "Zona_A"}
    otra = _correr(r["plano"], datos)
    assert otra["colocaciones"] == ["a", "Zona_A", "b"] and otra["plano"] == r["plano"]


def test_un_paso_de_deshacer_lleva_el_orden_aunque_no_sea_14(entorno_editor):  # noqa: F811
    """Un bloque sin exportar debajo de un detalle: el archivo (versión 9) no lo sabe decir; el paso, sí."""
    _, datos = entorno_editor
    r = _correr(_proyecto(datos, version=9), datos, """h.orden = PL.completar([], ["Zona_A", "a", "b"], ["T1"]);
      h.colocaciones = PL.ordenar(h.orden, "detalle", h.colocaciones); return {paso: guardar({ordenSiempre: true})};""")
    assert r["plano"]["version"] == 9 and "orden" not in r["plano"]["hojas"][0]
    vuelta = _correr(r["paso"], datos)
    assert vuelta["errores"] == [] and vuelta["colocaciones"] == ["Zona_A", "a", "b"]
    assert vuelta["plano"] == r["plano"]  # al guardar sigue siendo el mismo archivo


def test_un_detalle_sin_su_paquete_conserva_su_lugar():
    """En otro equipo (SharePoint): no se ve ni está en la pila del editor, pero el orden escrito lo nombra."""
    r = pila(f"""const hoja = {{detalles: [{{id: "a"}}, {{id: "perdido"}}, {{id: "b"}}], tablas: [{{id: "T1"}}]}};
      const c = [{{id: "a"}}, {{id: "b"}}];
      return [corto(P.paraGuardar({json.dumps(_orden('t:T1 d:a d:b'))}, c, hoja)),
        corto(P.paraGuardar({json.dumps(_orden('d:perdido t:T1 d:a d:b'))}, c, hoja))];""")
    assert r == ["t:T1 d:a d:perdido d:b", "d:perdido t:T1 d:a d:b"]


def test_un_borrador_con_otro_id_va_por_el_nombre_de_su_zona():
    r = pila(f"""const hoja = {{detalles: [], zonas: [{{nombre: "Zona_A"}}], tablas: [{{id: "T1"}}]}};
      return corto(P.paraGuardar({json.dumps(_orden('t:T1 d:PLANTA'))}, [{{id: "PLANTA", bloque: {{nombre: "Zona_A", zona: {{}}}}}}], hoja));""")
    assert r == "t:T1 d:Zona_A"


# --- editor.html y editor_ui.js -------------------------------------------------------------------

def test_html_un_script_antes_del_proyecto():
    html = (CARPETA_JS / "editor.html").read_text(encoding="utf-8")
    assert MARCADORES["/*@@JS_PILA@@*/"] == "editor_pila.js" and html.count("/*@@JS_PILA@@*/") == 1
    assert html.index("/*@@JS_PILA@@*/") < html.index("/*@@JS_PROYECTO@@*/") < html.index("/*@@JS_UI@@*/")
    assert not re.search(r"https?://|<script|</script", (Path(CARPETA_JS) / "editor_pila.js").read_text(encoding="utf-8"))


def test_la_interfaz_usa_la_pila():
    """Todo lo que mira qué está encima usa la misma pila; el orden es de cada hoja y nunca se guarda un «paso»."""
    assert re.search(r'CAMPOS_HOJA = \[[^\]]*"orden"\]', _ui())
    for cabecera in ("dibujarPila(niveles)", "pintarListaPlano()", "elementosEnPunto(p)", "reordenar(x, destino)"):
        assert "pilaDeLaHoja()" in _funcion(cabecera), cabecera
    assert "PL.renombrar(fuente.orden, ids)" in _funcion("duplicarHoja()")
    assert "PL.renombrar(estado.orden" in _funcion("renombrarZona(c, texto)")
    assert "orden: [filaOrden(t)]" in _funcion("pintarPropiedadesTabla(t)")
    ui = _ui()
    assert not re.search(r"historial\.(anotar|reiniciar|fijarActual)\(textoPlano", ui)
    assert "textoPaso" not in _funcion("guardado(nombre, descargado)") and "textoPlano: () => textoPlano()," in ui
