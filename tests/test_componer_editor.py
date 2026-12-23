"""«Componer PDF» desde el editor (componer_editor.py, sus rutas del servidor y el candado que comparte
con `componer --config`). Todo con datos sintéticos: el formato A1 sin la plantilla real, el rótulo
de prueba y un paquete sintético (conftest). La prueba de PARIDAD compone el mismo proyecto con la
orden de Componer.bat y con el botón (por HTTP, con el servidor que arma `preparar_servidor`) y
compara página por página con la misma revisión que usa `componer_proyecto` (`_firma`)."""

import errno
import json
import os
import threading
import time
from argparse import Namespace
from pathlib import Path

import pymupdf
import pytest
from conftest import crear_paquete_real, crear_plantilla_sintetica, escribir_formato
from test_servidor import pedido

import componedor.componer_editor as ce
from componedor import candado_componer, temporal_local
from componedor.aplicacion_editor import ErrorAplicacion
from componedor.candado_componer import CandadoComponer, ruta_candado
from componedor.cli import main, preparar_servidor
from componedor.componer_editor import ComposicionEditor, limpiar_nombre, ruta_libre
from componedor.componer_proyecto import _firma
from componedor.servidor import LIMITE_PLANO, limite_cuerpo, ruta_conocida

CARPETA_TEMPORAL_REAL = temporal_local.carpeta_temporal  # antes de que conftest la cambie

SHA = "4b1d" + "0" * 60
ZONA_PENDIENTE = {"dxf": "d1", "nombre": "Zona_01", "zona": [0, 0, 0.67, 0.65], "capas": None,
                  "excluir": None, "escala": "1:20", "centro_mm": [342.55, 297.0],
                  "tamano_m": [0.67, 0.65]}
FINALES = ("terminada", "fallida", "cancelada")


@pytest.fixture
def obra(tmp_path, monkeypatch):
    """Lo temporal «local» de cada composición, en tmp_path/local (para ver que se borra). Carpeta como la del Componedor: formato, plantilla y paquetes fuera de editor/, el plano en
    editor/ (sus rutas, relativas a editor/) y componedor.json con «componer»."""
    escribir_formato(tmp_path / "formato.json", plantilla=crear_plantilla_sintetica(tmp_path / "rotulo.pdf"))
    crear_paquete_real(tmp_path / "input", "a")
    (tmp_path / "editor").mkdir()
    (tmp_path / "editor" / "editor.html").write_text("<!DOCTYPE html><html><body>x</body></html>",
                                                      encoding="utf-8")
    (tmp_path / "componedor.json").write_text(json.dumps({
        "version": 1, "formato": "formato.json",
        "editor": {"paquetes": "input", "salida": "editor"},
        "componer": {"resultados": "resultados"}}), encoding="utf-8")
    monkeypatch.setattr(temporal_local, "carpeta_temporal", lambda: tmp_path / "local")
    return tmp_path


def texto(hojas=None, **extra) -> str:
    """Un proyecto versión 8 como lo escribe «Guardar» del editor (rutas relativas a editor/)."""
    hojas = hojas or [
        {"nombre": "Planta", "detalles": [{"id": "a", "manifiesto": "../input/a.manifest.json",
                                           "posicion_mm": [40, 300]}]},
        {"nombre": "Cortes", "detalles": [{"id": "a", "manifiesto": "../input/a.manifest.json",
                                           "posicion_mm": [300, 100]}]}]
    return json.dumps({"version": 8, "formato": "../formato.json", "hojas": hojas, **extra})


def composicion(obra, **kw) -> ComposicionEditor:
    kw.setdefault("abrir_archivo", lambda ruta: None)
    kw.setdefault("mostrar_en_carpeta", lambda ruta: None)
    return ComposicionEditor(obra / "editor", obra / "resultados", obra / "formato.json", **kw)


def esperar(c: ComposicionEditor, id_tarea: str, limite_s: float = 120) -> dict:
    fin = time.monotonic() + limite_s
    while True:
        foto = c.foto(id_tarea)
        if foto["estado"] in FINALES:
            return foto
        assert time.monotonic() < fin, foto
        time.sleep(0.05)


def sin_restos(obra) -> bool:
    """En resultados/ solo PDF terminados (nada oculto ni parcial), la carpeta temporal local vacía y
    ninguna copia del plano en editor/."""
    resultados = obra / "resultados"
    solo_pdf = all(r.suffix == ".pdf" and not r.name.startswith(".") for r in resultados.iterdir()) \
        if resultados.is_dir() else True
    local = obra / "local"
    return (solo_pdf and not (local.is_dir() and any(local.iterdir()))
            and not list((obra / "editor").glob(".componiendo-*")))


# --- nombre del PDF -----------------------------------------------------------------------------

DIA = time.strptime("2026-12-15 09:08:07", "%Y-%m-%d %H:%M:%S")


@pytest.mark.parametrize(("dado", "esperado"), [
    ("Obra.json", "Obra"), ("Obra.hojas.json", "Obra"), ("Obra.PDF", "Obra"), ("  Vía Ñ 2 ", "Vía Ñ 2"),
    ("..\\..\\x/Obra.json", "Obra"), ('a<b>c:d"e|f?g*h', "a_b_c_d_e_f_g_h"), ("con.json", "_con"),
    ("", "sin_nombre_20261215"), (None, "sin_nombre_20261215"), ("...", "sin_nombre_20261215"),
    (3, "sin_nombre_20261215"), ("x" * 200, "x" * 120)])
def test_el_nombre_se_limpia_sin_carpetas_ni_caracteres_de_windows(dado, esperado):
    assert limpiar_nombre(dado, DIA) == esperado


def test_un_pdf_que_ya_existe_no_se_pisa_el_nuevo_lleva_fecha_y_hora(tmp_path):
    assert ruta_libre(tmp_path, "Obra", DIA) == (tmp_path / "Obra.pdf", False)
    (tmp_path / "Obra.pdf").write_bytes(b"viejo")
    assert ruta_libre(tmp_path, "Obra", DIA) == (tmp_path / "Obra_20261215-090807.pdf", True)
    (tmp_path / "Obra_20261215-090807.pdf").write_bytes(b"otro")
    assert ruta_libre(tmp_path, "Obra", DIA) == (tmp_path / "Obra_20261215-090807_2.pdf", True)


# --- candado compartido con Componer.bat ---------------------------------------------------------

def test_el_candado_es_de_uno_solo_y_se_suelta(tmp_path):
    a, b = CandadoComponer(tmp_path / "r"), CandadoComponer(tmp_path / "r")
    assert a.tomar() and a.tomar()  # el mismo, dos veces: sigue siendo suyo
    assert not b.tomar() and b.ocupado() and not a.ocupado()
    assert "Ya se está componiendo" in b.mensaje_ocupado()
    a.soltar()
    assert b.tomar() and b.ruta.is_file()
    b.soltar()
    assert not a.ocupado()


def test_el_candado_va_en_la_carpeta_local_y_no_en_resultados(tmp_path):
    """resultados/ puede estar sincronizada con SharePoint/OneDrive: ahí no va nada del candado
    (ni siquiera se crea la carpeta)."""
    resultados = tmp_path / "OneDrive" / "resultados"
    with CandadoComponer(resultados) as c:
        assert c.tomar()
        assert c.ruta.parent == candado_componer.carpeta_local() and c.ruta.is_file()
        assert c.ruta.name.startswith("componiendo-") and c.ruta.suffix == ".lock"
    assert not resultados.exists() and not (tmp_path / "OneDrive").exists()


def test_la_misma_carpeta_escrita_distinto_da_el_mismo_candado(tmp_path, monkeypatch):
    """Componer.bat y el editor leen la ruta de componedor.json cada uno: relativa o absoluta,
    con «..» o en otras mayúsculas (Windows), es el mismo candado; otra carpeta, otro."""
    (tmp_path / "obra" / "x").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    absoluta = tmp_path / "obra" / "resultados"
    assert ruta_candado(absoluta) == ruta_candado("obra/resultados") \
        == ruta_candado(tmp_path / "obra" / "x" / ".." / "resultados") \
        == ruta_candado(str(absoluta).upper())
    assert ruta_candado(absoluta) != ruta_candado(tmp_path / "otra" / "resultados")
    a, b = CandadoComponer(absoluta), CandadoComponer(tmp_path / "otra" / "resultados")
    assert a.tomar() and b.tomar()  # carpetas distintas no se estorban
    assert CandadoComponer("obra/resultados").ocupado()
    a.soltar(), b.soltar()


def test_componer_bat_no_empieza_si_el_editor_esta_componiendo(obra, capsys):
    (obra / "editor" / "Obra.json").write_text(texto(), encoding="utf-8")
    otro = CandadoComponer(obra / "resultados")
    assert otro.tomar()
    try:
        codigo = main(["componer", str(obra / "editor" / "Obra.json"), "--config",
                       str(obra / "componedor.json"), "--sobrescribir"])
    finally:
        otro.soltar()
    assert codigo == 2 and "Ya se está componiendo" in capsys.readouterr().err
    assert not (obra / "resultados" / "Obra.pdf").exists()


def test_el_editor_no_empieza_si_componer_bat_esta_componiendo(obra):
    c = composicion(obra)
    otro = CandadoComponer(obra / "resultados")
    assert otro.tomar()
    try:
        with pytest.raises(ErrorAplicacion) as e:
            c.componer(texto(), "Obra")
    finally:
        otro.soltar()
    assert e.value.estado_http == 409 and "Ya se está componiendo" in e.value.mensaje


# --- componer de verdad -------------------------------------------------------------------------

def test_compone_el_proyecto_entero_en_resultados_con_avisos_por_hoja(obra):
    c = composicion(obra)
    foto = esperar(c, c.componer(texto(), "Obra.json")["tarea"]["id"])
    assert foto["estado"] == "terminada", foto["error"]
    r = foto["resultado"]
    assert r["archivo"] == "Obra.pdf" and Path(r["pdf"]) == obra / "resultados" / "Obra.pdf"
    assert r["paginas"] == 2 and r["hojas"] == 2 and r["mb"] > 0 and not r["renombrado"]
    assert all(a["hoja"] in (0, 1) and a["nombre_hoja"] in ("Planta", "Cortes") for a in r["avisos"])
    with pymupdf.open(r["pdf"]) as doc:
        assert doc.page_count == 2
    assert sin_restos(obra)
    assert c.abrir(foto["id"], "pdf") == {"ok": True}


def test_los_avisos_del_editor_van_al_registro_de_la_composicion(obra):
    """Decisión B (F5, R1b): «se usó la versión actual de X» queda también en el registro, primero y sin hoja."""
    c = composicion(obra)
    aviso = "VIA.dxf: se usó la versión actual de SharePoint (el PDF salió con el DXF nuevo)."
    foto = esperar(c, c.componer(texto(), "Obra", None, [aviso])["tarea"]["id"])
    assert foto["estado"] == "terminada", foto["error"]
    assert foto["resultado"]["avisos"][0] == {"hoja": None, "nombre_hoja": None, "texto": aviso}
    for malo in ("x", [1], [""], ["a"] * 51, ["a" * 501]):
        with pytest.raises(ErrorAplicacion) as e:
            c.componer(texto(), "Obra", None, malo)
        assert e.value.estado_http == 400


def test_la_segunda_vez_no_pisa_y_sin_nombre_usa_la_fecha(obra):
    c = composicion(obra)
    primero = esperar(c, c.componer(texto(), "Obra")["tarea"]["id"])
    antes = (obra / "resultados" / "Obra.pdf").read_bytes()
    segundo = esperar(c, c.componer(texto(), "Obra")["tarea"]["id"])
    assert primero["estado"] == segundo["estado"] == "terminada"
    r = segundo["resultado"]
    assert r["renombrado"] and r["pedido"] == "Obra.pdf" and r["archivo"].startswith("Obra_")
    assert (obra / "resultados" / "Obra.pdf").read_bytes() == antes  # el anterior, intacto
    tercero = esperar(c, c.componer(texto(), None)["tarea"]["id"])
    assert tercero["resultado"]["archivo"] == f"sin_nombre_{time.strftime('%Y%m%d')}.pdf"


def test_una_sola_hoja(obra):
    c = composicion(obra)
    foto = esperar(c, c.componer(texto(), "Obra", 1)["tarea"]["id"])
    assert foto["estado"] == "terminada" and foto["resultado"]["paginas"] == 1
    assert all(a["hoja"] == 1 and a["nombre_hoja"] == "Cortes" for a in foto["resultado"]["avisos"])
    falla = esperar(c, c.componer(texto(), "Obra", 5)["tarea"]["id"])
    assert falla["estado"] == "fallida" and "La hoja 6 no existe" in falla["error"]["mensaje"]


def test_con_bloques_pendientes_no_compone_y_dice_cuales_por_hoja(obra):
    hojas = [{"nombre": "Planta", "detalles": [{"id": "a", "manifiesto": "../input/a.manifest.json",
                                                "posicion_mm": [40, 300]}]},
             {"nombre": "Cortes", "zonas": [ZONA_PENDIENTE], "detalles": []}]
    t = texto(hojas, dxf=[{"id": "d1", "archivo": "../obra.dxf", "sha256": SHA, "margen_mm": 5}])
    c = composicion(obra)
    foto = esperar(c, c.componer(t, "Obra")["tarea"]["id"])
    assert foto["estado"] == "fallida"
    e = foto["error"]
    assert e["codigo"] == "PENDIENTES" and "Exportar todas" in e["consejo"]
    assert e["pendientes"] == [{"hoja": 1, "nombre_hoja": "Cortes", "bloques": ["Zona_01"]}]
    assert "Hoja 2 («Cortes»): Zona_01" in e["mensaje"]
    assert not (obra / "resultados" / "Obra.pdf").exists() and sin_restos(obra)
    # La hoja 1 sola no tiene pendientes: sí se compone.
    assert esperar(c, c.componer(t, "Obra", 0)["tarea"]["id"])["estado"] == "terminada"


def test_un_plano_con_problemas_falla_con_el_nombre_del_plano_y_no_el_temporal(obra):
    hojas = [{"nombre": "Planta", "detalles": [{"id": "a", "manifiesto": "../input/no_esta.manifest.json",
                                                "posicion_mm": [40, 300]}]}]
    c = composicion(obra)
    foto = esperar(c, c.componer(texto(hojas), "Obra")["tarea"]["id"])
    assert foto["estado"] == "fallida" and foto["error"]["codigo"] in ("NO_SE_COMPUSO", "PLANO_INVALIDO")
    assert ".componiendo-" not in foto["error"]["mensaje"] and sin_restos(obra)


@pytest.mark.parametrize(("cuerpo", "estado"), [
    ({"plano": None}, 400), ({"plano": "no es json"}, 400), ({"plano": "[1]"}, 400),
    ({"plano": texto(), "hoja": -1}, 400), ({"plano": texto(), "hoja": True}, 400)])
def test_pedidos_que_no_valen(obra, cuerpo, estado):
    with pytest.raises(ErrorAplicacion) as e:
        composicion(obra).componer(cuerpo.get("plano"), "Obra", cuerpo.get("hoja"))
    assert e.value.estado_http == estado


def test_abrir_solo_el_pdf_de_una_tarea_terminada(obra):
    abiertos, carpetas = [], []
    c = composicion(obra, abrir_archivo=abiertos.append, mostrar_en_carpeta=carpetas.append)
    foto = esperar(c, c.componer(texto(), "Obra")["tarea"]["id"])
    c.abrir(foto["id"], "pdf")
    c.abrir(foto["id"], "carpeta")
    assert abiertos == carpetas == [obra / "resultados" / "Obra.pdf"]
    with pytest.raises(ErrorAplicacion) as e:
        c.abrir(foto["id"], "C:/Windows/notepad.exe")
    assert e.value.estado_http == 400
    with pytest.raises(ErrorAplicacion) as e:
        c.abrir("c-999", "pdf")
    assert e.value.estado_http == 404
    (obra / "resultados" / "Obra.pdf").unlink()
    with pytest.raises(ErrorAplicacion) as e:
        c.abrir(foto["id"], "pdf")
    assert e.value.estado_http == 404 and "ya no está" in e.value.mensaje


# --- con un motor lento de mentira: una a la vez, cancelar, PDF bloqueado ---------------------------

@pytest.fixture
def lento(monkeypatch):
    """`componer_archivo_proyecto` que espera a `soltar` y deja un PDF de una página."""
    soltar, empezo = threading.Event(), threading.Event()

    def falso(ruta, salida, *args, **kw):
        empezo.set()
        assert soltar.wait(30)
        with pymupdf.open() as doc:
            doc.new_page()
            doc.save(salida)
        return type("R", (), {"hojas": []})()

    monkeypatch.setattr(ce, "componer_archivo_proyecto", falso)
    return soltar, empezo


def test_una_a_la_vez_en_el_editor(obra, lento):
    soltar, empezo = lento
    c = composicion(obra)
    primera = c.componer(texto(), "Obra")["tarea"]["id"]
    assert empezo.wait(10)
    # Mientras compone, lo temporal está en la carpeta local; en resultados no hay nada todavía.
    assert len(list((obra / "local").glob(f"componer-{primera}-*"))) == 1
    assert not (obra / "resultados").exists() or not any((obra / "resultados").iterdir())
    with pytest.raises(ErrorAplicacion) as e:
        c.componer(texto(), "Otra")
    assert e.value.estado_http == 409 and "ya está componiendo «Obra»" in e.value.mensaje
    soltar.set()
    assert esperar(c, primera)["estado"] == "terminada"
    assert not CandadoComponer(obra / "resultados").ocupado()  # se soltó
    assert sin_restos(obra) and [r.name for r in (obra / "resultados").iterdir()] == ["Obra.pdf"]


def test_cancelar_descarta_al_terminar(obra, lento):
    soltar, empezo = lento
    c = composicion(obra)
    id_tarea = c.componer(texto(), "Obra")["tarea"]["id"]
    assert empezo.wait(10)
    foto = c.cancelar(id_tarea)
    assert foto["cancelando"] and "no se puede cortar a la mitad" in foto["avance"]["message"]
    soltar.set()
    assert esperar(c, id_tarea)["estado"] == "cancelada"
    assert not (obra / "resultados" / "Obra.pdf").exists() and sin_restos(obra)


def test_pdf_bloqueado_se_guarda_con_otro_nombre_sin_volver_a_componer(obra, lento, monkeypatch):
    soltar, _ = lento
    soltar.set()
    real = ce.os.rename
    veces = []

    def bloqueado(origen, destino):
        if not veces:  # la primera vez, como Acrobat con el archivo abierto
            veces.append(destino)
            raise PermissionError(13, "El proceso no tiene acceso al archivo")
        return real(origen, destino)

    monkeypatch.setattr(ce.os, "rename", bloqueado)
    c = composicion(obra)
    foto = esperar(c, c.componer(texto(), "Obra")["tarea"]["id"])
    assert foto["estado"] == "fallida" and foto["error"]["codigo"] == "PDF_BLOQUEADO"
    assert "Acrobat" in foto["error"]["mensaje"] and foto["error"]["nombre_propuesto"] == "Obra_2"
    assert list((obra / "local").glob("componer-c-*/Obra.pdf"))  # lo compuesto espera su nombre, en local
    assert not (obra / "resultados").is_dir() or not any((obra / "resultados").iterdir())
    foto = c.renombrar(foto["id"], "Obra_2")
    assert foto["estado"] == "terminada" and foto["resultado"]["archivo"] == "Obra_2.pdf"
    assert (obra / "resultados" / "Obra_2.pdf").is_file() and sin_restos(obra)
    with pytest.raises(ErrorAplicacion) as e:
        c.renombrar(foto["id"], "Otra")
    assert e.value.estado_http == 409



def test_un_acceso_denegado_momentaneo_ya_no_da_pdf_bloqueado(obra, lento, monkeypatch):
    """WinError 32 en los primeros renombres (el antivirus revisando el PDF recién escrito): se
    reintenta (renombrar.reemplazar) y el PDF queda en resultados sin pedir otro nombre."""
    soltar, _ = lento
    soltar.set()
    real = ce.os.rename
    fallas = []

    def momentaneo(origen, destino):
        if len(fallas) < 2:
            fallas.append(Path(destino).name)
            e = PermissionError(13, "El proceso no puede obtener acceso al archivo")
            e.winerror = 32
            raise e
        return real(origen, destino)

    monkeypatch.setattr(ce.os, "rename", momentaneo)
    c = composicion(obra)
    foto = esperar(c, c.componer(texto(), "Obra")["tarea"]["id"])
    assert foto["estado"] == "terminada" and foto["resultado"]["archivo"] == "Obra.pdf"
    assert len(fallas) == 2 and (obra / "resultados" / "Obra.pdf").is_file() and sin_restos(obra)

# --- servidor -----------------------------------------------------------------------------------

def test_rutas_y_limite_de_5_mb():
    assert limite_cuerpo("/api/componer") == LIMITE_PLANO
    assert ruta_conocida("POST", "/api/componer") and ruta_conocida("GET", "/api/componer/c-3")
    for accion in ("cancelar", "abrir", "nombre"):
        assert ruta_conocida("POST", f"/api/componer/c-3/{accion}")
    assert not ruta_conocida("GET", "/api/componer/t-3") and not ruta_conocida("POST", "/api/componer/c-3/borrar")


@pytest.fixture
def servidor(obra):
    s = preparar_servidor(Namespace(config=obra / "componedor.json", puerto=0))
    s.app.componer._abrir_archivo = lambda ruta: None
    s.iniciar()
    yield s
    s.detener()
    s.app.cerrar()


def componer_http(s, cuerpo: dict) -> dict:
    estado, r = pedido(s, "POST", "/api/componer", cuerpo=json.dumps(cuerpo).encode("utf-8"))
    assert estado == 200, r
    fin = time.monotonic() + 120
    while True:
        estado, foto = pedido(s, "GET", f"/api/componer/{r['tarea']['id']}")
        assert estado == 200
        if foto["estado"] in FINALES:
            return foto
        assert time.monotonic() < fin
        time.sleep(0.1)


def test_paridad_con_componer_bat_pagina_por_pagina(obra, servidor):
    """El mismo proyecto: con la orden de Componer.bat (guardado en editor/) y con el botón (el
    texto por HTTP, sin guardar). Mismas páginas, con la revisión de `componer_proyecto`."""
    t = texto()
    (obra / "editor" / "Obra.json").write_text(t, encoding="utf-8")
    assert main(["componer", str(obra / "editor" / "Obra.json"), "--config",
                 str(obra / "componedor.json"), "--sobrescribir"]) == 0
    de_bat = obra / "resultados" / "Obra.pdf"
    foto = componer_http(servidor, {"plano": t, "nombre": "Obra.json", "hoja": None})
    assert foto["estado"] == "terminada", foto["error"]
    del_boton = Path(foto["resultado"]["pdf"])
    assert del_boton != de_bat and foto["resultado"]["renombrado"]  # no pisó el de Componer.bat
    with pymupdf.open(de_bat) as a, pymupdf.open(del_boton) as b:
        assert a.page_count == b.page_count == 2
        for i in range(a.page_count):
            assert _firma(a[i]) == _firma(b[i]), f"página {i + 1}"


def test_por_http_llega_el_nombre_del_plano_abierto(obra, servidor):
    foto = componer_http(servidor, {"plano": texto(), "nombre": "Entrega 1", "archivo": "Obra.json"})
    tarea = servidor.app.componer._tarea(foto["id"])
    assert tarea.datos["archivo"] == "Obra.json" and foto["resultado"]["archivo"] == "Entrega 1.pdf"


def test_por_http_abrir_y_errores(obra, servidor):
    foto = componer_http(servidor, {"plano": texto(), "nombre": "Obra"})
    estado, r = pedido(servidor, "POST", f"/api/componer/{foto['id']}/abrir",
                       cuerpo=json.dumps({"que": "pdf"}).encode())
    assert (estado, r) == (200, {"ok": True})
    estado, r = pedido(servidor, "GET", "/api/componer/c-999")
    assert estado == 404
    estado, r = pedido(servidor, "POST", "/api/componer", cuerpo=b'{"plano": "x"}')
    assert estado == 400 and "JSON" in r["error"]


def test_sin_seccion_componer_el_boton_pide_componer_bat(obra):
    datos = json.loads((obra / "componedor.json").read_text(encoding="utf-8"))
    del datos["componer"]
    (obra / "componedor.json").write_text(json.dumps(datos), encoding="utf-8")
    s = preparar_servidor(Namespace(config=obra / "componedor.json", puerto=0))
    s.iniciar()
    try:
        estado, r = pedido(s, "POST", "/api/componer", cuerpo=json.dumps({"plano": texto()}).encode())
    finally:
        s.detener()
        s.app.cerrar()
    assert estado == 409 and "Componer.bat" in r["error"]


def test_un_plano_viejo_de_una_sola_hoja(obra):
    """Un plano versión 1 a 7 (una hoja, sin «hojas»): se compone con `componer_plano`."""
    t = json.dumps({"version": 2, "formato": "../formato.json", "detalles": [
        {"id": "a", "manifiesto": "../input/a.manifest.json", "posicion_mm": [40, 300]}]})
    c = composicion(obra)
    foto = esperar(c, c.componer(t, "Viejo")["tarea"]["id"])
    assert foto["estado"] == "terminada", foto["error"]
    assert foto["resultado"]["archivo"] == "Viejo.pdf" and foto["resultado"]["paginas"] == 1
    assert all(a["hoja"] is None for a in foto["resultado"]["avisos"]) and sin_restos(obra)


# --- lo temporal en la carpeta local y la entrega del PDF (temporal_local.py) ----------------------

def _otro_disco(monkeypatch):
    """os.rename como entre dos discos: no puede mover de una carpeta a otra (WinError 17)."""
    real = os.rename

    def replace(origen, destino):
        if Path(origen).parent != Path(destino).parent:
            e = OSError(errno.EXDEV, "No se puede mover el archivo a una unidad de disco distinta")
            e.winerror = 17
            raise e
        return real(origen, destino)

    monkeypatch.setattr(temporal_local.os, "rename", replace)


def test_publicar_en_el_mismo_disco_renombra(tmp_path):
    (tmp_path / "local").mkdir(), (tmp_path / "res").mkdir()
    origen = tmp_path / "local" / "a.pdf"
    origen.write_bytes(b"%PDF" + b"x" * 1000)
    temporal_local.publicar(origen, tmp_path / "res" / "a.pdf")
    assert not origen.exists() and (tmp_path / "res" / "a.pdf").read_bytes()[:4] == b"%PDF"
    assert [r.name for r in (tmp_path / "res").iterdir()] == ["a.pdf"]


def test_publicar_entre_discos_copia_entera_y_luego_renombra(tmp_path, monkeypatch):
    _otro_disco(monkeypatch)
    (tmp_path / "local").mkdir(), (tmp_path / "res").mkdir()
    origen = tmp_path / "local" / "a.pdf"
    datos = os.urandom(3 * 1024 * 1024 + 17)  # más de un bloque de copia
    origen.write_bytes(datos)
    nombres_al_renombrar = []
    real = temporal_local.os.rename

    def mirar(o, d):  # el renombre final: desde el parcial completo, en la misma carpeta
        nombres_al_renombrar.append((Path(o).name, Path(d).name, Path(o).read_bytes() == datos))
        return real(o, d)

    monkeypatch.setattr(temporal_local.os, "rename", mirar)
    temporal_local.publicar(origen, tmp_path / "res" / "a.pdf")
    assert nombres_al_renombrar[-1] == (".a.pdf.parcial", "a.pdf", True)
    assert (tmp_path / "res" / "a.pdf").read_bytes() == datos and not origen.exists()
    assert [r.name for r in (tmp_path / "res").iterdir()] == ["a.pdf"]


def test_publicar_si_la_copia_falla_no_deja_pdf_a_medias(tmp_path, monkeypatch):
    _otro_disco(monkeypatch)
    (tmp_path / "local").mkdir(), (tmp_path / "res").mkdir()
    origen = tmp_path / "local" / "a.pdf"
    origen.write_bytes(b"%PDF" + b"x" * 5000)

    def a_medias(a, b, *_):
        b.write(a.read(100))
        raise OSError(errno.ENOSPC, "No hay espacio en el disco")

    monkeypatch.setattr(temporal_local.shutil, "copyfileobj", a_medias)
    with pytest.raises(OSError):
        temporal_local.publicar(origen, tmp_path / "res" / "a.pdf")
    assert not any((tmp_path / "res").iterdir())  # ni el final ni el parcial
    assert origen.stat().st_size == 5004  # el PDF local se conserva (para «otro nombre»)


def test_componer_entre_discos_deja_en_resultados_solo_el_pdf(obra, monkeypatch):
    _otro_disco(monkeypatch)
    c = composicion(obra)
    foto = esperar(c, c.componer(texto(), "Obra")["tarea"]["id"])
    assert foto["estado"] == "terminada", foto
    assert [r.name for r in (obra / "resultados").iterdir()] == ["Obra.pdf"] and sin_restos(obra)
    with pymupdf.open(obra / "resultados" / "Obra.pdf") as doc:
        assert doc.page_count == foto["resultado"]["paginas"]


def test_si_falla_la_carpeta_temporal_se_borra(obra, monkeypatch):
    def roto(*args, **kw):
        Path(args[1]).write_bytes(b"a medias")
        raise RuntimeError("se cayó el motor")

    monkeypatch.setattr(ce, "componer_archivo_proyecto", roto)
    c = composicion(obra)
    foto = esperar(c, c.componer(texto(), "Obra")["tarea"]["id"])
    assert foto["estado"] == "fallida" and foto["error"]["codigo"] == "ERROR_INTERNO"
    assert (obra / "local").is_dir() and sin_restos(obra)


def test_los_restos_viejos_de_un_servidor_caido_se_borran(tmp_path):
    base = tmp_path / "temporal"
    viejo, reciente = base / "componer-c-1-abc", base / "componer-c-1-xyz"
    for d in (viejo, reciente):
        d.mkdir(parents=True)
        (d / "Obra.pdf").write_bytes(b"x")
    hace_dos_dias = time.time() - 2 * 24 * 3600
    os.utime(viejo, (hace_dos_dias, hace_dos_dias))
    (base / "otra_cosa").mkdir()
    os.utime(base / "otra_cosa", (hace_dos_dias, hace_dos_dias))
    temporal_local.limpiar_viejos(base)
    assert not viejo.exists() and reciente.is_dir() and (base / "otra_cosa").is_dir()


def test_la_carpeta_temporal_es_local():
    real = CARPETA_TEMPORAL_REAL()  # la de verdad (conftest la cambia en cada prueba)
    assert real.parts[-2:] == ("Componedor", "temporal")
    if os.environ.get("LOCALAPPDATA"):
        assert real.parent.parent == Path(os.environ["LOCALAPPDATA"])


# --- F2, etapa 1: lo que exporta la cola (trabajador simulado) se compone ------------------------

def test_lo_exportado_con_el_trabajador_simulado_se_compone_y_la_cache_no_reexporta(obra):
    """Lo que hace «Componer PDF» con un bloque pendiente: la cola de «Exportar todas» lo exporta con el
    trabajador (aquí, tests/trabajador_falso.py), el editor pone el paquete en el plano y se compone.
    Pedirlo otra vez sale de la caché, sin trabajador."""
    from conftest import ZONA_A1, comando_falso, dxf_falso
    from test_aplicacion_editor import esperar_tarea

    from componedor.aplicacion_editor import AplicacionEditor
    from componedor.configuracion import ConfigExportador

    ruta = dxf_falso(obra / "bloques" / "A.dxf", blocks=[], preparar_s=0.02,
                     modelo={"bounds": [0.0, 0.0, 4.0, 2.0], "textos": []})
    config = ConfigExportador(comando_falso(), obra / "trabajo", paquetes=obra / "paquetes",
                              para_borrar=obra / "_para_borrar")
    app = AplicacionEditor(obra / "editor" / "editor.html", ZONA_A1, config, elegir=lambda inicial: ruta,
                           carpeta_bloques=obra / "bloques", modelspace=False)

    def terminada(r):
        foto = esperar_tarea(app, r["tarea"]["id"])
        assert foto["estado"] == "terminada", foto["error"]
        return foto["resultado"]

    try:
        a = terminada(app.elegir_bloque())
        sha = a["catalogo"]["dxf"]["sha256"]
        pedir = dict(zona=a["zona"], escala=20, nombre=a["nombre"], sha256=sha, centro_mm=[300.0, 300.0])
        primero = terminada(app.exportar_zona(**pedir))
        assert terminada(app.exportar_zona(**pedir))["en_cache"] is True
    finally:
        app.cerrar()
    manifiesto = obra / "paquetes" / a["nombre"] / f"{primero['paquete']}.manifest.json"
    assert manifiesto.is_file()
    plano = texto([{"nombre": "Planta", "detalles": [{"id": "A", "posicion_mm": [100, 100],
                    "manifiesto": "../" + manifiesto.relative_to(obra).as_posix()}]}])
    c = composicion(obra)
    foto = esperar(c, c.componer(plano, "Obra")["tarea"]["id"])
    assert foto["estado"] == "terminada", foto
    assert foto["resultado"]["paginas"] == 1 and (obra / "resultados" / "Obra.pdf").is_file()


# --- el nombre del PDF de un plano sin guardar: la ruta completa cabe en 260 caracteres -----------

def test_largo_maximo_cuenta_la_carpeta_y_la_fecha_que_se_agrega(obra):
    c = composicion(obra)
    carpeta = len(str((obra / "resultados").resolve())) + 1
    assert c.largo_maximo() == min(120, 259 - carpeta - len("_AAAAMMDD-HHMMSS_99.pdf"))
    maximo = c.largo_maximo()
    assert c.revisar_nombre("Obra.pdf") == {"nombre": "Obra", "maximo": maximo}
    assert c.revisar_nombre("x" * maximo)["nombre"] == "x" * maximo
    for malo in ("", "   ", None, 3):
        with pytest.raises(ErrorAplicacion) as e:
            c.revisar_nombre(malo)
        assert e.value.estado_http == 400


def test_un_nombre_que_no_cabe_en_la_ruta_no_empieza(obra, monkeypatch):
    c = composicion(obra)
    monkeypatch.setattr(ComposicionEditor, "largo_maximo", lambda self, carpeta=None: 10)
    with pytest.raises(ErrorAplicacion) as e:
        c.revisar_nombre("Nombre_de_once")
    assert e.value.estado_http == 400 and "como mucho 10 caracteres" in e.value.mensaje
    assert "260" in e.value.mensaje
    with pytest.raises(ErrorAplicacion):  # tampoco al componer (y no queda nada en marcha)
        c.componer(texto(), "Nombre_de_once")
    assert c.revisar_nombre("Corto")["nombre"] == "Corto"
    assert esperar(c, c.componer(texto(), "Corto")["tarea"]["id"])["estado"] == "terminada"


def test_por_http_revisar_el_nombre(servidor):
    assert ruta_conocida("POST", "/api/componer/nombre") and not ruta_conocida("GET", "/api/componer/nombre")
    estado, r = pedido(servidor, "POST", "/api/componer/nombre", cuerpo=json.dumps({"nombre": "Vía 3.pdf"}).encode())
    assert estado == 200 and r["nombre"] == "Vía 3" and r["maximo"] > 0
    estado, r = pedido(servidor, "POST", "/api/componer/nombre", cuerpo=json.dumps({"nombre": " "}).encode())
    assert estado == 400 and "Escriba un nombre" in r["error"]
