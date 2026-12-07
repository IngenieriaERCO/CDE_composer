"""Proyecto versión 10 (R1): detalles con ventana (recuadro fijo, pan y giro) al leer y al componer."""

import json

import numpy as np
import pymupdf
import pytest
from conftest import (
    RECT_CAD,
    crear_paquete_real,
    crear_plantilla_sintetica,
    escribir_formato,
)

from componedor.componer import PlanoNoComponible, componer_plano
from componedor.plano import PlanoInvalido, leer_plano
from componedor.plano_proyecto import leer_proyecto
from componedor.ventana_pdf import limites_por_puntos

CENTRO_RECT = [(RECT_CAD[0] + RECT_CAD[2]) / 2, (RECT_CAD[1] + RECT_CAD[3]) / 2]
ALTO_HOJA = 594.0


@pytest.fixture
def carpeta(tmp_path):
    escribir_formato(tmp_path / "formato.json", plantilla=crear_plantilla_sintetica(tmp_path / "r.pdf"))
    crear_paquete_real(tmp_path / "input", "a", sin_fondo=True)
    return tmp_path


def _ventana(centro=(300.0, 300.0), tamano=(240.0, 100.0), cad=CENTRO_RECT, giro=None):
    v = {"centro_mm": list(centro), "tamano_mm": list(tamano), "centro_cad": list(cad)}
    if giro is not None:
        v["giro_grados"] = giro
    return v


def _proyecto(carpeta, detalles, version=10, **hoja):
    datos = {"version": version, "formato": "formato.json",
             "hojas": [{"nombre": "Hoja 1", "detalles": detalles, **hoja}]}
    ruta = carpeta / "obra.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    return leer_proyecto(ruta)


def _detalle(ident="a", **ventana):
    return {"id": ident, "manifiesto": "input/a.manifest.json", "ventana": _ventana(**ventana)}


def _plano(carpeta, detalles, **hoja):
    (h,) = _proyecto(carpeta, detalles, **hoja).hojas
    assert h.problemas == []
    return h.plano


def _del_paquete(page):
    """Los trazos del paquete sintético: el rectángulo de 0,5 de grosor."""
    return [t for t in page.get_drawings() if t.get("width") == pytest.approx(0.5)]


# --- leer ------------------------------------------------------------------------------------

def test_version_10_lee_la_ventana(carpeta):
    plano = _plano(carpeta, [_detalle(giro=59.4)])
    (d,) = plano.detalles
    assert d.posicion_mm is None and not d.centrar
    assert d.ventana.giro_grados == 59.4 and d.ventana.centro_cad == tuple(CENTRO_RECT)


def test_ventana_solo_en_la_version_10_y_sin_posicion(carpeta):
    (h,) = _proyecto(carpeta, [_detalle()], version=9).hojas
    assert any("ventana: solo existe en la versión 10" in p for p in h.problemas)
    con_posicion = dict(_detalle(), posicion_mm=[30, 30], margen_mm=2)
    (h,) = _proyecto(carpeta, [con_posicion]).hojas
    assert any("con \"ventana\" no van posicion_mm, margen_mm" in p for p in h.problemas)
    (h,) = _proyecto(carpeta, [dict(_detalle(), ventana={"centro_mm": [1, 2]})]).hojas
    assert any("ventana.tamano_mm" in p for p in h.problemas)
    # Las tablas (versión 9) siguen valiendo en la 10.
    (h,) = _proyecto(carpeta, [_detalle()], tablas=[]).hojas
    assert h.problemas == []


def test_un_plano_suelto_version_10_se_lee_como_proyecto(carpeta):
    ruta = carpeta / "suelto.json"
    ruta.write_text(json.dumps({"version": 10, "formato": "formato.json", "hojas": []}), encoding="utf-8")
    with pytest.raises(PlanoInvalido, match="versión 10"):
        leer_plano(ruta)


# --- componer ---------------------------------------------------------------------------------

def test_sin_giro_el_dibujo_queda_centrado_en_el_recuadro(carpeta):
    plano = _plano(carpeta, [_detalle(tamano=(240.0, 100.0))])
    r = componer_plano(plano, carpeta / "sin_giro.pdf")
    (c,) = r.detalles
    assert c.ocupado == (180.0, 250.0, 420.0, 350.0) and c.dibujo == c.ocupado and c.giro == 0
    # El rectángulo CAD (10 x 4 m a 1:50 = 200 x 80 mm) centrado en (300, 300).
    with pymupdf.open(carpeta / "sin_giro.pdf") as doc:
        propios = _del_paquete(doc[0])
    assert limites_por_puntos(propios, lambda x, y: (x, ALTO_HOJA - y)) == pytest.approx(
        (200.0, 260.0, 400.0, 340.0), abs=0.01)


def test_con_giro_el_dibujo_gira_alrededor_del_centro_y_se_recorta(carpeta):
    # Pan: 1 m al Este del centro del rectángulo → sin giro, el rectángulo queda 20 mm a la IZQUIERDA
    # del centro del recuadro (280, 300); girado 90° antihorario, 20 mm ABAJO (300, 280).
    plano = _plano(carpeta, [_detalle(giro=90.0, cad=[CENTRO_RECT[0] + 1, CENTRO_RECT[1]])])
    r = componer_plano(plano, carpeta / "girado.pdf")  # se verifica solo (±0,1 mm)
    (c,) = r.detalles
    assert c.ocupado == (180.0, 250.0, 420.0, 350.0) and c.giro == pytest.approx(1.5707963, abs=1e-6)
    with pymupdf.open(carpeta / "girado.pdf") as doc:
        page = doc[0]
        # 200 x 80 mm girado 90°: 80 x 200 alrededor de (300, 280), sin recortar en get_drawings().
        assert limites_por_puntos(_del_paquete(page), lambda x, y: (x, ALTO_HOJA - y)) == pytest.approx(
            (260.0, 180.0, 340.0, 380.0), abs=0.01)
        # Lo que se VE está dentro del recuadro: en la imagen, nada negro fuera de él.
        pix = page.get_pixmap(dpi=50, clip=pymupdf.Rect(0, 0, page.rect.width, page.rect.height))
        assert _tinta_fuera(pix, (180.0, 250.0, 420.0, 350.0)) == 0
        assert _tinta_fuera(pix, (0.0, 0.0, 0.0, 0.0)) > 0  # el detalle sí se dibujó


def _tinta_fuera(pix, rect_mm):
    """Píxeles con tinta fuera de `rect_mm` (papel) y dentro del área de dibujo (sin el marco)."""
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3]
    escala = pix.width / 841.0
    xm = np.arange(pix.width)[None, :] / escala
    ym = ALTO_HOJA - np.arange(pix.height)[:, None] / escala
    x0, y0, x1, y1 = rect_mm
    en_area = (xm > 25) & (xm < 660) & (ym > 25) & (ym < 569)
    en_recuadro = (xm >= x0 - 1) & (xm <= x1 + 1) & (ym >= y0 - 1) & (ym <= y1 + 1)
    tinta = img.astype(int).sum(axis=2) < 720  # cualquier gris: la línea fina se suaviza
    return int((tinta & en_area & ~en_recuadro).sum())


def test_varias_ventanas_del_mismo_paquete_no_lo_repiten(carpeta):
    una = componer_plano(_plano(carpeta, [_detalle()]), carpeta / "una.pdf")
    tres = componer_plano(_plano(carpeta, [_detalle("a", centro=(150, 120), giro=0.0),
                                           _detalle("b", centro=(450, 300), giro=30.0),
                                           _detalle("c", centro=(300, 480), giro=-59.4)]),
                          carpeta / "tres.pdf")
    assert [c.id for c in tres.detalles] == ["a", "b", "c"] and una.detalles
    with pymupdf.open(carpeta / "tres.pdf") as doc:
        dibujos = [x for x in range(1, doc.xref_length())
                   if doc.xref_get_key(x, "Subtype")[1] == "/Form" and b" l\n" in doc.xref_stream(x)
                   and b"Do" not in doc.xref_stream(x)]
        # Uno es el del paquete; la plantilla sintética tiene el suyo (si tiene líneas).
        with pymupdf.open(carpeta / "una.pdf") as d1:
            dibujos_1 = [x for x in range(1, d1.xref_length())
                         if d1.xref_get_key(x, "Subtype")[1] == "/Form" and b" l\n" in d1.xref_stream(x)
                         and b"Do" not in d1.xref_stream(x)]
    assert len(dibujos) == len(dibujos_1)


def test_recuadro_fuera_del_area_o_sin_dibujo_no_compone(carpeta):
    with pytest.raises(PlanoNoComponible, match="el recuadro de su ventana"):
        componer_plano(_plano(carpeta, [_detalle(centro=(700, 300))]), carpeta / "x.pdf")
    lejos = [CENTRO_RECT[0] + 500, CENTRO_RECT[1]]
    with pytest.raises(PlanoNoComponible, match="no muestra nada del dibujo"):
        componer_plano(_plano(carpeta, [_detalle(cad=lejos)]), carpeta / "x.pdf")
    with pytest.raises(PlanoNoComponible, match="no muestra nada del dibujo"):
        componer_plano(_plano(carpeta, [_detalle(cad=lejos, giro=10.0)]), carpeta / "x.pdf")


def test_giro_con_ortofoto_espera_a_r4(carpeta):
    from componedor.componer import _colocar_ventana
    from componedor.importador import importar_paquete

    plano = _plano(carpeta, [_detalle(giro=10.0)])
    detalle = plano.detalles[0].__class__(**{**plano.detalles[0].__dict__, "ortofoto": True})
    aceptado = importar_paquete(detalle.manifiesto)
    errores = []
    with pymupdf.open(aceptado.paquete.ruta_pdf) as doc:
        from componedor.formato import cargar_formato
        assert _colocar_ventana(detalle, aceptado, doc, cargar_formato(plano.formato), False, {},
                                errores) is None
    assert "subfase R4" in errores[0]
