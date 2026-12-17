"""«Sacar convención de la hoja» (simbolo_hoja.py y su ruta del servidor): lo que se ve en un
rectángulo de la hoja armada, como símbolo de la biblioteca. Hoja sintética: el rótulo de prueba
(marco, línea de la columna del rótulo y un «logo» que es imagen) y un detalle con un rectángulo,
un cuadrito, texto y una palabra que el rectángulo de captura corta."""

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pymupdf
import pytest
from conftest import (
    PAGINA_CAD_MM,
    ZONA_A1,
    _dibujar_detalle_cad,
    crear_paquete_real,
    crear_plantilla_sintetica,
    escribir_formato,
)
from test_simbolos import _plano, biblioteca, entorno  # noqa: F401 (fixtures)

from componedor.aplicacion_editor import AplicacionEditor, ErrorAplicacion
from componedor.componer import componer_plano
from componedor.formato import cargar_formato
from componedor.plano_ortofoto import OrtofotoPlano
from componedor.servidor import (
    LIMITE_PLANO,
    RUTAS_CON_PLANO,
    limite_cuerpo,
    ruta_conocida,
)
from componedor.simbolo_dxf import (
    CAP_HELVETICA,
    PT_POR_MM,
    SimboloNoGuardado,
    casilla_util,
    guardar_simbolo,
)
from componedor.simbolo_hoja import (
    FUENTES_DE_COMPONER,
    capturar_region,
    clave_hoja,
    huellas_pendientes,
    plano_de_texto,
    plano_para_capturar,
    resumen,
    revisar_fuentes,
    revisar_rect,
    simbolos_marcados,
)
from componedor.unidades import mm_a_pt

CASILLA = (20.24, 8.36)
# El detalle (página de 260 x 120 mm) con su esquina inferior izquierda en (420, 300) de la hoja:
# x de papel = 420 + x de la página; y de papel = 300 + 120 − y de la página (Y abajo).
POSICION = [420, 300]
TODO = (450, 310, 665, 410)  # el rectángulo del detalle (457,3–657,3 × 321,3–401,3) entero
SHA = "4b1d" + "0" * 60
ZONA_PENDIENTE = {"dxf": "d1", "nombre": "Zona_01", "zona": [0, 0, 0.67, 0.65], "capas": None,
                  "excluir": None, "escala": "1:20", "centro_mm": [342.55, 297.0],
                  "tamano_m": [0.67, 0.65]}


def _paquete(carpeta: Path) -> None:
    """El detalle de conftest (sin fondo) más: un cuadrito de 15 x 10 mm, una línea recta, «ABC» y
    «CORTADA»."""
    doc = pymupdf.open()
    page = doc.new_page(width=mm_a_pt(PAGINA_CAD_MM[0]), height=mm_a_pt(PAGINA_CAD_MM[1]))
    _dibujar_detalle_cad(page, fondo=False)
    page.draw_rect(pymupdf.Rect(*(mm_a_pt(v) for v in (45, 25, 60, 35))), color=(0, 0, 0), width=0.3)
    # Una línea recta (alto 0) que fija el borde izquierdo y derecho de lo que se capture con ella.
    page.draw_line((mm_a_pt(40), mm_a_pt(50)), (mm_a_pt(100), mm_a_pt(50)), color=(0, 0, 0), width=0.3)
    page.insert_text((mm_a_pt(45), mm_a_pt(45)), "ABC", fontsize=10)
    page.insert_text((mm_a_pt(150), mm_a_pt(60)), "CORTADA", fontsize=10)
    crear_paquete_real(carpeta, "a", contenido=doc.tobytes())
    doc.close()


@pytest.fixture
def hoja(tmp_path):
    escribir_formato(tmp_path / "formato.json", plantilla=crear_plantilla_sintetica(tmp_path / "r.pdf"))
    _paquete(tmp_path / "input")
    return tmp_path


def _texto(hojas=None, **extra) -> str:
    hojas = hojas or [{"nombre": "H1", "detalles": [
        {"id": "a", "manifiesto": "input/a.manifest.json", "posicion_mm": POSICION}]}]
    return json.dumps({"version": 8, "formato": "formato.json", "hojas": hojas, **extra})


def _capturar(hoja, rect, texto=None, hoja_n=0):
    plano = plano_de_texto(texto or _texto(), hoja_n, hoja)
    return capturar_region(plano, rect, CASILLA, hoja / "trabajo", origen={"plano": "Obra.json"})


# --- capturar ------------------------------------------------------------------------------------

def test_captura_literal_de_lo_que_se_ve(hoja):
    c = _capturar(hoja, TODO)
    p = c.preparado
    # El rectángulo, el cuadrito, la línea y el texto (que no son trazos): todo entero, nada cortado.
    assert p.trazos == 3 and c.cortados == 0 and c.palabras_cortadas == [] and not c.ortofoto
    assert p.tamano_mm == pytest.approx((200.0, 80.0), abs=0.05)
    assert c.reduccion == pytest.approx(min(CASILLA[0] / 200, CASILLA[1] / 80), rel=1e-3)
    assert p.origen == {"clase": "hoja_region", "plano": "Obra.json", "rect_mm": list(TODO)}
    with pymupdf.open(p.pdf) as doc:
        page = doc[0]
        assert not page.get_images() and len(page.get_drawings()) == 3
        assert "ABC" in page.get_text() and "CORTADA" in page.get_text()  # texto tal cual
    # La letra más pequeña ya reducida a la casilla: 10 pt × 0,718 en la hoja, por f.
    assert p.texto.altura_min_mm == pytest.approx(10 * CAP_HELVETICA / PT_POR_MM * c.reduccion, rel=0.02)
    assert p.texto.ilegible and any("probablemente ilegible" in a for a in c.avisos())


def test_lo_cortado_por_el_borde_queda_fuera_y_se_avisa(hoja):
    # Corta el rectángulo del detalle (x = 657,3 queda fuera) y la palabra «CORTADA» (570–~589).
    c = _capturar(hoja, (450, 310, 580, 410))
    assert c.preparado.trazos == 2  # el cuadrito y la línea
    assert c.cortados == 1 and c.palabras_cortadas == ["CORTADA"]
    avisos = " ".join(c.avisos())
    assert "1 trazo(s) cortado(s)" in avisos and "«CORTADA»" in avisos
    with pymupdf.open(c.preparado.pdf) as doc:  # fuera de verdad: no oculto
        assert len(doc[0].get_drawings()) == 2 and doc[0].get_text().split() == ["ABC", "CORT"]  # a medias
    # La caja va de la línea (x 40–100 de la página) al cuadrito (y 25–50); «ABC» y «CORT» quedan
    # fuera de los trazos: caben en el margen y se avisa.
    assert c.preparado.tamano_mm == pytest.approx((60.0, 25.0), abs=0.05)
    assert c.preparado.margen_mm == pytest.approx(0.5 + c.sobresale_mm / c.reduccion, abs=0.01)
    assert "texto fuera de los trazos" in avisos


def test_un_marco_que_rodea_el_rectangulo_no_cuenta_como_cortado(hoja):
    # La línea de la columna del rótulo (x = 672,4) sí pasa por el rectángulo; el marco de la hoja
    # lo rodea (su caja lo envuelve) pero ninguna de sus líneas entra.
    c = _capturar(hoja, (450, 310, 700, 410))
    assert c.cortados == 1 and c.preparado.trazos == 3


def test_sin_nada_completo_no_se_guarda(hoja):
    with pytest.raises(SimboloNoGuardado, match=r"nada dibujado completo \(1 trazo\(s\) cortado"):
        _capturar(hoja, (430, 395, 500, 420))  # solo la esquina del rectángulo
    with pytest.raises(SimboloNoGuardado, match="nada dibujado completo: agrándelo"):
        _capturar(hoja, (100, 100, 200, 200))  # vacío


def test_una_imagen_dentro_no_se_guarda(hoja):
    with pytest.raises(SimboloNoGuardado, match=r"1 imagen\(es\).*solo vector"):
        _capturar(hoja, (750, 70, 820, 100))  # el «logo» del rótulo de prueba


def test_el_rotulo_y_el_marco_se_capturan_como_cualquier_trazo(hoja):
    # El marco del rótulo de prueba es UN trazo (un rectángulo): una esquina lo corta y queda fuera.
    with pytest.raises(SimboloNoGuardado, match=r"1 trazo\(s\) cortado"):
        _capturar(hoja, (5, 5, 30, 30))
    # Entero (con la línea de la columna y sin el logo no se puede: el logo es imagen).
    with pytest.raises(SimboloNoGuardado, match="imagen"):
        _capturar(hoja, (0, 0, 841, 594))


def test_el_rectangulo_se_ordena_y_se_recorta_a_la_hoja(hoja):
    from componedor.formato import cargar_formato

    f = cargar_formato(hoja / "formato.json", usar_plantilla=False)
    assert revisar_rect([665, 410, 450, 310], f) == (450, 310, 665, 410)
    assert revisar_rect([-5, -5, 30, 30], f) == (0, 0, 30, 30)
    for malo in ([1, 2, 3], [0, 0, 0.5, 10], [900, 0, 950, 10], [0, 0, True, 4]):
        with pytest.raises(SimboloNoGuardado):
            revisar_rect(malo, f)


# --- pendientes y ortofoto -----------------------------------------------------------------------

def _con_pendiente(hojas_extra=None):
    hojas = [{"nombre": "H1", "zonas": [ZONA_PENDIENTE], "detalles": [
        {"id": "a", "manifiesto": "input/a.manifest.json", "posicion_mm": POSICION}]}]
    return _texto(hojas, dxf=[{"id": "d1", "archivo": "obra.dxf", "sha256": SHA, "margen_mm": 5}])


def test_un_bloque_pendiente_dentro_se_rechaza_y_fuera_no_estorba(hoja):
    plano = plano_de_texto(_con_pendiente(), 0, hoja)
    (nombre, r), = huellas_pendientes(plano)
    assert nombre == "Zona_01"  # 33,5 x 32,5 mm a 1:20 más 5 mm de margen por lado
    assert r == pytest.approx((342.55 - 21.75, 297 - 21.25, 342.55 + 21.75, 297 + 21.25))
    with pytest.raises(SimboloNoGuardado, match="«Zona_01».*Expórtelo"):
        _capturar(hoja, (300, 280, 400, 330), _con_pendiente())
    c = _capturar(hoja, TODO, _con_pendiente())  # la hoja se arma sin el pendiente de fuera
    assert c.preparado.trazos == 3


def test_la_ortofoto_no_entra_y_queda_la_cuadricula(hoja):
    plano = plano_de_texto(_texto(), 0, hoja)
    d = replace(plano.detalles[0], ortofoto=True)
    con_foto = replace(plano, detalles=(d,), ortofoto=OrtofotoPlano(hoja / "foto.tif", cuadricula=True))
    armado = plano_para_capturar(con_foto)
    assert not armado.detalles[0].ortofoto and armado.detalles[0].cuadricula
    sin_cuadricula = replace(con_foto, ortofoto=OrtofotoPlano(hoja / "foto.tif"))
    assert not plano_para_capturar(sin_cuadricula).detalles[0].cuadricula


def test_el_aviso_de_ortofoto_solo_si_el_rectangulo_cae_sobre_ella(hoja):
    from componedor.simbolo_hoja import _sobre_ortofoto

    plano = plano_de_texto(_texto(), 0, hoja)
    con_foto = replace(plano, detalles=(replace(plano.detalles[0], ortofoto=True),),
                       ortofoto=OrtofotoPlano(hoja / "foto.tif"))
    ocupados = {"a": (457.3, 321.3, 657.3, 401.3)}
    assert _sobre_ortofoto(con_foto, ZONA_A1, ocupados, TODO)
    assert not _sobre_ortofoto(con_foto, ZONA_A1, ocupados, (700, 20, 800, 100))
    assert not _sobre_ortofoto(plano, ZONA_A1, ocupados, TODO)  # nadie la usa
    extendida = replace(con_foto, ortofoto=OrtofotoPlano(hoja / "foto.tif", extender=True))
    assert _sobre_ortofoto(extendida, ZONA_A1, ocupados, (100, 100, 120, 120))


# --- leer el plano del editor --------------------------------------------------------------------

def test_plano_de_texto(hoja):
    dos = [{"nombre": "H1", "detalles": []},
           {"nombre": "H2", "detalles": [{"id": "a", "manifiesto": "input/a.manifest.json",
                                         "posicion_mm": POSICION}]}]
    plano = plano_de_texto(_texto(dos), 1, hoja)
    assert plano.hoja == "H2" and plano.detalles[0].manifiesto == hoja / "input" / "a.manifest.json"
    assert not list(hoja.glob(".captura_simbolo_*"))  # la copia temporal se borró
    with pytest.raises(SimboloNoGuardado, match="La hoja 2 no existe"):
        plano_de_texto(_texto(dos), 2, hoja)
    with pytest.raises(SimboloNoGuardado, match="no es un JSON válido"):
        plano_de_texto("{", 0, hoja)
    with pytest.raises(SimboloNoGuardado, match="«H1» tiene problemas"):
        plano_de_texto(_texto([{"nombre": "H1", "detalles": [], "raro": 1}]), 0, hoja)
    # Un plano de una sola hoja (versión 7) no necesita «hoja».
    v7 = json.dumps({"version": 7, "formato": "formato.json", "detalles": []})
    assert plano_de_texto(v7, None, hoja).detalles == ()
    assert not list(hoja.glob(".captura_simbolo_*"))


def test_se_guarda_en_la_biblioteca_como_cualquier_simbolo(hoja):
    c = _capturar(hoja, TODO)
    informe = guardar_simbolo(c.preparado, "sintetica", "SE SINTETICA", hoja / "simbolos" / "indice.json")
    entrada, = json.loads((hoja / "simbolos" / "indice.json").read_text(encoding="utf-8"))["simbolos"]
    assert entrada["origen"]["clase"] == "hoja_region" and entrada["trazos"] == 3
    assert informe.ruta_pdf.is_file()


# --- el servidor del editor -----------------------------------------------------------------------

@pytest.fixture
def app(hoja):
    (hoja / "editor").mkdir()
    a = AplicacionEditor(hoja / "editor.html", ZONA_A1, None,
                         simbolos={"indice": hoja / "simbolos" / "indice.json",
                                   "casilla_mm": CASILLA, "de_prueba": True})
    yield a
    a.cerrar()


def test_el_servidor_captura_y_guarda(app, hoja):
    r = app.capturar_simbolo_hoja(_texto(), 0, list(TODO), "Obra.json")["preparado"]
    assert r["previa"]["data_url"].startswith("data:image/png;base64,") and r["trazos"] == 3
    assert r["cortados"] == 0 and r["texto"]["ilegible"] and r["avisos"]
    assert r["reduccion"] == pytest.approx(0.1012, abs=1e-3)
    assert not (hoja / "simbolos").exists()  # todavía sin guardar
    g = app.guardar_simbolo(r["token"], "captura_1", "CAPTURA")
    assert g["simbolo"]["id"] == "captura_1"
    entrada, = json.loads((hoja / "simbolos" / "indice.json").read_text(encoding="utf-8"))["simbolos"]
    assert entrada["origen"] == {"clase": "hoja_region", "plano": "Obra.json", "hoja": 0,
                                 "rect_mm": list(TODO)}


def test_el_servidor_rechaza_con_el_mensaje(app):
    with pytest.raises(ErrorAplicacion) as e:
        app.capturar_simbolo_hoja(_texto(), 0, [750, 70, 820, 100])
    assert e.value.estado_http == 422 and "imagen" in e.value.mensaje
    assert not app._simbolos_preparados
    with pytest.raises(ErrorAplicacion) as e:
        app.capturar_simbolo_hoja(None, 0, list(TODO))
    assert e.value.estado_http == 400


def test_la_ruta_lleva_el_plano_entero():
    assert ruta_conocida("POST", "/api/simbolos/hoja") and not ruta_conocida("GET", "/api/simbolos/hoja")
    assert "/api/simbolos/hoja" in RUTAS_CON_PLANO and limite_cuerpo("/api/simbolos/hoja") == LIMITE_PLANO


def test_resumen_para_el_editor(hoja):
    r = resumen(_capturar(hoja, (450, 310, 580, 410)))
    assert r["cortados"] == 1 and r["palabras_cortadas"] == ["CORTADA"] and r["ortofoto"] is False
    assert len(r["avisos"]) == 4  # trazos, palabra, tamaño de la letra y texto que sobresale


def test_el_simbolo_capturado_se_compone_en_su_casilla(entorno):  # noqa: F811
    """Con el texto que sobresale: componer verifica trazos y caja en la casilla, y el texto va."""
    _paquete(entorno / "input2")
    texto = _texto([{"nombre": "H1", "detalles": [
        {"id": "a", "manifiesto": "input2/a.manifest.json", "posicion_mm": POSICION}]}])
    plano = plano_de_texto(texto, 0, entorno)
    formato = cargar_formato(entorno / "formato.json", usar_plantilla=False)
    c = capturar_region(plano, (450, 310, 580, 410), casilla_util(formato), entorno / "trabajo")
    guardar_simbolo(c.preparado, "captura", "CAPTURA", entorno / "simbolos" / "indice.json")
    resultado = componer_plano(_plano(entorno, [{"simbolo": "captura"}]), entorno / "con.pdf")
    (colocado,) = resultado.simbolos
    assert colocado.simbolo.id == "captura" and colocado.escala < 1
    with pymupdf.open(entorno / "con.pdf") as doc:
        assert "ABC" in doc[0].get_text()
    # El símbolo no trae fuentes con los nombres del rótulo («RotuloF»…): la reescritura las nombra F0, F1…
    with pymupdf.open(c.preparado.pdf if c.preparado.pdf.exists()
                      else entorno / "simbolos" / "biblioteca" / "captura.pdf") as doc:
        nombres = {f[4] for f in doc[0].get_fonts(full=True)}
        assert nombres and not nombres & FUENTES_DE_COMPONER


def test_un_simbolo_con_fuentes_del_rotulo_no_se_guarda(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((10, 30), "X", fontname="helv")
    with pytest.raises(SimboloNoGuardado, match="helv"):
        revisar_fuentes(doc)
    assert "RotuloF" in FUENTES_DE_COMPONER and "TablaN" in FUENTES_DE_COMPONER


def test_se_borra_lo_que_sale_del_papel_lo_oculto_y_los_rellenos_vacios():
    """Como en la hoja real de la vía: un detalle cuyo dibujo sale del papel y de su recorte, y
    rellenos de área cero (invisibles, que la redacción no alcanza)."""
    from componedor.simbolo_hoja import _redactar, _reescribir

    grande = pymupdf.open()
    g = grande.new_page(width=400, height=200)
    g.draw_rect(pymupdf.Rect(110, 60, 130, 80), color=(0, 0, 0))  # dentro del rectángulo
    g.draw_line((0, 190), (380, 195), color=(0, 0, 0))  # sale del papel (abajo)
    s = g.new_shape()
    s.draw_polyline([(120, 10), (120, 40)])  # relleno de ancho cero, fuera del rectángulo
    s.finish(color=None, fill=(0, 0, 0))
    s.commit()
    hoja = pymupdf.open()
    h = hoja.new_page(width=200, height=100)
    # El detalle se coloca corrido: parte de su página queda fuera de la hoja y oculta (clip).
    h.show_pdf_page(pymupdf.Rect(-50, -25, 350, 175), grande, 0, clip=pymupdf.Rect(0, 0, 400, 200))
    caja = pymupdf.Rect(50, 30, 100, 70)
    sin_reescribir = _redactar(hoja, caja)
    assert any(not caja.contains(d["rect"]) for d in sin_reescribir[0].get_drawings())  # el vacío
    limpia = _reescribir(sin_reescribir, caja)
    dibujos = limpia[0].get_drawings()
    assert len(dibujos) == 1 and caja.contains(dibujos[0]["rect"])


# --- la última hoja armada ------------------------------------------------------------------------

def test_la_hoja_armada_se_reutiliza_solo_si_nada_cambio(app, hoja):
    cache = app.hoja_armada
    app.capturar_simbolo_hoja(_texto(), 0, list(TODO))
    app.capturar_simbolo_hoja(_texto(), 0, [450, 310, 580, 410])  # otro rectángulo, misma hoja
    assert cache.armadas == 1
    # Un cambio del plano (aunque sea el rótulo): se vuelve a armar, no sirve la hoja vieja.
    otro = _texto([{"nombre": "H1", "rotulo": {"titulo": "OTRO"}, "detalles": [
        {"id": "a", "manifiesto": "input/a.manifest.json", "posicion_mm": POSICION}]}])
    app.capturar_simbolo_hoja(otro, 0, list(TODO))
    assert cache.armadas == 2
    # Guardar un símbolo que la hoja no tiene marcado no la cambia: sigue sirviendo.
    r = app.capturar_simbolo_hoja(otro, 0, list(TODO))["preparado"]
    assert cache.armadas == 2
    app.guardar_simbolo(r["token"], "nuevo", "NUEVO")
    app.capturar_simbolo_hoja(otro, 0, list(TODO))
    assert cache.armadas == 2
    app.cerrar()
    assert cache._carpeta is None


def test_la_clave_cuenta_los_simbolos_marcados_en_la_hoja(app, hoja):
    """De la biblioteca cuentan los símbolos marcados en el rótulo (de la hoja o del proyecto): si
    uno marcado se reemplaza o se quita, la hoja vieja no sirve; otro símbolo no la toca."""
    carpeta_bib = hoja / "simbolos"
    app.config = SimpleNamespace(para_borrar=hoja / "_para_borrar")  # para reemplazar
    for ident in ("marcado", "otro"):
        r = app.capturar_simbolo_hoja(_texto(), 0, list(TODO))["preparado"]
        app.guardar_simbolo(r["token"], ident, ident.upper())
    marcado = _texto([{"nombre": "H1", "rotulo": {"convenciones": [{"simbolo": "marcado", "descripcion": "M"}]},
                       "detalles": [{"id": "a", "manifiesto": "input/a.manifest.json", "posicion_mm": POSICION}]}])
    plano = plano_de_texto(marcado, 0, hoja)
    assert simbolos_marcados((plano.rotulo, plano.rotulos_proyecto)) == {"marcado"}
    clave = lambda: clave_hoja(marcado, 0, plano, carpeta_bib, 1.0)
    antes = clave()
    # Otro símbolo (no marcado) reemplazado por uno distinto: la misma clave.
    r = app.capturar_simbolo_hoja(_texto(), 0, [450, 310, 580, 410])["preparado"]
    app.guardar_simbolo(r["token"], "otro", "OTRO 2", True)
    assert clave() == antes
    # El marcado reemplazado por otro dibujo: otra clave.
    r = app.capturar_simbolo_hoja(_texto(), 0, [450, 310, 580, 410])["preparado"]
    app.guardar_simbolo(r["token"], "marcado", "M", True)
    cambiada = clave()
    assert cambiada != antes
    # Solo la descripción del marcado (el índice cambia, el PDF no): otra clave.
    indice = carpeta_bib / "indice.json"
    datos = json.loads(indice.read_text(encoding="utf-8"))
    next(x for x in datos["simbolos"] if x["id"] == "marcado")["descripcion"] = "M2"
    indice.write_text(json.dumps(datos), encoding="utf-8")
    assert clave() != cambiada
    # El índice que ya no se lee: también otra clave (la hoja no se arma igual).
    indice.write_text("{", encoding="utf-8")
    assert clave() not in (antes, cambiada)


def test_una_hoja_vieja_no_se_usa_tras_un_cambio(app, hoja):
    """El dibujo de la hoja cambia (se mueve el detalle): la captura sale de la hoja nueva."""
    r = app.capturar_simbolo_hoja(_texto(), 0, list(TODO))["preparado"]
    assert r["trazos"] == 3
    corrido = _texto([{"nombre": "H1", "detalles": [
        {"id": "a", "manifiesto": "input/a.manifest.json", "posicion_mm": [100, 100]}]}])
    with pytest.raises(ErrorAplicacion, match="nada dibujado"):  # el detalle ya no está ahí
        app.capturar_simbolo_hoja(corrido, 0, list(TODO))
    # Un detalle reexportado con el MISMO nombre: cambia su manifiesto, cambia la clave.
    plano = plano_de_texto(_texto(), 0, hoja)
    antes = clave_hoja(_texto(), 0, plano, None, 1.0)
    m = hoja / "input" / "a.manifest.json"
    m.write_text(m.read_text(encoding="utf-8").replace('"1.0"', '"1.0" ', 1), encoding="utf-8")
    assert clave_hoja(_texto(), 0, plano, None, 1.0) != antes
