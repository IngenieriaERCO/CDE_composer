"""«Cargar notas de un archivo» en el editor (editor_notas.js y editor_panel_notas_archivo.js, en Node): no duplicar,
copiar solo texto y no cambiar la versión del plano. Notas inventadas."""

import json

from test_editor_bloques_js import entorno_editor  # noqa: F401 (fixture)
from test_editor_preparar_js import CARPETA_JS, con_node, js
from test_editor_proyecto_js import _p
from test_editor_revisar_dxf_js import node
from test_editor_v12_js import LEER_Y_GUARDAR

from componedor.editor_html import MARCADORES

A = {"texto": "NOTA A.", "vinetas": []}
B = {"texto": "NOTA B:", "vinetas": ["UNO.", "DOS."]}
CATALOGO = {"avisos": [], "grupos": [{"titulo": "Vías", "archivos": [
    {"archivo": "vias/a.txt", "ruta_plano": "../notas/vias/a.txt", "absoluta": "C:/x/notas/vias/a.txt", "avisos": [],
     "problemas": [], "notas": [{"texto": "NOTA A.", "vinetas": [], "origen": "a.txt, línea 2"}]}]}]}


def _n(codigo):
    return js(f"const A = {json.dumps(A)}, B = {json.dumps(B)}, C = {json.dumps(CATALOGO)}; {codigo}", "editor_notas.js")


@con_node
def test_cargar_dos_veces_no_duplica():
    r = _n("""const uno = P.agregarCargadas([], [A, B, A], [], null); const dos = P.agregarCargadas(uno, [A, B], [], null);
      return [P.notasParaGuardar(undefined, uno), dos.length, P.estadoCargada(dos, B, [], null).indice];""")
    assert r == [{"adicionales": ["NOTA A.", B]}, 2, 1]


@con_node
def test_tampoco_al_reabrir_el_plano_ni_con_su_numero_o_espacios():
    r = _n("""const l = P.lista({ adicionales: ["3. NOTA  A.", B] }, null).items;
      const otra = { texto: "NOTA B:", vinetas: ["UNO."] };
      return [P.agregarCargadas(l, [A, B], [], null).length, P.agregarCargadas(l, [otra], [], null).length];""")
    assert r == [2, 3]  # con otras viñetas es otra nota


@con_node
def test_con_las_tipicas_y_con_archivos():
    r = _n("""const l = P.agregarCargadas([], [A], [], C); const t = P.marcar([], "vias/a.txt, línea 2", C, []);
      const ar = ["../notas/vias/a.txt"];
      return [l[0].clave, P.marcar(l, l[0].clave, C, []).length, P.agregarCargadas(t, [A], [], C).length,
        P.agregarCargadas([], [A, B], ar, C).map((x) => x.texto), P.estadoCargada([], A, ar, C).enArchivos];""")
    assert r == ["vias/a.txt, línea 2", 1, 1, ["NOTA B:"], True]


def test_el_plano_guarda_solo_texto_y_no_cambia_de_version(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    adicionales = _n("return P.notasParaGuardar(undefined, P.agregarCargadas([], [A, B], [], null)).adicionales;")
    plano = {"version": 8, "formato": datos["formato"],
             "hojas": [{"nombre": "Hoja 1", "detalles": [], "rotulo": {"notas": {"adicionales": adicionales}}}]}
    r = _p(LEER_Y_GUARDAR, {"proyecto": plano, "datos": datos, "tablas": str(CARPETA_JS / "editor_tablas.js")})
    salida = json.loads(r["texto"])
    assert r["errores"] == [] and salida["version"] == 8
    assert salida["hojas"][0]["rotulo"]["notas"] == {"adicionales": ["NOTA A.", B]}


PANEL = r"""
class El { constructor(t) { this.tagName = t; this.children = []; this.id = ""; this._t = ""; this.e = {}; }
  setAttribute(a, v) { this[a === "class" ? "className" : a] = String(v); }
  addEventListener(n, f) { this.e[n] = f; }
  set textContent(t) { this._t = String(t); } get textContent() { return this._t + this.children.map((c) => c.textContent).join(" "); }
  appendChild(c) { this.children.push(c); return c; } append(...cs) { this.children.push(...cs); }
  replaceChildren(...cs) { this.children = cs; }
  todos(f) { return [].concat(...this.children.map((c) => (f(c) ? [c] : []).concat(c.todos(f)))); } }
globalThis.document = { createElement: (t) => new El(t) };
globalThis.window = globalThis; globalThis.self = globalThis;
window.location = UBICACION;
const pedidos = [], explorados = [];
let respuesta = null;
window.fetch = async (ruta, op) => { pedidos.push([ruta, op.body]);
  return { ok: !respuesta.error, status: respuesta.error ? 400 : 200, json: async () => respuesta }; };
const N = require(DIR + "/editor_notas.js"); globalThis.EditorNotas = N;
globalThis.EditorServidor = require(DIR + "/editor_servidor.js");
globalThis.EditorPanelAbrir = { explorar: (t) => explorados.push(t) };
const caja = new El("div"); let items = [];
const contexto = () => ({ caja, items, archivos: [], catalogo: null, editable: true,
  cambiarLista: (l) => { items = l; EditorPanelNotasArchivo.pintar(contexto()); } });
globalThis.EditorPanelNotas = { contexto };
require("vm").runInThisContext(require("fs").readFileSync(DIR + "/editor_panel_notas_archivo.js", "utf-8"));
const id = (i) => caja.todos((n) => n.id === i)[0];
const casillas = () => caja.todos((n) => n.type === "checkbox");
const esperar = () => new Promise((ok) => setTimeout(ok, 20));
"""


def _panel(codigo, ubicacion='{ protocol: "http:", hostname: "127.0.0.1", search: "?t=k" }'):
    return node(f"const DIR = {json.dumps(str(CARPETA_JS))};" + PANEL.replace("UBICACION", ubicacion) +
                f"const A = {json.dumps(A)}, B = {json.dumps(B)};"
                f"(async () => {{ const r = await (async () => {{ {codigo} }})();"
                "process.stdout.write(JSON.stringify(r)); process.exit(0); })();")


@con_node
def test_panel_elegir_marcar_agregar_todas_y_desmarcar():
    r = _panel("""
      respuesta = { cargadas: { nombre: "x.txt", notas: [A, B], avisos: ["AVISO ANSI"] } };
      id("btn-cargar-notas").e.click(); await esperar();
      const ve = [caja.textContent.includes("AVISO ANSI"), casillas().map((c) => c.checked)];
      let c = casillas()[1]; c.checked = true; c.e.change();
      const una = [items.map((i) => i.texto), casillas().map((x) => x.checked)];
      id("btn-agregar-notas").e.click();
      const todas = [items.map((i) => i.texto), id("btn-agregar-notas").disabled];
      c = casillas()[1]; c.checked = false; c.e.change();
      const quitada = items.map((i) => i.texto);
      id("btn-notas-sharepoint").e.click(); id("btn-cerrar-notas").e.click();
      return [ve, una, todas, quitada, pedidos, explorados, casillas().length, items.length];""")
    assert r[0] == [True, [False, False]] and r[1] == [["NOTA B:"], [False, True]]
    assert r[2] == [["NOTA B:", "NOTA A."], True] and r[3] == ["NOTA A."]
    assert r[4] == [["/api/notas/elegir", "{}"]]  # sin ninguna ruta
    assert r[5:] == [["notas"], 0, 1]


@con_node
def test_panel_error_cancelar_y_sin_servidor():
    r = _panel("""
      EditorPanelNotasArchivo.mostrar({ nombre: "x.txt", notas: [A], avisos: [] });
      respuesta = { error: "«y.txt» no es un archivo de texto." };
      id("btn-cargar-notas").e.click(); await esperar();
      const error = id("error-notas-archivo").textContent;
      respuesta = { cargadas: null }; id("btn-cargar-notas").e.click(); await esperar();
      return [error, !!id("error-notas-archivo"), casillas().length];""")
    assert r == ["«y.txt» no es un archivo de texto.", False, 1]  # al cancelar sigue la lista de antes
    assert _panel('return [id("btn-cargar-notas").disabled, id("btn-notas-sharepoint").disabled];',
                  '{ protocol: "file:" }') == [True, True]


def test_modulo_en_orden_y_botones_de_siempre():
    html = (CARPETA_JS / "editor.html").read_text(encoding="utf-8")
    pos = [html.index(m) for m in ("/*@@JS_PANEL_NOTAS@@*/", "/*@@JS_SERVIDOR@@*/", "/*@@JS_PANEL_ABRIR@@*/",
                                   "/*@@JS_PANEL_NOTAS_ARCHIVO@@*/")]
    assert pos == sorted(pos) and MARCADORES["/*@@JS_PANEL_NOTAS_ARCHIVO@@*/"] == "editor_panel_notas_archivo.js"
    panel = (CARPETA_JS / "editor_panel_notas.js").read_text(encoding="utf-8")
    assert '"Agregar nota"' in panel and '"Notas típicas"' in panel
    assert js('return [P.sirve("A.TXT", "notas"), P.sirve("a.csv", "notas"), P.TIPOS.notas.boton || null];') == [True, False, None]
