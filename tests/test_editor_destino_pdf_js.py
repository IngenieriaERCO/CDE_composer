"""El cuadro «¿Dónde dejar el PDF?» de «Componer PDF» y la subida a SharePoint (editor_destino_pdf.js y
editor_panel_destino_pdf.js), con el mismo DOM de mentira de test_editor_componer_js.py. Datos inventados."""

import json
import re

import pytest
from test_editor_componer_js import (
    CARPETA,
    DOM_FALSO,
    LOGICA,
    PANEL,
    SERVIDOR,
    TERMINADA,
    node,
)

from componedor.editor_html import MARCADORES

DESTINO = CARPETA / "editor_destino_pdf.js"
PANEL_DESTINO = CARPETA / "editor_panel_destino_pdf.js"
SHAREPOINT = CARPETA / "editor_sharepoint.js"

ENTREGABLES = [{"clase": "carpeta", "drive": "d1", "item": None, "texto": "Proyecto Sintético"},
               {"clase": "carpeta", "drive": "d1", "item": "c_ent", "texto": "02_Entregables"}]

# El explorador (editor_panel_abrir.js) y los cuadros (editor_dialogo.js), de mentira: `eleccion` responde los
# cuadros en orden; `explorador` es lo que se elige; `subidas`, cómo termina cada subida.
DOBLES = """
      const preguntas = []; let eleccion = []; let explorador = null; const pedidasAlExplorador = [];
      window.EditorDialogo = { preguntar: async (o) => { preguntas.push(o); return eleccion.shift(); } };
      let subidas = [{ estado: "terminada" }]; const subidos = []; let reintentar = null; let textoReintento = null;
      window.EditorPanelAbrir = {
        elegirCarpeta: async (c) => { pedidasAlExplorador.push(c); return explorador; },
        seguirSubida: async (pdf, decir) => { subidos.push(pdf); decir("Subiendo…"); const f = subidas.shift() || { estado: "terminada" };
          return f.estado === "terminada" ? { estado: "terminada", resultado: { nombre: pdf.nombre, origen: { drive: "d1",
            item: "p9", etag: '"{p9},1"', carpeta: "c_ent", en_raiz: false, nombre: pdf.nombre } } } : f; },
        ofrecerReintento: (t, f) => { textoReintento = t; reintentar = f; }, quitarReintento: () => {} };
      let origenPdf = null; let origenSp = null;
      Object.assign(window.EditorUI, { origenSp: () => origenSp, ponerOrigenPdf: (o) => { origenPdf = o; } });
      respuestas["GET /api/componer/resultados"] = { id: null, texto: "C:/Prueba/resultados", aviso: null };
      respuestas["GET /api/sharepoint/estado"] = { disponible: true, cuenta: "prueba@ejemplo.invalid" };
      respuestas["POST /api/sharepoint/propuesta"] = { camino: MIGAS, motivo: "entregables" };
      respuestas["POST /api/sharepoint/revisar_destino"] = { conflictos: [] };
      const id = (i) => document.getElementById(i);
      const radio = async (i) => { ["destino-pdf-equipo", "destino-pdf-sharepoint"].forEach((r) => { id(r).checked = r === i; });
        id(i).oyentes.change[0](); await esperar(20); };
      const pulsado = () => { const p = boton.click(); return { p }; };
      const componerPedido = () => pedidos.filter((p) => p[1] === "/api/componer");
""".replace("MIGAS", json.dumps(ENTREGABLES))


def panel(codigo: str):
    archivos = json.dumps([str(f) for f in (SERVIDOR, SHAREPOINT, DESTINO, LOGICA, PANEL_DESTINO, PANEL)])
    return node(f"const ARCHIVOS = {archivos};" + DOM_FALSO + DOBLES + TERMINADA +
                f"(async () => {{ const salida = await (async () => {{ {codigo} }})();"
                "process.stdout.write(JSON.stringify(salida)); process.exit(0); })();")


def logica(codigo: str):
    return node(f"const D = require({json.dumps(str(DESTINO))});"
                f"process.stdout.write(JSON.stringify((() => {{ {codigo} }})()));")


# --- lógica ------------------------------------------------------------------------------------------

def test_carpeta_inicial_no_arrastra_la_de_otro_proyecto():
    otro = [{"clase": "carpeta", "drive": "d1", "item": "c_otro", "texto": "02_Entregables"}]
    r = logica(f"""const A = {{ camino: {json.dumps(ENTREGABLES)}, motivo: "entregables" }};
      const B = {{ camino: {json.dumps(otro)}, motivo: "entregables" }}, S = {{ camino: A.camino, motivo: "reciente" }};
      const elegida = {{ drive: "d1", item: "mia", texto: "Mía" }};
      const rec = {{ clave: D.clave(A, "Obra.json"), destino: elegida }};
      return [D.carpetaInicial(A, "Obra.json", null).texto, D.carpetaInicial(A, "Obra2.json", rec).item,
        D.carpetaInicial(B, "Obra.json", rec).item, D.carpetaInicial(S, "Obra.json", null), D.carpetaInicial(null, "Obra.json", rec),
        D.carpetaInicial(S, "x.json", {{ clave: D.clave(S, "x.json"), destino: elegida }}).item];""")
    assert r[0] == "Proyecto Sintético / 02_Entregables"
    assert r[1] == "mia"  # mismo proyecto: la que eligió en la sesión
    assert r[2] == "c_otro"  # otro proyecto: su carpeta de entregables
    assert r[3] is None and r[4] is None  # sin deducir: hay que elegirla (la última puede ser de otro proyecto)
    assert r[5] == "mia"


def test_una_biblioteca_o_un_sitio_no_es_una_carpeta():
    assert logica("""return [D.destinoDe([]), D.destinoDe(null), D.destinoDe([{ clase: "sitio", id: "s", texto: "S" }]),
      D.destinoDe([{ clase: "sitios", texto: "Sitios" }, { clase: "carpeta", drive: "d", item: null, texto: "Docs" }]).item];
    """) == [None, None, None, None]


def test_el_cuadro_de_conflicto_tiene_los_tres_botones_de_r2b():
    r = logica('return D.preguntaConflicto("Obra.pdf");')
    assert [b["texto"] for b in r["botones"]] == ["Guardar como copia", "Reemplazar de todos modos", "Cancelar"]
    assert [b["id"] for b in r["botones"]] == ["btn-guardar-copia", "btn-reemplazar-igual", "btn-cancelar-conflicto"]


# --- el cuadro -----------------------------------------------------------------------------------------

def test_este_equipo_compone_en_resultados_sin_subir_nada():
    r = panel("""const { p } = pulsado(); await esperar(20);
      const cuadro = textoCaja(), nombre = id("nombre-nuevo-pdf").value, antes = componerPedido().length;
      await id("btn-componer-con-nombre").click(); await p;
      return [cuadro, nombre, antes, componerPedido()[0][2], subidos.length, textoCaja()];""")
    assert "Este equipo" in r[0] and "SharePoint" in r[0] and "C:/Prueba/resultados" in r[0] and r[1] == "Obra"
    assert "todavía no tiene nombre" not in r[0]
    assert r[2] == 0 and r[3] == {"plano": '{"version": 8}', "nombre": "Obra", "hoja": None,
                                      "archivo": "Obra.json"}
    assert r[4] == 0 and "PDF listo" in r[5]


def test_otra_carpeta_manda_su_id_y_se_recuerda():
    r = panel("""respuestas["POST /api/componer/carpeta"] = { carpeta: { id: "k-1", texto: "D:/Entregas", aviso: "Esta carpeta está sincronizada con OneDrive: x" } };
      let { p } = pulsado(); await esperar(20);
      await id("btn-cambiar-carpeta-pdf").click();
      const cuadro = textoCaja(); id("nombre-nuevo-pdf").value = "Obra final";
      await id("btn-componer-con-nombre").click(); await p;
      ({ p } = pulsado()); await esperar(20);
      const otra = [textoCaja(), id("nombre-nuevo-pdf").value];
      await id("btn-cancelar-nombre-pdf").click(); await p;
      return [cuadro, pedidos.find((x) => x[1] === "/api/componer/carpeta")[2], componerPedido().map((x) => x[2].carpeta), otra, caja().hidden];""")
    assert "D:/Entregas" in r[0] and "sincronizada con OneDrive" in r[0]
    assert r[1] == {"actual": None} and r[2] == ["k-1"]  # solo el id; cancelar no compone
    assert "D:/Entregas" in r[3][0] and r[3][1] == "Obra final" and r[4] is True


def test_cancelar_el_cuadro_de_windows_deja_la_carpeta_como_estaba():
    r = panel("""respuestas["POST /api/componer/carpeta"] = { carpeta: null };
      const { p } = pulsado(); await esperar(20); await id("btn-cambiar-carpeta-pdf").click();
      const cuadro = textoCaja(); docOyentes.keydown({ key: "Escape" }); await p; return [cuadro, componerPedido().length];""")
    assert "C:/Prueba/resultados" in r[0] and r[1] == 0


def test_sharepoint_propone_entregables_compone_y_sube_una_sola_vez():
    r = panel("""let { p } = pulsado(); await esperar(20); await radio("destino-pdf-sharepoint");
      const cuadro = textoCaja(); await id("btn-componer-con-nombre").click(); await p; await esperar(20);
      const D = window.EditorPanelDestinoPdf;
      return [cuadro, componerPedido()[0][2], subidos, textoCaja(), D.subidoDe("c-1"), D.subidoDe("c-2"), preguntas.length, mensajes.pop()];""")
    assert "Proyecto Sintético / 02_Entregables" in r[0] and "también" in r[0].lower()
    assert "carpeta" not in r[1]  # el local, en resultados: respaldo
    assert r[2] == [{"tarea": "c-1", "drive": "d1", "carpeta": "c_ent", "nombre": "Obra.pdf"}]
    assert "PDF subido a SharePoint: «Obra.pdf»" in r[3] and r[6] == 0
    assert r[4] == {"nombre": "Obra.pdf", "carpeta": "Proyecto Sintético / 02_Entregables"} and r[5] is None
    assert r[7][0] == "ok" and "También queda en este equipo: «Obra.pdf»" in r[7][1]


def test_sin_deducir_la_carpeta_hay_que_elegirla():
    r = panel(f"""respuestas["POST /api/sharepoint/propuesta"] = {{ camino: {json.dumps(ENTREGABLES)}, motivo: "reciente" }};
      const {{ p }} = pulsado(); await esperar(20); await radio("destino-pdf-sharepoint");
      const cuadro = textoCaja(); await id("btn-componer-con-nombre").click();
      const error = id("error-nombre-pdf").textContent, n = componerPedido().length;
      explorador = {json.dumps(ENTREGABLES)}; await id("btn-cambiar-carpeta-pdf").click();
      const elegida = id("carpeta-pdf").textContent; await id("btn-componer-con-nombre").click(); await p; await esperar(20);
      return [cuadro, error, n, elegida, subidos.length];""")
    assert "no se pudo deducir" in r[0] and "02_Entregables" not in r[0]
    assert r[1] == "Elija la carpeta de SharePoint con «Cambiar carpeta…»." and r[2] == 0
    assert "02_Entregables" in r[3] and r[4] == 1


@pytest.mark.parametrize(("estado", "texto"), [
    ({"disponible": True, "cuenta": None}, "iniciar sesión"), ({"sin_conexion": True}, "no hay conexión"),
    ({"disponible": False, "motivo": "Falta la sección"}, "Falta la sección"),
    ({"__estado": 500, "error": "algo falló"}, "algo falló")])
def test_sin_sesion_o_sin_conexion_lo_dice_y_este_equipo_sigue(estado, texto):
    r = panel(f"""respuestas["GET /api/sharepoint/estado"] = {json.dumps(estado)};
      const {{ p }} = pulsado(); await esperar(20); await radio("destino-pdf-sharepoint"); const cuadro = textoCaja();
      await radio("destino-pdf-equipo"); await id("btn-componer-con-nombre").click(); await p;
      return [cuadro, textoCaja(), subidos.length];""")
    assert "sin elegir" in r[0] and texto in r[0] and "PDF listo" in r[1] and r[2] == 0


SUBIR = """const { p } = pulsado(); await esperar(20); await radio("destino-pdf-sharepoint");
      await id("btn-componer-con-nombre").click(); await p; await esperar(20);"""
EXISTE = """respuestas["POST /api/sharepoint/revisar_destino"] = () => ({ conflictos:
        pedidos[pedidos.length - 1][2].archivos.map((a) => a.nombre).filter((n) => ["Obra.pdf", "Obra_v2.pdf"].includes(n)) });
      respuestas["POST /api/sharepoint/nombre_libre"] = { nombre: "Obra_v3.pdf" };"""


def test_si_ya_existe_pregunta_y_reemplaza():
    r = panel(EXISTE + 'eleccion = ["reemplazar"];' + SUBIR + "return [preguntas.map((q) => q.id), subidos];")
    assert r[0] == ["dialogo-conflicto-sharepoint"]
    assert r[1] == [{"tarea": "c-1", "drive": "d1", "carpeta": "c_ent", "nombre": "Obra.pdf", "reemplazar": True}]


def test_si_ya_existe_copia_con_el_siguiente_nombre_libre():
    r = panel(EXISTE + """eleccion = ["copia", { valor: true, texto: "Obra_v2" }, { valor: true, texto: "Obra_v3.pdf" }];"""
              + SUBIR + "return [preguntas.map((q) => [q.id, q.campo && q.campo.valor, q.error]), subidos.map((s) => [s.nombre, s.reemplazar])];")
    assert r[0][1][:2] == ["dialogo-copia-sharepoint", "Obra_v3.pdf"]  # propone el libre
    assert "Ya existe «Obra_v2.pdf»" in r[0][2][2]  # escribió uno ocupado: vuelve a preguntar
    assert r[1] == [["Obra_v3.pdf", None]]


@pytest.mark.parametrize("eleccion", ['["cancelar"]', '["copia", { valor: false, texto: "x" }]'])
def test_cancelar_el_conflicto_no_sube_y_el_pdf_queda(eleccion):
    r = panel(EXISTE + f"eleccion = {eleccion};" + SUBIR + "return [subidos.length, textoCaja(), window.EditorPanelDestinoPdf.subidoDe('c-1')];")
    assert r[0] == 0 and "El PDF no se subió a SharePoint. Queda en este equipo: «Obra.pdf»." in r[1] and r[2] is None


def test_si_aparece_uno_mientras_sube_vuelve_a_preguntar():
    r = panel("""subidas = [{ estado: "fallida", codigo: 409, error: "Ya existe" }]; eleccion = ["reemplazar"];""" + SUBIR
              + "return [preguntas.length, subidos.map((s) => s.reemplazar || false), textoCaja()];")
    assert r[0] == 1 and r[1] == [False, True] and "PDF subido" in r[2]


def test_si_falla_la_subida_reintentar_no_vuelve_a_componer_ni_a_preguntar():
    r = panel(EXISTE + """eleccion = ["reemplazar"]; subidas = [{ estado: "fallida", codigo: 503, error: "Se cortó la conexión." }];""" + SUBIR
              + """const fallo = [textoReintento, textoCaja()]; await reintentar();
      return [fallo, componerPedido().length, preguntas.length, subidos.length, textoCaja()];""")
    assert "está listo en este equipo" in r[0][0] and "Se cortó la conexión." in r[0][1]
    assert r[1:4] == [1, 1, 2] and "PDF subido a SharePoint" in r[4]


def test_el_pdf_junto_al_plano_actualiza_su_version_para_guardar():
    r = panel("""origenSp = { drive: "d1", item: "pl", etag: '"{pl},1"', carpeta: "c_ent", en_raiz: false, nombre: "Obra.json" };""" + SUBIR
              + "return origenPdf;")
    assert r["item"] == "p9" and r["etag"] == '"{p9},1"'
    r = panel("""origenSp = { drive: "d1", item: "pl", etag: '"{pl},1"', carpeta: "c_otra", en_raiz: false, nombre: "Obra.json" };""" + SUBIR
              + "return origenPdf;")
    assert r is None  # es otra carpeta: no es el PDF del plano


def test_componer_y_guardar_los_dos_no_pregunta_ni_sube():
    """R2b llama a componer({ sinDestino: true }): compone en resultados y lo sube ese flujo, una sola vez."""
    r = panel("""const { p } = pulsado(); await esperar(20); await radio("destino-pdf-sharepoint");
      await id("btn-componer-con-nombre").click(); await p; await esperar(20); const antes = subidos.length;
      await window.EditorPanelComponer.componer({ sinDestino: true }); await esperar(20);
      return [antes, subidos.length, componerPedido().map((x) => x[2].carpeta || null), !!window.EditorPanelComponer.ultimoPdf()];""")
    assert r == [1, 1, [None, None], True]


def test_plano_sin_nombre_un_solo_cuadro():
    r = panel("""archivo = null; const { p } = pulsado(); await esperar(20); const cuadro = textoCaja();
      await id("btn-componer-con-nombre").click(); const error = id("error-nombre-pdf").textContent;
      id("nombre-nuevo-pdf").value = "Vía 3"; await id("btn-componer-con-nombre").click(); await p;
      return [cuadro, error, componerPedido()[0][2].nombre];""")
    assert "todavía no tiene nombre" in r[0] and "¿Dónde dejar el PDF?" in r[0]
    assert r[1] == "Escriba un nombre para el PDF." and r[2] == "Vía 3"


def test_otra_carpeta_bloqueada_ofrece_resultados():
    r = panel("""respuestas["GET /api/componer/c-1"] = { id: "c-1", estado: "fallida", error: { codigo: "PDF_BLOQUEADO",
        mensaje: "No se pudo guardar", nombre_propuesto: "Obra_2", otra_carpeta: true } };
      respuestas["POST /api/componer/c-1/nombre"] = { id: "c-1", estado: "terminada", resultado: { archivo: "Obra_2.pdf",
        pedido: "Obra_2.pdf", paginas: 1, mb: 0.1, carpeta: "resultados", avisos: [] } };
      const { p } = pulsado(); await esperar(20); await id("btn-componer-con-nombre").click(); await p;
      await id("btn-guardar-en-resultados").click(); return [pedidos[pedidos.length - 1][2], textoCaja()];""")
    assert r[0] == {"nombre": "Obra_2", "en_resultados": True} and "PDF listo" in r[1]


# --- editor.html y reglas ---------------------------------------------------------------------------------

def test_marcadores_orden_y_sin_enlaces_externos():
    html = (CARPETA / "editor.html").read_text(encoding="utf-8")
    assert MARCADORES["/*@@JS_DESTINO_PDF@@*/"] == "editor_destino_pdf.js"
    assert MARCADORES["/*@@JS_PANEL_DESTINO_PDF@@*/"] == "editor_panel_destino_pdf.js"
    orden = [html.index(f"/*@@JS_{m}@@*/") for m in ("PANEL_ABRIR", "DESTINO_PDF", "COMPONER", "PANEL_DESTINO_PDF", "PANEL_COMPONER")]
    assert orden == sorted(orden)
    for archivo in (DESTINO, PANEL_DESTINO):
        assert not re.search(r"https?://|xmlns|<img|<link|<script|innerHTML", archivo.read_text(encoding="utf-8"))


def test_guardar_no_marca_un_pdf_que_ya_se_subio():
    """La pantalla se prueba en Edge; aquí, que la casilla de R2b mira lo que ya subió «Componer PDF»."""
    codigo = (CARPETA / "editor_panel_abrir.js").read_text(encoding="utf-8")
    assert "casilla.checked = vigente && !subido;" in codigo and "Subir también el PDF" in codigo
