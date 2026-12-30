"""Caché local de SharePoint (cache_sharepoint.py) con un Graph falso local (sin red). Todo en tmp_path."""

import errno
import json
import threading
from pathlib import Path

import pytest
from graph_falso import DRIVE, GraphFalso, habilitar, proyecto_sintetico

from componedor import cache_sharepoint, renombrar, sharepoint_local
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


# --- «Acceso denegado» momentáneo (WinError 5/32) -----------------------------------------------------------


def _negado() -> PermissionError:
    e = PermissionError(errno.EACCES, "Acceso denegado", r"C:\carpeta\privada")
    e.winerror = 5
    return e


@pytest.fixture
def esperas(monkeypatch):
    pedidas: list[float] = []
    monkeypatch.setattr(renombrar, "_esperar", pedidas.append)
    return pedidas


def _negar_reemplazo(monkeypatch, destino: str, veces: int) -> None:
    """os.replace que niega `veces` veces el reemplazo de un archivo con ese nombre."""
    real, quedan = renombrar.os.replace, [veces]

    def falso(origen, a):
        if Path(a).name == destino and quedan[0]:
            quedan[0] -= 1
            raise _negado()
        return real(origen, a)

    monkeypatch.setattr(renombrar.os, "replace", falso)


def _negar_lectura_del_indice(monkeypatch, veces: int) -> None:
    real, quedan = Path.read_text, [veces]

    def falso(self, *a, **kw):
        if self.name == "indice.json" and quedan[0]:
            quedan[0] -= 1
            raise PermissionError(errno.EACCES, "Permission denied")  # como lo da open(): sin WinError
        return real(self, *a, **kw)

    monkeypatch.setattr(Path, "read_text", falso)


@pytest.mark.parametrize("clave", ["planta", "tabla"])
@pytest.mark.parametrize("cual", ["archivo", "indice"])
def test_negado_un_instante_la_descarga_termina(falso, tmp_path, monkeypatch, esperas, clave, cual):
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    _negar_reemplazo(monkeypatch, "indice.json" if cual == "indice" else falso.items[ids[clave]].nombre, 2)
    c = _traer(cache, falso, ids[clave])
    assert c.bajada and cache.en_cache(DRIVE, ids[clave]) == c.ruta
    assert esperas == [0.1, 0.25] and falso.descargas[ids[clave]] == 1  # no se baja otra vez


@pytest.mark.parametrize("cual", ["PLANTA_EJEMPLO.dxf", "indice.json"])
def test_si_sigue_negado_mensaje_claro_y_sin_restos(falso, tmp_path, monkeypatch, esperas, cual):
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    _negar_reemplazo(monkeypatch, cual, 99)
    with pytest.raises(ErrorCache, match="PLANTA_EJEMPLO.dxf.*vuelva a intentarlo") as e:
        _traer(cache, falso, ids["planta"])
    assert "privada" not in str(e.value) and "WinError" not in str(e.value)
    assert not [p for p in (tmp_path / "cache").rglob("*") if p.suffix in (".tmp", ".parcial")]


def test_indice_ocupado_al_leer_se_reintenta(falso, tmp_path, monkeypatch, esperas):
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    c = _traer(cache, falso, ids["planta"])
    _negar_lectura_del_indice(monkeypatch, 2)
    assert cache.en_cache(DRIVE, ids["planta"]) == c.ruta and esperas == [0.1, 0.25]


def test_indice_que_no_se_puede_leer_no_se_guarda_vacio(falso, tmp_path, monkeypatch, esperas):
    """Antes, una lectura negada valía como índice vacío y al guardar se perdían los demás archivos."""
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    planta = _traer(cache, falso, ids["planta"])
    with monkeypatch.context() as m:
        _negar_lectura_del_indice(m, 999)
        with pytest.raises(ErrorCache, match="vuelva a intentarlo"):
            _traer(cache, falso, ids["corte"])
    assert cache.en_cache(DRIVE, ids["planta"]) == planta.ruta


def test_el_nombre_viejo_ocupado_no_impide_la_descarga(falso, tmp_path, monkeypatch):
    ids = proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    _traer(cache, falso, ids["planta"])
    falso.items[ids["planta"]].nombre = "PLANTA_NUEVA.dxf"
    falso.cambiar(ids["planta"], b"nueva")
    real = Path.unlink

    def ocupado(self, *a, **kw):
        if self.name == "PLANTA_EJEMPLO.dxf":
            raise _negado()
        return real(self, *a, **kw)

    monkeypatch.setattr(Path, "unlink", ocupado)
    c = _traer(cache, falso, ids["planta"])
    assert c.ruta.name == "PLANTA_NUEVA.dxf" and cache.en_cache(DRIVE, ids["planta"]) == c.ruta


def test_leer_y_guardar_el_indice_a_la_vez(tmp_path):
    """De verdad, con hilos y dos CacheSharePoint: ni «Acceso denegado» al guardar ni índice vacío al leer."""
    escribe, lee = CacheSharePoint(tmp_path), CacheSharePoint(tmp_path)
    entradas = {f"d|{i}": {"nombre": "x" * 40} for i in range(50)}
    escribe._guardar_indice(entradas)
    fin, vacias = threading.Event(), []

    def leer():
        while not fin.is_set():
            if len(lee._indice()) != 50:
                vacias.append(1)

    hilos = [threading.Thread(target=leer) for _ in range(3)]
    for h in hilos:
        h.start()
    try:
        for _ in range(100):
            escribe._guardar_indice(entradas)
    finally:
        fin.set()
        for h in hilos:
            h.join()
    assert vacias == []
