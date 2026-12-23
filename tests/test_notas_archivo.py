"""«Cargar notas de un archivo» (v0.0.2, lote A): codificaciones, lo que no es texto, el cuadro de este equipo, HTTP y
SharePoint. Graph falso local; notas inventadas."""

import json
import threading

import pytest
from conftest import ZONA_A1
from graph_falso import DRIVE, proyecto_sintetico
from test_imagen_sharepoint import _editor, _terminar, falso  # noqa: F401 (fixture)
from test_servidor import HTML, pedido

from componedor import dialogo_dxf, notas_archivo
from componedor.aplicacion_editor import AplicacionEditor
from componedor.notas import leer_archivo_notas
from componedor.notas_editor import ErrorNotas, NotasEditor
from componedor.servidor import ServidorEditor
from componedor.sharepoint_editor import ErrorSharePoint

TEXTO = "# Comentario\r\nEL DISEÑO ES SINTÉTICO.\r\n\r\nTUBERÍAS:\r\n- DE CONCRETO.\r\n  - DE «PVC».\r\n3. CON NÚMERO.\r\n"
NOTAS = [{"texto": "EL DISEÑO ES SINTÉTICO.", "vinetas": []},
         {"texto": "TUBERÍAS:", "vinetas": ["DE CONCRETO.", "DE «PVC»."]}, {"texto": "CON NÚMERO.", "vinetas": []}]


def _txt(tmp_path, datos, nombre="notas.txt"):
    ruta = tmp_path / nombre
    ruta.write_bytes(datos)
    return ruta


@pytest.mark.parametrize("datos, con_aviso", [
    (TEXTO.encode("utf-8"), False), (TEXTO.encode("utf-8-sig"), False), (TEXTO.encode("utf-16"), False),
    (b"\xfe\xff" + TEXTO.encode("utf-16-be"), False), (TEXTO.encode("cp1252"), True)])
def test_codificaciones(tmp_path, datos, con_aviso):
    r = notas_archivo.leer(_txt(tmp_path, datos))
    assert r["nombre"] == "notas.txt" and r["notas"] == NOTAS
    assert any("ANSI (Windows-1252)" in a for a in r["avisos"]) is con_aviso
    assert any("su propio número «3.»" in a for a in r["avisos"])
    assert str(tmp_path) not in json.dumps(r)


@pytest.mark.parametrize("datos", [
    b"NOTA\x00 CON NULO", b"\x89PNG\r\n\x1a\n\x00\x00", "NOTA".encode("utf-16-le"), b"NOTA \x07", b"NOTA \x81 ANSI",
    b"\xff\xfeN", "NOTA\x00".encode("utf-16"), "NOTA".encode("utf-32")])
def test_lo_que_no_es_texto_se_rechaza(tmp_path, datos):
    with pytest.raises(ValueError, match="no es un archivo de texto"):
        notas_archivo.leer(_txt(tmp_path, datos))


def test_limite_extension_vacio_y_vineta_suelta(tmp_path):
    justo = b"A" * notas_archivo.MAXIMO_BYTES
    assert len(notas_archivo.leer(_txt(tmp_path, justo))["notas"]) == 1
    with pytest.raises(ValueError, match="el máximo para un archivo de notas es 1 MB"):
        notas_archivo.leer(_txt(tmp_path, justo + b"A"))
    with pytest.raises(ValueError, match="no es un archivo .txt"):
        notas_archivo.leer(_txt(tmp_path, b"NOTA", "notas.csv"))
    with pytest.raises(ValueError, match="no tiene notas") as e:
        notas_archivo.leer(_txt(tmp_path, b"# solo\n\n"))
    assert str(tmp_path) not in str(e.value)
    with pytest.raises(ValueError, match="No se pudo leer «no.txt»") as e:
        notas_archivo.leer(tmp_path / "no.txt")
    assert str(tmp_path) not in str(e.value)
    r = notas_archivo.leer(_txt(tmp_path, b"- SUELTA\nNOTA"))  # se dice, y las demás sirven
    assert [n["texto"] for n in r["notas"]] == ["NOTA"] and "es una viñeta" in r["avisos"][0]


def test_el_catalogo_y_archivos_siguen_solo_en_utf8(tmp_path):
    notas, _, problemas = leer_archivo_notas(_txt(tmp_path, TEXTO.encode("cp1252")))
    assert notas == [] and "no está en UTF-8" in problemas[0]
    ruta = _txt(tmp_path, b"# nada")
    assert f"el archivo '{ruta}' no tiene notas" in leer_archivo_notas(ruta)[2][0]


def test_elegir_en_este_equipo(tmp_path):
    ruta, iniciales = _txt(tmp_path, TEXTO.encode()), []
    editor = NotasEditor(lambda inicial: iniciales.append(inicial) or ruta)
    assert editor.elegir()["cargadas"]["notas"] == NOTAS
    editor.elegir()
    assert iniciales == [None, tmp_path]  # la segunda vez, en la última carpeta
    assert NotasEditor(lambda inicial: None).elegir() == {"cargadas": None}
    with pytest.raises(ErrorNotas) as e:
        NotasEditor(lambda inicial: tmp_path / "x.csv").elegir()
    assert e.value.estado_http == 400


def test_un_solo_cuadro_a_la_vez(tmp_path):
    abierto, soltar = threading.Event(), threading.Event()
    editor = NotasEditor(lambda inicial: abierto.set() or soltar.wait(10) and None)
    hilo = threading.Thread(target=editor.elegir)
    hilo.start()
    assert abierto.wait(10)
    with pytest.raises(ErrorNotas) as e:
        editor.elegir()
    soltar.set()
    hilo.join(10)
    assert e.value.estado_http == 409


def test_el_cuadro_pide_un_txt(monkeypatch, tmp_path):
    comandos = []

    def run(argv, **k):
        comandos.append(argv)
        return dialogo_dxf.subprocess.CompletedProcess(argv, 0, json.dumps({"ruta": str(tmp_path / "a.txt")}).encode(), b"")

    monkeypatch.setattr(dialogo_dxf.subprocess, "run", run)
    assert dialogo_dxf.elegir_notas(tmp_path) == tmp_path / "a.txt"
    assert comandos[0][3:5] == ["--tipo", "notas"]
    assert dialogo_dxf.TIPOS["notas"][1][0] == ("Archivos de texto", "*.txt")


@pytest.fixture
def app(tmp_path):
    (tmp_path / "ed").mkdir()
    (tmp_path / "ed" / "editor.html").write_text(HTML, encoding="utf-8")
    ruta = _txt(tmp_path, TEXTO.encode())
    a = AplicacionEditor(tmp_path / "ed" / "editor.html", ZONA_A1, None, sharepoint=_editor(tmp_path),
                         elegir_notas=lambda inicial: ruta)
    yield a
    a.cerrar()


def test_por_http_sin_rutas(app, tmp_path):
    s = ServidorEditor(app)
    s.iniciar()
    try:
        # Aunque alguien mande una ruta, no se usa: solo cuenta lo elegido en el cuadro.
        estado, r = pedido(s, "POST", "/api/notas/elegir", cuerpo=json.dumps({"archivo": "C:/otro.txt"}).encode())
        assert estado == 200 and r["cargadas"]["notas"] == NOTAS and set(r["cargadas"]) == {"nombre", "notas", "avisos"}
        assert tmp_path.name not in json.dumps(r)
        assert pedido(s, "POST", "/api/notas/elegir", token=False)[0] == 403
    finally:
        s.detener()


@pytest.fixture
def carpeta_sp(falso):  # noqa: F811
    proyecto_sintetico(falso)
    raiz = next(i.id for i in falso.items.values() if i.nombre == "Proyecto Sintético")
    return falso.agregar_carpeta("i_notas", "04_Notas", raiz)


def test_desde_sharepoint_solo_texto_y_recuerda_la_carpeta(app, falso, carpeta_sp):  # noqa: F811
    falso.agregar_archivo("i_txt", "generales.txt", "i_notas", TEXTO.encode("cp1252"))
    tarea = _terminar(app.sharepoint, app.traer_de_sharepoint(DRIVE, "i_txt", "notas")["descarga"])
    assert tarea["estado"] == "terminada", tarea
    r = tarea["resultado"]
    assert r["nombre"] == "generales.txt" and r["notas"] == NOTAS and "ANSI" in r["avisos"][0]
    assert set(r) == {"nombre", "notas", "avisos"}  # ni «sp:», ni ids, ni rutas
    assert app.sharepoint.inicio("notas")["camino"][-1]["item"] == "i_notas"
    assert app.sharepoint.inicio("imagen")["camino"] == []


def test_desde_sharepoint_lo_que_no_sirve(app, falso, carpeta_sp, monkeypatch):  # noqa: F811
    falso.agregar_archivo("i_malo", "malo.txt", "i_notas", b"\x00\x01\x02")
    falso.agregar_archivo("i_csv", "notas.csv", "i_notas", b"NOTA")
    tarea = _terminar(app.sharepoint, app.traer_de_sharepoint(DRIVE, "i_malo", "notas")["descarga"])
    assert tarea["estado"] == "fallida" and "«malo.txt» no es un archivo de texto" in tarea["error"]
    with pytest.raises(ErrorSharePoint) as e:
        app.traer_de_sharepoint(DRIVE, "i_csv", "notas")
    assert e.value.estado_http == 400
    antes = dict(falso.descargas)
    falso.agregar_archivo("i_grande", "grande.txt", "i_notas", b"A" * (notas_archivo.MAXIMO_BYTES + 1))
    with pytest.raises(ErrorSharePoint, match="es 1 MB") as e:
        app.traer_de_sharepoint(DRIVE, "i_grande", "notas")
    assert e.value.estado_http == 413 and falso.descargas == antes  # sin bajarlo
