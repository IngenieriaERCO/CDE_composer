"""R4: ortofoto y cuadrícula en un detalle con ventana girada (proyecto versión 10).

Se mide, en el PDF compuesto, que la foto y la cuadrícula quedan donde el dibujo pone cada punto CAD
(±0,1 mm) en las esquinas y en el centro del recuadro, con giro 0, 30° y 59,4°."""

import json
import math

import numpy as np
import pymupdf
import pytest
from conftest import (
    RECT_CAD,
    X0_CAD,
    Y0_CAD,
    crear_paquete_real,
    crear_plantilla_sintetica,
    escribir_formato,
)
from ortofoto_sintetica import crear_geotiff, muestrear

from componedor.cad_a_papel import MatrizCad
from componedor.componer import componer_plano
from componedor.configuracion import ConfigOrtofoto
from componedor.ortofoto_fuente import fecha
from componedor.ortofoto_girada import toca
from componedor.plano_proyecto import leer_proyecto
from componedor.unidades import pt_a_mm
from componedor.ventana_detalle import (
    VentanaPlano,
    cad_a_papel_girado,
    girar,
    origen_pagina,
    region_sin_girar,
)

ALTO = 594.0
CENTRO = (300.0, 300.0)
TAMANO = (240.0, 100.0)
CENTRO_CAD = ((RECT_CAD[0] + RECT_CAD[2]) / 2, (RECT_CAD[1] + RECT_CAD[3]) / 2)  # múltiplos de 1 m
MATRIZ = MatrizCad(20.0, 0.0, 0.0, -20.0, 17.3 - 20 * X0_CAD, 20 * (Y0_CAD + 6) + 18.7)
ALTO_PAGINA = 120.0
POCO = ConfigOrtofoto(100, 85)
TOL = 0.1  # mm


@pytest.fixture
def entorno(tmp_path):
    escribir_formato(tmp_path / "formato.json", plantilla=crear_plantilla_sintetica(tmp_path / "r.pdf"))
    crear_paquete_real(tmp_path / "input", "a", sin_fondo=True)
    # 30 × 30 m alrededor del dibujo: cubre el recuadro con cualquier giro.
    crear_geotiff(tmp_path / "fotos" / "orto.tif", ancho=600, alto=600, origen=(X0_CAD - 9, Y0_CAD + 19),
                  pixel=0.05, sinusoidal=True)
    return tmp_path


def _plano(carpeta, giro, centro_cad=CENTRO_CAD, tamano=TAMANO, centro=CENTRO, cuadricula=None, **orto):
    tif = carpeta / "fotos" / "orto.tif"
    ventana = {"centro_mm": list(centro), "tamano_mm": list(tamano), "centro_cad": list(centro_cad)}
    if giro:
        ventana["giro_grados"] = giro
    seccion = {"archivo": "fotos/orto.tif", "bytes": tif.stat().st_size, "modificado": fecha(tif), "crs": None,
               "crs_dibujo": "EPSG:9377", "opacidad": 1, **orto}
    hoja = {"nombre": "Hoja 1",
            "detalles": [{"id": "a", "manifiesto": "input/a.manifest.json", "ventana": ventana, "ortofoto": True}]}
    if cuadricula:
        hoja["cuadricula"] = cuadricula
    datos = {"version": 10, "formato": "formato.json", "ortofoto": seccion, "hojas": [hoja]}
    ruta = carpeta / "obra.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    (h,) = leer_proyecto(ruta).hojas
    assert h.problemas == []
    return h.plano


def _ventana(giro, centro_cad=CENTRO_CAD):
    return VentanaPlano(CENTRO, TAMANO, centro_cad, giro or 0.0)


def _a_papel(v, x, y):
    return cad_a_papel_girado(v, MATRIZ, ALTO_PAGINA, x, y)


def _a_cad(v, x, y):
    """Papel → CAD a través de la ventana (lo inverso de `_a_papel`)."""
    ox, oy = origen_pagina(v, MATRIZ, ALTO_PAGINA)
    px, py = girar((x, y), v.centro_mm, -math.radians(v.giro_grados))
    return MATRIZ.pagina_a_cad(px - ox, oy + ALTO_PAGINA - py)


def _puntos_control(v):
    """Las 4 esquinas del recuadro (0,5 mm hacia dentro) y su centro, en CAD."""
    x0, y0, x1, y1 = v.rect
    papel = [(x0 + 0.5, y0 + 0.5), (x1 - 0.5, y0 + 0.5), (x1 - 0.5, y1 - 0.5), (x0 + 0.5, y1 - 0.5), v.centro_mm]
    return [_a_cad(v, *p) for p in papel]


def _imagenes(ruta):
    with pymupdf.open(ruta) as doc:
        page = doc[0]
        salida = []
        for i in page.get_image_info(xrefs=True):
            if doc.xref_get_key(i["xref"], "Filter")[1] != "/DCTDecode":
                continue
            pix = pymupdf.Pixmap(doc.extract_image(i["xref"])["image"])
            rgb = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3]
            salida.append((i["transform"], rgb))
    return salida


def _en_papel(t, u, w):
    """(u, w) del cuadrado unidad de una imagen (0, 0 arriba a la izquierda) → mm de papel."""
    a, b, c, d, e, f = t
    return pt_a_mm(a * u + c * w + e), ALTO - pt_a_mm(b * u + d * w + f)


@pytest.mark.parametrize("giro", [0, 30.0, 59.4])
def test_la_foto_queda_donde_el_dibujo_pone_cada_punto(entorno, giro):
    """En las esquinas y el centro del recuadro: el píxel de la foto que se ve ahí es el de la ortofoto en
    ese punto CAD. Se mide la posición: se busca en el PDF el píxel cuyo CAD (por el mosaico que lo pinta)
    es ese punto, y se compara su lugar en la hoja con el que le da el dibujo (±0,1 mm)."""
    r = componer_plano(_plano(entorno, giro), entorno / f"g{giro}.pdf", config_ortofoto=POCO)
    assert r.ortofoto.cobertura == {"a": 1.0}
    assert not any("ortofoto" in a.lower() for a in r.advertencias), r.advertencias
    v = _ventana(giro)
    mosaicos = r.ortofoto.mosaicos
    imagenes = _imagenes(entorno / f"g{giro}.pdf")
    assert len(imagenes) == len(mosaicos)
    det = r.detalles[0]
    pagina = det.pagina_completa
    for punto in _puntos_control(v):
        esperado = _a_papel(v, *punto)
        # El mosaico que tiene el punto: su CAD es su rectángulo (sin girar) por la página del paquete.
        sin_girar = girar(esperado, v.centro_mm, -math.radians(v.giro_grados)) if giro else esperado
        (m,) = [m for m in mosaicos if m.rect_mm[0] <= sin_girar[0] <= m.rect_mm[2]
                and m.rect_mm[1] <= sin_girar[1] <= m.rect_mm[3]]
        x_cad0, y_cad1 = MATRIZ.pagina_a_cad(m.rect_mm[0] - pagina[0], pagina[3] - m.rect_mm[3])
        x_cad1, y_cad0 = MATRIZ.pagina_a_cad(m.rect_mm[2] - pagina[0], pagina[3] - m.rect_mm[1])
        u = (punto[0] - x_cad0) / (x_cad1 - x_cad0)
        w = (y_cad1 - punto[1]) / (y_cad1 - y_cad0)
        # Su imagen en el PDF: la de ese tamaño en píxeles que, por su matriz, queda en ese mosaico.
        candidatas = [t for t, rgb in imagenes if rgb.shape[1] == m.px[0] and rgb.shape[0] == m.px[1]
                      and math.dist(_en_papel(t, 0.5, 0.5), girar(((m.rect_mm[0] + m.rect_mm[2]) / 2,
                                                                     (m.rect_mm[1] + m.rect_mm[3]) / 2),
                                                                    v.centro_mm, math.radians(v.giro_grados)))
                      < TOL]
        assert len(candidatas) == 1
        leido = _en_papel(candidatas[0], u, w)
        assert math.dist(leido, esperado) <= TOL, (punto, leido, esperado)


@pytest.mark.parametrize("giro", [0, 30.0, 59.4])
def test_los_pixeles_de_la_foto_son_los_de_la_ortofoto(entorno, giro):
    """El contenido: cada píxel de cada mosaico, llevado a la hoja por su matriz y de ahí al CAD a través de
    la ventana, tiene el color de la ortofoto en ese punto (como `error_de_posicion` sin giro)."""
    componer_plano(_plano(entorno, giro), entorno / f"p{giro}.pdf", config_ortofoto=POCO)
    v = _ventana(giro)
    for t, rgb in _imagenes(entorno / f"p{giro}.pdf"):
        alto, ancho = rgb.shape[:2]
        js, is_ = np.mgrid[0:alto:9, 0:ancho:9]
        papel = [_en_papel(t, (i + 0.5) / ancho, (j + 0.5) / alto) for i, j in zip(is_.ravel(), js.ravel())]
        x0, y0, x1, y1 = v.rect
        dentro = [k for k, p in enumerate(papel) if x0 + 1 < p[0] < x1 - 1 and y0 + 1 < p[1] < y1 - 1]
        cad = np.array([_a_cad(v, *papel[k]) for k in dentro])
        esperado = muestrear(entorno / "fotos" / "orto.tif", cad[:, 0], cad[:, 1])
        leido = rgb[js.ravel()[dentro], is_.ravel()[dentro]].astype(np.float64)
        assert float(np.abs(esperado - leido).mean()) < 6


@pytest.mark.parametrize("giro", [0, 30.0, 59.4])
def test_la_cuadricula_queda_sobre_las_coordenadas_del_dibujo(entorno, giro):
    """Cada línea dibujada: sus dos extremos están en el borde del recuadro y caen, en el CAD, sobre su Este
    o su Norte (±0,1 mm de papel). Las dos que pasan por el centro CAD del recuadro se cruzan en su centro."""
    r = componer_plano(_plano(entorno, giro, cuadricula={"visible": True, "intervalo_m": 1}),
                       entorno / f"c{giro}.pdf", config_ortofoto=POCO)
    (c,) = r.cuadriculas
    v = _ventana(giro)
    with pymupdf.open(entorno / f"c{giro}.pdf") as doc:
        page = doc[0]
        lineas = [x for x in page.get_drawings() if x.get("color") == (0.0, 0.0, 0.0)
                  and x.get("width") and abs(x["width"] - 0.085 * 72 / 25.4) < 1e-3]
        segmentos = [(pt_a_mm(i[1].x), ALTO - pt_a_mm(i[1].y), pt_a_mm(i[2].x), ALTO - pt_a_mm(i[2].y))
                     for x in lineas for i in x["items"] if i[0] == "l"]
        palabras = {w[4] for w in page.get_text("words")}
    assert len(segmentos) == len(c.este) + len(c.norte) > 10
    x0, y0, x1, y1 = v.rect
    mm_por_m = 20.0  # 1:50 en m
    for k, s in enumerate(segmentos):
        valor = (c.este + c.norte)[k]
        indice = 0 if k < len(c.este) else 1
        for p in (s[:2], s[2:]):
            en_borde = min(abs(p[0] - x0), abs(p[0] - x1), abs(p[1] - y0), abs(p[1] - y1))
            assert en_borde <= TOL and x0 - TOL <= p[0] <= x1 + TOL and y0 - TOL <= p[1] <= y1 + TOL
            assert abs(_a_cad(v, *p)[indice] - valor) * mm_por_m <= TOL
    centro_e = c.este.index(CENTRO_CAD[0])
    centro_n = c.norte.index(CENTRO_CAD[1])
    e, n = segmentos[centro_e], segmentos[len(c.este) + centro_n]
    assert _cruce(e, n) == pytest.approx(CENTRO, abs=TOL)
    # Etiquetas: por fuera del recuadro y se leen en el PDF; con giro, todas horizontales (sin giro, el
    # Norte va vertical, como siempre).
    assert c.etiquetas and {et.giro for et in c.etiquetas} == ({0} if giro else {0, 90})
    assert {et.texto for et in c.etiquetas} <= palabras
    for et in c.etiquetas:
        r_ = et.rect_mm
        assert r_[2] <= x0 + 1e-6 or r_[0] >= x1 - 1e-6 or r_[3] <= y0 + 1e-6 or r_[1] >= y1 - 1e-6


def _cruce(a, b):
    (x1, y1, x2, y2), (x3, y3, x4, y4) = a, b
    d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / d
    return x1 + t * (x2 - x1), y1 + t * (y2 - y1)


def test_sin_giro_todo_sigue_igual(entorno):
    """Giro 0: los mismos mosaicos rectos de siempre (sin página auxiliar ni giro) y la cuadrícula de antes."""
    r = componer_plano(_plano(entorno, 0, cuadricula={"visible": True, "intervalo_m": 1}), entorno / "s.pdf",
                       config_ortofoto=POCO)
    assert all(m.giro is None for m in r.ortofoto.mosaicos)
    assert r.ortofoto.mosaicos[0].rect_mm == pytest.approx((180.0, 250.0, 420.0, 350.0), abs=0.01)
    (c,) = r.cuadriculas
    assert all(x0 == x1 or y0 == y1 for x0, y0, x1, y1 in c.lineas_mm)  # paralelas a la hoja
    assert {et.giro for et in c.etiquetas} == {0, 90}  # el Norte, vertical como siempre


def test_solo_los_mosaicos_que_tocan_el_recuadro(entorno):
    """Con mosaicos chicos se ve que las esquinas de la caja sin girar, fuera del recuadro, no se leen."""
    from componedor.ortofoto_pdf import poner_ortofoto
    from componedor.ortofoto_render import abrir_fuente
    from componedor.ventana_detalle import poligono_sin_girar

    r = componer_plano(_plano(entorno, 45.0), entorno / "t.pdf", config_ortofoto=POCO)
    (det,) = [d for d in [_detalle_ortofoto(r)]]
    with pymupdf.open() as doc, abrir_fuente(entorno / "fotos" / "orto.tif") as fuente:
        page = doc.new_page(width=841 * 72 / 25.4, height=ALTO * 72 / 25.4)
        from rasterio.crs import CRS
        informe = poner_ortofoto(page, ALTO, [det], {"a": fuente}, CRS.from_epsg(9377), 100, lado=64)
    from componedor.ortofoto_pdf import cuadricula
    _, todos = cuadricula(det.recorte, 100, 64)
    poligono = poligono_sin_girar(det.giro.recuadro_mm, det.giro.centro_mm, det.giro.angulo)
    assert len(informe.mosaicos) < len(todos)
    assert all(toca(m.rect_mm, poligono) for m in informe.mosaicos)
    assert len(informe.mosaicos) == sum(toca(m.rect_mm, poligono) for m in todos)
    assert informe.cobertura == {"a": 1.0}


def _detalle_ortofoto(resultado):
    from componedor.ortofoto_pdf import DetalleOrtofoto, GiroOrtofoto

    c = resultado.detalles[0]
    return DetalleOrtofoto("a", c.pagina_completa, MATRIZ, 1000.0, False,
                           region_sin_girar(c.ocupado, c.centro_giro, c.giro),
                           GiroOrtofoto(c.giro, c.centro_giro, c.ocupado))


def test_parte_sin_foto_sale_en_blanco_con_aviso(entorno):
    # Una ortofoto que solo cubre la mitad oeste del recuadro.
    crear_geotiff(entorno / "fotos" / "orto.tif", ancho=200, alto=600, origen=(X0_CAD - 4, Y0_CAD + 19),
                  pixel=0.05, sinusoidal=True)
    r = componer_plano(_plano(entorno, 30.0), entorno / "b.pdf", config_ortofoto=POCO)
    cobertura = r.ortofoto.cobertura["a"]
    assert 0.3 < cobertura < 0.7
    (aviso,) = [a for a in r.advertencias if "pide ortofoto que no está en el GeoTIFF" in a]
    assert f"~{(1 - cobertura) * 100:.1f} %" in aviso


def test_extender_con_ventana_girada_avisa_y_queda_en_el_recuadro(entorno):
    r = componer_plano(_plano(entorno, 30.0, extender=True), entorno / "e.pdf", config_ortofoto=POCO)
    assert not r.extendida
    assert any("no se puede con una ventana girada" in a and "'a'" in a for a in r.advertencias)
    assert all(m.giro is not None for m in r.ortofoto.mosaicos)


def test_lejos_de_la_foto_no_la_cubre(entorno):
    crear_geotiff(entorno / "fotos" / "orto.tif", ancho=40, alto=20, origen=(X0_CAD + 900, Y0_CAD + 900), pixel=0.05)
    r = componer_plano(_plano(entorno, 30.0, cuadricula={"visible": True, "intervalo_m": 1}), entorno / "l.pdf",
                       config_ortofoto=POCO)
    assert r.ortofoto.cobertura == {"a": 0.0} and r.ortofoto.mosaicos == []
    assert any("no cubre el detalle 'a'" in a for a in r.advertencias)
    assert r.cuadriculas[0].lineas_mm  # la cuadrícula va igual
