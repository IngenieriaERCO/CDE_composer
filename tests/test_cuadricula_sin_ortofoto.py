"""R5: cuadrícula en un detalle con ventana SIN ortofoto (proyecto versión 10, "cuadricula": true).

La cuadrícula va igual que la de la ortofoto (mismas líneas, mismas etiquetas, recta o girada), pero no
mete imágenes ni da el aviso de «el plano tiene la ortofoto y ningún detalle la usa»."""

import json

import pymupdf
import pytest
from conftest import crear_paquete_real, crear_plantilla_sintetica, escribir_formato
from ortofoto_sintetica import crear_geotiff
from test_componer_ortofoto_girada import (
    CENTRO,
    CENTRO_CAD,
    POCO,
    TAMANO,
    TOL,
    X0_CAD,
    Y0_CAD,
    _a_cad,
    _ventana,
)

from componedor.componer import componer_plano, cuadricula_de_hoja
from componedor.ortofoto_fuente import fecha
from componedor.plano_proyecto import leer_proyecto

CUADRICULA = {"visible": True, "intervalo_m": 1}


@pytest.fixture
def entorno(tmp_path):
    escribir_formato(tmp_path / "formato.json", plantilla=crear_plantilla_sintetica(tmp_path / "r.pdf"))
    crear_paquete_real(tmp_path / "input", "a", sin_fondo=True)
    crear_geotiff(tmp_path / "fotos" / "orto.tif", ancho=600, alto=600, origen=(X0_CAD - 9, Y0_CAD + 19),
                  pixel=0.05, sinusoidal=True)
    return tmp_path


def _proyecto(carpeta, giro=0.0, detalle=None, hoja=None, con_ortofoto=False, version=10):
    """Un proyecto de una hoja con el detalle 'a' en una ventana. `detalle` y `hoja`: claves que se agregan."""
    ventana = {"centro_mm": list(CENTRO), "tamano_mm": list(TAMANO), "centro_cad": list(CENTRO_CAD)}
    if giro:
        ventana["giro_grados"] = giro
    d = {"id": "a", "manifiesto": "input/a.manifest.json", "ventana": ventana, **(detalle or {})}
    datos = {"version": version, "formato": "formato.json",
             "hojas": [{"nombre": "Hoja 1", "detalles": [d], **(hoja or {})}]}
    if con_ortofoto:
        tif = carpeta / "fotos" / "orto.tif"
        datos["ortofoto"] = {"archivo": "fotos/orto.tif", "bytes": tif.stat().st_size, "modificado": fecha(tif),
                             "crs": None, "crs_dibujo": "EPSG:9377", "opacidad": 1}
    ruta = carpeta / "obra.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    return leer_proyecto(ruta)


def _plano(carpeta, **kw):
    (h,) = _proyecto(carpeta, **kw).hojas
    assert h.problemas == []
    return h.plano


def _imagenes(ruta) -> int:
    with pymupdf.open(ruta) as doc:
        return len(doc[0].get_image_info())


def _segmentos(ruta):
    """Las líneas de la cuadrícula en el PDF (negras de 0,085 mm), en mm de papel."""
    with pymupdf.open(ruta) as doc:
        page = doc[0]
        alto = page.rect.height * 25.4 / 72
        k = 25.4 / 72
        lineas = [x for x in page.get_drawings() if x.get("color") == (0.0, 0.0, 0.0)
                  and x.get("width") and abs(x["width"] - 0.085 * 72 / 25.4) < 1e-3]
        return [(i[1].x * k, alto - i[1].y * k, i[2].x * k, alto - i[2].y * k)
                for x in lineas for i in x["items"] if i[0] == "l"]


@pytest.mark.parametrize("giro", [0, 59.4])
def test_sin_ortofoto_la_cuadricula_va_sin_imagenes(entorno, giro):
    """Sin la sección "ortofoto": la cuadrícula sale (recta o girada con la ventana), cada línea cae sobre su
    coordenada (±0,1 mm) y el PDF tiene las mismas imágenes que sin cuadrícula (ninguna nueva)."""
    con = componer_plano(_plano(entorno, giro=giro, detalle={"cuadricula": True}, hoja={"cuadricula": CUADRICULA}),
                         entorno / "con.pdf", config_ortofoto=POCO)
    sin = componer_plano(_plano(entorno, giro=giro, hoja={"cuadricula": CUADRICULA}), entorno / "sin.pdf",
                         config_ortofoto=POCO)
    assert con.ortofoto is None and sin.cuadriculas == []
    assert _imagenes(entorno / "con.pdf") == _imagenes(entorno / "sin.pdf")
    (c,) = con.cuadriculas
    segmentos = _segmentos(entorno / "con.pdf")
    assert len(segmentos) == len(c.este) + len(c.norte) > 10
    v = _ventana(giro)
    for k, s in enumerate(segmentos):
        valor, eje = (c.este + c.norte)[k], (0 if k < len(c.este) else 1)
        for p in (s[:2], s[2:]):
            assert abs(_a_cad(v, *p)[eje] - valor) * 20.0 <= TOL  # 1:50 en m: 20 mm por m
    assert c.etiquetas and {et.giro for et in c.etiquetas} == ({0} if giro else {0, 90})
    assert not any("ortofoto" in a for a in con.advertencias)


def test_mismas_lineas_que_con_la_ortofoto(entorno):
    """La cuadrícula sin foto es la misma que la de la ortofoto (líneas y etiquetas), con giro."""
    sola = componer_plano(_plano(entorno, giro=30.0, detalle={"cuadricula": True}, hoja={"cuadricula": CUADRICULA}),
                          entorno / "sola.pdf", config_ortofoto=POCO)
    foto = componer_plano(_plano(entorno, giro=30.0, detalle={"ortofoto": True}, hoja={"cuadricula": CUADRICULA},
                                 con_ortofoto=True), entorno / "foto.pdf", config_ortofoto=POCO)
    (a,), (b,) = sola.cuadriculas, foto.cuadriculas
    assert a.este == b.este and a.norte == b.norte
    assert [v for s in a.lineas_mm for v in s] == pytest.approx([v for s in b.lineas_mm for v in s], abs=1e-9)
    assert [(e.texto, e.rect_mm) for e in a.etiquetas] == [(e.texto, e.rect_mm) for e in b.etiquetas]
    assert _imagenes(entorno / "sola.pdf") < _imagenes(entorno / "foto.pdf")


def test_ortofoto_en_el_proyecto_sin_usarla_no_avisa_ni_mete_la_foto(entorno):
    r = componer_plano(_plano(entorno, detalle={"cuadricula": True}, hoja={"cuadricula": CUADRICULA},
                              con_ortofoto=True), entorno / "p.pdf", config_ortofoto=POCO)
    assert r.ortofoto is None and len(r.cuadriculas) == 1
    assert not any("ningún detalle la usa" in a for a in r.advertencias)
    # Sin «Cuadrícula» el aviso de siempre sigue.
    r = componer_plano(_plano(entorno, hoja={"cuadricula": CUADRICULA}, con_ortofoto=True), entorno / "q.pdf",
                       config_ortofoto=POCO)
    assert any("ningún detalle la usa" in a for a in r.advertencias)


def test_cuadricula_de_la_hoja_apagada_avisa_y_no_la_pone(entorno):
    r = componer_plano(_plano(entorno, detalle={"cuadricula": True}, hoja={"cuadricula": {"visible": False}}),
                       entorno / "p.pdf", config_ortofoto=POCO)
    assert r.cuadriculas == []
    assert any("«Cuadrícula» (a)" in a and "apagada" in a for a in r.advertencias)


def test_intervalo_por_defecto_y_cuadricula_de_hoja(entorno):
    """Sin intervalo en la hoja, el de componedor.json (POCO: 50 m). La de la hoja manda sobre la de la ortofoto."""
    p = _plano(entorno, detalle={"cuadricula": True}, hoja={"cuadricula": {"visible": True}})
    assert cuadricula_de_hoja(p) == (True, None)
    r = componer_plano(p, entorno / "p.pdf", config_ortofoto=POCO)
    assert r.cuadriculas[0].intervalo_m == 50.0
    assert cuadricula_de_hoja(_plano(entorno)) == (False, None)


def test_errores_al_leer(entorno):
    def problemas(**kw):
        (h,) = _proyecto(entorno, **kw).hojas
        return h.problemas
    assert problemas(detalle={"cuadricula": "si"}) == [
        "detalles[0].cuadricula: se esperaba true o false; tiene texto 'si'"]
    # Solo en la versión 10 (en la 9 tampoco hay ventana).
    assert any("cuadricula: solo existe en la versión 10" in p for p in problemas(detalle={"cuadricula": True},
                                                                                  version=9))
    # Sin ventana no va.
    sin_ventana = {"id": "a", "manifiesto": "input/a.manifest.json", "posicion_mm": [100, 100], "cuadricula": True}
    datos = {"version": 10, "formato": "formato.json", "hojas": [{"nombre": "H", "detalles": [sin_ventana]}]}
    (entorno / "o.json").write_text(json.dumps(datos), encoding="utf-8")
    (h,) = leer_proyecto(entorno / "o.json").hojas
    assert h.problemas == ['detalles[0].cuadricula: solo va en un detalle con "ventana" (la cuadrícula se recorta '
                           'a su recuadro)']
    # false se admite y no cambia nada.
    assert problemas(detalle={"cuadricula": False}) == []
