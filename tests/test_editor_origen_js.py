"""F5, origen del detalle exportado, en el editor (Node): un proyecto v12 abierto en otro equipo, con detalles
exportados cuyo paquete no está aquí. Los que salieron de una zona de un DXF de SharePoint vuelven como borrador
(se vuelven a exportar desde la caché); si no se tocan, se guardan tal como vinieron. Los demás («ausentes») se
conservan tal cual. Y el estilo de impresión de cada zona. Datos inventados."""

import json

from test_editor_bloques_js import SHA, entorno_editor  # noqa: F401 (fixture)
from test_editor_proyecto_js import RECT, _p

from componedor.plano_proyecto import leer_proyecto

SP = {"drive": "b!bibliotecaSintetica", "carpeta": "01CARPETASINTETICA", "nombre": "Proyecto Sintético"}
QX = "AbCdEfGhIjKlMnOpQrStUvWxYz0="
DXF_SP = {"id": "d1", "archivo": "sp:00_bloques/PLANTA_EJEMPLO.dxf", "item": "01ITEMPLANTA", "sha256": SHA,
          "quickxor": QX, "margen_mm": 5}
ESTILO = {"ctb": "CTB_ERCO_V2.ctb", "transparencia": False}
ZONA = {"dxf": "d1", "nombre": "Zona_01", "zona": RECT, "capas": None, "excluir": ["COTAS"], "escala": "1:20",
        "centro_mm": [342.55, 297.0], "tamano_m": [0.67, 0.65], "estilo": ESTILO}
FALTA = {"id": "Zona_01", "manifiesto": "../input/otro_equipo/Zona_01_1-20.manifest.json",
         "posicion_mm": [300.0, 270.0], "origen": {"zona": "Zona_01"}, "etiqueta_escala": False,
         "titulo": {"texto": "PLANTA GENERAL"}}

LEER_Y_GUARDAR = """
  const l = P.leerProyecto(JSON.stringify(entrada.proyecto), entrada.datos);
  if (l.errores.length) return {errores: l.errores};
  const r = l.hojas[0].resultado;
  if (entrada.mover) for (const c of r.colocaciones) if (c.faltaPaquete) c.centro = [c.centro[0] + 10, c.centro[1]];
  const hojas = l.hojas.map((h) => ({nombre: h.nombre, colocaciones: h.resultado.colocaciones,
    extra: {original: h.resultado.original, rotulo: h.resultado.rotulo, copiado: h.resultado.copiado,
            ausentes: h.resultado.ausentes}}));
  return {errores: [], avisos: r.avisos,
    colocaciones: r.colocaciones.map((c) => ({id: c.id, borrador: !!c.bloque, falta: !!c.faltaPaquete,
      etiqueta: c.etiqueta_escala, titulo: c.titulo ? c.titulo.texto : null, estilo: c.bloque ? c.bloque.zona.estilo : null})),
    ausentes: r.ausentes, texto: P.serializarProyecto(hojas, entrada.datos, {sharepoint: l.sharepoint})};"""


def _proyecto(datos, detalles, zona=ZONA, dxf=DXF_SP, version=12):
    return {"version": version, "formato": datos["formato"], "sharepoint": SP, "dxf": [dxf],
            "hojas": [{"nombre": "Planta", "detalles": detalles, "zonas": [zona], "rotulo": {"titulo": "PLANTA"}}]}


def _correr(proyecto, datos, mover=False):
    return _p(LEER_Y_GUARDAR, {"proyecto": proyecto, "datos": datos, "mover": mover})


def test_sin_el_paquete_vuelve_como_borrador_y_sin_tocar_se_guarda_igual(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    aqui = {"id": "a", "manifiesto": datos["detalles"][0]["manifiesto"], "posicion_mm": [30, 40]}
    proyecto = _proyecto(datos, [aqui, FALTA])
    r = _correr(proyecto, datos)
    assert r["errores"] == []
    assert r["colocaciones"] == [
        {"id": "a", "borrador": False, "falta": False, "titulo": None, "estilo": None},
        {"id": "Zona_01", "borrador": True, "falta": True, "etiqueta": False, "titulo": "PLANTA GENERAL",
         "estilo": ESTILO}]
    assert any("'Zona_01': su paquete no está en este equipo: se volverá a exportar" in a for a in r["avisos"])
    salida = json.loads(r["texto"])
    assert salida["hojas"][0]["detalles"] == [aqui, FALTA]  # el detalle exportado, tal como vino (mismo orden)
    assert salida["hojas"][0]["zonas"] == [ZONA]  # y su zona, con su estilo
    assert salida["version"] == 12


def test_si_se_mueve_se_guarda_como_borrador_con_su_estilo(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    r = _correr(_proyecto(datos, [FALTA]), datos, mover=True)
    salida = json.loads(r["texto"])
    assert salida["hojas"][0]["detalles"] == []  # ya no es el exportado: hay que exportarlo
    (z,) = salida["hojas"][0]["zonas"]
    assert z["centro_mm"] == [352.55, 297.0] and z["estilo"] == ESTILO and z["etiqueta_escala"] is False
    assert z["titulo"]["texto"] == "PLANTA GENERAL"


def test_sin_estilo_avisa_que_usara_el_del_editor(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    zona = {k: v for k, v in ZONA.items() if k != "estilo"}
    r = _correr(_proyecto(datos, [FALTA], zona=zona), datos)
    assert r["errores"] == []
    assert any("con el estilo de impresión elegido en el editor (el plano no guarda el suyo)" in a for a in r["avisos"])
    assert json.loads(r["texto"])["hojas"][0]["zonas"] == [zona]  # sin tocar: sin estilo, como vino


def test_sin_origen_queda_tal_cual_en_su_lugar(entorno_editor, tmp_path):  # noqa: F811
    _carpeta, datos = entorno_editor
    aqui = {"id": "a", "manifiesto": datos["detalles"][0]["manifiesto"], "posicion_mm": [30, 40]}
    viejo = {"id": "viejo", "manifiesto": "../input/otro_equipo/viejo.manifest.json", "posicion_mm": [400, 300]}
    r = _correr(_proyecto(datos, [viejo, aqui]), datos)
    assert r["errores"] == []
    assert [c["id"] for c in r["colocaciones"]] == ["a", "Zona_01"]  # la zona sigue de borrador
    assert any("'viejo': su paquete no está en este equipo y no se puede volver a exportar" in a for a in r["avisos"])
    salida = json.loads(r["texto"])
    assert salida["hojas"][0]["detalles"] == [viejo, aqui]


def test_un_plano_que_no_es_v12_sigue_con_el_error_de_siempre(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    proyecto = _proyecto(datos, [FALTA], zona={k: v for k, v in ZONA.items() if k != "estilo"}, version=11,
                         dxf={"id": "d1", "archivo": "VIA_SINTETICA_prueba.dxf", "sha256": SHA, "margen_mm": 5})
    del proyecto["sharepoint"]
    r = _correr(proyecto, datos)
    assert any("no está en el catálogo del editor" in e for e in r["errores"])


def test_el_estilo_de_una_zona_solo_en_la_v12_y_sin_rutas(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    malo = dict(ZONA, estilo={"ctb": "C:/estilos/CTB_ERCO_V2.ctb", "transparencia": True})
    r = _correr(_proyecto(datos, [], zona=malo), datos)
    assert any(".estilo: se esperaba" in e for e in r["errores"])
    v11 = _proyecto(datos, [], version=11, dxf={"id": "d1", "archivo": "VIA_SINTETICA_prueba.dxf", "sha256": SHA,
                                                  "margen_mm": 5})
    del v11["sharepoint"]
    r = _correr(v11, datos)
    assert any(".estilo: solo existe en la versión 12" in e for e in r["errores"])


def test_python_lee_lo_que_guarda_el_editor(entorno_editor, tmp_path):  # noqa: F811
    carpeta, datos = entorno_editor
    r = _correr(_proyecto(datos, [FALTA]), datos)
    ruta = carpeta / "editor" / "obra.json"
    ruta.write_text(r["texto"], encoding="utf-8")
    p = leer_proyecto(ruta)
    assert p.problemas == [] and [d.id for d in p.hojas[0].plano.detalles] == ["Zona_01"]


ESTILO_JS = """
  const B = require(entrada.bloques);
  const sp = {archivo: "sp:00_bloques/PLANTA_EJEMPLO.dxf"};
  return [B.estiloParaZona({ctb: "CTB_ERCO_V2.ctb", sha256: "ab", transparencia: false}, sp),
    B.estiloParaZona({ctb: null, sha256: null, transparencia: true}, sp),
    B.estiloParaZona({ctb: "CTB_ERCO_V2.ctb", transparencia: true}, {archivo: "C:/obra/PLANTA.dxf"}),
    B.estiloParaZona(null, sp), B.leerEstiloZona({ctb: "a/b.ctb", transparencia: true})];"""


def test_el_estilo_se_guarda_solo_para_un_dxf_de_sharepoint():
    from pathlib import Path

    import componedor
    bloques = str(Path(componedor.__path__[0]) / "editor" / "editor_bloques.js")
    r = _p(ESTILO_JS, {"bloques": bloques})
    assert r == [{"ctb": "CTB_ERCO_V2.ctb", "transparencia": False}, {"ctb": None, "transparencia": True},
                 None, None, None]


def test_un_borrador_con_estilo_se_exporta_con_el_suyo():
    """O3: el borrador de un detalle sin su paquete se exporta con el estilo que guardó su zona; uno sin estilo,
    con el elegido en el editor."""
    from test_editor_zonas_js import AREA, _zona
    from test_editor_zonas_js import js as js_zonas
    con = _zona("Zona_01", 50, (300, 300))
    con["bloque"]["zona"]["estilo"] = ESTILO
    sin = _zona("Zona_02", 50, (300, 150))
    catalogo = {"dxf": {"sha256": "ab", "nombre": "PRSI.dxf"}, "sesion_activa": True}
    r = js_zonas("const [c, cat, a] = entrada; return E.pedidosZonas(c, cat, a, {ctb: null, transparencia: true});",
                 [[con, sin], catalogo, AREA])
    assert [p["cuerpo"]["estilo"] for p in r["pedidos"]] == [ESTILO, {"ctb": None, "transparencia": True}]


PENDIENTES_JS = """
  const S = require(entrada.sp);
  const p = entrada.plano;
  return [S.dxfPendientes(p).map((d) => d.id), S.dxfPendientes(p, ["Zona_01"]).map((d) => d.id),
    S.avisoEstiloEditor("Zona_01", {ctb: "CTB_ERCO_V2.ctb", transparencia: false}), S.avisoEstiloEditor("Zona_01", null)];"""


def test_decision_b_tambien_para_los_que_se_vuelven_a_exportar():
    """Un detalle exportado sin su paquete aquí cuenta como pendiente para la decisión B; el aviso del estilo."""
    from pathlib import Path

    import componedor
    sp = str(Path(componedor.__path__[0]) / "editor" / "editor_sharepoint.js")
    plano = {"version": 12, "dxf": [DXF_SP], "hojas": [{"detalles": [FALTA], "zonas": [ZONA]}]}
    sin, con, aviso, sin_ctb = _p(PENDIENTES_JS, {"sp": sp, "plano": plano})
    assert sin == [] and con == ["d1"]
    assert aviso == ("«Zona_01»: se exportó con el estilo «CTB_ERCO_V2.ctb», sin transparencia (el elegido en el "
                     "editor): el plano no guardaba el suyo.")
    assert "con el estilo sin CTB (el elegido" in sin_ctb
