"""`componer` con ortofoto (plano versión 4): detrás de los detalles, en su sitio, los detalles
siguen siendo vectores, copia reducida, original contra copia y errores claros."""

import json
import os
import re
import shutil

import pymupdf
import pytest
from conftest import (
    MATRIZ_SINTETICA,
    X0_CAD,
    Y0_CAD,
    crear_paquete_real,
    crear_plantilla_sintetica,
    escribir_formato,
)
from conftest import componer_pagina_entera as componer_plano  # sin recorte
from ortofoto_sintetica import crear_geotiff, error_de_posicion, imagenes_pdf

from componedor.cad_a_papel import MatrizCad
from componedor.cli import main
from componedor.componer import PlanoNoComponible
from componedor.configuracion import ConfigOrtofoto
from componedor.ortofoto_copia import leer_indice
from componedor.ortofoto_fuente import diferencias, fecha
from componedor.ortofoto_pdf import papel_a_cad
from componedor.plano import leer_plano

OCUPADO = (30.0, 40.0, 290.0, 160.0)
MATRIZ = MatrizCad(*MATRIZ_SINTETICA)
ALTO = 594.0
POCO = ConfigOrtofoto(100, 85)  # 100 ppp: pruebas rápidas


@pytest.fixture
def entorno(tmp_path):
    escribir_formato(tmp_path / "formato.json",
                     plantilla=crear_plantilla_sintetica(tmp_path / "rotulo.pdf"))
    crear_paquete_real(tmp_path / "input", "a", sin_fondo=True)
    crear_geotiff(tmp_path / "fotos" / "orto.tif", ancho=400, alto=200,
                  origen=(X0_CAD - 2, Y0_CAD + 8), pixel=0.05, sinusoidal=True)
    return tmp_path


def plano(carpeta, ortofoto=True, **cambios):
    tif = carpeta / "fotos" / "orto.tif"
    datos = {"version": 4, "formato": "../formato.json",
             "detalles": [{"id": "a", "manifiesto": "../input/a.manifest.json",
                           "posicion_mm": list(OCUPADO[:2])}]}
    if ortofoto:
        datos["ortofoto"] = {"archivo": "../fotos/orto.tif", "bytes": tif.stat().st_size,
                             "modificado": fecha(tif), "crs": None, "crs_dibujo": "EPSG:9377",
                             "opacidad": 1, **cambios}
    ruta = carpeta / "planos" / "plano.json"
    ruta.parent.mkdir(exist_ok=True)
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    return leer_plano(ruta)


def a_cad(x, y):
    return papel_a_cad((x, y), OCUPADO, MATRIZ)


def test_detras_de_los_detalles_en_su_sitio_y_los_vectores_intactos(entorno):
    sin = componer_plano(plano(entorno, ortofoto=False), entorno / "sin.pdf", config_ortofoto=POCO)
    con = componer_plano(plano(entorno), entorno / "con.pdf", config_ortofoto=POCO)
    assert sin.ortofoto is None
    o = con.ortofoto
    assert o.fuente == "original" and o.ppp == 100 and o.cobertura == {"a": 1.0}
    assert o.px == {"a": (1024, 472)} and len(o.mosaicos) == 1
    with pymupdf.open(entorno / "sin.pdf") as a, pymupdf.open(entorno / "con.pdf") as b:
        # Los mismos trazos y textos: los detalles siguen siendo vectores.
        assert len(a[0].get_drawings()) == len(b[0].get_drawings())
        assert a[0].get_text() == b[0].get_text()
        assert len(b[0].get_image_info()) == len(a[0].get_image_info()) + 1
        # Orden: la imagen de la ortofoto se pinta antes (debajo) que el detalle, que entra
        # como formulario (show_pdf_page): el último formulario de la página.
        orden = re.findall(r"/(\w+) Do", b[0].read_contents().decode("latin-1"))
        (jpeg,) = [i[7] for i in b[0].get_images(full=True) if i[8] == "DCTDecode"]
        formularios = [n for n in orden if n.startswith("fzFrm")]
        # plantilla → ortofoto → detalle
        assert orden.index(formularios[0]) < orden.index(jpeg) < orden.index(formularios[-1])
    nuevas = [i for i in imagenes_pdf(entorno / "con.pdf", ALTO) if i["filtro"] == "/DCTDecode"]
    assert len(nuevas) == 1 and nuevas[0]["rect_mm"] == pytest.approx(OCUPADO, abs=0.01)
    ruta_tif = entorno / "fotos" / "orto.tif"
    assert error_de_posicion(nuevas[0], a_cad, ruta_tif) < 4


def test_copia_reducida_al_lado_del_plano(entorno):
    r = componer_plano(plano(entorno), entorno / "p.pdf", config_ortofoto=POCO)
    carpeta = entorno / "planos" / "plano_ortofoto"
    assert r.copia.carpeta == carpeta and r.copia.escrita and r.copia.archivos == 1
    indice = leer_indice(carpeta)
    tif = entorno / "fotos" / "orto.tif"
    assert indice["original"] == {"nombre": "orto.tif", "bytes": tif.stat().st_size,
                                  "modificado": fecha(tif)}
    assert indice["crs_dibujo"] == "EPSG:9377" and indice["ppp"] == 100
    (d,) = indice["detalles"]
    # Página (13 × 6 m) + 10 % por lado, al píxel de la ortofoto (5 cm: más grueso que 100 ppp).
    assert d["id"] == "a" and d["px"] == [312, 144]
    assert (carpeta / d["archivo"]).is_file()
    # Otra vez, sin cambios: la copia ya está al día y no se reescribe.
    otra = componer_plano(plano(entorno), entorno / "p.pdf", sobrescribir=True,
                          config_ortofoto=POCO)
    assert otra.copia.escrita is False


@pytest.mark.parametrize("como", ["falta", "cambia"])
def test_sin_el_original_usa_la_copia_y_avisa(entorno, como):
    componer_plano(plano(entorno), entorno / "p.pdf", config_ortofoto=POCO)
    leido = plano(entorno)  # el plano guarda bytes y fecha del original de ahora
    tif = entorno / "fotos" / "orto.tif"
    if como == "falta":
        shutil.move(tif, entorno / "otro_lugar.tif")
    else:
        estado = tif.stat()
        os.utime(tif, ns=(estado.st_atime_ns, estado.st_mtime_ns + 7_000_000_000))
    r = componer_plano(leido, entorno / "q.pdf", config_ortofoto=POCO)
    assert r.ortofoto.fuente == "copia" and r.copia is None
    aviso = r.advertencias[0]
    assert "se usó la copia reducida" in aviso
    assert ("no se encontró" in aviso) if como == "falta" else ("cambió" in aviso and "fecha" in aviso)
    (imagen,) = [i for i in imagenes_pdf(entorno / "q.pdf", ALTO) if i["filtro"] == "/DCTDecode"]
    original = entorno / "otro_lugar.tif" if como == "falta" else tif
    bien = error_de_posicion(imagen, a_cad, original)  # misma foto, en su sitio (dos JPEG)
    assert bien < 8 and error_de_posicion(imagen, a_cad, original, corrimiento=(1, 0)) > 2 * bien


def test_sin_original_ni_copia_no_se_compone(entorno):
    leido = plano(entorno)
    (entorno / "fotos" / "orto.tif").unlink()
    with pytest.raises(PlanoNoComponible, match="no se encontró .*orto.tif.* y no hay una copia "
                                                "reducida que sirva"):
        componer_plano(leido, entorno / "p.pdf")
    assert not (entorno / "p.pdf").exists()


def test_la_copia_de_otro_sistema_del_dibujo_no_sirve(entorno):
    componer_plano(plano(entorno), entorno / "p.pdf", config_ortofoto=POCO)
    otro = plano(entorno, crs_dibujo="EPSG:3116")
    (entorno / "fotos" / "orto.tif").unlink()
    with pytest.raises(PlanoNoComponible, match="no hay una copia reducida que sirva"):
        componer_plano(otro, entorno / "q.pdf")


def test_sin_sistema_del_dibujo_no_se_compone(entorno):
    with pytest.raises(PlanoNoComponible, match="no dice el sistema de coordenadas del dibujo"):
        componer_plano(plano(entorno, crs_dibujo=None), entorno / "p.pdf")


def test_ortofoto_sin_sistema_usa_el_elegido_en_el_plano(entorno):
    crear_geotiff(entorno / "fotos" / "orto.tif", ancho=400, alto=200, crs=None,
                  origen=(X0_CAD - 2, Y0_CAD + 8), pixel=0.05, sinusoidal=True)
    with pytest.raises(PlanoNoComponible, match="no dice su sistema de coordenadas y el plano "
                                                "no lo eligió"):
        componer_plano(plano(entorno), entorno / "p.pdf")
    r = componer_plano(plano(entorno, crs="EPSG:9377"), entorno / "p.pdf", config_ortofoto=POCO)
    assert r.ortofoto.cobertura == {"a": 1.0}


def test_opacidad_y_paquete_con_fondo(entorno):
    crear_paquete_real(entorno / "input", "a")  # el mismo, ahora con fondo blanco (antiguo)
    r = componer_plano(plano(entorno, opacidad=0.5), entorno / "p.pdf", config_ortofoto=POCO)
    assert any("tiene fondo blanco de página" in a for a in r.advertencias)
    (imagen,) = [i for i in imagenes_pdf(entorno / "p.pdf", ALTO) if i["filtro"] == "/DCTDecode"]
    assert imagen["mascara"] is not None and int(imagen["mascara"].max()) == 128


def test_diferencias():
    plano_ = {"nombre": "a.tif", "bytes": 10, "modificado": "2026-11-18T21:26:25Z"}
    assert diferencias(plano_, {"nombre": "A.TIF", "bytes": 10,
                                "modificado": "2026-11-18T21:26:25Z"}) == []
    assert diferencias({"nombre": "a.tif", "bytes": None, "modificado": None},
                       {"nombre": "a.tif", "bytes": 99, "modificado": "x"}) == []
    assert diferencias(plano_, {"nombre": "a.tif", "bytes": 11, "modificado": "y"}) == [
        "tamaño: el plano dice 10 y es 11", "fecha: el plano dice 2026-11-18T21:26:25Z y es y"]


def test_cli_resume_la_ortofoto(entorno, capsys):
    p = plano(entorno)
    assert main(["componer", str(p.ruta), "--salida", str(entorno / "p.pdf")]) == 0
    salida = capsys.readouterr().out
    assert "Ortofoto (el original:" in salida and "a 300 ppp, calidad 85, opacidad 100 %" in salida
    # La CLI recorta con 1 mm: la foto va detrás de lo que se ve (202 × 82 mm a 300 ppp).
    assert "a: 2386 × 969 px, cubre el 100 % de lo que se ve del detalle" in salida
    assert "Copia reducida escrita:" in salida
    assert "los 3 mosaico(s) de la ortofoto (los detalles siguen siendo vectores)" in salida  # 2386 px: 3 de 1024
    assert "cada mosaico de la ortofoto es JPEG y está en su sitio (±0,1 mm)" in salida


# --- versión 5: solo los detalles marcados ------------------------------------------------------

def plano_v5(carpeta, marcas, quitar_original=False):
    """Dos detalles del mismo paquete: «a» arriba y «b» abajo; marcas = (a, b)."""
    leido = plano(carpeta)  # para la sección "ortofoto" con bytes y fecha
    datos = json.loads(leido.ruta.read_text(encoding="utf-8"))
    datos["version"] = 5
    datos["detalles"] = [
        {"id": "a", "manifiesto": "../input/a.manifest.json", "posicion_mm": list(OCUPADO[:2])},
        {"id": "b", "manifiesto": "../input/a.manifest.json", "posicion_mm": [30.0, 300.0]}]
    for d, m in zip(datos["detalles"], marcas, strict=True):
        if m:
            d["ortofoto"] = True
    leido.ruta.write_text(json.dumps(datos), encoding="utf-8")
    if quitar_original:
        (carpeta / "fotos" / "orto.tif").unlink()
    return leer_plano(leido.ruta)


def test_solo_los_detalles_marcados_llevan_ortofoto(entorno):
    r = componer_plano(plano_v5(entorno, (True, False)), entorno / "p.pdf", config_ortofoto=POCO)
    assert list(r.ortofoto.cobertura) == ["a"]
    assert {m.detalle for m in r.ortofoto.mosaicos} == {"a"}
    jpeg = [i for i in imagenes_pdf(entorno / "p.pdf", ALTO) if i["filtro"] == "/DCTDecode"]
    assert len(jpeg) == 1 and jpeg[0]["rect_mm"] == pytest.approx(OCUPADO, abs=0.01)
    # La copia reducida solo lleva los marcados.
    assert [d["id"] for d in leer_indice(entorno / "planos" / "plano_ortofoto")["detalles"]] == ["a"]
    r = componer_plano(plano_v5(entorno, (True, True)), entorno / "q.pdf", config_ortofoto=POCO)
    assert set(r.ortofoto.cobertura) == {"a", "b"}


def test_ninguno_marcado_no_necesita_la_ortofoto(entorno):
    """Ninguno marcado: sale sin ortofoto, con aviso, y ni siquiera hace falta el archivo."""
    r = componer_plano(plano_v5(entorno, (False, False), quitar_original=True), entorno / "p.pdf")
    assert r.ortofoto is None and r.copia is None
    assert any("ningún detalle la usa" in a for a in r.advertencias)
    assert [i for i in imagenes_pdf(entorno / "p.pdf", ALTO) if i["filtro"] == "/DCTDecode"] == []


# --- etapa B: «Extender a todo el layout» y cuadrícula ---------------------------------------

AREA = (22.7, 22.7, 662.4, 571.3)


def plano_b(carpeta, marcas, **seccion):
    leido = plano_v5(carpeta, marcas)
    datos = json.loads(leido.ruta.read_text(encoding="utf-8"))
    datos["ortofoto"].update(seccion)
    leido.ruta.write_text(json.dumps(datos), encoding="utf-8")
    return leer_plano(leido.ruta)


def test_extendida_cubre_el_area_con_el_mismo_mapeo(entorno):
    """Un solo detalle con ortofoto: la foto cubre toda el área de dibujo (donde hay foto),
    con el mapeo de ese detalle; el otro, sin ortofoto, lleva fondo blanco de su página."""
    r = componer_plano(plano_b(entorno, (True, False), extender=True), entorno / "p.pdf",
                       config_ortofoto=ConfigOrtofoto(30, 85))
    assert r.extendida
    jpeg = [i for i in imagenes_pdf(entorno / "p.pdf", ALTO) if i["filtro"] == "/DCTDecode"]
    caja = (min(i["rect_mm"][0] for i in jpeg), min(i["rect_mm"][1] for i in jpeg),
            max(i["rect_mm"][2] for i in jpeg), max(i["rect_mm"][3] for i in jpeg))
    # La foto sintética cubre 20 × 10 m alrededor del detalle «a»: más que su página, dentro del área.
    assert caja[0] < OCUPADO[0] and caja[2] > OCUPADO[2] and caja[3] > OCUPADO[3]
    assert AREA[0] - 0.01 <= caja[0] and caja[2] <= AREA[2] + 0.01
    for i in jpeg:  # mismo mapeo: cada mosaico, la foto que predice el CAD de «a»
        assert error_de_posicion(i, a_cad, entorno / "fotos" / "orto.tif") < 6
    with pymupdf.open(entorno / "p.pdf") as d:
        blancos = [x for x in d[0].get_drawings() if x.get("fill") == (1.0, 1.0, 1.0)
                   and abs(x["rect"].width - 260 * 72 / 25.4) < 0.5
                   and abs(x["rect"].height - 120 * 72 / 25.4) < 0.5]
    assert len(blancos) >= 1  # el fondo blanco de «b»


def test_extender_con_dos_detalles_no_vale(entorno):
    r = componer_plano(plano_b(entorno, (True, True), extender=True), entorno / "p.pdf",
                       config_ortofoto=POCO)
    assert not r.extendida
    assert any("solo vale con UN detalle con ortofoto y hay 2" in a for a in r.advertencias)
    assert set(r.ortofoto.cobertura) == {"a", "b"}


def test_cuadricula_en_el_pdf(entorno):
    r = componer_plano(plano_b(entorno, (True, False),
                               cuadricula={"visible": True, "intervalo_m": 2}),
                       entorno / "p.pdf", config_ortofoto=POCO)
    (c,) = r.cuadriculas
    assert c.intervalo_m == 2 and len(c.este) == 7 and len(c.norte) == 3
    with pymupdf.open(entorno / "p.pdf") as d:
        palabras = {w[4] for w in d[0].get_text("words")}
        assert {e.texto for e in c.etiquetas} <= palabras  # se leen (y se buscan) en el PDF
        lineas = [x for x in d[0].get_drawings() if x.get("color") == (0.0, 0.0, 0.0)
                  and x.get("width") and abs(x["width"] - 0.085 * 72 / 25.4) < 1e-3]
        assert len(lineas) == 1 and len(lineas[0]["items"]) == 10
    # El intervalo por defecto sale de la configuración.
    r = componer_plano(plano_b(entorno, (True, False), cuadricula={"visible": True}),
                       entorno / "q.pdf", config_ortofoto=ConfigOrtofoto(100, 85, 4.0))
    assert r.cuadriculas[0].intervalo_m == 4.0
    # Sin «visible»: no hay cuadrícula.
    r = componer_plano(plano_b(entorno, (True, False), cuadricula={"visible": False}),
                       entorno / "s.pdf", config_ortofoto=POCO)
    assert r.cuadriculas == []


def test_cuadricula_aunque_la_foto_no_cubra(entorno):
    crear_geotiff(entorno / "fotos" / "orto.tif", ancho=40, alto=20,
                  origen=(X0_CAD + 900, Y0_CAD + 900), pixel=0.05)
    r = componer_plano(plano_b(entorno, (True, False),
                               cuadricula={"visible": True, "intervalo_m": 2}),
                       entorno / "p.pdf", config_ortofoto=POCO)
    assert r.ortofoto.cobertura == {"a": 0.0} and r.ortofoto.mosaicos == []
    assert len(r.cuadriculas[0].lineas_mm) == 10  # las coordenadas valen igual


def test_acceso_denegado_que_no_se_va_deja_el_pdf_y_el_mismo_aviso(entorno, monkeypatch):
    """La copia reducida no se pudo renombrar ni con los reintentos: el PDF sale igual, con el aviso de siempre."""
    from componedor import renombrar

    def niega(origen, destino):
        e = PermissionError(13, "Acceso denegado", str(origen), None, str(destino))
        e.winerror = 5
        raise e

    monkeypatch.setattr(renombrar.os, "rename", niega)
    monkeypatch.setattr(renombrar, "_esperar", lambda s: None)
    r = componer_plano(plano(entorno), entorno / "p.pdf", config_ortofoto=POCO)
    assert (entorno / "p.pdf").is_file() and r.copia is None
    (aviso,) = [a for a in r.advertencias if "copia reducida" in a]
    assert aviso.startswith("No se pudo escribir la copia reducida de la ortofoto en «")
    assert "Acceso denegado" in aviso and "plano_ortofoto.nueva" in aviso
    assert not (entorno / "planos" / "plano_ortofoto.nueva").exists()
