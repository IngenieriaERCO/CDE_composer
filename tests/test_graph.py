"""Microsoft Graph / SharePoint: configuración, URL, cliente, autenticación y `probar-graph`.

Datos sintéticos (dominio contoso); ninguna prueba llama a Microsoft.
"""

import json
import re
from pathlib import Path

import pytest

from componedor import graph_autenticacion, graph_cliente, graph_prueba
from componedor.cli import main
from componedor.configuracion import ConfigInvalida
from componedor.graph_autenticacion import ErrorAutenticacion, obtener_token
from componedor.graph_cliente import ErrorGraph, interpretar_url, listar_carpeta, obtener_biblioteca
from componedor.graph_configuracion import ConfigGraph, leer_config_graph
from componedor.graph_prueba import ejecutar_probar_graph, probar_graph

CLIENTE = "11111111-2222-3333-4444-555555555555"
TENANT = "66666666-7777-8888-9999-000000000000"


def _config_json(carpeta: Path, sharepoint=None) -> Path:
    datos = {"version": 1, "formato": "formato.json",
             "editor": {"paquetes": "p", "salida": "e"}, "componer": {"resultados": "r"}}
    if sharepoint is not None:
        datos["sharepoint"] = sharepoint
    ruta = carpeta / "componedor.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    return ruta


SP_OK = {"cliente_id": CLIENTE, "tenant_id": TENANT}


@pytest.fixture(autouse=True)
def _sin_tocar_ssl(monkeypatch):
    """Las pruebas no deben cambiar el SSL del proceso (truststore es global)."""
    monkeypatch.setattr(graph_autenticacion.truststore, "inject_into_ssl", lambda: None)


# --- configuración ---------------------------------------------------------------------------

def test_config_graph_lee_ids_y_permisos_por_defecto(tmp_path):
    cfg = leer_config_graph(_config_json(tmp_path, SP_OK))
    assert cfg.cliente_id == CLIENTE and cfg.tenant_id == TENANT
    assert cfg.permisos == ("Sites.ReadWrite.All", "User.Read")
    assert cfg.autoridad == f"https://login.microsoftonline.com/{TENANT}"
    assert cfg.ambitos == ["https://graph.microsoft.com/Sites.ReadWrite.All",
                           "https://graph.microsoft.com/User.Read"]


def test_config_graph_sin_seccion_da_error_claro(tmp_path):
    with pytest.raises(ConfigInvalida, match="sharepoint"):
        leer_config_graph(_config_json(tmp_path))


def test_config_graph_rechaza_guid_malo_y_clave_desconocida(tmp_path):
    with pytest.raises(ConfigInvalida) as e:
        leer_config_graph(_config_json(tmp_path, {"cliente_id": "no-es-guid",
                                                  "tenant_id": TENANT, "otra": 1}))
    assert "sharepoint.cliente_id" in str(e.value)
    assert "sharepoint.otra" in str(e.value)


def test_config_graph_no_admite_scopes_reservados(tmp_path):
    with pytest.raises(ConfigInvalida, match="offline_access"):
        leer_config_graph(_config_json(tmp_path, {**SP_OK, "permisos": ["offline_access"]}))


def test_sharepoint_esta_en_claves_generales_de_componedor_json():
    from componedor.configuracion import CLAVES_GENERALES
    assert "sharepoint" in CLAVES_GENERALES


def test_componedor_json_del_repositorio_tiene_la_app_registrada():
    raiz = Path(__file__).parent.parent
    cfg = leer_config_graph(raiz / "componedor.json")
    # Sin copiar aquí los ids reales: basta con que sean GUID y no los ficticios de estas pruebas.
    guid = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
    assert guid.match(cfg.cliente_id) and guid.match(cfg.tenant_id)
    assert {cfg.cliente_id, cfg.tenant_id}.isdisjoint({CLIENTE, TENANT})


# --- URL -------------------------------------------------------------------------------------

def test_interpretar_url_de_carpeta_con_parametro_id():
    url = ("https://contoso.sharepoint.com/sites/Prueba/Documentos%20compartidos/Forms/AllItems.aspx"
           "?id=%2Fsites%2FPrueba%2FDocumentos%20compartidos%2FCarpeta%20A%2FSub&p=true")
    u = interpretar_url(url)
    assert (u.host, u.sitio, u.biblioteca, u.carpeta) == (
        "contoso.sharepoint.com", "/sites/Prueba", "Documentos compartidos", "Carpeta A/Sub")


def test_interpretar_url_de_vista_sin_id_queda_en_raiz():
    u = interpretar_url("https://contoso.sharepoint.com/sites/Prueba/Documentos%20compartidos/Forms/AllItems.aspx")
    assert u.biblioteca == "Documentos compartidos" and u.carpeta == ""


def test_interpretar_url_de_solo_sitio():
    u = interpretar_url("https://contoso.sharepoint.com/sites/Prueba")
    assert u.sitio == "/sites/Prueba" and u.biblioteca == "" and u.carpeta == ""


@pytest.mark.parametrize("url", ["http://contoso.sharepoint.com/sites/P", "https://contoso.sharepoint.com/otra/ruta", "no es una url"])
def test_interpretar_url_rechaza_lo_que_no_es_un_sitio(url):
    with pytest.raises(ErrorGraph):
        interpretar_url(url)


# --- cliente Graph (HTTP simulado) -----------------------------------------------------------

def test_listar_carpeta_pide_la_ruta_codificada_y_sigue_paginas(monkeypatch):
    llamadas = []
    paginas = {
        "primera": {"value": [{"name": "Sub", "folder": {}}], "@odata.nextLink": "siguiente"},
        "siguiente": {"value": [{"name": "a b.pdf", "size": 12}]},
    }

    def falsa(token, url):
        llamadas.append(url)
        return paginas["primera" if len(llamadas) == 1 else "siguiente"]

    monkeypatch.setattr(graph_cliente, "_get", falsa)
    elementos = listar_carpeta("tok", "drv1", "Carpeta A/Sub")
    assert "/drives/drv1/root:/Carpeta%20A/Sub:/children" in llamadas[0]
    assert llamadas[1] == "siguiente"
    assert [(e.nombre, e.es_carpeta, e.tamano) for e in elementos] == [("Sub", True, None),
                                                                       ("a b.pdf", False, 12)]


def test_listar_carpeta_404_explica_que_puede_ser_permiso(monkeypatch):
    def falla(token, url):
        raise ErrorGraph("Graph respondió 404: x", 404)

    monkeypatch.setattr(graph_cliente, "_get", falla)
    with pytest.raises(ErrorGraph, match="no tiene permiso"):
        listar_carpeta("tok", "drv1", "Carpeta A")


def test_obtener_biblioteca_busca_por_direccion_web(monkeypatch):
    ub = interpretar_url("https://contoso.sharepoint.com/sites/Prueba/Documentos%20compartidos/X")
    drives = {"value": [
        {"id": "d1", "name": "Otra", "webUrl": "https://contoso.sharepoint.com/sites/Prueba/Otra"},
        {"id": "d2", "name": "Documentos", "webUrl": "https://contoso.sharepoint.com/sites/Prueba/Documentos compartidos"},
    ]}
    monkeypatch.setattr(graph_cliente, "_get", lambda t, u: drives)
    assert obtener_biblioteca("tok", "site1", ub)["id"] == "d2"


def test_obtener_biblioteca_error_lista_las_disponibles(monkeypatch):
    ub = interpretar_url("https://contoso.sharepoint.com/sites/Prueba/Inexistente/X")
    monkeypatch.setattr(graph_cliente, "_get", lambda t, u: {"value": [
        {"id": "d1", "name": "Documentos", "webUrl": "https://contoso.sharepoint.com/sites/Prueba/Documentos"}]})
    with pytest.raises(ErrorGraph, match="Documentos"):
        obtener_biblioteca("tok", "site1", ub)


# --- autenticación (MSAL simulado) -----------------------------------------------------------

class _AppFalsa:
    def __init__(self, interactivo_ok=True):
        self.interactivo_ok = interactivo_ok
        self.interactivo_llamado = False

    def get_accounts(self):
        return []

    def acquire_token_interactive(self, scopes, **opciones):
        self.interactivo_llamado = True
        if self.interactivo_ok:
            return {"access_token": "TOKEN-SINTETICO"}
        return {"error": "access_denied", "error_description": "Cancelado por el usuario"}


def test_obtener_token_interactivo_devuelve_el_token(monkeypatch, tmp_path):
    app = _AppFalsa()
    monkeypatch.setattr(graph_autenticacion.msal, "PublicClientApplication",
                        lambda *a, **k: app)
    cache = tmp_path / "Componedor" / "graph_cache.json"
    cfg = ConfigGraph(CLIENTE, TENANT)
    assert obtener_token(cfg, cache) == "TOKEN-SINTETICO"
    assert app.interactivo_llamado
    # Sin cambios en la caché, no se escribe nada (el simulador no toca la caché).
    assert not cache.exists()


def test_obtener_token_activa_el_almacen_de_windows_antes_de_msal(monkeypatch, tmp_path):
    orden = []
    monkeypatch.setattr(graph_autenticacion.truststore, "inject_into_ssl",
                        lambda: orden.append("truststore"))

    def app(*a, **k):
        orden.append("msal")
        return _AppFalsa()
    monkeypatch.setattr(graph_autenticacion.msal, "PublicClientApplication", app)
    obtener_token(ConfigGraph(CLIENTE, TENANT), tmp_path / "c.json")
    assert orden == ["truststore", "msal"]


def test_ruta_cache_predeterminada_esta_en_localappdata(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert graph_autenticacion.ruta_cache_predeterminada() == tmp_path / "Componedor" / "graph_cache.json"


def test_obtener_token_error_de_entra_se_reporta(monkeypatch, tmp_path):
    monkeypatch.setattr(graph_autenticacion.msal, "PublicClientApplication",
                        lambda *a, **k: _AppFalsa(interactivo_ok=False))
    with pytest.raises(ErrorAutenticacion, match="Cancelado"):
        obtener_token(ConfigGraph(CLIENTE, TENANT), tmp_path / "c.json")


# --- probar-graph ----------------------------------------------------------------------------

def _fake_red(monkeypatch):
    def get(token, url):
        if url.endswith("/me?$select=displayName,userPrincipalName"):
            return {"displayName": "Persona Prueba", "userPrincipalName": "prueba@contoso.com"}
        if "/sites/contoso.sharepoint.com:" in url:
            return {"id": "site1", "displayName": "Sitio Prueba"}
        if url.endswith("/sites/site1/drives?$select=id,name,webUrl"):
            return {"value": [{"id": "drv1", "name": "Documentos",
                               "webUrl": "https://contoso.sharepoint.com/sites/Prueba/Documentos compartidos"}]}
        if "/drives/drv1/root:/Carpeta%20A:/children" in url:
            return {"value": [{"name": "Sub", "folder": {}}, {"name": "plano.pdf", "size": 2048}]}
        raise AssertionError(f"URL inesperada: {url}")
    monkeypatch.setattr(graph_cliente, "_get", get)


def test_probar_graph_lista_la_carpeta(monkeypatch):
    _fake_red(monkeypatch)
    lineas = probar_graph("https://contoso.sharepoint.com/sites/Prueba/Documentos%20compartidos/Carpeta%20A",
                          ConfigGraph(CLIENTE, TENANT), token_fn=lambda c: "tok")
    texto = "\n".join(lineas)
    assert "Sesión iniciada: Persona Prueba (prueba@contoso.com)" in texto
    assert "Sitio: Sitio Prueba" in texto and "Biblioteca: Documentos" in texto
    assert "[carpeta] Sub" in texto and "plano.pdf (2048 bytes)" in texto


def test_ejecutar_probar_graph_codigos_de_salida(monkeypatch, tmp_path, capsys):
    _fake_red(monkeypatch)
    cfg = _config_json(tmp_path, SP_OK)
    url = "https://contoso.sharepoint.com/sites/Prueba/Documentos%20compartidos/Carpeta%20A"
    assert ejecutar_probar_graph(url, cfg, token_fn=lambda c: "tok") == 0
    assert "plano.pdf" in capsys.readouterr().out

    assert ejecutar_probar_graph(url, tmp_path / "no.json", token_fn=lambda c: "tok") == 2

    def sin_sesion(c):
        raise ErrorAutenticacion("sin sesión")
    assert ejecutar_probar_graph(url, cfg, token_fn=sin_sesion) == 1
    assert "sin sesión" in capsys.readouterr().out


def test_cli_probar_graph_esta_registrado(monkeypatch, tmp_path, capsys):
    _fake_red(monkeypatch)
    monkeypatch.setattr(graph_prueba, "obtener_token", lambda c, *a: "tok")
    cfg = _config_json(tmp_path, SP_OK)
    codigo = main(["probar-graph",
                   "https://contoso.sharepoint.com/sites/Prueba/Documentos%20compartidos/Carpeta%20A",
                   "--config", str(cfg)])
    assert codigo == 0
    assert "Sitio: Sitio Prueba" in capsys.readouterr().out


def test_interpretar_url_de_la_vista_con_share_y_otros_parametros():
    # Forma de la barra del navegador dentro de una carpeta (sitio, carpeta y share inventados).
    url = ("https://ejemplo.sharepoint.com/sites/SitioSintetico/Shared%20Documents/Forms/AllItems.aspx"
           "?id=%2Fsites%2FSitioSintetico%2FShared%20Documents%2FProyecto%20Sint%C3%A9tico%2F00_bloques"
           "&viewid=11111111%2D2222&FolderCTID=0x0120AAAA&share=TOKENSECRETO")
    u = interpretar_url(url)
    assert (u.host, u.sitio, u.biblioteca, u.carpeta) == (
        "ejemplo.sharepoint.com", "/sites/SitioSintetico", "Shared Documents", "Proyecto Sintético/00_bloques")


def test_interpretar_url_no_decodifica_dos_veces():
    # Una carpeta que se llama «50%25» (con un «%» de verdad) en el parámetro id.
    u = interpretar_url("https://ejemplo.sharepoint.com/sites/S/Docs/Forms/AllItems.aspx?id=%2Fsites%2FS%2FDocs%2F50%2525")
    assert u.carpeta == "50%25"


@pytest.mark.parametrize("url", [
    "https://ejemplo.sharepoint.com/sites/S/Shared%20Documents/Proyecto/00_bloques",
    "https://ejemplo.sharepoint.com/:f:/r/sites/S/Shared%20Documents/Proyecto/00_bloques?csf=1&web=1&e=abc",
])
def test_interpretar_url_de_ruta_directa_y_vinculo_con_ruta(url):
    u = interpretar_url(url)
    assert (u.sitio, u.biblioteca, u.carpeta) == ("/sites/S", "Shared Documents", "Proyecto/00_bloques")


def test_interpretar_url_de_un_archivo():
    u = interpretar_url("https://ejemplo.sharepoint.com/sites/S/Shared%20Documents/Proyecto/00_bloques/P%201.dxf")
    assert u.carpeta == "Proyecto/00_bloques/P 1.dxf"


@pytest.mark.parametrize("url", [
    "http://ejemplo.sharepoint.com/sites/S?share=TOKENSECRETO",
    "https://ejemplo.sharepoint.com/otra/ruta?share=TOKENSECRETO",
    "https://ejemplo.sharepoint.com/:f:/s/S/TOKENSECRETO",
    "TOKENSECRETO",
])
def test_interpretar_url_el_error_no_repite_la_direccion(url):
    with pytest.raises(ErrorGraph) as e:
        interpretar_url(url)
    assert "TOKENSECRETO" not in str(e.value) and "ejemplo" not in str(e.value)
    assert "Se esperaba un enlace de SharePoint" in str(e.value)
