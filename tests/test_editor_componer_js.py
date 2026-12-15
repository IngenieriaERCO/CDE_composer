"""«Componer PDF» en el editor (F1), en Node: la lógica (editor_componer.js), los pedidos del cliente
(editor_servidor.js con un fetch de mentira), el panel (editor_panel_componer.js) con un DOM mínimo de
mentira, y el lugar del botón y de los dos <script> en editor.html."""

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
LOGICA = CARPETA / "editor_componer.js"
PANEL = CARPETA / "editor_panel_componer.js"
SERVIDOR = CARPETA / "editor_servidor.js"


def node(script: str):
    r = subprocess.run([NODE, "-e", script], capture_output=True, text=True, encoding="utf-8", check=False,
                       timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def logica(codigo: str):
    return node(f"const C = require({json.dumps(str(LOGICA))});"
                f"process.stdout.write(JSON.stringify((function () {{ {codigo} }})()));")


# --- lógica ---------------------------------------------------------------------------------------

def test_sintaxis_de_los_dos_modulos():
    for archivo in (LOGICA, PANEL):
        r = subprocess.run([NODE, "--check", str(archivo)], capture_output=True, text=True, check=False)
        assert r.returncode == 0, r.stderr


def test_pendientes_por_hoja_solo_los_bloques_sin_exportar():
    hojas = [{"indice": 0, "nombre": "Planta", "colocaciones": [{"id": "a"}, {"id": "Zona_01", "bloque": {}}]},
             {"indice": 1, "nombre": "Cortes", "colocaciones": [{"id": "b"}]},
             {"indice": 2, "nombre": "Perfil", "colocaciones": [{"id": "X", "bloque": {"zona": {}}}, {"id": "Y", "bloque": {}}]}]
    r = logica(f"const p = C.pendientes({json.dumps(hojas)}); return [p, C.textoPendientes(p), C.pendientes([]), C.pendientes(null)];")
    assert r[0] == [{"hoja": 0, "nombreHoja": "Planta", "bloques": ["Zona_01"]},
                    {"hoja": 2, "nombreHoja": "Perfil", "bloques": ["X", "Y"]}]
    assert r[1] == ["Hoja 1 («Planta»): Zona_01", "Hoja 3 («Perfil»): X, Y"]
    assert r[2] == r[3] == []
    # Lo que manda el servidor (PENDIENTES) se escribe igual.
    servidor = [{"hoja": 1, "nombre_hoja": "Cortes", "bloques": ["Zona_02"]}]
    assert logica(f"return C.textoPendientes({json.dumps(servidor)});") == ["Hoja 2 («Cortes»): Zona_02"]


def test_nombre_y_cuerpo():
    r = logica('return [C.nombrePdf("Obra.json"), C.nombrePdf("Obra.hojas.json"), C.nombrePdf(null), '
               'C.nombrePdf("sub/Vía Ñ.JSON"), C.cuerpo("{}", "Obra"), C.cuerpo("{}", "", 2)];')
    assert r[:4] == ["Obra", "Obra", "", "Vía Ñ"]
    assert r[4] == {"plano": "{}", "nombre": "Obra", "hoja": None}
    assert r[5] == {"plano": "{}", "nombre": "", "hoja": 2}


def test_etapas_y_linea_de_avance():
    fotos = [{"estado": "en_cola", "avance": {}},
             {"estado": "en_curso", "avance": {"stage": "revisar", "message": "Revisando el plano…"}},
             {"estado": "en_curso", "avance": {"stage": "componer", "message": "Componiendo 3 hoja(s)…"}},
             {"estado": "en_curso", "cancelando": True, "avance": {"stage": "guardar"}}]
    r = logica(f"const f = {json.dumps(fotos)}; return f.map((x) => [C.etapa(x).numero, C.textoAvance(x, 75)]);")
    assert r[0] == [0, "En espera · lleva 1 min 15 s"]
    assert r[1] == [1, "Paso 1 de 3 · Revisando el plano… · lleva 1 min 15 s"]
    assert r[2] == [2, "Paso 2 de 3 · Componiendo 3 hoja(s)… · lleva 1 min 15 s"]
    assert r[3] == [3, "Cancelando · Paso 3 de 3 · Guardando el PDF…" + " · lleva 1 min 15 s"]
    assert logica("return [C.duracion(0), C.duracion(59.4), C.duracion(3600)];") == ["0 s", "59 s", "60 min 00 s"]


def test_resultado_avisos_y_error():
    r = {"archivo": "Obra_20261215-090807.pdf", "pedido": "Obra.pdf", "renombrado": True, "paginas": 2, "mb": 1.26,
         "avisos": [{"hoja": 1, "nombre_hoja": "Cortes", "texto": "el detalle a se traslapa"},
                    {"hoja": None, "nombre_hoja": None, "texto": "suelto"}]}
    s = logica(f"const r = {json.dumps(r)}; return [C.textoResultado(r), C.avisosPorHoja(r.avisos), "
               "C.textoResultado({archivo: 'A.pdf', paginas: 1, mb: 0.04, avisos: []}), "
               "C.textoError({error: {mensaje: 'No se pudo', consejo: 'Haga esto'}}), C.textoError({})];")
    assert s[0] == ("PDF listo: Obra_20261215-090807.pdf · 2 página(s) · 1,3 MB. Ya había un «Obra.pdf»: no se pisó; "
                    "el nuevo lleva la fecha y la hora. 2 advertencia(s): están en el panel Advertencias.")
    assert s[1] == ["Hoja 2 («Cortes») · el detalle a se traslapa", "suelto"]
    assert s[2] == "PDF listo: A.pdf · 1 página(s) · 41 KB. Sin advertencias."
    assert s[3] == "No se pudo\nHaga esto" and s[4] == "No se pudo componer el PDF."


def test_el_cliente_pide_las_rutas_de_componer():
    script = (f"const S = require({json.dumps(str(SERVIDOR))});"
              "const vistos = [];"
              "const f = async (ruta, op) => { vistos.push([op.method, ruta, op.body ? JSON.parse(op.body) : null]);"
              "  return { ok: true, json: async () => ({}) }; };"
              "const c = S.crearCliente({ token: 'k' }, f);"
              "(async () => { await c.componer({ plano: '{}', nombre: 'Obra', hoja: null }); await c.composicion('c-1');"
              "  await c.cancelarComposicion('c-1'); await c.abrirComposicion('c-1', 'carpeta');"
              "  await c.renombrarComposicion('c-1', 'Otra');"
              "  process.stdout.write(JSON.stringify(vistos)); })();")
    assert node(script) == [
        ["POST", "/api/componer", {"plano": "{}", "nombre": "Obra", "hoja": None}],
        ["GET", "/api/componer/c-1", None],
        ["POST", "/api/componer/c-1/cancelar", {}],
        ["POST", "/api/componer/c-1/abrir", {"que": "carpeta"}],
        ["POST", "/api/componer/c-1/nombre", {"nombre": "Otra"}]]


# --- el panel, con un DOM de mentira --------------------------------------------------------------

DOM_FALSO = r"""
class El {
  constructor(tag) { this.tagName = tag; this.atributos = {}; this.children = []; this.parentNode = null; this.oyentes = {};
    this.hidden = false; this.disabled = false; this.value = ""; this.className = ""; this._texto = ""; }
  setAttribute(a, v) { this.atributos[a] = String(v); if (a === "id") this.id = String(v); if (a === "class") this.className = String(v);
    if (a === "disabled") this.disabled = true; }
  getAttribute(a) { return a in this.atributos ? this.atributos[a] : null; }
  removeAttribute(a) { delete this.atributos[a]; }
  set textContent(t) { this._texto = String(t); this.children = []; }
  get textContent() { return this._texto + this.children.map((c) => c.textContent).join(""); }
  appendChild(c) { c.parentNode = this; this.children.push(c); return c; }
  replaceChildren(...cs) { this.children = []; cs.forEach((c) => this.appendChild(c)); }
  insertBefore(c, ref) { c.parentNode = this; const i = ref ? this.children.indexOf(ref) : -1;
    if (i < 0) this.children.push(c); else this.children.splice(i, 0, c); return c; }
  get nextSibling() { const p = this.parentNode; if (!p) return null; return p.children[p.children.indexOf(this) + 1] || null; }
  get lastChild() { return this.children[this.children.length - 1] || null; }
  addEventListener(t, f) { (this.oyentes[t] = this.oyentes[t] || []).push(f); }
  click() { return Promise.all((this.oyentes.click || []).map((f) => f({}))); }
  buscar(id) { if (this.id === id) return this; for (const c of this.children) { const r = c.buscar(id); if (r) return r; } return null; }
}
const body = new El("body");
const panel = new El("section");
const advertencias = panel.appendChild(new El("ul")); advertencias.setAttribute("id", "advertencias");
const boton = body.appendChild(new El("button")); boton.setAttribute("id", "btn-componer-pdf"); boton.disabled = true;
body.appendChild(panel);
const docOyentes = {};
globalThis.document = { body, createElement: (t) => new El(t), getElementById: (id) => body.buscar(id),
  addEventListener: (t, f) => (docOyentes[t] = f) };
globalThis.window = globalThis; globalThis.self = globalThis;
window.location = { protocol: "http:", hostname: "127.0.0.1", search: "?t=k" };
const pedidos = [];
let respuestas = {};
window.fetch = async (ruta, op) => { pedidos.push([op.method, ruta, op.body ? JSON.parse(op.body) : null]);
  const r = respuestas[op.method + " " + ruta]; const datos = typeof r === "function" ? r() : r;
  return { ok: !datos || !datos.__estado, status: datos && datos.__estado || 200, json: async () => datos || {} }; };
const mensajes = [];
let hojas = [{ indice: 0, nombre: "Planta", colocaciones: [{ id: "a" }] }];
window.EditorUI = { hojasParaExportar: () => hojas, textoPlano: () => '{"version": 8}', archivo: () => "Obra.json",
  mensaje: (t, tipo) => mensajes.push([tipo, t]) };
let exportadas = 0;
window.EditorPanelDxf = { exportarTodas: () => { exportadas++; } };
const vm = require("vm");
const fs = require("fs");
globalThis.module = undefined; // en `node -e` existe: los módulos se cargan como en el navegador (window.X)
for (const f of ARCHIVOS) vm.runInThisContext(fs.readFileSync(f, "utf-8"));
const caja = () => document.getElementById("caja-componer");
const textoCaja = () => caja().textContent;
const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));
"""


def panel(codigo: str):
    archivos = json.dumps([str(SERVIDOR), str(LOGICA), str(PANEL)])
    return node(f"const ARCHIVOS = {archivos};" + DOM_FALSO +
                f"(async () => {{ const salida = await (async () => {{ {codigo} }})();"
                "process.stdout.write(JSON.stringify(salida)); process.exit(0); })();")


def test_con_servidor_el_boton_se_habilita_y_los_avisos_van_bajo_advertencias():
    r = panel("const ids = panel.children.map((c) => c.id || c.tagName); "
              "return [boton.disabled, ids, caja().hidden, document.getElementById('avisos-componer').hidden];")
    assert r[0] is False
    assert r[1] == ["advertencias", "h3", "avisos-componer"]
    assert r[2] is True and r[3] is True


def test_con_pendientes_no_pide_nada_y_ofrece_exportar_todas():
    r = panel("hojas = [{ indice: 1, nombre: 'Cortes', colocaciones: [{ id: 'Zona_01', bloque: {} }] }];"
              "await boton.click();"
              "const t = textoCaja(); await document.getElementById('btn-componer-exportar').click();"
              "return [pedidos.length, t, exportadas, caja().hidden, mensajes.length];")
    assert r[0] == 0 and "Hoja 2 («Cortes»): Zona_01" in r[1] and "Exportar todas" in r[1]
    assert r[2] == 1 and r[3] is True and r[4] == 1


def test_compone_y_al_terminar_ofrece_abrir_y_pone_los_avisos():
    r = panel("""
      respuestas["POST /api/componer"] = { tarea: { id: "c-1", estado: "en_cola", avance: {} } };
      respuestas["GET /api/componer/c-1"] = { id: "c-1", estado: "terminada", avance: {}, resultado: {
        archivo: "Obra.pdf", pedido: "Obra.pdf", renombrado: false, paginas: 2, mb: 1.2, carpeta: "resultados",
        avisos: [{ hoja: 0, nombre_hoja: "Planta", texto: "se traslapa" }] } };
      respuestas["POST /api/componer/c-1/abrir"] = { ok: true };
      await boton.click();
      const t = textoCaja();
      await document.getElementById("btn-abrir-pdf").click();
      await document.getElementById("btn-abrir-carpeta-pdf").click();
      const avisos = document.getElementById("avisos-componer");
      return [pedidos, t, avisos.hidden, avisos.children.map((c) => c.textContent), mensajes[0][0]];""")
    pedidos, texto, oculto, avisos, tipo = r
    assert pedidos[0] == ["POST", "/api/componer", {"plano": '{"version": 8}', "nombre": "Obra", "hoja": None}]
    assert ["GET", "/api/componer/c-1", None] in pedidos
    assert pedidos[-2:] == [["POST", "/api/componer/c-1/abrir", {"que": "pdf"}],
                            ["POST", "/api/componer/c-1/abrir", {"que": "carpeta"}]]
    assert "PDF listo: Obra.pdf · 2 página(s)" in texto and "Abrir PDF" in texto and "Abrir carpeta" in texto
    assert oculto is False and avisos == ["Hoja 1 («Planta») · se traslapa"] and tipo == "aviso"


def test_si_ya_se_esta_componiendo_lo_dice():
    r = panel("""
      respuestas["POST /api/componer"] = { __estado: 409, error: "Ya se está componiendo un PDF en «resultados»." };
      await boton.click();
      return textoCaja();""")
    assert "No se empezó a componer" in r and "Ya se está componiendo" in r


def test_pendientes_que_encuentra_el_servidor_y_pdf_bloqueado_con_otro_nombre():
    r = panel("""
      respuestas["POST /api/componer"] = { tarea: { id: "c-1", estado: "en_cola", avance: {} } };
      respuestas["GET /api/componer/c-1"] = { id: "c-1", estado: "fallida", error: { codigo: "PENDIENTES",
        mensaje: "No se compone", pendientes: [{ hoja: 0, nombre_hoja: "Planta", bloques: ["Zona_09"] }] } };
      await boton.click();
      const pendientes = textoCaja();
      respuestas["POST /api/componer"] = { tarea: { id: "c-2", estado: "en_cola", avance: {} } };
      respuestas["GET /api/componer/c-2"] = { id: "c-2", estado: "fallida", error: { codigo: "PDF_BLOQUEADO",
        mensaje: "No se pudo guardar «Obra.pdf»: … Acrobat …", consejo: "Cierre el PDF", nombre_propuesto: "Obra_2" } };
      respuestas["POST /api/componer/c-2/nombre"] = { id: "c-2", estado: "terminada", resultado: {
        archivo: "Obra_3.pdf", pedido: "Obra_3.pdf", paginas: 1, mb: 0.1, carpeta: "resultados", avisos: [] } };
      await boton.click();
      const bloqueado = textoCaja();
      const campo = document.getElementById("nombre-pdf-componer");
      const propuesto = campo.value;
      campo.value = "Obra_3";
      await document.getElementById("btn-guardar-nombre-pdf").click();
      return [pendientes, bloqueado, propuesto, pedidos[pedidos.length - 1], textoCaja()];""")
    pendientes, bloqueado, propuesto, ultimo, final = r
    assert "Hoja 1 («Planta»): Zona_09" in pendientes
    assert "Acrobat" in bloqueado and "Cierre el PDF" in bloqueado and propuesto == "Obra_2"
    assert ultimo == ["POST", "/api/componer/c-2/nombre", {"nombre": "Obra_3"}]
    assert "PDF listo: Obra_3.pdf" in final


def test_cancelar_mientras_compone():
    r = panel("""
      let n = 0;
      respuestas["POST /api/componer"] = { tarea: { id: "c-1", estado: "en_cola", avance: {} } };
      respuestas["GET /api/componer/c-1"] = () => (++n < 3
        ? { id: "c-1", estado: "en_curso", avance: { stage: "componer", message: "Componiendo 2 hoja(s)…" } }
        : { id: "c-1", estado: "cancelada", avance: {} });
      respuestas["POST /api/componer/c-1/cancelar"] = { id: "c-1", estado: "en_curso", cancelando: true,
        avance: { stage: "componer" } };
      const pulsado = boton.click();
      await esperar(50);
      const enMarcha = textoCaja();
      await document.getElementById("btn-cancelar-componer").click();
      const cancelando = textoCaja();
      await pulsado;
      return [enMarcha, cancelando, textoCaja()];""")
    assert "Paso 2 de 3 · Componiendo 2 hoja(s)…" in r[0] and "Cancelar" in r[0]
    assert "Cancelando" in r[1]
    assert "Cancelado: no se guardó ningún PDF." in r[2]


def test_sin_servidor_el_boton_queda_apagado():
    archivos = json.dumps([str(SERVIDOR), str(LOGICA), str(PANEL)])
    script = (f"const ARCHIVOS = {archivos};"
              + DOM_FALSO.replace('window.location = { protocol: "http:"', 'window.location = { protocol: "file:"')
              + "process.stdout.write(JSON.stringify([boton.disabled, boton.title, !!caja()]));")
    deshabilitado, titulo, hay_caja = node(script)
    assert deshabilitado is True and "Abrir editor.bat" in titulo and not hay_caja


# --- editor.html ------------------------------------------------------------------------------------

def test_boton_junto_a_guardar_y_scripts_al_final():
    html = (CARPETA / "editor.html").read_text(encoding="utf-8")
    guardar = html.index('id="btn-menu-guardar"')
    boton = html.index('<button id="btn-componer-pdf" type="button" disabled')
    assert guardar < boton < html.index('id="btn-cargar-dxf"')
    assert ">Componer PDF</button>" in html
    # Lo que no se toca.
    assert '<button id="btn-cargar-dxf" type="button" disabled>Cargar DXF</button>' in html
    assert '<div id="panel-dxf" class="panel-dxf" hidden></div>' in html
    assert html.index("/*@@JS_PESTANAS_PANEL@@*/") < html.index("/*@@JS_COMPONER@@*/") < html.index(
        "/*@@JS_PANEL_COMPONER@@*/") < html.index("</body>")
    assert MARCADORES["/*@@JS_COMPONER@@*/"] == "editor_componer.js"
    assert MARCADORES["/*@@JS_PANEL_COMPONER@@*/"] == "editor_panel_componer.js"
    for archivo in ("editor_componer.js", "editor_panel_componer.js"):
        codigo = (CARPETA / archivo).read_text(encoding="utf-8")
        assert not re.search(r"https?://|xmlns|<img|<link|<script", codigo), archivo
