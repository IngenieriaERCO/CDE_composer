"""Dónde dejar el PDF de «Componer PDF» (lado del servidor): otra carpeta de este equipo elegida en el cuadro de Windows
(solo viaja su id), nunca pisar, el aviso de OneDrive, guardar en resultados si la otra carpeta no deja, y el nombre
libre de un PDF solo en SharePoint. Carpetas y nombres inventados; SharePoint es el Graph falso.
"""

import json
import os
from pathlib import Path

import pytest
from graph_falso import DRIVE
from test_componer_editor import (  # noqa: F401
    composicion,
    esperar,
    lento,
    obra,
    servidor,
    sin_restos,
    texto,
)
from test_servidor import pedido
from test_subir_pdf_sharepoint import _editor, falso  # noqa: F401

import componedor.componer_editor as ce
from componedor import carpeta_sincronizada, destino_plano, dialogo_dxf, temporal_local
from componedor.aplicacion_editor import ErrorAplicacion
from componedor.servidor import ruta_conocida


@pytest.fixture
def otra(tmp_path):
    carpeta = tmp_path / "Entregas del cliente"
    carpeta.mkdir()
    return carpeta


# --- otra carpeta de este equipo -------------------------------------------------------------------

def test_compone_en_la_carpeta_elegida_y_no_en_resultados(obra, otra):  # noqa: F811
    vistas = []
    c = composicion(obra, elegir_carpeta=lambda inicial: vistas.append(inicial) or otra)
    r = c.cambiar_carpeta()["carpeta"]
    assert r == {"id": "k-1", "texto": str(otra.resolve()), "aviso": None}
    assert vistas == [obra / "resultados"]  # el cuadro abre en resultados
    foto = esperar(c, c.componer(texto(), "Obra", carpeta="k-1")["tarea"]["id"])
    assert foto["estado"] == "terminada", foto
    assert foto["resultado"]["carpeta"] == str(otra.resolve()) and foto["resultado"]["otra_carpeta"] is True
    assert [p.name for p in otra.iterdir()] == ["Obra.pdf"] and not (obra / "resultados").exists()
    assert sin_restos(obra)
    assert c.pdf_de(foto["id"]) == otra.resolve() / "Obra.pdf"
    # La misma carpeta otra vez: el mismo id, y el cuadro abre en ella.
    assert c.cambiar_carpeta("k-1")["carpeta"]["id"] == "k-1" and vistas[-1] == otra.resolve()


def test_en_otra_carpeta_tampoco_pisa(obra, otra, lento):  # noqa: F811
    lento[0].set()
    (otra / "Obra.pdf").write_bytes(b"ajeno")
    c = composicion(obra, elegir_carpeta=lambda inicial: otra)
    c.cambiar_carpeta()
    r = esperar(c, c.componer(texto(), "Obra", carpeta="k-1")["tarea"]["id"])["resultado"]
    assert (otra / "Obra.pdf").read_bytes() == b"ajeno"
    assert r["renombrado"] is True and r["archivo"].startswith("Obra_2") and len(list(otra.iterdir())) == 2


@pytest.mark.skipif(os.name != "nt", reason="os.rename solo se niega a pisar en Windows")
def test_un_pdf_que_aparece_un_instante_antes_no_se_pisa(obra, lento, monkeypatch):  # noqa: F811
    """Entre mirar si el nombre está libre y renombrar, otro programa guarda uno igual."""
    lento[0].set()
    real = temporal_local.publicar
    destinos = []

    def publicar(origen, final):
        if not destinos:
            Path(final).write_bytes(b"ajeno")
        destinos.append(Path(final).name)
        return real(origen, final)

    monkeypatch.setattr(temporal_local, "publicar", publicar)
    c = composicion(obra)
    r = esperar(c, c.componer(texto(), "Obra")["tarea"]["id"])
    assert r["estado"] == "terminada" and r["resultado"]["renombrado"] is True and len(destinos) == 2
    assert (obra / "resultados" / "Obra.pdf").read_bytes() == b"ajeno"
    assert (obra / "resultados" / r["resultado"]["archivo"]).is_file() and sin_restos(obra)


def test_si_la_otra_carpeta_no_deja_guardar_queda_en_resultados(obra, otra, lento, monkeypatch):  # noqa: F811
    lento[0].set()
    real = os.rename

    def sin_permiso(origen, destino):
        if Path(destino).parent == otra.resolve():
            raise PermissionError(13, "Acceso denegado")
        return real(origen, destino)

    monkeypatch.setattr(ce.os, "rename", sin_permiso)
    c = composicion(obra, elegir_carpeta=lambda inicial: otra)
    c.cambiar_carpeta()
    foto = esperar(c, c.componer(texto(), "Obra", carpeta="k-1")["tarea"]["id"])
    assert foto["error"]["codigo"] == "PDF_BLOQUEADO" and foto["error"]["otra_carpeta"] is True
    foto = c.renombrar(foto["id"], "Obra")  # en la misma carpeta sigue sin poder: no se pierde
    assert foto["estado"] == "fallida"
    foto = c.renombrar(foto["id"], "Obra", True)
    assert foto["estado"] == "terminada" and foto["resultado"]["otra_carpeta"] is False
    assert (obra / "resultados" / "Obra.pdf").is_file() and not any(otra.iterdir()) and sin_restos(obra)


def test_carpetas_que_no_valen(obra, otra):  # noqa: F811
    c = composicion(obra, elegir_carpeta=lambda inicial: otra)
    for malo in ("k-9", str(otra), 3, {"ruta": "x"}):  # una ruta no es un id
        with pytest.raises(ErrorAplicacion) as e:
            c.componer(texto(), "Obra", carpeta=malo)
        assert e.value.estado_http == 404
    c.cambiar_carpeta()
    otra.rmdir()
    with pytest.raises(ErrorAplicacion, match="elija otra"):
        c.componer(texto(), "Obra", carpeta="k-1")
    assert not otra.exists()  # la que eligió el usuario no se vuelve a crear


def test_el_cuadro_cancelado_o_con_resultados(obra):  # noqa: F811
    assert composicion(obra, elegir_carpeta=lambda i: None).cambiar_carpeta() == {"carpeta": None}
    (obra / "resultados").mkdir()
    r = composicion(obra, elegir_carpeta=lambda i: obra / "resultados").cambiar_carpeta()["carpeta"]
    assert r["id"] is None  # es la de siempre

    def falla(inicial):
        raise ValueError("No se pudo abrir el cuadro")
    with pytest.raises(ErrorAplicacion) as e:
        composicion(obra, elegir_carpeta=falla).cambiar_carpeta()
    assert e.value.estado_http == 400


def test_un_solo_cuadro_a_la_vez(obra):  # noqa: F811
    c = composicion(obra)

    def mientras(inicial):
        with pytest.raises(ErrorAplicacion) as e:
            c.cambiar_carpeta()
        assert e.value.estado_http == 409
    c._elegir_carpeta = mientras
    assert c.cambiar_carpeta() == {"carpeta": None}


def test_el_largo_del_nombre_cuenta_la_carpeta_elegida(obra, otra):  # noqa: F811
    c = composicion(obra, elegir_carpeta=lambda inicial: otra)
    c.cambiar_carpeta()
    largo = len(str(otra.resolve())) + 1
    assert c.revisar_nombre("Obra", "k-1")["maximo"] == min(120, 259 - largo - len("_AAAAMMDD-HHMMSS_99.pdf"))


def test_por_http_las_carpetas(servidor, otra):  # noqa: F811
    assert ruta_conocida("GET", "/api/componer/resultados") and not ruta_conocida("POST", "/api/componer/resultados")
    assert ruta_conocida("POST", "/api/componer/carpeta") and not ruta_conocida("GET", "/api/componer/carpeta")
    estado, r = pedido(servidor, "GET", "/api/componer/resultados")
    assert estado == 200 and r["id"] is None and r["texto"].endswith("resultados")
    servidor.app.componer._elegir_carpeta = lambda inicial: otra
    estado, r = pedido(servidor, "POST", "/api/componer/carpeta", cuerpo=json.dumps({"actual": None}).encode())
    assert estado == 200 and r["carpeta"]["id"] == "k-1"
    estado, r = pedido(servidor, "POST", "/api/componer/nombre",
                       cuerpo=json.dumps({"nombre": "Obra", "carpeta": "k-1"}).encode())
    assert estado == 200 and r["nombre"] == "Obra"
    estado, r = pedido(servidor, "POST", "/api/componer",
                       cuerpo=json.dumps({"plano": texto(), "nombre": "Obra", "carpeta": str(otra)}).encode())
    assert estado == 404  # nunca una ruta del navegador


# --- el cuadro de Windows (sin abrirlo) --------------------------------------------------------------

def test_elegir_carpeta_valida_lo_elegido(monkeypatch, tmp_path):
    comandos = []

    def abrir(ruta):
        def run(comando, **kw):
            comandos.append(comando)
            return type("R", (), {"returncode": 0, "stderr": b"",
                                  "stdout": json.dumps({"ruta": ruta}).encode("utf-8")})()
        monkeypatch.setattr(dialogo_dxf.subprocess, "run", run)

    abrir(str(tmp_path))
    assert dialogo_dxf.elegir_carpeta(tmp_path) == tmp_path.resolve()
    assert comandos[0][1:5] == ["-m", "componedor.dialogo_dxf", "--tipo", "carpeta"]
    abrir(None)
    assert dialogo_dxf.elegir_carpeta() is None
    abrir(str(tmp_path / "no_existe"))
    with pytest.raises(ValueError, match="No existe la carpeta"):
        dialogo_dxf.elegir_carpeta()


# --- ¿sincronizada con OneDrive? ----------------------------------------------------------------------

def test_aviso_si_la_carpeta_esta_sincronizada(obra, otra, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(carpeta_sincronizada, "_del_registro", lambda: [str(otra)])
    for v in carpeta_sincronizada.VARIABLES:
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("OneDrive", str(tmp_path / "Nube"))
    assert carpeta_sincronizada.sincronizada(otra) and carpeta_sincronizada.sincronizada(otra / "planos")
    assert carpeta_sincronizada.sincronizada(str(tmp_path / "Nube" / "x").upper()) is (os.name == "nt")
    assert not carpeta_sincronizada.sincronizada(tmp_path / "Nube2")  # mismo comienzo, otra carpeta
    c = composicion(obra, elegir_carpeta=lambda inicial: otra)
    assert "sincronizada con OneDrive" in c.cambiar_carpeta()["carpeta"]["aviso"]
    assert c.carpeta_por_defecto()["aviso"] is None


def test_sin_registro_ni_variables_no_avisa(monkeypatch, tmp_path):
    for v in carpeta_sincronizada.VARIABLES:
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setattr(carpeta_sincronizada, "winreg", None)
    assert carpeta_sincronizada.raices() == [] and not carpeta_sincronizada.sincronizada(tmp_path)


# --- SharePoint: el nombre libre de un PDF solo --------------------------------------------------------

def test_siguiente_nombre_libre_de_un_pdf():
    existentes = ["Obra.pdf", "OBRA_v2.PDF", "Obra_v3.json"]
    assert destino_plano.siguiente_libre("Obra.pdf", existentes) == "Obra_v3.pdf"
    assert destino_plano.siguiente_libre("Obra_v2.pdf", existentes) == "Obra_v3.pdf"
    assert destino_plano.siguiente_libre("Obra.json", existentes) == "Obra_v2.json"  # como siempre


def test_nombre_libre_de_un_pdf_en_sharepoint(falso, tmp_path):  # noqa: F811
    falso.agregar_archivo("p1", "Obra.pdf", falso.entregables, b"x")
    e = _editor(tmp_path)
    assert e.nombre_libre(DRIVE, falso.entregables, "Obra.pdf") == {"nombre": "Obra_v2.pdf"}
