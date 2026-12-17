"""Bloque pendiente con ventana (proyecto versión 11, etapa 1): la envolvente recta que se exporta
(igual en Python y en JS), la matriz virtual del pendiente (lo que se ve antes de exportar es lo que
se ve después), «cabe» medido con el recuadro y leer/guardar la versión 11 sin cambiar las otras."""

import json
import math

import pytest
from test_editor_bloques_js import SHA, entorno_editor  # noqa: F401 (fixture)
from test_editor_proyecto_js import RECT, _p
from test_editor_ventana_js import _v
from test_editor_zonas_js import AREA, _zona
from test_editor_zonas_js import js as js_zonas

from componedor.cad_a_papel import MatrizCad
from componedor.plano_proyecto import leer_proyecto
from componedor.ventana_detalle import (
    HOLGURA_ENVOLVENTE_MM,
    VentanaPlano,
    cad_a_papel_girado,
    envolvente_cad,
)

K = 20.0  # mm de papel por metro a 1:50
CAD = [4736060.0, 2234186.0]


def _js_v(centro, tamano, cad, giro):
    return {"centro": list(centro), "tamano": list(tamano), "centro_cad": list(cad), "giro": giro}


def _envolvente_js(v, k, holgura=None):
    extra = "" if holgura is None else f", {holgura}"
    return _v(f"return V.envolventeCad(entrada, {k}{extra});", v)


# --- envolvente ----------------------------------------------------------------------------------

def test_holgura_igual_que_python():
    assert _v("return V.HOLGURA_ENVOLVENTE_MM;") == HOLGURA_ENVOLVENTE_MM == 0.5


def test_envolvente_a_0_grados_es_el_rectangulo_del_recuadro():
    v = _js_v((300.0, 300.0), (200.0, 100.0), CAD, 0)
    sin_holgura = _envolvente_js(v, K, 0)
    assert sin_holgura == pytest.approx([CAD[0] - 5, CAD[1] - 2.5, CAD[0] + 5, CAD[1] + 2.5], abs=1e-9)
    h = 0.5 / K
    assert _envolvente_js(v, K) == pytest.approx(
        [CAD[0] - 5 - h, CAD[1] - 2.5 - h, CAD[0] + 5 + h, CAD[1] + 2.5 + h], abs=1e-9)


@pytest.mark.parametrize("giro", [90.0, -90.0])
def test_envolvente_a_90_grados_cambia_ancho_y_alto(giro):
    x0, y0, x1, y1 = _envolvente_js(_js_v((300.0, 300.0), (200.0, 100.0), CAD, giro), K, 0)
    assert (x1 - x0, y1 - y0) == pytest.approx((100.0 / K, 200.0 / K), abs=1e-9)
    assert ((x0 + x1) / 2, (y0 + y1) / 2) == pytest.approx(tuple(CAD), abs=1e-9)  # el pan, al centro


def test_envolvente_a_30_grados():
    w, h, a = 260.0, 132.0, math.radians(30)
    x0, y0, x1, y1 = _envolvente_js(_js_v((327.0, 296.0), (w, h), CAD, 30.0), K)
    ancho = (w * math.cos(a) + h * math.sin(a) + 2 * 0.5) / K
    alto = (w * math.sin(a) + h * math.cos(a) + 2 * 0.5) / K
    assert (x1 - x0, y1 - y0) == pytest.approx((ancho, alto), abs=1e-9)


@pytest.mark.parametrize("giro", [0.0, 30.0, 59.4, 90.0, -120.0, 180.0, 359.9])
def test_python_y_js_calculan_la_misma_envolvente(giro):
    centro, tamano = (327.76, 296.46), (606.15, 173.4)
    js = _envolvente_js(_js_v(centro, tamano, CAD, giro), 1000.0 / 18)
    py = envolvente_cad(VentanaPlano(centro, tamano, tuple(CAD), giro), 1000.0 / 18)
    assert js == pytest.approx(list(py), abs=1e-9)


# --- matriz virtual: lo mismo antes y después de exportar ---------------------------------------

def test_mismos_puntos_cad_en_el_papel_pendiente_y_exportado():
    """El pendiente (sin paquete, con su matriz virtual) y el exportado (con la página de la
    envolvente, el margen y el centrado del Exportador) ponen los MISMOS puntos CAD en el mismo
    sitio del papel; y el recuadro queda cubierto entero por la página exportada."""
    v = _js_v((327.76, 296.46), (259.86, 132.63), [2.2624, 1.3007], 30.0)
    k = 1000.0 / 15
    r = _v("""
      const v = entrada.v, k = entrada.k;
      const virtual = V.detalleVirtual([0.1087, 0.1170, 4.8597, 2.5007], k, 5);
      const env = V.envolventeCad(v, k);
      const exportado = V.detalleVirtual(env, k, 5);
      exportado.cad_a_pagina[4] += 3.7;  // el centrado del Exportador: otra traslación, misma escala
      exportado.cad_a_pagina[5] += 1.3;
      exportado.tamano_pagina_mm = exportado.tamano_pagina_mm.map((t) => t + 7.4);
      const r = V.rect(v);
      const esquinas = [[r[0], r[1]], [r[2], r[1]], [r[2], r[3]], [r[0], r[3]]];
      const cad = esquinas.map(([x, y]) => V.papelACad(v, virtual, x, y));
      const aPapel = (d, p) => { const q = V.cadAPagina(d.cad_a_pagina, p[0], p[1]); return V.paginaAPapel(v, d, q[0], q[1]); };
      return {esquinas, cad, virtual: cad.map((p) => aPapel(virtual, p)), exportado: cad.map((p) => aPapel(exportado, p)),
        matriz: exportado.cad_a_pagina, alto: exportado.tamano_pagina_mm[1], cobertura: V.cobertura(v, exportado)};""",
           {"v": v, "k": k})
    for e, a, b in zip(r["esquinas"], r["virtual"], r["exportado"]):
        assert a == pytest.approx(e, abs=0.01) and b == pytest.approx(e, abs=0.01)
        assert b == pytest.approx(a, abs=1e-6)
    assert r["cobertura"] == {"toca": True, "completa": True}  # sin esquinas vacías
    # Python (componer) pone los mismos puntos CAD en el mismo sitio con la matriz del exportado.
    py = VentanaPlano(tuple(v["centro"]), tuple(v["tamano"]), tuple(v["centro_cad"]), 30.0)
    for e, p in zip(r["esquinas"], r["cad"]):
        assert list(cad_a_papel_girado(py, MatrizCad(*r["matriz"]), r["alto"], *p)) == pytest.approx(e, abs=0.01)


# --- «cabe» con el recuadro y el pedido de exportar ---------------------------------------------

def _con_ventana(c, centro, tamano, giro):
    c["ventana"] = _js_v(centro, tamano, [101.0, 200.5], giro)
    return c


def test_pedido_de_un_pendiente_con_ventana():
    """Su página (la envolvente a 1:50) sería mayor que el área, pero cabe su recuadro: se pide con
    la ventana y sin zona (el servidor calcula la envolvente). Uno con el recuadro más grande que el
    área no se pide; un exportado con ventana se vuelve a exportar con SU zona."""
    catalogo = {"dxf": {"sha256": "ab", "nombre": "PRSI.dxf"}, "sesion_activa": True}
    grande = _zona("Via", 50, (342.0, 297.0), rect=(80.0, 180.0, 122.0, 222.0))  # 840 × 840 mm a 1:50
    _con_ventana(grande, (342.0, 297.0), (606.15, 173.4), 59.4)
    sin_lugar = _con_ventana(_zona("Ancha", 50, (342.0, 297.0)), (342.0, 297.0), (700.0, 100.0), 10.0)
    exportada = {"id": "Hecha", "pos": [0, 0], "detalle": {"escala": 50, "tamano_pagina_mm": [900.0, 900.0]},
                 "zona": dict(_zona("Hecha", 50, (0, 0))["bloque"]["zona"], nombre="Hecha", tamano_m=[2, 1],
                              dxf={"sha256": "ab", "nombre": "PRSI.dxf"})}
    _con_ventana(exportada, (300.0, 300.0), (200.0, 100.0), 45.0)
    r = js_zonas("const [c, cat, a] = entrada; return E.pedidosZonas(c, cat, a, null, true);",
                 [[grande, sin_lugar, exportada], catalogo, AREA])
    assert [p["id"] for p in r["pedidos"]] == ["Via", "Hecha"]
    via, hecha = (p["cuerpo"] for p in r["pedidos"])
    assert "zona" not in via and via["ventana"] == {"centro_mm": [342.0, 297.0], "tamano_mm": [606.15, 173.4],
                                                     "centro_cad": [101.0, 200.5], "giro_grados": 59.4}
    assert hecha["zona"] == [100.0, 200.0, 102.0, 201.0] and hecha["ventana"]["giro_grados"] == 45.0
    assert {o["id"]: o["motivo"] for o in r["omitidos"]} == {
        "Ancha": "el recuadro de su ventana no cabe en el área de dibujo: achíquelo"}


# --- proyecto versión 11 -------------------------------------------------------------------------

VENTANA = {"centro_mm": [342.55, 297.0], "tamano_mm": [300.0, 120.0], "centro_cad": [4736059.3, 2234186.1],
           "giro_grados": 30.0}


def _proyecto(datos, version, ventana=None):
    zona = {"dxf": "d1", "nombre": "Zona_01", "zona": RECT, "capas": None, "excluir": None,
            "escala": "1:20", "centro_mm": [342.55, 297.0], "tamano_m": [0.67, 0.65]}
    if ventana is not None:
        zona["ventana"] = ventana
    return {"version": version, "formato": datos["formato"],
            "dxf": [{"id": "d1", "archivo": "VIA_SINTETICA_prueba.dxf", "sha256": SHA, "margen_mm": 5}],
            "hojas": [{"nombre": "Planta", "detalles": [], "zonas": [zona]}]}


LEER_Y_GUARDAR = """
  const l = P.leerProyecto(JSON.stringify(entrada.proyecto), entrada.datos);
  if (l.errores.length) return {errores: l.errores};
  const hojas = () => l.hojas.map((h) => ({nombre: h.nombre, colocaciones: h.resultado.colocaciones,
    extra: {original: h.resultado.original, rotulo: h.resultado.rotulo}}));
  const c = l.hojas[0].resultado.colocaciones[0];
  const igual = P.serializarProyecto(hojas(), entrada.datos, {});
  const ventana = c.ventana || null;
  delete c.ventana;
  return {errores: [], version: l.version, ventana, igual, sin: P.serializarProyecto(hojas(), entrada.datos, {})};
"""


def test_version_11_se_abre_y_se_guarda_igual(entorno_editor):  # noqa: F811
    carpeta, datos = entorno_editor
    proyecto = _proyecto(datos, 11, VENTANA)
    r = _p(LEER_Y_GUARDAR, {"proyecto": proyecto, "datos": datos})
    assert r["errores"] == [] and r["version"] == 11
    assert r["ventana"] == {"centro": [342.55, 297.0], "tamano": [300.0, 120.0],
                            "centro_cad": [4736059.3, 2234186.1], "giro": 30.0}
    assert json.loads(r["igual"]) == proyecto  # sin tocar nada: lo mismo
    # Sin la ventana, el pendiente vuelve a ser uno de siempre: versión 8, sin la clave.
    assert json.loads(r["sin"]) == _proyecto(datos, 8)
    # Python lo lee: un borrador con su ventana (y componer dice que falta exportarlo).
    ruta = carpeta / "editor" / "obra.json"
    ruta.write_text(r["igual"], encoding="utf-8")
    p = leer_proyecto(ruta)
    assert p.problemas == []
    (z,) = p.hojas[0].plano.borradores
    assert z.ventana == VentanaPlano((342.55, 297.0), (300.0, 120.0), (4736059.3, 2234186.1), 30.0)


def test_un_plano_sin_ventana_en_borradores_se_guarda_igual_que_hoy(entorno_editor):  # noqa: F811
    _, datos = entorno_editor
    proyecto = _proyecto(datos, 8)
    r = _p(LEER_Y_GUARDAR, {"proyecto": proyecto, "datos": datos})
    assert r["errores"] == [] and r["ventana"] is None
    assert json.loads(r["igual"]) == proyecto and "ventana" not in r["igual"]


@pytest.mark.parametrize("version", [8, 10])
def test_ventana_en_un_borrador_solo_en_la_11(entorno_editor, version):  # noqa: F811
    carpeta, datos = entorno_editor
    proyecto = _proyecto(datos, version, VENTANA)
    r = _p(LEER_Y_GUARDAR, {"proyecto": proyecto, "datos": datos})
    assert any("ventana: solo existe en la versión 11 del proyecto" in e for e in r["errores"])
    ruta = carpeta / "editor" / "obra.json"
    ruta.write_text(json.dumps(proyecto), encoding="utf-8")
    assert any("ventana: solo existe en la versión 11 del proyecto" in e for e in leer_proyecto(ruta).problemas)


def test_version_11_con_una_ventana_que_no_vale(entorno_editor):  # noqa: F811
    carpeta, datos = entorno_editor
    proyecto = _proyecto(datos, 11, dict(VENTANA, tamano_mm=[0, 120.0]))
    r = _p(LEER_Y_GUARDAR, {"proyecto": proyecto, "datos": datos})
    assert any("tamano_mm" in e for e in r["errores"])
    ruta = carpeta / "editor" / "obra.json"
    ruta.write_text(json.dumps(proyecto), encoding="utf-8")
    assert any("tamano_mm" in e for e in leer_proyecto(ruta).problemas)


# --- etapa 2: los 8 tiradores del recuadro (rectos en el papel) ----------------------------------

TIRADORES = """
  const v = entrada.v, k = entrada.k;
  const d = V.detalleVirtual([0, 0, 10, 5], k, 5);
  const punto = [2.5, 1.75];  // un punto del dibujo: debe quedar en el mismo sitio del papel
  const enPapel = (w) => { const q = V.cadAPagina(d.cad_a_pagina, ...punto); return V.paginaAPapel(w, d, q[0], q[1]); };
  const casos = entrada.casos.map(([t, dx, dy]) => V.ajustarLado(v, d, t, [dx, dy], {paso: 1, zona: entrada.zona}));
  const borde = ["e", "so"].map((t) => V.ladoAlBorde(v, d, t, entrada.zona));
  return {antes: enPapel(v), casos: casos.map((w) => ({rect: V.rect(w), giro: w.giro, papel: enPapel(w)})),
    borde: borde.map((w) => ({rect: V.rect(w), papel: enPapel(w)}))};
"""


def test_tiradores_mueven_el_recuadro_y_el_dibujo_queda_quieto():
    v = _js_v((300.0, 300.0), (200.0, 100.0), [5.0, 2.5], 30.0)
    casos = [["e", 10.4, 7.0], ["n", 3.0, -20.6], ["so", -15.0, -15.0], ["o", 400.0, 0], ["ne", 1000.0, 1000.0]]
    r = _v(TIRADORES, {"v": v, "k": K, "casos": casos, "zona": AREA})
    e, n, so, o, ne = r["casos"]
    assert e["rect"] == pytest.approx([200, 250, 410, 350])  # 10,4 → 10 (paso 1 mm); dy no cuenta
    assert n["rect"] == pytest.approx([200, 250, 400, 329])  # 20,6 → 21 hacia abajo
    assert so["rect"] == pytest.approx([185, 235, 400, 350])
    assert o["rect"] == pytest.approx([399, 250, 400, 350])  # no cruza el otro lado: 1 mm mínimo
    assert ne["rect"] == pytest.approx([200, 250, AREA[2], AREA[3]])  # no sale del área
    for c in r["casos"] + r["borde"]:
        assert c["papel"] == pytest.approx(r["antes"], abs=1e-6)  # el dibujo no se movió
    assert all(c["giro"] == 30.0 for c in r["casos"])  # ni giró
    assert r["borde"][0]["rect"] == pytest.approx([200, 250, AREA[2], 350])
    assert r["borde"][1]["rect"] == pytest.approx([AREA[0], AREA[1], 400, 350])
