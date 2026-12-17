"""Dónde abre el explorador de SharePoint en este equipo (carpetas_sharepoint.py, F5 R1b) y lo que el editor
trae a la caché (sharepoint_editor.py), con el Graph falso local. Todos los datos son inventados."""

import json
import time

import pytest
from graph_falso import DRIVE, GraphFalso, habilitar, proyecto_sintetico

from componedor import cache_sharepoint, sharepoint_local
from componedor.cache_sharepoint import CacheSharePoint, ErrorCache
from componedor.carpetas_sharepoint import CarpetasRecientes, camino, ruta_por_defecto
from componedor.graph_configuracion import ConfigGraph
from componedor.sharepoint_editor import ErrorSharePoint, SharePointEditor

CFG = ConfigGraph("11111111-2222-3333-4444-555555555555", "66666666-7777-8888-9999-000000000000")
SITIO = {"clase": "sitio", "id": "ejemplo.invalid,0000,1111", "texto": "Sitio Sintético"}
BIBLIOTECA = {"clase": "carpeta", "drive": DRIVE, "item": None, "texto": "Documentos"}


def _carpeta(item, texto):
    return {"clase": "carpeta", "drive": DRIVE, "item": item, "texto": texto}


# --- carpetas.json ------------------------------------------------------------------------------------

def test_por_defecto_esta_en_la_carpeta_de_sharepoint_de_este_equipo():
    assert ruta_por_defecto() == sharepoint_local.carpeta_base() / "carpetas.json"


def test_sin_nada_empieza_por_los_sitios_y_luego_por_el_ultimo_sitio(tmp_path):
    r = CarpetasRecientes(tmp_path / "carpetas.json")
    assert r.inicio("bloque") == [] and r.inicio("plano") == []
    assert r.recordar("bloque", [SITIO, BIBLIOTECA, _carpeta("01B", "00_bloques")])
    otra = CarpetasRecientes(tmp_path / "carpetas.json")  # como al volver a abrir el editor
    assert otra.inicio("bloque")[-1] == _carpeta("01B", "00_bloques")
    assert otra.inicio("tabla") == [SITIO]  # la primera vez de tablas: el último sitio visitado
    assert otra.inicio("plano") == [SITIO]


def test_cada_tipo_tiene_su_carpeta_y_el_plano_solo_deja_el_sitio(tmp_path):
    r = CarpetasRecientes(tmp_path / "carpetas.json")
    r.recordar("bloque", [SITIO, BIBLIOTECA, _carpeta("01B", "B")])
    r.recordar("tabla", [BIBLIOTECA, _carpeta("01T", "T")])  # por un enlace: sin sitio
    otro_sitio = {**SITIO, "id": "ejemplo.invalid,2222,3333", "texto": "Otro"}
    r.recordar("plano", [otro_sitio, BIBLIOTECA])
    assert r.inicio("bloque")[-1]["item"] == "01B" and r.inicio("tabla")[-1]["item"] == "01T"
    assert r.inicio("ortofoto") == [otro_sitio]
    assert set(json.loads(r.ruta.read_text(encoding="utf-8"))["carpetas"]) == {"bloque", "tabla"}


@pytest.mark.parametrize("malo", [
    [],
    [SITIO],  # no termina en una carpeta
    [_carpeta("../x", "X")],
    [{**BIBLIOTECA, "drive": None}],
    [{**BIBLIOTECA, "texto": "https://ejemplo.invalid/x?share=SECRETO"}],
    [{"clase": "enlace", "url": "https://ejemplo.invalid/x"}],
    [BIBLIOTECA] * 21,
    "no es una lista",
])
def test_lo_que_no_es_un_camino_no_se_guarda(tmp_path, malo):
    r = CarpetasRecientes(tmp_path / "carpetas.json")
    assert camino(malo) is None
    assert r.recordar("bloque", malo) is False
    assert not r.ruta.exists()


def test_solo_guarda_ids_y_nombres_y_un_archivo_danado_empieza_de_cero(tmp_path):
    ruta = tmp_path / "carpetas.json"
    ruta.write_text("{ roto", encoding="utf-8")
    r = CarpetasRecientes(ruta)
    assert r.inicio("bloque") == []
    r.recordar("bloque", [{**SITIO, "url": "https://ejemplo.invalid/?share=SECRETO"},
                          {**_carpeta("01B", "B"), "web": "https://ejemplo.invalid"}])
    texto = ruta.read_text(encoding="utf-8")
    assert "SECRETO" not in texto and "http" not in texto
    assert r.inicio("bloque") == [SITIO, _carpeta("01B", "B")]
    assert not list(tmp_path.glob("*.tmp"))


# --- el editor con el Graph falso -----------------------------------------------------------------------

@pytest.fixture
def falso(monkeypatch):
    f = GraphFalso().iniciar()
    habilitar(monkeypatch, f)
    yield f
    f.detener()


@pytest.fixture
def editor(tmp_path):
    return SharePointEditor(CFG, {}, token_fn=lambda c, i: "token-sintetico",
                            cache=CacheSharePoint(tmp_path / "cache"),
                            recientes=CarpetasRecientes(tmp_path / "carpetas.json"))


def _terminar(editor, ident):
    fin = time.monotonic() + 10
    while (tarea := editor.descarga(ident))["estado"] == "en_curso":
        assert time.monotonic() < fin
        time.sleep(0.01)
    return tarea


def test_traer_un_bloque_lo_deja_en_la_cache_con_su_referencia(falso, editor):
    ids = proyecto_sintetico(falso)
    fin = _terminar(editor, editor.traer(DRIVE, ids["corte"], "bloque", lambda r: {"ruta": r})["descarga"])
    assert fin["estado"] == "terminada"
    ref = editor.cache.referencia(fin["resultado"]["ruta"])
    assert ref["archivo"] == "sp:Proyecto Sintético/00_bloques/sub/CORTE_A.dxf"
    assert ref["drive"] == DRIVE and ref["item"] == ids["corte"] and ref["quickxor"]
    assert editor.cache.buscar_sp("Proyecto Sintético/00_bloques/sub/CORTE_A.dxf") == fin["resultado"]["ruta"]


def test_el_explorador_vuelve_a_la_carpeta_del_ultimo_bloque(falso, editor):
    ids = proyecto_sintetico(falso)
    assert editor.inicio("bloque") == {"camino": []}
    migas = [SITIO, BIBLIOTECA, _carpeta(falso.raiz, "Proyecto Sintético"), _carpeta(ids["bloques"], "00_bloques")]
    _terminar(editor, editor.traer(DRIVE, ids["planta"], "bloque", lambda r: {}, migas)["descarga"])
    assert editor.inicio("bloque") == {"camino": migas}
    assert editor.inicio("tabla") == {"camino": [SITIO]}  # tablas aún no: el último sitio
    with pytest.raises(ErrorSharePoint, match="desconocido"):
        editor.inicio("otro")


def test_por_busqueda_o_enlace_se_recuerda_la_carpeta_del_archivo(falso, editor):
    """Sin migas (o con unas que no llevan a su carpeta): solo la carpeta donde está el archivo."""
    ids = proyecto_sintetico(falso)
    _terminar(editor, editor.traer(DRIVE, ids["corte"], "bloque", lambda r: {})["descarga"])
    assert editor.inicio("bloque")["camino"] == [_carpeta("c_sub", "sub")]
    otras = [SITIO, BIBLIOTECA, _carpeta(ids["bloques"], "00_bloques")]  # no es la carpeta de la tabla
    _terminar(editor, editor.traer(DRIVE, ids["tabla"], "tabla", lambda r: {}, otras)["descarga"])
    assert editor.inicio("tabla")["camino"] == [_carpeta(ids["tablas"], "02_Tablas")]


def test_un_archivo_en_la_raiz_de_la_biblioteca(falso, editor):
    falso.agregar_archivo("i_suelto", "SUELTO.dxf", falso.raiz, b"0\nSECTION\n")
    # «Proyecto Sintético» hace de carpeta de primer nivel: su archivo tiene padre «raiz».
    _terminar(editor, editor.traer(DRIVE, "i_suelto", "bloque", lambda r: {})["descarga"])
    assert editor.inicio("bloque")["camino"] == [_carpeta(falso.raiz, "Proyecto Sintético")]


def test_si_falla_la_descarga_no_se_recuerda_nada(falso, editor):
    ids = proyecto_sintetico(falso)
    fin = _terminar(editor, editor.traer(DRIVE, ids["planta"], "bloque",
                                         lambda r: (_ for _ in ()).throw(RuntimeError("no sirve")),
                                         [SITIO, BIBLIOTECA, _carpeta(ids["bloques"], "00_bloques")])["descarga"])
    assert fin["estado"] == "fallida"
    assert editor.inicio("bloque") == {"camino": []}


def test_traer_reintenta_si_se_acaba_el_tiempo_de_espera(falso, editor, monkeypatch):
    """Pedido de la prueba a mano de R1a: una descarga que se corta por tiempo de espera se reintenta sola."""
    ids = proyecto_sintetico(falso)
    original, cortes = cache_sharepoint.request.urlopen, []

    def urlopen(url, timeout=None):  # urllib es uno solo: solo se cortan las descargas, no los pedidos a Graph
        if isinstance(url, str) and "/descarga/" in url and len(cortes) < 2:
            cortes.append(url)
            raise TimeoutError("timed out")
        return original(url, timeout=timeout)

    monkeypatch.setattr(cache_sharepoint.request, "urlopen", urlopen)
    fin = _terminar(editor, editor.traer(DRIVE, ids["planta"], "bloque", lambda r: {})["descarga"])
    assert fin["estado"] == "terminada" and len(cortes) == 2
    assert editor.cache.en_cache(DRIVE, ids["planta"]) is not None


def test_si_se_corta_siempre_lo_dice_sin_dejar_nada(falso, tmp_path, monkeypatch):
    ids = proyecto_sintetico(falso)
    original = cache_sharepoint.request.urlopen

    def urlopen(url, timeout=None):
        if isinstance(url, str) and "/descarga/" in url:
            raise TimeoutError("timed out")
        return original(url, timeout=timeout)

    monkeypatch.setattr(cache_sharepoint.request, "urlopen", urlopen)
    from componedor import graph_lectura as gl
    cache = CacheSharePoint(tmp_path / "cache")
    f = gl.ficha("t", DRIVE, ids["planta"])
    with pytest.raises(ErrorCache, match="tiempo de espera.*3 reintentos"):
        cache.traer(f, lambda: gl.url_descarga("t", DRIVE, ids["planta"]))
    assert cache.en_cache(DRIVE, ids["planta"]) is None
    assert list(cache.carpeta(DRIVE, ids["planta"]).iterdir()) == []


# --- la aplicación: una tabla y un bloque de SharePoint quedan con «sp:» --------------------------------

def test_una_tabla_de_sharepoint_queda_con_sp_y_se_abre_desde_la_cache(falso, editor, tmp_path):
    from conftest import ZONA_A1
    from test_tablas import cuadro, libro

    from componedor.aplicacion_editor import AplicacionEditor

    ids = proyecto_sintetico(falso)
    libro(tmp_path / "cuadro.xlsx", cuadro)
    falso.agregar_archivo("i_cuadro", "cuadro.xlsx", ids["tablas"], (tmp_path / "cuadro.xlsx").read_bytes())
    (tmp_path / "editor").mkdir()
    (tmp_path / "editor" / "editor.html").write_text("<!DOCTYPE html>", encoding="utf-8")
    app = AplicacionEditor(tmp_path / "editor" / "editor.html", ZONA_A1, None, carpeta_tablas=tmp_path / "tablas",
                           sharepoint=editor)
    try:
        migas = [BIBLIOTECA, _carpeta(falso.raiz, "Proyecto Sintético"), _carpeta(ids["tablas"], "02_Tablas")]
        fin = _terminar(editor, app.traer_de_sharepoint(DRIVE, "i_cuadro", "tabla", None, migas)["descarga"])
        assert fin["estado"] == "terminada"
        assert editor.inicio("tabla") == {"camino": migas}
        archivo = fin["resultado"]["archivo"]
        assert archivo == "sp:Proyecto Sintético/02_Tablas/cuadro.xlsx"
        ficha = app.tablas.abrir(archivo)["tabla"]
        assert ficha["archivo_plano"] == archivo
        assert ficha["sp"]["drive"] == DRIVE and ficha["sp"]["item"] == "i_cuadro" and ficha["sp"]["quickxor"]
        assert str(tmp_path) not in json.dumps(ficha["sp"])  # ninguna ruta de este equipo
        # Un bloque de la caché: el plano lo nombra con «sp:».
        fin = _terminar(editor, editor.traer(DRIVE, ids["planta"], "bloque", lambda r: {"ruta": r})["descarga"])
        assert app.archivo_para_plano(fin["resultado"]["ruta"]) == "sp:Proyecto Sintético/00_bloques/PLANTA_EJEMPLO.dxf"
        # Sin la copia en este equipo: lo dice (el mismo texto que al abrir el plano y al componer).
        with pytest.raises(Exception, match="«otra.xlsx» no está en este equipo: conéctese a SharePoint una vez para bajarlo"):
            app.tablas.abrir("sp:Proyecto Sintético/02_Tablas/otra.xlsx")
    finally:
        app.cerrar()
