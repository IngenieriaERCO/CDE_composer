"""Proyecto versión 10 (R1): detalles con ventana (recuadro fijo, pan y giro) al leer y al componer."""

import json
import math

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
    for giro in (None, 10.0):  # sin y con giro: un mensaje claro, sin «fuera de 'area_dibujo'»
        with pytest.raises(PlanoNoComponible, match="no muestra NADA de su dibujo") as e:
            componer_plano(_plano(carpeta, [_detalle(cad=lejos, giro=giro)]), carpeta / "x.pdf")
        assert "fuera de 'area_dibujo'" not in str(e.value) and "- detalle 'a'" in str(e.value)


@pytest.mark.parametrize("giro", [None, 30.0])
def test_parte_en_blanco_compone_con_aviso(carpeta, giro):
    """La ventana pide dibujo que no está en el paquete (el recuadro se sale de la página): se compone, esa
    parte queda en blanco y se avisa (como el aviso naranja del editor)."""
    with pymupdf.open(carpeta / "input" / "a.pdf") as doc:
        ancho = doc[0].rect.width * 25.4 / 72
    # Un recuadro más ancho que la página del paquete: los lados caen fuera.
    plano = _plano(carpeta, [_detalle(tamano=(ancho + 60.0, 60.0), giro=giro)])
    r = componer_plano(plano, carpeta / "blanco.pdf")  # se verifica solo (±0,1 mm)
    (aviso,) = [a for a in r.advertencias if "pide dibujo que no está en el paquete" in a]
    assert aviso.startswith("detalle 'a':") and "% del recuadro sale en blanco" in aviso


def test_sin_parte_en_blanco_no_avisa(carpeta):
    for giro in (None, 30.0):
        r = componer_plano(_plano(carpeta, [_detalle(tamano=(60.0, 30.0), giro=giro)]), carpeta / f"dentro_{giro}.pdf")
        assert not any("pide dibujo" in a for a in r.advertencias)


def test_parte_en_blanco_cuanto():
    from componedor.ventana_detalle import VentanaPlano, parte_en_blanco

    # Página de 100 x 50 mm con su esquina en (0, 0); recuadro de 100 x 50 centrado en ella: nada en blanco.
    v = VentanaPlano((50.0, 25.0), (100.0, 50.0), (0.0, 0.0), 0.0)
    assert parte_en_blanco(v, (0.0, 0.0), (100.0, 50.0)) == 0.0
    # Corrida 50 mm a la derecha: la mitad en blanco.
    assert parte_en_blanco(v, (-50.0, 0.0), (100.0, 50.0)) == pytest.approx(0.5)
    # Girada 90°: el recuadro de 100 x 50 sobre una página de 50 x 100 que no gira con él… cubre la mitad.
    g = VentanaPlano((50.0, 25.0), (100.0, 50.0), (0.0, 0.0), 90.0)
    assert parte_en_blanco(g, (0.0, 0.0), (100.0, 50.0)) == pytest.approx(0.5)


def test_giro_con_ortofoto_ya_se_coloca(carpeta):
    """R4: un detalle girado con ortofoto ya no se rechaza al colocarlo (la foto la ponen ortofoto_girada y
    test_componer_ortofoto_girada.py)."""
    from componedor.componer import _colocar_ventana
    from componedor.importador import importar_paquete

    plano = _plano(carpeta, [_detalle(giro=10.0)])
    detalle = plano.detalles[0].__class__(**{**plano.detalles[0].__dict__, "ortofoto": True})
    aceptado = importar_paquete(detalle.manifiesto)
    errores = []
    with pymupdf.open(aceptado.paquete.ruta_pdf) as doc:
        from componedor.formato import cargar_formato
        c = _colocar_ventana(detalle, aceptado, doc, cargar_formato(plano.formato), False, {}, errores, [])
    assert errores == [] and c is not None and c.giro


# --- la hoja sin envolver (la rosa del rótulo oculta) ------------------------------------------------------

ROSA_ROTULO = (612.0, 51.0, 652.0, 91.0)


@pytest.mark.parametrize("visible", [False, True])
def test_girado_con_la_rosa_del_rotulo_oculta_o_visible(tmp_path, visible):
    """Al ocultar la rosa del rótulo, `apply_redactions` reescribe el contenido de la hoja en un solo
    «/Fm1 Do» sin q/Q; el primer `show_pdf_page` lo envolvía entonces con dos contenidos más («q» y «Q»)
    y el detalle girado fallaba («dejó 3 contenidos nuevos»). Con la rosa visible no pasaba: su propio
    `show_pdf_page` ya había envuelto la hoja."""
    plantilla = crear_plantilla_sintetica(tmp_path / "r.pdf", elementos_mm=[ROSA_ROTULO])
    escribir_formato(tmp_path / "formato.json", plantilla=plantilla,
                     elementos_plantilla=[{"nombre": "rosa_vientos", "rect_mm": list(ROSA_ROTULO)}])
    crear_paquete_real(tmp_path / "input", "a", sin_fondo=True)
    plano = _plano(tmp_path, [_detalle(giro=59.4)], rosa_vientos={"visible": visible})
    r = componer_plano(plano, tmp_path / "rosa_rotulo.pdf")  # se verifica solo (±0,1 mm)
    assert r.detalles[0].giro == pytest.approx(math.radians(59.4))
    with pymupdf.open(tmp_path / "rosa_rotulo.pdf") as doc:
        # El rectángulo del paquete, girado 59,4° (sus puntos, fuera de la caja del recuadro sin girar).
        assert limites_por_puntos(_del_paquete(doc[0]), lambda x, y: (x, ALTO_HOJA - y))[1] < 250


def test_insertar_girado_en_una_hoja_sin_envolver(tmp_path):
    """El caso de arriba, solo: una hoja cuyo contenido no está entre q/Q."""
    from componedor.ventana_pdf import insertar_girado

    crear_paquete_real(tmp_path, "a", sin_fondo=True)
    with pymupdf.open() as hoja_doc, pymupdf.open(tmp_path / "a.pdf") as paquete:
        hoja = hoja_doc.new_page(width=841 * 72 / 25.4, height=ALTO_HOJA * 72 / 25.4)
        hoja.draw_rect(pymupdf.Rect(10, 10, 50, 50), color=(0, 0, 0))
        (xref,) = hoja.get_contents()
        hoja_doc.update_stream(xref, b"0 0 0 RG 10 10 40 40 re S")  # sin q/Q, como deja apply_redactions
        assert not hoja.is_wrapped
        ancho, alto = (v * 25.4 / 72 for v in paquete[0].rect[2:])
        insertar_girado(hoja, ALTO_HOJA, paquete, (100.0, 100.0), (ancho, alto), (300.0, 300.0),
                        math.radians(30), (100.0, 100.0, 500.0, 500.0))
        assert len(hoja.get_contents()) == 4  # «q», lo de antes, «Q» y el paquete envuelto
        assert len(hoja.get_drawings()) == 2  # lo de antes sigue y el paquete se agregó
