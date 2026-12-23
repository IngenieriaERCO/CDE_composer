"""Imagen de localización desde SharePoint (plano versión 13): leer el plano, componer con la copia de la caché de
este equipo, y traerla con los límites de una imagen nueva. Graph falso local; todo inventado."""

import json
import shutil
import time
import zlib

import pymupdf
import pytest
from conftest import (
    ARIAL,
    ZONA_A1,
    crear_paquete_real,
    crear_plantilla_sintetica,
    escribir_formato,
    rotulo_a1,
)
from graph_falso import DRIVE, GraphFalso, habilitar, proyecto_sintetico
from test_localizacion import jpg, png
from test_servidor import HTML, pedido

from componedor import limites_imagen as li
from componedor import preparar_sharepoint as ps
from componedor.aplicacion_editor import AplicacionEditor
from componedor.cache_sharepoint import CacheSharePoint
from componedor.carpetas_sharepoint import CarpetasRecientes
from componedor.componer_proyecto import componer_archivo_proyecto
from componedor.graph_configuracion import ConfigGraph
from componedor.localizacion_editor import (
    ErrorLocalizacion,
    LocalizacionEditor,
    validar_imagen,
)
from componedor.plano_proyecto import ProyectoInvalido, leer_proyecto
from componedor.quickxor import quickxor_de_bytes
from componedor.servidor import ServidorEditor
from componedor.sharepoint_editor import ErrorSharePoint, SharePointEditor

CFG = ConfigGraph("11111111-2222-3333-4444-555555555555", "66666666-7777-8888-9999-000000000000")
RUTA = "Proyecto Sintético/03_Localizacion/loc.png"


@pytest.fixture
def falso(monkeypatch):
    f = GraphFalso().iniciar()
    habilitar(monkeypatch, f)
    yield f
    f.detener()


@pytest.fixture
def imagen(falso, tmp_path):
    """La biblioteca sintética con «03_Localizacion/loc.png». El id de la imagen."""
    proyecto_sintetico(falso)
    raiz = next(i.id for i in falso.items.values() if i.nombre == "Proyecto Sintético")
    falso.agregar_carpeta("i_loc", "03_Localizacion", raiz)
    return falso.agregar_archivo("i_imagen", "loc.png", "i_loc", png(tmp_path / "a.png", 90, 60).read_bytes())


@pytest.fixture
def obra(tmp_path):
    rotulo = rotulo_a1(fuente={"archivo": str(ARIAL)})
    rotulo["campos"]["localizacion_imagen"] = {"tipo": "imagen", "rect_mm": [673.4, 455.8, 827.3, 570.2], "ppp": 300}
    escribir_formato(tmp_path / "formato.json", plantilla=crear_plantilla_sintetica(tmp_path / "r.pdf"), rotulo=rotulo)
    crear_paquete_real(tmp_path / "input", "a")
    return tmp_path


def _editor(tmp_path, token_fn=None):
    return SharePointEditor(CFG, {}, token_fn=token_fn or (lambda c, i: "token-sintetico"),
                            cache=CacheSharePoint(), recientes=CarpetasRecientes(tmp_path / "carpetas.json"))


def _terminar(editor, ident):
    fin = time.monotonic() + 10
    while (tarea := editor.descarga(ident))["estado"] == "en_curso":
        assert time.monotonic() < fin
        time.sleep(0.01)
    return tarea


def _ref(falso, item="i_imagen", ruta=RUTA):
    contenido = falso.items[item].contenido
    return {"archivo": "sp:" + ruta, "drive": DRIVE, "item": item, "quickxor": quickxor_de_bytes(contenido),
            "bytes": len(contenido)}


def _preparar(editor, *refs):
    tarea = _terminar(editor, editor.preparar([{"tipo": "imagen", **r} for r in refs])["descarga"])
    assert tarea["estado"] == "terminada", tarea
    return tarea["resultado"]["archivos"]


def _plano(carpeta, *imagenes, version=13):
    detalle = {"id": "a", "manifiesto": "input/a.manifest.json", "centrar": True}
    hojas = [{"nombre": f"Hoja {i + 1}", "detalles": [detalle | {"id": f"d{i}"}],
              "rotulo": {"titulo": "PLANTA"} | ({"localizacion_imagen": v} if v else {})}
             for i, v in enumerate(imagenes)]
    ruta = carpeta / "obra.json"
    ruta.write_text(json.dumps({"version": version, "formato": "formato.json", "hojas": hojas}, ensure_ascii=False),
                    encoding="utf-8")
    return ruta


def _componer(ruta):
    r = componer_archivo_proyecto(ruta, ruta.with_suffix(".pdf"), True)
    return [h.localizacion for h in _hojas(r)], [a for a in _avisos(r)]


def _hojas(r):
    return [getattr(h, "resultado", h) for h in r.hojas]


def _avisos(r):
    return [a for h in _hojas(r) for a in h.advertencias if "localizacion_imagen" in a]


# --- el plano ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("version", [8, 9, 10, 11, 12])
def test_antes_de_la_13_no_hay_imagen_sp(obra, falso, imagen, version):
    ruta = _plano(obra, _ref(falso), version=version)
    with pytest.raises(ProyectoInvalido, match="solo existe en la versión 13"):
        leer_proyecto(ruta)


@pytest.mark.parametrize("version", [8, 9, 10, 11, 12, 13])
def test_una_imagen_de_este_equipo_vale_en_todas(obra, version):
    png(obra / "loc.png", 90, 60)
    imagenes, avisos = _componer(_plano(obra, {"archivo": "loc.png"}, version=version))
    assert imagenes[0].origen == "original" and avisos == []


@pytest.mark.parametrize("cambio, texto", [
    ({"item": None}, "item: se esperaba el id"), ({"drive": "../x"}, "drive: se esperaba el id"),
    ({"archivo": "sp:../loc.png"}, "sin «..»"), ({"quickxor": "corto"}, "quickXorHash"),
])
def test_referencia_que_no_vale(obra, falso, imagen, cambio, texto):
    with pytest.raises(ProyectoInvalido, match=texto):
        leer_proyecto(_plano(obra, _ref(falso) | cambio))
    sin = {k: v for k, v in _ref(falso).items() if k != "drive"}
    with pytest.raises(ProyectoInvalido, match="drive: se esperaba el id"):
        leer_proyecto(_plano(obra, sin))


# --- componer ----------------------------------------------------------------------------------------------------

def test_cada_hoja_compone_con_la_suya_sin_conexion_y_sin_dejar_copias(obra, falso, imagen, tmp_path):
    falso.agregar_archivo("i_otra", "otra.png", "i_loc", png(tmp_path / "b.png", 40, 80).read_bytes())
    otra = _ref(falso, "i_otra", "Proyecto Sintético/03_Localizacion/otra.png")
    _preparar(_editor(tmp_path), _ref(falso), otra)
    falso.detener()  # sin conexión
    png(obra / "local.png", 30, 30)
    imagenes, avisos = _componer(_plano(obra, _ref(falso), otra, {"archivo": "local.png"}))
    assert [i.px for i in imagenes] == [(90, 60), (40, 80), (30, 30)] and avisos == []
    assert [i.origen for i in imagenes] == ["sharepoint", "sharepoint", "original"]
    # Solo la de este equipo deja copia, con el nombre de siempre (las de SharePoint no cuentan como «otra»).
    assert [r.name for r in obra.glob("*_localizacion*")] == ["obra_localizacion.png"]


def test_sin_la_imagen_en_este_equipo_no_se_compone(obra, falso, imagen):
    ruta = _plano(obra, _ref(falso))
    with pytest.raises(Exception) as e:
        _componer(ruta)
    assert "«loc.png» no está en este equipo: conéctese a SharePoint una vez para bajarlo" in str(e.value)
    assert "AppData" not in str(e.value) and str(CacheSharePoint().base) not in str(e.value)
    assert not ruta.with_suffix(".pdf").exists()


def test_cambiada_conserva_la_del_plano_y_si_no_esta_usa_la_actual_con_aviso(obra, falso, imagen, tmp_path):
    vieja = _ref(falso)
    editor = _editor(tmp_path)
    _preparar(editor, vieja)
    falso.cambiar(imagen, png(tmp_path / "n.png", 50, 50).read_bytes())
    (a,) = _preparar(editor, vieja)
    assert (a["estado"], a["version_en_cache"]) == (ps.CAMBIADO, "plano")
    imagenes, avisos = _componer(_plano(obra, vieja))
    assert imagenes[0].px == (90, 60) and avisos == []  # la del plano: el aviso lo pone el editor
    shutil.rmtree(editor.cache.base)  # otro equipo: no tiene la del plano
    (a,) = _preparar(editor, vieja)
    assert (a["estado"], a["version_en_cache"]) == (ps.CAMBIADO, "actual")
    imagenes, avisos = _componer(_plano(obra, vieja))
    assert imagenes[0].px == (50, 50)
    assert len(avisos) == 1 and "«loc.png» cambió en SharePoint" in avisos[0]


def test_sin_quickxor_compara_tamano_y_fecha_de_sharepoint(obra, falso, imagen, tmp_path):
    ref = {k: v for k, v in _ref(falso).items() if k != "quickxor"}
    editor = _editor(tmp_path)
    _preparar(editor, ref)
    ref["modificado"] = editor.cache.entrada(DRIVE, imagen)["modificado"]
    assert _componer(_plano(obra, ref))[1] == []  # la fecha de la copia es la de la descarga: no cuenta
    assert len(_componer(_plano(obra, ref | {"modificado": "2020-01-01T00:00:00Z"}))[1]) == 1


def test_reemplazada_no_se_usa_sola(falso, imagen, tmp_path):
    ref = _ref(falso)
    falso.resubir(imagen, "i_nueva", png(tmp_path / "n.png", 20, 20).read_bytes())
    editor = _editor(tmp_path)
    (a,) = _preparar(editor, ref)
    assert a["estado"] == ps.REEMPLAZADO and a["actual"]["item"] == "i_nueva"
    assert editor.cache.en_cache(DRIVE, "i_nueva") is None


# --- traerla y verla ------------------------------------------------------------------------------------------------

@pytest.fixture
def app(tmp_path):
    carpeta = tmp_path / "ed"
    carpeta.mkdir()
    (carpeta / "editor.html").write_text(HTML, encoding="utf-8")
    a = AplicacionEditor(carpeta / "editor.html", ZONA_A1, None, sharepoint=_editor(tmp_path))
    yield a
    a.cerrar()


def test_traer_da_la_referencia_y_recuerda_la_carpeta(app, falso, imagen):
    tarea = _terminar(app.sharepoint, app.traer_de_sharepoint(DRIVE, imagen, "imagen")["descarga"])
    assert tarea["estado"] == "terminada", tarea
    ficha = tarea["resultado"]["localizacion"]
    assert ficha["px"] == [90, 60] and ficha["formato"] == "png"
    modificado = ficha["referencia"].pop("modificado")
    assert modificado.endswith("Z") and ficha["referencia"] == _ref(falso)
    assert app.sharepoint.inicio("imagen")["camino"][-1]["item"] == "i_loc"
    assert app.sharepoint.inicio("tabla")["camino"] == []  # cada tipo, la suya


def test_traer_una_muy_pesada_no_la_baja(app, falso, imagen, monkeypatch):
    monkeypatch.setattr("componedor.sharepoint_editor.MAXIMO_BYTES_IMAGEN", 100)
    with pytest.raises(ErrorSharePoint, match="hasta 25 MB") as e:
        app.traer_de_sharepoint(DRIVE, imagen, "imagen")
    assert e.value.estado_http == 413 and falso.descargas == {}


@pytest.mark.parametrize("nombre, contenido, texto", [
    ("grande.png", None, "hasta 50"), ("falsa.png", b"no es una imagen", "no es una imagen PNG ni JPG")])
def test_traer_una_que_no_sirve(app, falso, imagen, nombre, contenido, texto):
    falso.agregar_archivo("i_mala", nombre, "i_loc", contenido or _png_enorme())
    tarea = _terminar(app.sharepoint, app.traer_de_sharepoint(DRIVE, "i_mala", "imagen")["descarga"])
    assert tarea["estado"] == "fallida" and texto in tarea["error"]
    assert app.sharepoint.inicio("imagen")["camino"] == []


def test_verla_por_http_solo_con_sus_ids(app, falso, imagen):
    _preparar(app.sharepoint, _ref(falso))
    s = ServidorEditor(app)
    s.iniciar()
    cuerpo = json.dumps({"drive": DRIVE, "item": imagen}).encode()
    try:
        estado, r = pedido(s, "POST", "/api/localizacion/sharepoint", cuerpo=cuerpo)
        assert estado == 200 and r["localizacion"]["archivo_plano"] == "sp:" + RUTA
        estado, datos = pedido(s, "POST", "/api/localizacion/sharepoint/imagen", cuerpo=cuerpo)
        assert estado == 200 and datos == falso.items[imagen].contenido
        assert pedido(s, "POST", "/api/localizacion/sharepoint/imagen", cuerpo=cuerpo, token=False)[0] == 403
        for malo, codigo in (({"drive": DRIVE, "item": "i_no"}, 404), ({"drive": "../..", "item": "x"}, 400), ({}, 400)):
            assert pedido(s, "POST", "/api/localizacion/sharepoint/imagen", cuerpo=json.dumps(malo).encode())[0] == codigo
    finally:
        s.detener()


def test_un_dxf_de_la_cache_no_se_entrega_como_imagen(falso, imagen, tmp_path):
    editor = _editor(tmp_path)
    editor.preparar([{"tipo": "bloque", **_ref(falso, "i_planta", "Proyecto Sintético/00_bloques/PLANTA_EJEMPLO.dxf")}])
    fin = time.monotonic() + 10
    while editor.cache.en_cache(DRIVE, "i_planta") is None and time.monotonic() < fin:
        time.sleep(0.01)
    with pytest.raises(ErrorLocalizacion, match="no es un .png"):
        LocalizacionEditor(tmp_path, cache=editor.cache).imagen_sp(DRIVE, "i_planta")


# --- límites: solo al elegir una nueva ---------------------------------------------------------------------------------

def _png_enorme() -> bytes:
    """Un PNG de 1 bit de 10 000 × 6 000 px (60 megapíxeles) que pesa pocos KB."""
    def trozo(tipo, datos):
        return len(datos).to_bytes(4, "big") + tipo + datos + zlib.crc32(tipo + datos).to_bytes(4, "big")
    cabeza = (10_000).to_bytes(4, "big") + (6_000).to_bytes(4, "big") + bytes([1, 0, 0, 0, 0])
    return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", cabeza) + trozo(b"IDAT", zlib.compress(bytes(1251 * 6_000), 9))
            + trozo(b"IEND", b""))


def test_pixeles_sin_descomprimir(tmp_path):
    assert li.pixeles(png(tmp_path / "a.png", 90, 60).read_bytes()) == (90, 60)
    assert li.pixeles(jpg(tmp_path / "a.jpg", 70, 40).read_bytes()) == (70, 40)
    assert li.pixeles(_png_enorme()) == (10_000, 6_000)
    assert li.pixeles(b"") is None and li.pixeles(b"\xff\xd8\xff\xe0") is None and li.pixeles(b"PK") is None


def test_los_limites_valen_solo_para_una_nueva(tmp_path, monkeypatch):
    grande = tmp_path / "grande.png"
    grande.write_bytes(_png_enorme())
    loc = LocalizacionEditor(tmp_path, elegir=lambda i: grande)
    with pytest.raises(ErrorLocalizacion, match="60,0 megapíxeles"):
        loc.elegir()
    with pytest.raises(ErrorLocalizacion, match="hasta 50"):
        loc.elegir("otra.png")  # el plano usa otra: esta es nueva
    assert loc.elegir("grande.png")["localizacion"]["px"] == [10_000, 6_000]  # la que ya usa el plano
    monkeypatch.setattr(li, "MAXIMO_BYTES", 50)
    chica = png(tmp_path / "chica.png", 90, 60)
    with pytest.raises(ValueError, match="hasta 25 MB"):
        validar_imagen(chica, nueva=True)
    assert validar_imagen(chica)[1:] == ("png", (90, 60))


def test_la_hoja_para_convenciones_se_rearma_si_cambia_la_imagen(obra, falso, imagen, tmp_path):
    from componedor.simbolo_hoja import clave_hoja, plano_de_texto
    ref = _ref(falso)
    ruta = _plano(obra, ref)
    texto = ruta.read_text(encoding="utf-8")

    def clave():
        return clave_hoja(texto, 0, plano_de_texto(texto, 0, obra), None, None)
    sin = clave()
    _preparar(_editor(tmp_path), ref)
    assert clave() != sin


def test_la_imagen_queda_en_el_pdf(obra, falso, imagen, tmp_path):
    _preparar(_editor(tmp_path), _ref(falso))
    ruta = _plano(obra, _ref(falso))
    _componer(ruta)
    with pymupdf.open(ruta.with_suffix(".pdf")) as doc:
        assert (90, 60) in [(i[2], i[3]) for i in doc[0].get_images()]
