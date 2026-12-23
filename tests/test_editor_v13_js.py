"""Imagen de localización de SharePoint en el editor (plano versión 13), en Node: leer y guardar, qué se pide a la
caché, el aviso de referencias locales, la copia del plano de antes y los avisos para la composición. Datos inventados."""

import json

from test_editor_bloques_js import SHA, entorno_editor  # noqa: F401 (fixture)
from test_editor_preparar_js import CARPETA_JS, con_node, js
from test_editor_proyecto_js import _p
from test_editor_v12_js import LEER_Y_GUARDAR, QX, TABLA_SP

DRIVE = "b!bibliotecaSintetica"
IMAGEN = {"archivo": "sp:03_Localizacion/loc.png", "drive": DRIVE, "item": "01ITEMIMAGEN", "bytes": 4321,
          "quickxor": QX, "modificado": "2026-12-10T08:15:00Z"}
LOCAL = {"archivo": "../qgis/loc.png", "bytes": 10, "modificado": "2026-11-19T10:00:00Z"}
TABLAS = str(CARPETA_JS / "editor_tablas.js")


def _proyecto(datos, *imagenes, version=13, **hoja):
    return {"version": version, "formato": datos["formato"],
            "hojas": [{"nombre": f"Hoja {i + 1}", "detalles": [],
                       "rotulo": {"titulo": "PLANTA", **({"localizacion_imagen": v} if v else {})}, **hoja}
                      for i, v in enumerate(imagenes)]}


def _correr(proyecto, datos):
    return _p(LEER_Y_GUARDAR, {"proyecto": proyecto, "datos": datos, "tablas": TABLAS})


def test_cada_hoja_guarda_la_suya_y_es_version_13(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    otra = IMAGEN | {"item": "01OTRA", "archivo": "sp:03_Localizacion/otra.jpg"}
    r = _correr(_proyecto(datos, IMAGEN, otra, LOCAL, None), datos)
    assert r["errores"] == []
    salida = json.loads(r["texto"])
    assert salida["version"] == 13 and "sharepoint" not in salida
    assert [h["rotulo"].get("localizacion_imagen") for h in salida["hojas"]] == [IMAGEN, otra, LOCAL, None]


def test_sin_imagen_sp_vuelve_a_la_version_de_antes(entorno_editor):  # noqa: F811
    """Los planos 8 a 12 no cambian: una imagen de este equipo no sube la versión."""
    _, datos = entorno_editor
    for tablas, version in (({}, 8), ({"tablas": [TABLA_SP | {"drive": DRIVE}]}, 12)):
        for abierta in {version, 13}:
            r = _correr(_proyecto(datos, LOCAL, version=abierta, **tablas), datos)
            assert r["errores"] == [] and json.loads(r["texto"])["version"] == version


def test_una_imagen_sp_antes_de_la_13_o_sin_ids_se_rechaza(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    for version in (8, 12):
        r = _correr(_proyecto(datos, IMAGEN, version=version), datos)
        assert any("solo existe en la versión 13" in e for e in r["errores"])
    for clave in ("item", "drive"):
        r = _correr(_proyecto(datos, {k: v for k, v in IMAGEN.items() if k != clave}), datos)
        assert any(f"rotulo.localizacion_imagen.{clave}: se esperaba el id" in e for e in r["errores"])


def _plano(*rotulos, **mas):
    return {"version": 13, "hojas": [{"nombre": f"H{i}", "detalles": [], "rotulo": r} for i, r in enumerate(rotulos)], **mas}


@con_node
def test_referencias_de_la_imagen_una_por_archivo():
    plano = _plano({"localizacion_imagen": IMAGEN}, {"localizacion_imagen": IMAGEN}, {"localizacion_imagen": LOCAL}, {})
    assert js(f"return P.referenciasSp({json.dumps(plano)});") == [{"tipo": "imagen", **IMAGEN}]


@con_node
def test_el_aviso_de_locales_nombra_la_imagen_y_las_notas():
    notas = {"archivos": ["../notas/generales.txt", "../notas/drenaje.txt"], "adicionales": ["HOLA."]}
    plano = _plano({"localizacion_imagen": LOCAL, "notas": notas}, {"localizacion_imagen": IMAGEN, "notas": notas},
                   dxf=[{"id": "d1", "archivo": "C:/datos/LOCAL.dxf", "sha256": SHA}])
    assert js(f"return P.referenciasLocales({json.dumps(plano)}).map(P.textoLocal);") == [
        "Bloque: LOCAL.dxf", "Imagen de localización: loc.png", "Notas: generales.txt", "Notas: drenaje.txt"]
    solo_sp = _plano({"localizacion_imagen": IMAGEN, "notas": {"adicionales": ["HOLA."]}}, {})
    assert js(f"return P.referenciasLocales({json.dumps(solo_sp)});") == []


@con_node
def test_copia_del_original_al_pasar_a_la_13():
    r = js("""const pasa = (a, b, copiado) => P.necesitaCopiaV12({texto: "{}", version: a, copiado}, {version: b});
      return [pasa(12, 13), pasa(8, 13), pasa(11, 12), pasa(13, 13), pasa(13, 12), pasa(12, 12), pasa(12, 13, true)];""")
    assert r == [True, True, True, False, False, False, False]


@con_node
def test_cambiar_la_referencia_en_todas_las_hojas():
    plano = _plano({"localizacion_imagen": IMAGEN}, {"localizacion_imagen": LOCAL}, {"localizacion_imagen": IMAGEN})
    nueva = {"archivo": "sp:03_Localizacion/loc.png", "item": "01NUEVA", "bytes": 7, "quickxor": "Q2"}
    r = js(f"const p = {json.dumps(plano)}; const n = P.cambiarReferencia(p, {json.dumps({'tipo': 'imagen', **IMAGEN})}, "
           f"{json.dumps(nueva)}); return [n, p.hojas.map((h) => h.rotulo.localizacion_imagen)];")
    assert r == [2, [nueva | {"drive": DRIVE}, LOCAL, nueva | {"drive": DRIVE}]]


@con_node
def test_aviso_para_la_composicion_si_cambio_y_se_usa_la_del_plano():
    def avisos(imagen, **resultado):
        a = {"tipo": "imagen", "drive": DRIVE, "item": IMAGEN["item"], "estado": "cambiado", "version_en_cache": "plano",
             "actual": {"quickxor": "OTRO", "bytes": 9}} | resultado
        return js(f"return P.avisosImagen({json.dumps(_plano({'localizacion_imagen': imagen}))}, [{json.dumps(a)}]);")
    (texto,) = avisos(IMAGEN)
    assert "«loc.png»: cambió en SharePoint" in texto and "la versión que guardó el plano" in texto
    assert avisos(IMAGEN, version_en_cache="actual") == []  # ese lo da componer
    assert avisos(IMAGEN | {"quickxor": "OTRO"}) == []  # se volvió a elegir la nueva
    assert avisos(LOCAL) == [] and avisos(IMAGEN, estado="igual") == []


@con_node
def test_valor_y_version_de_la_ficha():
    ficha = {"nombre": "loc.png", "archivo_plano": IMAGEN["archivo"], "bytes": 4321, "referencia": IMAGEN}
    r = js(f"""const f = {json.dumps(ficha)}; const v = {json.dumps(IMAGEN)}; const sin = Object.assign({{}}, v);
      delete sin.quickxor;
      return [P.valorParaPlano(f), P.esSp(v), P.esSp({json.dumps(LOCAL)}), P.esSp(undefined), P.esOtraVersion(v, f),
        P.esOtraVersion(Object.assign({{}}, v, {{quickxor: "X"}}), f), P.esOtraVersion(sin, f),
        P.esOtraVersion(Object.assign({{}}, sin, {{bytes: 1}}), f)];""", "editor_localizacion.js")
    assert r == [IMAGEN, True, False, False, False, True, False, True]


def test_el_boton_no_cambia_los_de_antes():
    panel = (CARPETA_JS / "editor_panel_localizacion.js").read_text(encoding="utf-8")
    assert 'id: "btn-cargar-localizacion"' in panel and '"Cargar imagen de localización"' in panel
    assert 'id: "btn-localizacion-sharepoint"' in panel and '"Desde SharePoint…"' in panel
