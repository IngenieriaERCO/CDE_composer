"""`diagnostico-sharepoint` (diagnostico_sharepoint.py) con un Graph falso local (sin red ni sesión real)."""

import json
from urllib import parse

import pytest
from graph_falso import DRIVE, GraphFalso, habilitar, proyecto_sintetico

from componedor import cli
from componedor.cache_sharepoint import CacheSharePoint
from componedor.diagnostico_sharepoint import diagnosticar, ejecutar_diagnostico
from componedor.graph_configuracion import ConfigGraph
from componedor.graph_sharepoint import Entrada

CONFIG = ConfigGraph("00000000-0000-0000-0000-000000000001", "00000000-0000-0000-0000-000000000002")


@pytest.fixture
def falso(monkeypatch):
    f = GraphFalso().iniciar()
    habilitar(monkeypatch, f)
    yield f
    f.detener()


def _opciones(tmp_path, item, carpeta=True):
    return {"token_fn": lambda c: "token-sintetico", "cache": CacheSharePoint(tmp_path / "cache"),
            "resolver": lambda t, u: Entrada(item, DRIVE, "x", carpeta, None)}


def test_coincide_y_la_segunda_vez_usa_la_cache(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    opciones = _opciones(tmp_path, ids["bloques"])
    lineas = diagnosticar("https://ejemplo.sharepoint.com/x", CONFIG, 3, **opciones)
    assert lineas[0].startswith("Solo lectura")
    assert sum("quickXor coincide; bajado a la caché" in ln for ln in lineas) == 3
    assert "quickXor: coincide en 3 de 3." in lineas
    # Los valores no se muestran.
    texto = "\n".join(lineas)
    assert all(it.quickxor == "auto" for it in falso.items.values())
    from componedor.quickxor import quickxor_de_bytes
    assert not any(quickxor_de_bytes(it.contenido) in texto for it in falso.items.values() if not it.carpeta)
    otra = diagnosticar("https://ejemplo.sharepoint.com/x", CONFIG, 3, **opciones)
    assert sum("ya estaba en la caché (no se bajó)" in ln for ln in otra) == 3
    # Nada se escribió en SharePoint: solo GET y POST a $batch (que aquí no se usa).
    assert {m for m, _, _ in falso.pedidos} <= {"GET"}


def test_toma_los_mas_pequenos(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    lineas = diagnosticar("u", CONFIG, 1, **_opciones(tmp_path, ids["bloques"]))
    assert any("otra/PLANTA_EJEMPLO.dxf" in ln for ln in lineas)  # el homónimo es el más chico


def test_no_coincide_usa_el_respaldo(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    falso.items[ids["corte"]].quickxor = "AAAAAAAAAAAAAAAAAAAAAAAAAAA="
    lineas = diagnosticar("u", CONFIG, 3, **_opciones(tmp_path, ids["bloques"]))
    assert any("CORTE_A.dxf" in ln and "NO coincide" in ln and "nunca dará «DXF cambió»" in ln for ln in lineas)
    assert "quickXor: coincide en 2 de 3." in lineas


def test_un_archivo_suelto(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    lineas = diagnosticar("u", CONFIG, 3, **_opciones(tmp_path, ids["tabla"], carpeta=False))
    assert any("cantidades.xlsx" in ln and "coincide" in ln for ln in lineas)


def test_errores_dan_codigo_1(falso, tmp_path, capsys):
    opciones = _opciones(tmp_path, "noExiste", carpeta=False)
    config = tmp_path / "componedor.json"
    config.write_text(json.dumps({"version": 1, "formato": "f.json", "sharepoint": {
        "cliente_id": CONFIG.cliente_id, "tenant_id": CONFIG.tenant_id}}), encoding="utf-8")
    assert ejecutar_diagnostico("u", config, 3, **opciones) == 1
    assert "Error: No existe" in capsys.readouterr().out


def test_max_fuera_de_rango_y_config(tmp_path, capsys):
    assert ejecutar_diagnostico("u", tmp_path / "no.json", 0) == 2
    assert ejecutar_diagnostico("u", tmp_path / "no.json", 3) == 2
    assert "Error:" in capsys.readouterr().out


def test_esta_en_la_linea_de_comandos(monkeypatch):
    vistos = {}
    monkeypatch.setattr("componedor.diagnostico_sharepoint.ejecutar_diagnostico",
                        lambda url, config, maximo: vistos.update(url=url, maximo=maximo) or 0)
    assert cli.main(["diagnostico-sharepoint", "https://x.sharepoint.com/c", "--max", "5"]) == 0
    assert vistos == {"url": "https://x.sharepoint.com/c", "maximo": 5}


# --- direcciones pegadas tal cual (sitio, carpeta y «share» inventados) -------------------------

SECRETO = "TOKENSECRETOshare99"
CARPETA = "/sites/SitioSintetico/Shared Documents/Proyecto Sintético/00_bloques"
VISTA = ("https://ejemplo.sharepoint.com/sites/SitioSintetico/Shared%20Documents/Forms/AllItems.aspx"
         "?id=" + parse.quote(CARPETA, safe="") + "&viewid=11111111%2D2222&FolderCTID=0x0120AAAA"
         f"&share={SECRETO}")
DIRECTA = "https://ejemplo.sharepoint.com" + parse.quote(CARPETA)
ARCHIVO = DIRECTA + "/sub/CORTE_A.dxf"


def _reales(tmp_path):
    return {"token_fn": lambda c: "token-sintetico", "cache": CacheSharePoint(tmp_path / "cache")}


@pytest.mark.parametrize("url", [VISTA, DIRECTA, DIRECTA.replace(".com/", ".com/:f:/r/", 1)])
def test_la_direccion_de_la_barra_dentro_de_la_carpeta(falso, tmp_path, url):
    proyecto_sintetico(falso)
    lineas = diagnosticar(url, CONFIG, 3, **_reales(tmp_path))
    assert sum("quickXor coincide; bajado a la caché" in ln for ln in lineas) == 3
    pedidos = " ".join(r for _, r, _ in falso.pedidos)
    assert SECRETO not in pedidos and "viewid" not in pedidos and "FolderCTID" not in pedidos


def test_la_direccion_de_un_archivo(falso, tmp_path):
    proyecto_sintetico(falso)
    lineas = diagnosticar(ARCHIVO, CONFIG, 3, **_reales(tmp_path))
    assert any("CORTE_A.dxf" in ln and "quickXor coincide" in ln for ln in lineas)
    assert "quickXor: coincide en 1 de 1." in lineas


def test_un_acceso_directo_en_la_carpeta_no_se_baja(falso, tmp_path):
    ids = proyecto_sintetico(falso)
    falso.agregar_atajo("i_atajo", "acceso directo", ids["bloques"])  # tamaño 0: sería el «más pequeño»
    lineas = diagnosticar(VISTA, CONFIG, 3, **_reales(tmp_path))
    assert "quickXor: coincide en 3 de 3." in lineas
    assert not any("acceso directo" in ln for ln in lineas)


def test_ni_la_direccion_ni_el_share_aparecen_en_nada(falso, tmp_path, capsys):
    proyecto_sintetico(falso)
    cache = CacheSharePoint(tmp_path / "cache")
    assert ejecutar_diagnostico(VISTA, _config(tmp_path), 3, token_fn=lambda c: "t", cache=cache) == 0
    # Una carpeta que no existe: el error tampoco repite la dirección.
    mala = VISTA.replace("00_bloques", "no_existe")
    assert ejecutar_diagnostico(mala, _config(tmp_path), 3, token_fn=lambda c: "t", cache=cache) == 1
    for basura in ("https://otro.com/sites/X?share=" + SECRETO, "texto suelto " + SECRETO,
                   "https://ejemplo.sharepoint.com/otra/cosa?share=" + SECRETO):
        assert ejecutar_diagnostico(basura, _config(tmp_path), 3, token_fn=lambda c: "t", cache=cache) == 1
    salida = capsys.readouterr().out
    assert "Se esperaba un enlace de SharePoint" in salida and "No se pudo abrir el enlace" in salida
    indice = (tmp_path / "cache" / "indice.json").read_text(encoding="utf-8")
    for texto in (salida, indice):
        # «…/Forms/AllItems.aspx?id=…» sí sale, como la forma esperada; la dirección pegada, no.
        for prohibido in (SECRETO, "share=", "viewid", "FolderCTID", "ejemplo.sharepoint.com", "SitioSintetico",
                          "%2Fsites", "no_existe"):
            assert prohibido not in texto, prohibido


def _config(tmp_path):
    ruta = tmp_path / "componedor.json"
    if not ruta.exists():
        ruta.write_text(json.dumps({"version": 1, "formato": "f.json", "sharepoint": {
            "cliente_id": CONFIG.cliente_id, "tenant_id": CONFIG.tenant_id}}),
                        encoding="utf-8")
    return ruta
