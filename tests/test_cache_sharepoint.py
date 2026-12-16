"""Caché local de SharePoint (cache_sharepoint.py) con un Graph falso local (sin red). Todo en tmp_path."""

import json

import pytest
from graph_falso import DRIVE, GraphFalso, habilitar, proyecto_sintetico

from componedor import cache_sharepoint, sharepoint_local
from componedor import graph_lectura as gl
from componedor.cache_sharepoint import CacheSharePoint, ErrorCache

TOKEN = "token-sintetico"


@pytest.fixture
def falso(monkeypatch):
    f = GraphFalso().iniciar()
    habilitar(monkeypatch, f)
    yield f
    f.detener()


def _traer(cache, falso, item, **kw):
    f = gl.ficha(TOKEN, DRIVE, item)
    return cache.traer(f, lambda: gl.url_descarga(TOKEN, DRIVE, item), **kw)


def test_baja_verifica_y_anota(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    c = _traer(cache, falso, ids["planta"], ruta_sp="00_bloques/PLANTA_EJEMPLO.dxf")
    assert c.bajada and c.quickxor_coincide is True and c.ruta.name == "PLANTA_EJEMPLO.dxf"
    assert c.ruta.read_bytes() == falso.items[ids["planta"]].contenido
    e = cache.entrada(DRIVE, ids["planta"])
    assert e["ruta_sp"] == "00_bloques/PLANTA_EJEMPLO.dxf" and e["sha256"] == c.sha256 and e["ctag"]
    assert c.ruta.is_relative_to(tmp_path / "cache")


def test_la_segunda_vez_no_baja_nada(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    _traer(cache, falso, ids["planta"])
    c = _traer(cache, falso, ids["planta"])
    assert not c.bajada and falso.descargas[ids["planta"]] == 1


def test_otra_version_en_sharepoint_se_baja_y_reemplaza_sin_copias_2(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    primera = _traer(cache, falso, ids["planta"])
    falso.cambiar(ids["planta"], b"0\nSECTION\nplanta editada")
    segunda = _traer(cache, falso, ids["planta"])
    assert segunda.bajada and segunda.ruta == primera.ruta
    assert segunda.ruta.read_bytes() == b"0\nSECTION\nplanta editada"
    assert sorted(p.name for p in segunda.ruta.parent.iterdir()) == ["PLANTA_EJEMPLO.dxf"]


def test_dos_archivos_con_el_mismo_nombre_no_se_pisan(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    a = _traer(cache, falso, ids["planta"])
    b = _traer(cache, falso, ids["homonimo"])
    assert a.ruta != b.ruta and a.ruta.name == b.ruta.name == "PLANTA_EJEMPLO.dxf"
    assert a.ruta.read_bytes() != b.ruta.read_bytes()


def test_renombrado_en_sharepoint_queda_una_sola_copia(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    _traer(cache, falso, ids["planta"])
    falso.items[ids["planta"]].nombre = "PLANTA_NUEVA.dxf"
    falso.cambiar(ids["planta"], b"nueva")
    c = _traer(cache, falso, ids["planta"])
    assert [p.name for p in c.ruta.parent.iterdir()] == ["PLANTA_NUEVA.dxf"]


def test_descarga_cortada_no_deja_nada(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    falso.cortar[ids["planta"]] = 50
    with pytest.raises(ErrorCache):
        _traer(cache, falso, ids["planta"])
    carpeta = cache.carpeta(DRIVE, ids["planta"])
    assert list(carpeta.iterdir()) == [] and cache.entrada(DRIVE, ids["planta"]) is None


def test_tamano_distinto_al_de_graph_se_descarta(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    f = gl.ficha(TOKEN, DRIVE, ids["planta"])
    falso.items[ids["planta"]].contenido += b"mas"  # cambia entre la ficha y la descarga
    with pytest.raises(ErrorCache, match="incompleta"):
        cache.traer(f, lambda: gl.url_descarga(TOKEN, DRIVE, ids["planta"]))
    assert cache.en_cache(DRIVE, ids["planta"]) is None


def test_quickxor_que_no_coincide_se_guarda_y_se_anota(falso, tmp_path):
    """Si el quickXor calculado no es el de Graph, la copia (de tamaño correcto) queda, anotada: se
    reconoce después por tamaño y cTag, y nunca da «DXF cambió» por esto."""
    ids = proyecto_sintetico(falso)
    falso.items[ids["corte"]].quickxor = "AAAAAAAAAAAAAAAAAAAAAAAAAAA="
    cache = CacheSharePoint(tmp_path / "cache")
    c = _traer(cache, falso, ids["corte"])
    assert c.quickxor_coincide is False and c.ruta.is_file()
    assert cache.entrada(DRIVE, ids["corte"])["quickxor_coincide"] is False
    assert not _traer(cache, falso, ids["corte"]).bajada  # el cTag basta para reconocerla


def test_sin_quickxor_de_graph(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    falso.items[ids["tabla"]].quickxor = None
    c = _traer(CacheSharePoint(tmp_path / "cache"), falso, ids["tabla"])
    assert c.quickxor_coincide is None and c.ruta.is_file()


def test_sin_conexion_se_usa_la_copia(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    c = _traer(cache, falso, ids["planta"])
    falso.detener()
    otra = CacheSharePoint(tmp_path / "cache")  # el índice sobrevive al reinicio
    assert otra.en_cache(DRIVE, ids["planta"]) == c.ruta
    assert otra.ruta(DRIVE, ids["planta"]) == c.ruta


def test_copia_alterada_en_el_disco_no_sirve_sin_conexion(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    c = _traer(cache, falso, ids["planta"])
    c.ruta.write_bytes(b"corta")
    assert cache.en_cache(DRIVE, ids["planta"]) is None


def test_cancelar(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    with pytest.raises(ErrorCache, match="cancelada"):
        _traer(cache, falso, ids["planta"], cancelado=lambda: True)
    assert cache.en_cache(DRIVE, ids["planta"]) is None


def test_una_carpeta_no_se_baja(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    with pytest.raises(ErrorCache, match="carpeta"):
        CacheSharePoint(tmp_path).traer(gl.ficha(TOKEN, DRIVE, ids["bloques"]), lambda: "")


def test_en_produccion_solo_https(tmp_path, monkeypatch):
    assert not cache_sharepoint._segura("http://ejemplo/x") and cache_sharepoint._segura("https://ejemplo/x")
    f = gl.Ficha(DRIVE, "i1", "a.dxf", 3, '"e"', '"c"', None, None)
    with pytest.raises(ErrorCache, match="no segura"):
        CacheSharePoint(tmp_path).traer(f, lambda: "http://127.0.0.1:9/descarga/i1")


def test_carpeta_por_defecto_junto_a_lo_de_sharepoint():
    """%LOCALAPPDATA%/Componedor/sharepoint/cache (en las pruebas, conftest la lleva a una temporal)."""
    assert CacheSharePoint().base == sharepoint_local.carpeta_base() / "cache"


def test_nombre_local_apto_para_windows():
    assert cache_sharepoint.nombre_local('a:b*c?.dxf') == "a_b_c_.dxf"
    assert cache_sharepoint.nombre_local("  ") == "archivo"


def test_indice_es_json_legible(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    _traer(cache, falso, ids["planta"])
    datos = json.loads((tmp_path / "cache" / "indice.json").read_text(encoding="utf-8"))
    assert datos["version"] == 1 and len(datos["archivos"]) == 1
