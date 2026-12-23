"""plano.json versión 12 (plano_sharepoint.py, plano_proyecto.py): archivos de SharePoint «sp:…» que se
leen de la caché de este equipo, y el aviso de un plano de una versión más nueva. Datos sintéticos."""

import json
from pathlib import Path

import pymupdf
import pytest
from conftest import (
    ARIAL,
    crear_paquete_real,
    crear_plantilla_sintetica,
    escribir_formato,
    rotulo_a1,
)
from test_tablas import cuadro, libro, requiere_narrow

from componedor.cache_sharepoint import CacheSharePoint, carpeta_cache
from componedor.componer import componer_plano
from componedor.componer_proyecto import componer_archivo_proyecto
from componedor.plano import PlanoInvalido, leer_plano, plano_desde_datos
from componedor.plano_proyecto import ProyectoInvalido, es_proyecto, leer_proyecto
from componedor.plano_sharepoint import es_sp, nombre_sp, ruta_sp
from componedor.simbolo_hoja import SimboloNoGuardado, plano_de_texto
from componedor.versiones_plano import VERSION_MAXIMA, mas_nueva

SHA = "4b1d" + "0" * 60
QX = "AbCdEfGhIjKlMnOpQrStUvWxYz0="
SP = {"drive": "b!bibliotecaSintetica", "carpeta": "01CARPETASINTETICA", "nombre": "Proyecto Sintético"}


def _dxf(**extra):
    return {"id": "d1", "archivo": "sp:00_bloques/PLANTA_EJEMPLO.dxf", "item": "01ITEMPLANTA", "sha256": SHA,
            "quickxor": QX, "bytes": 2100, "modificado": "2026-12-10T08:15:00Z", "unidades": "m", "margen_mm": 5,
            **extra}


def _proyecto(carpeta: Path, version=12, tablas=None, **extra) -> Path:
    hoja = {"nombre": "Hoja 1", "detalles": [], "rotulo": {"titulo": "PLANTA"}}
    if tablas is not None:
        hoja["tablas"] = tablas
    datos = {"version": version, "formato": "formato.json", "hojas": [hoja], **extra}
    ruta = carpeta / "obra.json"
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    return ruta


@pytest.fixture
def cache(tmp_path):
    return CacheSharePoint(tmp_path / "cache")


# --- rutas sp: -----------------------------------------------------------------------------------

@pytest.mark.parametrize("texto, esperado", [
    ("sp:00_bloques/P.dxf", "00_bloques/P.dxf"), ("sp:P.dxf", "P.dxf"), ("sp:a/b/c.xlsx", "a/b/c.xlsx"),
    ("sp:../P.dxf", None), ("sp:/P.dxf", None), ("sp:a\\P.dxf", None), ("sp:C:/P.dxf", None), ("sp:", None),
    ("sp:a//P.dxf", None), ("sp: a/P.dxf", None), ("00_bloques/P.dxf", None), ("C:/x/P.dxf", None),
])
def test_ruta_sp(texto, esperado):
    assert ruta_sp(texto) == esperado


def test_nombre_y_es_sp():
    assert nombre_sp("sp:00_bloques/sub/P.dxf") == "P.dxf" and es_sp("sp:P.dxf") and not es_sp("P.dxf")


# --- leer la versión 12 ---------------------------------------------------------------------------

def test_un_dxf_sp_se_lee_de_la_cache(tmp_path, cache):
    escribir_formato(tmp_path / "formato.json")
    ruta = _proyecto(tmp_path, sharepoint=SP, dxf=[_dxf()])
    assert es_proyecto(ruta)
    p = leer_proyecto(ruta, cache)
    assert p.problemas == []
    (hoja,) = p.hojas
    # La hoja no usa el DXF (sin pendientes): se comprueba en la lista leída por plano_sharepoint.
    from componedor import plano_sharepoint
    datos = plano_sharepoint.preparar(json.loads(ruta.read_text(encoding="utf-8")), [], cache)
    assert "sharepoint" not in datos and set(datos["dxf"][0]) == {"id", "archivo", "sha256", "bytes", "unidades",
                                                                     "margen_mm"}
    assert Path(datos["dxf"][0]["archivo"]) == cache.ruta(SP["drive"], "01ITEMPLANTA", "PLANTA_EJEMPLO.dxf")
    assert hoja.plano is not None


def test_la_v12_admite_todo_lo_de_la_11(tmp_path, cache):
    """Una copia de un plano v11 con "version": 12 se lee igual (tablas, ventanas, borrador girado)."""
    escribir_formato(tmp_path / "formato.json")
    for version in (11, 12):
        ruta = _proyecto(tmp_path, version=version,
                         tablas=[{"id": "T1", "archivo": "t.xlsx", "centro_mm": [300, 200], "ancho_mm": 120}])
        assert leer_proyecto(ruta, cache).problemas == []


@pytest.mark.parametrize("cambio, texto", [
    ({"dxf": [_dxf()]}, "dxf[0].drive: un archivo «sp:» necesita su biblioteca"),
    ({"sharepoint": SP, "dxf": [_dxf(drive="a/b")]}, "dxf[0].drive: se esperaba"),
    ({"sharepoint": {**SP, "carpetas": {}}}, "sharepoint.carpetas: campo no reconocido"),
    ({"sharepoint": {**SP, "drive": "a/b"}, "dxf": [_dxf()]}, "sharepoint.drive"),
    ({"sharepoint": {**SP, "otra": 1}}, "sharepoint.otra: campo no reconocido"),
    ({"sharepoint": "x"}, "sharepoint: se esperaba"),
    ({"sharepoint": SP, "dxf": [_dxf(item="../x")]}, "dxf[0].item"),
    ({"sharepoint": SP, "dxf": [{k: v for k, v in _dxf().items() if k != "item"}]}, "dxf[0].item"),
    ({"sharepoint": SP, "dxf": [_dxf(quickxor="corto")]}, "dxf[0].quickxor"),
    ({"sharepoint": SP, "dxf": [_dxf(modificado="ayer")]}, "dxf[0].modificado"),
    ({"sharepoint": SP, "dxf": [_dxf(archivo="sp:../fuera.dxf")]}, "dxf[0].archivo: después de «sp:»"),
    ({"sharepoint": SP, "dxf": [_dxf(archivo="local.dxf")]}, "dxf[0].item: solo va con un archivo de SharePoint"),
])
def test_problemas_de_la_v12(tmp_path, cache, cambio, texto):
    escribir_formato(tmp_path / "formato.json")
    with pytest.raises(ProyectoInvalido) as e:
        leer_proyecto(_proyecto(tmp_path, **cambio), cache)
    assert texto in str(e.value)


@pytest.mark.parametrize("cambio, texto", [
    ({"sharepoint": SP}, "sharepoint: solo existe en la versión 12"),
    ({"dxf": [_dxf()]}, "dxf[0].item: solo existe en la versión 12"),
    ({"dxf": [{"id": "d1", "archivo": "sp:P.dxf", "sha256": SHA, "margen_mm": 5}]}, "«sp:» (SharePoint) solo existe"),
])
def test_las_claves_de_sharepoint_no_existen_antes_de_la_12(tmp_path, cache, cambio, texto):
    escribir_formato(tmp_path / "formato.json")
    with pytest.raises(ProyectoInvalido) as e:
        leer_proyecto(_proyecto(tmp_path, version=11, **cambio), cache)
    assert texto in str(e.value)


def test_una_tabla_sp_sin_su_carpeta_de_proyecto(tmp_path, cache):
    escribir_formato(tmp_path / "formato.json")
    tabla = {"id": "T1", "archivo": "sp:02_Tablas/cantidades.xlsx", "item": "01ITEMTABLA", "centro_mm": [300, 200],
             "ancho_mm": 120}
    with pytest.raises(ProyectoInvalido, match=r"hojas\[0\].tablas\[0\].drive: un archivo «sp:» necesita"):
        leer_proyecto(_proyecto(tmp_path, tablas=[tabla]), cache)


@pytest.fixture
def obra(tmp_path):
    escribir_formato(tmp_path / "formato.json", plantilla=crear_plantilla_sintetica(tmp_path / "r.pdf"),
                     rotulo=rotulo_a1(fuente={"archivo": str(ARIAL)}))
    crear_paquete_real(tmp_path / "input", "a")
    return tmp_path


@requiere_narrow
def test_componer_con_una_tabla_de_sharepoint_desde_la_cache(obra, cache):
    """La tabla está en la caché de este equipo (bajada antes): se compone sin conexión."""
    destino = cache.carpeta(SP["drive"], "01ITEMTABLA") / "cantidades.xlsx"
    destino.parent.mkdir(parents=True)
    libro(destino, cuadro)
    tabla = {"id": "T1", "archivo": "sp:02_Tablas/cantidades.xlsx", "item": "01ITEMTABLA", "quickxor": QX,
             "bytes": destino.stat().st_size, "modificado": "2026-12-10T08:15:00Z", "centro_mm": [450, 150],
             "ancho_mm": 150}
    ruta = _proyecto(obra, tablas=[tabla], sharepoint=SP)
    (hoja,) = leer_proyecto(ruta, cache).hojas
    assert hoja.problemas == []
    plano = hoja.plano
    assert plano.tablas[0].archivo == destino
    componer_plano(plano, obra / "salida.pdf")
    with pymupdf.open(obra / "salida.pdf") as doc:
        assert "CUADRO DE PRUEBA" in doc[0].get_text()


@requiere_narrow
def test_componer_bat_lee_la_tabla_de_la_cache_de_este_equipo(obra):
    """Componer.bat (componer_archivo_proyecto, sin pasar caché): usa la de este equipo."""
    destino = CacheSharePoint().carpeta(SP["drive"], "01ITEMTABLA") / "cantidades.xlsx"
    destino.parent.mkdir(parents=True)
    libro(destino, cuadro)
    tabla = {"id": "T1", "archivo": "sp:02_Tablas/cantidades.xlsx", "item": "01ITEMTABLA", "quickxor": QX,
             "bytes": destino.stat().st_size, "centro_mm": [450, 150], "ancho_mm": 150}
    componer_archivo_proyecto(_proyecto(obra, tablas=[tabla], sharepoint=SP), obra / "salida.pdf")
    with pymupdf.open(obra / "salida.pdf") as doc:
        assert "CUADRO DE PRUEBA" in doc[0].get_text()


def test_componer_sin_la_tabla_en_este_equipo_lo_dice_sin_rutas_del_equipo(obra):
    """La tabla «sp:» no está en la caché (otro equipo, sin conexión): mensaje claro, sin la ruta de la caché."""
    tabla = {"id": "T1", "archivo": "sp:02_Tablas/cantidades.xlsx", "item": "01ITEMTABLA", "quickxor": QX,
             "bytes": 10, "centro_mm": [450, 150], "ancho_mm": 150}
    (hoja,) = leer_proyecto(_proyecto(obra, tablas=[tabla], sharepoint=SP)).hojas
    assert hoja.problemas == []  # el plano se lee; lo que falta lo dice al componer
    with pytest.raises(Exception) as e:
        componer_plano(hoja.plano, obra / "salida.pdf")
    assert "«cantidades.xlsx» no está en este equipo: conéctese a SharePoint una vez para bajarlo" in str(e.value)
    assert str(carpeta_cache()) not in str(e.value) and "AppData" not in str(e.value)


# --- versión más nueva --------------------------------------------------------------------------

def test_mensaje_de_version_mas_nueva():
    assert mas_nueva(VERSION_MAXIMA) is None and mas_nueva(12) is None and mas_nueva(True) is None
    assert mas_nueva(14) == ("Este plano es de una versión más nueva del Componedor (versión 14; este Componedor "
                             "entiende hasta la 13): actualícelo.")


def test_un_proyecto_de_una_version_mas_nueva(tmp_path):
    escribir_formato(tmp_path / "formato.json")
    ruta = _proyecto(tmp_path, version=14)
    with pytest.raises(ProyectoInvalido, match="versión más nueva del Componedor"):
        leer_proyecto(ruta)
    with pytest.raises(PlanoInvalido, match="versión más nueva del Componedor"):  # lo que hace `componer`
        leer_plano(ruta)
    assert not es_proyecto(ruta)


def test_desde_el_editor_tambien(tmp_path):
    texto = json.dumps({"version": 14, "formato": "formato.json", "hojas": []})
    with pytest.raises(SimboloNoGuardado, match="versión más nueva del Componedor"):
        plano_de_texto(texto, 0, tmp_path)
    with pytest.raises(PlanoInvalido, match="versión más nueva del Componedor"):
        plano_desde_datos({"version": 99, "formato": "f.json", "detalles": []}, tmp_path / "p.json")


def test_un_plano_v11_se_reconoce_como_proyecto(tmp_path):
    """Antes, leer_plano no reconocía la 11 como proyecto (decía «versión no soportada»)."""
    escribir_formato(tmp_path / "formato.json")
    with pytest.raises(PlanoInvalido, match="es un proyecto de varias hojas"):
        leer_plano(_proyecto(tmp_path, version=11))


# --- R1b: cada referencia con su biblioteca ------------------------------------------------------

def test_cada_referencia_usa_su_propia_biblioteca(tmp_path, cache):
    """Bloques de otra biblioteca que la del proyecto: la copia es la de SU biblioteca; sin "sharepoint"
    también vale: la sección es opcional y las referencias se bastan solas."""
    from componedor import plano_sharepoint
    otra = "b!otraBibliotecaSintetica"
    for extra in ({"sharepoint": SP}, {}):
        problemas = []
        datos = plano_sharepoint.preparar({"dxf": [_dxf(drive=otra, archivo="sp:Otro Proyecto/00_bloques/P.dxf")],
                                           **extra}, problemas, cache)
        assert problemas == []
        assert Path(datos["dxf"][0]["archivo"]) == cache.ruta(otra, "01ITEMPLANTA", "P.dxf")
        assert "drive" not in datos["dxf"][0]
