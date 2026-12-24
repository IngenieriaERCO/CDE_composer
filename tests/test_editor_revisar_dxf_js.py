"""«DXF que cambiaron» en el editor (F2, etapa 2), en Node: la lógica (editor_revisar_dxf.js) y el panel
(editor_panel_revisar_dxf.js) con un DOM mínimo de mentira y un fetch de mentira; el gancho al abrir un plano
(editor_ui.js) y el lugar de los <script> en editor.html. Datos sintéticos."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import componedor
from componedor.editor_html import MARCADORES

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node no está instalado")
CARPETA = Path(componedor.__file__).parent / "editor"
LOGICA = CARPETA / "editor_revisar_dxf.js"
PANEL = CARPETA / "editor_panel_revisar_dxf.js"
SERVIDOR = CARPETA / "editor_servidor.js"


def node(script: str):
    r = subprocess.run([NODE, "-e", script], capture_output=True, text=True, encoding="utf-8", check=False,
                       timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def logica(codigo: str):
    return node(f"const R = require({json.dumps(str(LOGICA))});"
                f"process.stdout.write(JSON.stringify((function () {{ {codigo} }})()));")


CAMBIADO = {"dxf": "A.dxf", "estado": "cambiado", "motivo": "el tamaño cambió (10 → 12 bytes)",
            "detalles": [{"hoja": 1, "nombre_hoja": "Cortes", "id": "B2"}, {"hoja": 0, "nombre_hoja": "Planta", "id": "B1"},
                         {"hoja": 1, "nombre_hoja": "Cortes", "id": "B3"}]}
NUBE = {"dxf": "N.dxf", "estado": "no_verificado", "motivo": "«N.dxf» está solo en la nube (OneDrive): no se descargó "
        "para revisarlo", "detalles": [{"hoja": 0, "nombre_hoja": None, "id": "Z"}]}


# --- lógica ---------------------------------------------------------------------------------------

def test_sintaxis():
    for archivo in (LOGICA, PANEL):
        r = subprocess.run([NODE, "--check", str(archivo)], capture_output=True, text=True, check=False)
        assert r.returncode == 0, r.stderr


def test_textos_por_hoja():
    r = logica(f"const c = {json.dumps(CAMBIADO)}, n = {json.dumps(NUBE)};"
               "return [R.textoLugar(c.detalles), R.textoAviso(c), R.textoAviso(n), R.textoConfirmar(c)];")
    assert r[0] == "Hoja 1 («Planta»): B1; Hoja 2 («Cortes»): B2, B3"
    assert r[1] == ("El DXF «A.dxf» cambió desde que se exportó (el tamaño cambió (10 → 12 bytes)). Hoja 1 («Planta»): "
                    "B1; Hoja 2 («Cortes»): B2, B3. Quite el detalle viejo y cárguelo de nuevo desde el DXF nuevo; el "
                    "editor no lo cambia solo.")
    assert r[2] == ("No se pudo revisar si cambió el DXF «N.dxf»: «N.dxf» está solo en la nube (OneDrive): no se "
                    "descargó para revisarlo. Hoja 1: Z.")
    assert r[3] == "«A.dxf»: Hoja 1 («Planta»): B1; Hoja 2 («Cortes»): B2, B3"


def test_cambiados_vigentes_y_marcas():
    hojas = [{"indice": 0, "nombre": "Planta", "colocaciones": [{"id": "B1"}, {"id": "Z"}]},
             {"indice": 1, "nombre": "Cortes", "colocaciones": [{"id": "B3"}]}]
    r = logica(f"const l = [{json.dumps(CAMBIADO)}, {json.dumps(NUBE)}], h = {json.dumps(hojas)};"
               "const v = R.vigentes(l, h);"
               "return [R.cambiados(l).map((i) => i.dxf), R.noVerificados(l).map((i) => i.dxf),"
               " v[0].detalles.map((d) => d.id), R.marcasPorHoja(v), R.vigentes(l, null).length,"
               " R.vigentes(l, [{ indice: 0, colocaciones: [] }]), l[0].detalles.length];")
    cambiados, nube, ids, marcas, sin_hojas, ninguno, original = r
    assert cambiados == ["A.dxf"] and nube == ["N.dxf"]
    assert ids == ["B1", "B3"]  # B2 ya no está en el plano: su aviso se va
    assert set(marcas) == {"0", "1"} and set(marcas["0"]) == {"B1"} and set(marcas["1"]) == {"B3"}
    assert "El DXF «A.dxf» cambió desde que se exportó" in marcas["0"]["B1"]
    assert sin_hojas == 2 and ninguno == [] and original == 3  # no toca la lista que llegó


def test_linea_de_en_el_plano_y_huella():
    r = logica('return [R.esLineaDe("B1 (centro 1; 2) · 1:50 · sin exportar", "B1"), R.esLineaDe("B10 (1; 2)", "B1"),'
               ' R.esLineaDe("T1 · tabla (centro 1; 2)", "T1"), R.esLineaDe(null, "B1"),'
               ' R.huellaDetalles([{ indice: 0, colocaciones: [{ id: "a" }, { id: "b" }] }, { indice: 1, colocaciones: [] }])];')
    assert r == [True, False, True, False, "0:a|b/1:"]


# --- el panel, con un DOM de mentira --------------------------------------------------------------

DOM_FALSO = r"""
class El {
  constructor(tag) { this.tagName = tag; this.atributos = {}; this.children = []; this.parentNode = null;
    this.hidden = false; this.className = ""; this.title = ""; this._texto = ""; }
  setAttribute(a, v) { this.atributos[a] = String(v); if (a === "id") this.id = String(v); if (a === "class") this.className = String(v); }
  getAttribute(a) { return a in this.atributos ? this.atributos[a] : null; }
  removeAttribute(a) { delete this.atributos[a]; }
  set textContent(t) { this._texto = String(t); this.children = []; }
  get textContent() { return this._texto + this.children.map((c) => c.textContent).join(""); }
  appendChild(c) { c.parentNode = this; this.children.push(c); return c; }
  replaceChildren(...cs) { this.children = []; cs.forEach((c) => this.appendChild(c)); }
  insertBefore(c, ref) { c.parentNode = this; const i = ref ? this.children.indexOf(ref) : -1;
    if (i < 0) this.children.push(c); else this.children.splice(i, 0, c); return c; }
  get nextSibling() { const p = this.parentNode; if (!p) return null; return p.children[p.children.indexOf(this) + 1] || null; }
  buscar(id) { if (this.id === id) return this; for (const c of this.children) { const r = c.buscar(id); if (r) return r; } return null; }
}
const body = new El("body");
const panel = body.appendChild(new El("section"));
const listaPlano = panel.appendChild(new El("ol")); listaPlano.setAttribute("id", "lista-plano");
const advertencias = panel.appendChild(new El("ul")); advertencias.setAttribute("id", "advertencias");
globalThis.document = { body, createElement: (t) => new El(t), getElementById: (id) => body.buscar(id) };
globalThis.window = globalThis; globalThis.self = globalThis;
window.location = { protocol: "http:", hostname: "127.0.0.1", search: "?t=k" };
// MutationObserver de mentira: `repintarLista()` hace lo que el editor (pintarListaPlano) y avisa.
let observador = null;
globalThis.MutationObserver = class { constructor(f) { this.f = f; } observe(n, op) { observador = { f: this.f, n, op }; } };
const pedidos = [];
let respuestas = {};
window.fetch = async (ruta, op) => { pedidos.push([op.method, ruta, op.body ? JSON.parse(op.body) : null]);
  const r = respuestas[op.method + " " + ruta]; const datos = typeof r === "function" ? r() : r;
  return { ok: !datos || !datos.__estado, status: datos && datos.__estado || 200, json: async () => datos || {} }; };
let hojas = [{ indice: 0, nombre: "Planta", colocaciones: [{ id: "B1" }, { id: "B10" }] },
             { indice: 1, nombre: "Cortes", colocaciones: [{ id: "B3" }] }];
let activa = 0;
window.EditorUI = { hojasParaExportar: () => hojas, textoPlano: () => '{"version": 11}', hojaActiva: () => activa };
function repintarLista() {
  listaPlano.replaceChildren(...hojas[activa].colocaciones.map((c, i) => {
    const li = new El("li"); li.setAttribute("class", i === 0 ? "sel" : ""); li.textContent = c.id + " (centro 1; 2) · 1:50";
    return li; }));
  if (observador) observador.f([]);
}
respuestas["POST /api/dxf/revisar"] = { dxf: [
  { dxf: "A.dxf", estado: "cambiado", motivo: "el contenido cambió (el SHA-256 es otro)",
    detalles: [{ hoja: 0, nombre_hoja: "Planta", id: "B1" }, { hoja: 1, nombre_hoja: "Cortes", id: "B3" }] },
  { dxf: "N.dxf", estado: "no_verificado", motivo: "«N.dxf» está solo en la nube (OneDrive): no se descargó para revisarlo",
    detalles: [{ hoja: 0, nombre_hoja: "Planta", id: "B10" }] }] };
repintarLista();
const vm = require("vm");
const fs = require("fs");
globalThis.module = undefined;
for (const f of ARCHIVOS) vm.runInThisContext(fs.readFileSync(f, "utf-8"));
const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));
const marcas = () => listaPlano.children.map((li) => [li.textContent.split(" ")[0], li.className, li.title]);
const avisos = () => document.getElementById("avisos-dxf-cambiados");
const ayuda = () => document.getElementById("ayuda-dxf-cambiados");
"""


def panel(codigo: str, antes: str = ""):
    archivos = json.dumps([str(SERVIDOR), str(LOGICA), str(PANEL)])
    return node(f"const ARCHIVOS = {archivos};" + DOM_FALSO.replace("const vm = require", antes + "\nconst vm = require") +
                f"(async () => {{ const salida = await (async () => {{ {codigo} }})();"
                "process.stdout.write(JSON.stringify(salida)); process.exit(0); })();")


def test_al_arrancar_revisa_avisa_y_marca_los_de_la_hoja_activa():
    r = panel("""
      await esperar(20);
      const ids = panel.children.map((c) => c.id || c.tagName);
      return [pedidos, ids, avisos().hidden, avisos().children.map((li) => [li.className, li.textContent, li.getAttribute("title")]), marcas(),
              EditorPanelRevisarDxf.desactualizados().map((i) => i.dxf)];""")
    pedidos, ids, oculta, lista, marcas, desactualizados = r
    assert pedidos == [["POST", "/api/dxf/revisar", {"plano": '{"version": 11}'}]]
    assert ids == ["lista-plano", "advertencias", "h3", "ayuda-dxf-cambiados", "avisos-dxf-cambiados"] and oculta is False
    assert lista[0][:2] == ["aviso dxf-cambiado", "«A.dxf» cambió. Hoja 1 («Planta»): B1; Hoja 2 («Cortes»): B3."]
    assert lista[0][2].startswith("El DXF «A.dxf» cambió desde que se exportó")  # el completo, en el title
    assert lista[1][0] == "info no-verificado" and "solo en la nube" in lista[1][1] and "Hoja 1 («Planta»): B10" in lista[1][1]
    assert marcas[0][:2] == ["B1", "sel dxf-cambiado"] and "SHA-256" in marcas[0][2]
    assert marcas[1] == ["B10", "", ""]  # «no verificado» no se marca; B10 no es B1
    assert desactualizados == ["A.dxf"]


def test_al_cambiar_de_hoja_marca_la_otra_y_al_quitar_el_detalle_se_va_el_aviso():
    r = panel("""
      await esperar(20);
      activa = 1; repintarLista();
      const otra = marcas();
      activa = 0; hojas[0].colocaciones = [{ id: "B10" }]; repintarLista();  // el usuario quitó B1
      const sinB1 = [marcas(), avisos().children[0].textContent];
      const n = pedidos.length;
      await esperar(900);  // cambiaron los detalles: vuelve a preguntar
      return [otra, sinB1, n, pedidos.length];""")
    otra, sin_b1, n, despues = r
    assert otra == [["B3", "sel dxf-cambiado", otra[0][2]]] and "A.dxf" in otra[0][2]
    assert sin_b1[0] == [["B10", "sel", ""]] and "Hoja 2 («Cortes»): B3" in sin_b1[1] and "B1;" not in sin_b1[1]
    assert n == 1 and despues == 2


def test_una_respuesta_sin_cambios_quita_las_marcas_y_esconde_la_lista():
    r = panel("""
      await esperar(20);
      respuestas["POST /api/dxf/revisar"] = { dxf: [] };
      const lista = await EditorPanelRevisarDxf.revisar();
      return [lista, marcas(), avisos().hidden, ayuda().hidden];""")
    assert r == [[], [["B1", "sel", ""], ["B10", "", ""]], True, True]


def test_la_instruccion_sale_una_vez_y_solo_si_hay_cambiados():
    r = panel("""
      await esperar(20);
      const con = [ayuda().hidden, ayuda().textContent, avisos().textContent.includes("Quite")];
      respuestas["POST /api/dxf/revisar"] = { dxf: [{ dxf: "N.dxf", estado: "no_verificado", motivo: "x",
        detalles: [{ hoja: 0, nombre_hoja: "Planta", id: "B10" }] }] };
      await EditorPanelRevisarDxf.revisar();
      return [con, ayuda().hidden, avisos().hidden];""")
    assert r == [[False, "Quite el detalle viejo y agréguelo de nuevo.", False], True, False]


def test_si_el_servidor_no_responde_devuelve_null_y_deja_lo_que_habia():
    r = panel("""
      await esperar(20);
      respuestas["POST /api/dxf/revisar"] = { __estado: 500, error: "falló" };
      return [await EditorPanelRevisarDxf.revisar(), EditorPanelRevisarDxf.desactualizados().length];""")
    assert r == [None, 1]


def test_al_abrir_otro_plano_vuelve_a_revisar():
    r = panel("await esperar(20); EditorPanelRevisarDxf.alAbrir(); await esperar(20); return pedidos.length;")
    assert r == 2


def test_sin_servidor_no_hace_nada():
    r = panel("await esperar(20); return [pedidos.length, panel.children.length, await EditorPanelRevisarDxf.revisar(),"
              " EditorPanelRevisarDxf.desactualizados()];",
              antes='window.location = { protocol: "file:" };')
    assert r == [0, 2, [], []]


# --- el cliente, el gancho y el HTML ---------------------------------------------------------------

def test_el_cliente_pide_la_ruta():
    r = node(f"const S = require({json.dumps(str(SERVIDOR))}); const pedidos = [];"
             "const c = S.crearCliente({ token: 'k' }, async (ruta, op) => { pedidos.push([op.method, ruta, JSON.parse(op.body)]);"
             " return { ok: true, status: 200, json: async () => ({ dxf: [] }) }; });"
             "(async () => { const r = await c.revisarDxf('{}'); process.stdout.write(JSON.stringify([r, pedidos])); })();")
    assert r == [{"dxf": []}, [["POST", "/api/dxf/revisar", {"plano": "{}"}]]]


def test_al_abrir_un_plano_el_editor_pide_revisar():
    ui = (CARPETA / "editor_ui.js").read_text(encoding="utf-8")
    abrir = ui[ui.index("function abrirHojas("):ui.index("function hojasLeidas(")]
    assert "window.EditorPanelRevisarDxf.alAbrir()" in abrir


def test_scripts_en_orden_y_sin_nada_externo():
    html = (CARPETA / "editor.html").read_text(encoding="utf-8")
    assert html.index("/*@@JS_PANEL_DXF@@*/") < html.index("/*@@JS_REVISAR_DXF@@*/") < html.index(
        "/*@@JS_PANEL_REVISAR_DXF@@*/") < html.index("/*@@JS_COMPONER@@*/")
    assert MARCADORES["/*@@JS_REVISAR_DXF@@*/"] == "editor_revisar_dxf.js"
    assert MARCADORES["/*@@JS_PANEL_REVISAR_DXF@@*/"] == "editor_panel_revisar_dxf.js"
    for archivo in (LOGICA, PANEL):
        assert not re.search(r"https?://|xmlns|<img|<link|<script", archivo.read_text(encoding="utf-8")), archivo
