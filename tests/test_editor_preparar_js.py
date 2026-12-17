"""F5 (R1b-3 a R1b-5): la lógica del editor para abrir un plano v12 en cualquier equipo (editor_sharepoint.js,
editor_bloque_archivo.js y editor_componer.js, en Node) y que los módulos nuevos estén en editor.html.

Datos inventados: biblioteca «b!bibliotecaFalsa_01», archivos «PLANTA_EJEMPLO.dxf» y «Tablas.xlsx»."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import componedor
from componedor.editor_html import MARCADORES

NODE = shutil.which("node")
CARPETA_JS = Path(componedor.__file__).parent / "editor"
con_node = pytest.mark.skipif(NODE is None, reason="Node no está instalado")

DRIVE = "b!bibliotecaFalsa_01"


def js(codigo: str, modulo: str = "editor_sharepoint.js"):
    script = (f"const P = require({json.dumps(str(CARPETA_JS / modulo))});"
              f"process.stdout.write(JSON.stringify((function () {{ {codigo} }})()));")
    r = subprocess.run([NODE, "-e", script], capture_output=True, text=True, encoding="utf-8", check=False)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def plano_v12():
    """Un proyecto v12 con un bloque de SharePoint sin exportar, uno exportado, uno local y dos tablas."""
    return {
        "version": 12, "sharepoint": {"drive": DRIVE, "carpeta": "c_1", "nombre": "Proyecto Sintético"},
        "dxf": [
            {"id": "d1", "archivo": "sp:00_bloques/PLANTA_EJEMPLO.dxf", "item": "i_planta", "quickxor": "q1",
             "modificado": "2026-01-01T00:00:00Z", "bytes": 10, "sha256": "a" * 64},
            {"id": "d2", "archivo": "sp:00_bloques/sub/CORTE_A.dxf", "item": "i_corte", "drive": DRIVE,
             "quickxor": "q2", "sha256": "b" * 64},
            {"id": "d3", "archivo": "C:/datos/LOCAL.dxf", "sha256": "c" * 64},
        ],
        "hojas": [
            {"nombre": "Hoja 1",
             "detalles": [{"id": "x1", "origen": {"dxf": "d1"}},
                          {"id": "x2", "manifiesto": "p.manifest.json", "origen": {"dxf": "d2"}}],
             "tablas": [{"archivo": "sp:02_Tablas/Tablas.xlsx", "item": "i_tabla", "quickxor": "q3",
                         "sha256": "d" * 64},
                        {"archivo": "C:/datos/Local.xlsx"}]},
            {"nombre": "Hoja 2", "detalles": [{"id": "x3", "origen": {"dxf": "d1"}}],
             "tablas": [{"archivo": "sp:02_Tablas/Tablas.xlsx", "item": "i_tabla"}]},
        ],
    }


@con_node
def test_referencias_sp_una_por_archivo_con_su_version():
    refs = js(f"return P.referenciasSp({json.dumps(plano_v12())});")
    assert [(r["tipo"], r["archivo"], r["item"], r["drive"]) for r in refs] == [
        ("bloque", "sp:00_bloques/PLANTA_EJEMPLO.dxf", "i_planta", DRIVE),
        ("bloque", "sp:00_bloques/sub/CORTE_A.dxf", "i_corte", DRIVE),
        ("tabla", "sp:02_Tablas/Tablas.xlsx", "i_tabla", DRIVE),  # la tabla de las dos hojas, una sola vez
    ]
    assert refs[0]["quickxor"] == "q1" and refs[0]["bytes"] == 10 and refs[0]["sha256"] == "a" * 64


@con_node
def test_referencias_sp_sin_biblioteca_no_se_mandan():
    plano = plano_v12()
    del plano["sharepoint"]
    refs = js(f"return P.referenciasSp({json.dumps(plano)});")
    assert [r["item"] for r in refs] == ["i_corte"]  # solo la que trae su "drive"


@con_node
def test_referencias_locales_dice_cuales_sin_rutas():
    r = js(f"const l = P.referenciasLocales({json.dumps(plano_v12())}); return [l.map(P.textoLocal), P.AVISO_LOCALES];")
    assert r[0] == ["Bloque: LOCAL.dxf", "Tabla: Local.xlsx"]
    assert "referencias locales" in r[1] and "otros usuarios" in r[1]
    assert js('return P.referenciasLocales({version: 12, dxf: [{archivo: "sp:a.dxf"}], hojas: []});') == []


@con_node
def test_necesita_copia_v12_solo_si_pasa_de_una_version_anterior_a_la_12():
    codigo = """const v12 = {version: 12};
      return [P.necesitaCopiaV12({texto: "{}", version: 11}, v12), P.necesitaCopiaV12({texto: "{}", version: 12}, v12),
        P.necesitaCopiaV12({texto: "{}", version: 8}, {version: 11}),
        P.necesitaCopiaV12({texto: "{}", version: 8, copiado: true}, v12), P.necesitaCopiaV12(null, v12),
        P.textoCopiaV12("plano.antes_v12.20260101-000000.bak", 11)];"""
    r = js(codigo)
    assert r[:5] == [True, False, False, False, False]
    assert "%LOCALAPPDATA%\\Componedor\\copias\\plano.antes_v12.20260101-000000.bak" in r[5]
    assert "versión 11" in r[5]


@con_node
def test_resumen_preparar_separa_movidos_reemplazados_y_avisos():
    resultado = {"sin_conexion": "sin conexión", "archivos": [
        {"estado": "igual", "archivo": "sp:a.dxf", "bajado": True},
        {"estado": "igual", "archivo": "sp:a.dxf", "actual": {"archivo": "sp:nueva/a.dxf"}},
        {"estado": "reemplazado", "archivo": "sp:b.dxf", "mensaje": "M1", "actual": {"item": "i2"}},
        {"estado": "falta", "archivo": "sp:c.dxf", "mensaje": "M2"},
        {"estado": "cambiado", "archivo": "sp:d.dxf", "mensaje": "M3"},
        {"estado": "sin_verificar", "archivo": "sp:e.dxf", "mensaje": "no va"}]}
    r = js(f"const r = P.resumenPreparar({json.dumps(resultado)}); return [r.lineas, r.reemplazados.length, "
           "r.movidos.length, r.bajados, r.faltan];")
    assert r[0][0].startswith("SharePoint: sin conexión.")
    assert r[0][1:] == ["M2", "M3"]  # el reemplazado se pregunta aparte (decisión C)
    assert r[1:] == [1, 1, 1, 1]


@con_node
def test_cambiar_referencia_de_un_bloque_y_de_una_tabla():
    codigo = f"""const p = {json.dumps(plano_v12())};
      const n1 = P.cambiarReferencia(p, {{tipo: "bloque", drive: "{DRIVE}", item: "i_planta"}},
        {{archivo: "sp:00_bloques/PLANTA_EJEMPLO.dxf", item: "i_nuevo", quickxor: "qN", bytes: 20, sha256: "{'e' * 64}"}});
      const n2 = P.cambiarReferencia(p, {{tipo: "tabla", drive: "{DRIVE}", item: "i_tabla"}},
        {{archivo: "sp:otra/Tablas.xlsx", quickxor: "qT"}});
      const n3 = P.cambiarReferencia(p, {{tipo: "bloque", drive: "otra", item: "i_corte"}}, {{archivo: "sp:x.dxf"}});
      return [n1, n2, n3, p.dxf[0], p.hojas[0].tablas[0], p.hojas[1].tablas[0]];"""
    n1, n2, n3, dxf, t1, t2 = js(codigo)
    assert (n1, n2, n3) == (1, 2, 0)
    assert dxf["item"] == "i_nuevo" and dxf["quickxor"] == "qN" and dxf["bytes"] == 20 and dxf["sha256"] == "e" * 64
    assert "modificado" not in dxf  # la versión nueva no lo trae: no queda la de antes
    assert t1["archivo"] == t2["archivo"] == "sp:otra/Tablas.xlsx" and "sha256" not in t1


@con_node
def test_dxf_pendientes_solo_los_de_bloques_sin_exportar():
    r = js(f"return P.dxfPendientes({json.dumps(plano_v12())}).map((d) => [d.id, d.drive]);")
    assert r == [["d1", DRIVE]]  # d2 está exportado; d3 no lo usa ningún detalle


@con_node
def test_solo_version_actual_es_la_decision_b():
    cambiados = [
        {"tipo": "bloque", "drive": DRIVE, "item": "i_planta", "estado": "cambiado", "version_en_cache": "actual",
         "actual": {"quickxor": "qN"}},
        {"tipo": "bloque", "drive": DRIVE, "item": "i_corte", "estado": "cambiado", "version_en_cache": "plano"}]
    codigo = (f"const p = {json.dumps(plano_v12())}; const pend = P.dxfPendientes(p);"
              f"return [P.soloVersionActual(pend, {json.dumps(cambiados)}),"
              f" P.soloVersionActual(pend, [Object.assign({{}}, {json.dumps(cambiados[0])}, {{version_en_cache: 'plano'}})]),"
              " P.avisoVersionActual('PLANTA_EJEMPLO.dxf')];")
    lista, con_la_del_plano, aviso = js(codigo)
    assert lista == [{"ref": {"tipo": "bloque", "drive": DRIVE, "item": "i_planta"}, "actual": {"quickxor": "qN"},
                      "nombre": "PLANTA_EJEMPLO.dxf"}]
    assert con_la_del_plano == []  # la caché tiene la versión del plano: se usa esa, sin preguntar
    assert "PLANTA_EJEMPLO.dxf" in aviso and "versión actual" in aviso


@con_node
def test_aviso_no_esta_para_bloques_de_sharepoint_y_por_nombre():
    codigo = """return [P.avisoNoEsta("sp:00_bloques/PLANTA_EJEMPLO.dxf", 404), P.avisoNoEsta("P.dxf", 404),
      P.avisoNoEsta("C:/datos/P.dxf", 404), P.avisoNoEsta("sp:a.dxf", 500)];"""
    sp, nombre, ruta, otro = js(codigo, "editor_bloque_archivo.js")
    assert sp == "«PLANTA_EJEMPLO.dxf» no está en este equipo: conéctese a SharePoint una vez para bajarlo."
    assert "no está en este equipo" in nombre
    assert ruta is None and otro is None


@con_node
@con_node
def test_el_aviso_no_esta_es_el_mismo_en_el_editor_y_en_el_servidor():
    """Un solo texto (bloques, tablas, vista previa, «Componer» y al abrir): cache_sharepoint.no_esta."""
    from componedor.cache_sharepoint import no_esta

    editor = js('return P.noEstaSp("sp:Proyecto Sintético/00_bloques/PLANTA_EJEMPLO.dxf");', "editor_bloque_archivo.js")
    assert editor == no_esta("PLANTA_EJEMPLO.dxf") + "."
    assert no_esta("X.xlsx") == "«X.xlsx» no está en este equipo: conéctese a SharePoint una vez para bajarlo"


def test_el_cuerpo_de_componer_lleva_los_avisos_solo_si_hay():
    r = js('return [P.cuerpo("{}", "a", null, ["x"]), P.cuerpo("{}", "a", null, []), P.cuerpo("{}", "a", null)];',
           "editor_componer.js")
    assert r[0]["avisos"] == ["x"]
    assert "avisos" not in r[1] and "avisos" not in r[2]


def test_los_modulos_nuevos_estan_en_editor_html_en_su_orden():
    html = (CARPETA_JS / "editor.html").read_text(encoding="utf-8")
    assert MARCADORES["/*@@JS_DIALOGO@@*/"] == "editor_dialogo.js"
    assert MARCADORES["/*@@JS_PANEL_PREPARAR@@*/"] == "editor_panel_preparar.js"
    pos = [html.index(m) for m in ("/*@@JS_SHAREPOINT@@*/", "/*@@JS_DIALOGO@@*/", "/*@@JS_PANEL_ABRIR@@*/",
                                   "/*@@JS_PANEL_REVISAR_DXF@@*/", "/*@@JS_PANEL_PREPARAR@@*/",
                                   "/*@@JS_PANEL_COMPONER@@*/")]
    assert pos == sorted(pos)


def test_el_cliente_tiene_las_rutas_nuevas():
    texto = (CARPETA_JS / "editor_servidor.js").read_text(encoding="utf-8")
    assert '"/api/plano/copia_v12"' in texto and "actual ? { actual }" in texto
