"""F5, R2b: la lógica del PDF junto al plano en «Guardar ▸ SharePoint» (editor_sharepoint.js, en Node): cuándo el PDF
está al día, su nombre, qué se revisa antes de subir, los cuadros y el texto del avance. Datos sintéticos."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import componedor

NODE = shutil.which("node")
CARPETA_JS = Path(componedor.__file__).parent / "editor"
con_node = pytest.mark.skipif(NODE is None, reason="Node no está instalado")

ORIGEN = {"drive": "drvSintetico", "item": "plano1", "etag": '"{plano1},3"', "carpeta": "carpetaA", "en_raiz": False,
          "carpeta_texto": "02_Entregables", "nombre": "Plano.json"}
ORIGEN_PDF = {**ORIGEN, "item": "pdf1", "etag": '"{pdf1},7"', "nombre": "Plano.pdf"}


def js(codigo: str):
    script = (f"const P = require({json.dumps(str(CARPETA_JS / 'editor_sharepoint.js'))});"
              f"const ORIGEN = {json.dumps(ORIGEN)}; const ORIGEN_PDF = {json.dumps(ORIGEN_PDF)};"
              f"process.stdout.write(JSON.stringify((function () {{ {codigo} }})()));")
    r = subprocess.run([NODE, "-e", script], capture_output=True, text=True, encoding="utf-8", check=False)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@con_node
def test_el_pdf_esta_al_dia_solo_si_es_de_este_mismo_texto():
    r = js("""const u = {tarea: "t1", texto: "{\\"a\\":1}"};
      return [P.pdfVigente(u, "{\\"a\\":1}"), P.pdfVigente(u, "{\\"a\\":2}"), P.pdfVigente(null, "x"),
        P.pdfVigente({tarea: "", texto: "x"}, "x"), P.pdfVigente({tarea: "t1", texto: "x"}, null)];""")
    assert r == [True, False, False, False, False]


@con_node
def test_nombre_del_pdf():
    assert js('return [P.nombrePdf("Plano.json"), P.nombrePdf("plano_v2.JSON"), P.nombrePdf("sin")];') == [
        "Plano.pdf", "plano_v2.pdf", "sin.pdf"]


@con_node
def test_que_se_revisa_antes_de_subir_los_dos():
    r = js("""const aqui = {drive: "drvSintetico", item: "carpetaA"};
      return [P.archivosParaRevisar(aqui, "Plano.json", ORIGEN, ORIGEN_PDF),
        P.archivosParaRevisar(aqui, "Plano.json", ORIGEN, null),
        P.archivosParaRevisar(aqui, "Plano_v2.json", ORIGEN, ORIGEN_PDF),
        P.archivosParaRevisar({drive: "drvSintetico", item: "otra"}, "Plano.json", ORIGEN, ORIGEN_PDF)];""")
    assert r[0] == [{"nombre": "Plano.json", "etag": '"{plano1},3"'}, {"nombre": "Plano.pdf", "etag": '"{pdf1},7"'}]
    assert r[1] == [{"nombre": "Plano.json", "etag": '"{plano1},3"'}, {"nombre": "Plano.pdf", "etag": None}]
    assert r[2] == [{"nombre": "Plano_v2.json", "etag": None}, {"nombre": "Plano_v2.pdf", "etag": None}]
    assert r[3] == [{"nombre": "Plano.json", "etag": None}, {"nombre": "Plano.pdf", "etag": None}]


@con_node
def test_un_solo_cuadro_para_los_dos_con_los_tres_botones_de_siempre():
    r = js('return [P.preguntaConflictoPar(["Plano.json", "Plano.pdf"]), P.preguntaConflictoPar(["Plano.pdf"]),'
           ' P.preguntaConflicto("Plano.json", 412)];')
    dos, uno, r2a = r
    assert "«Plano.json» y «Plano.pdf» ya están" in dos["texto"] and "«Plano.pdf» ya está" in uno["texto"]
    assert dos["id"] == r2a["id"] == "dialogo-conflicto-sharepoint"
    assert [(b["valor"], b["id"]) for b in dos["botones"]] == [(b["valor"], b["id"]) for b in r2a["botones"]] == [
        ("copia", "btn-guardar-copia"), ("reemplazar", "btn-reemplazar-igual"), ("cancelar", "btn-cancelar-conflicto")]
    assert "el mismo para los dos" in dos["nota"]


@con_node
def test_pregunta_si_el_pdf_no_esta_al_dia():
    viejo, ninguno = js("return [P.preguntaPdfViejo(true), P.preguntaPdfViejo(false)];")
    assert "cambió después" in viejo["texto"] and "no tiene un PDF" in ninguno["texto"]
    assert [(b["texto"], b["valor"]) for b in viejo["botones"]] == [
        ("Componer y guardar los dos", "componer"), ("Guardar solo el plano", "plano"), ("Cancelar", "cancelar")]


@con_node
def test_texto_del_avance():
    r = js('return [P.textoSubida("Plano.pdf", 5 * 1024 * 1024, 20 * 1024 * 1024), P.textoSubida("Plano.pdf", 0, 0)];')
    assert r[0].startswith("Subiendo «Plano.pdf» a SharePoint:") and "(25 %)" in r[0]
    assert "%" not in r[1]


def test_el_panel_sube_el_pdf_despues_del_plano():
    """La pantalla (editor_panel_abrir.js) se prueba en Edge; aquí, que usa lo de arriba y nunca manda rutas."""
    panel = (CARPETA_JS / "editor_panel_abrir.js").read_text(encoding="utf-8")
    for texto in ("Subir también el PDF", "P.pdfVigente(", "P.preguntaPdfViejo(", "P.archivosParaRevisar(",
                  "P.preguntaConflictoPar(", "\"revisar_destino\"", "\"subir_pdf\"", "subidaSharePoint(",
                  "Reintentar subida", "UI().ponerOrigenPdf(r.origen_pdf)", "con_pdf: conPdf === true"):
        assert texto in panel, texto
    assert "ruta" not in panel.split('"subir_pdf"', 1)[1].split(";", 1)[0]  # solo el id de la composición
    componer = (CARPETA_JS / "editor_panel_componer.js").read_text(encoding="utf-8")
    assert "ultimoPdf" in componer and "x.enviado = { tarea: r.tarea.id, texto, destino, nombre }" in componer
    assert "componer({ sinDestino: true })" in panel  # «Componer y guardar los dos»: sin cuadro ni segunda subida
