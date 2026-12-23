"""Las copias de la imagen de localización: el editor («Componer PDF» y «capturar símbolo») no deja
ninguna en editor/, tampoco si falla o se cancela, y dos hojas con imágenes distintas de la misma
extensión no se pisan la copia. Todo con imágenes y planos inventados."""

import json
import shutil
import threading

import pymupdf
import pytest
from conftest import (
    ARIAL,
    crear_paquete_real,
    crear_plantilla_sintetica,
    escribir_formato,
    requiere_arial,
    rotulo_a1,
)
from test_componer_editor import composicion, esperar
from test_localizacion import CAMPO, png, valor

import componedor.componer_editor as ce
from componedor import temporal_local
from componedor.cli import main
from componedor.componer_proyecto import ProyectoNoComponible, componer_archivo_proyecto
from componedor.localizacion import LocalizacionInvalida, preparar
from componedor.simbolo_hoja import armar_hoja, plano_de_texto

A, B = "a.png", "b.png"


@pytest.fixture
def obra(tmp_path, monkeypatch):
    escribir_formato(tmp_path / "formato.json", plantilla=crear_plantilla_sintetica(tmp_path / "rotulo.pdf"),
                     rotulo=rotulo_a1(fuente={"archivo": str(ARIAL)}))
    crear_paquete_real(tmp_path / "input", "a", sin_fondo=True)
    (tmp_path / "editor").mkdir()
    png(tmp_path / "qgis" / A, 900, 600)
    png(tmp_path / "qgis" / B, 700, 500)
    monkeypatch.setattr(temporal_local, "carpeta_temporal", lambda: tmp_path / "local")
    return tmp_path


def _hoja(nombre, imagen):
    return {"nombre": nombre, "detalles": [{"id": "a", "manifiesto": "../input/a.manifest.json",
                                            "posicion_mm": [40, 300]}],
            "rotulo": {"localizacion_imagen": imagen, "localizacion_escala": "1:5000"}}


def _texto(obra, *imagenes) -> str:
    """Un proyecto con una hoja por imagen (None: una que no existe)."""
    valores = [valor(obra / "qgis" / i, obra / "editor") if i else {"archivo": "no_esta.png", "bytes": 1}
               for i in imagenes]
    return json.dumps({"version": 8, "formato": "../formato.json",
                       "hojas": [_hoja(f"H{n}", v) for n, v in enumerate(valores, start=1)]})


def _en_editor(obra) -> list[str]:
    return sorted(r.name for r in (obra / "editor").iterdir())


# --- el editor no deja copias --------------------------------------------------------------------

@requiere_arial
@pytest.mark.parametrize("hoja", [None, 1])
def test_componer_pdf_no_deja_copias_en_editor(obra, hoja):
    c = composicion(obra)
    foto = esperar(c, c.componer(_texto(obra, A, B), "Obra", hoja)["tarea"]["id"])
    assert foto["estado"] == "terminada", foto["error"]
    assert _en_editor(obra) == []


@requiere_arial
def test_un_plano_viejo_de_una_hoja_tampoco(obra):
    hoja = _hoja("", valor(obra / "qgis" / A, obra / "editor"))
    del hoja["nombre"]
    c = composicion(obra)
    foto = esperar(c, c.componer(json.dumps({"version": 2, "formato": "../formato.json", **hoja}),
                                 "Viejo")["tarea"]["id"])
    assert foto["estado"] == "terminada", foto["error"]
    assert _en_editor(obra) == []


@requiere_arial
def test_si_falla_no_deja_copias_y_el_error_no_nombra_el_temporal(obra):
    c = composicion(obra)  # la hoja 1 se compone y la 2 falla
    foto = esperar(c, c.componer(_texto(obra, A, None), "Obra")["tarea"]["id"])
    assert foto["estado"] == "fallida" and "no_esta.png" in foto["error"]["mensaje"]
    assert "una copia" not in foto["error"]["mensaje"] and ".componiendo-" not in foto["error"]["mensaje"]
    assert _en_editor(obra) == []


@requiere_arial
def test_si_se_cancela_no_deja_copias(obra, monkeypatch):
    empezo, soltar = threading.Event(), threading.Event()
    real = ce.componer_archivo_proyecto

    def lento(*args, **kw):
        empezo.set()
        assert soltar.wait(30)
        return real(*args, **kw)  # compone de verdad: es lo que dejaba la copia

    monkeypatch.setattr(ce, "componer_archivo_proyecto", lento)
    c = composicion(obra)
    tarea = c.componer(_texto(obra, A, B), "Obra")["tarea"]["id"]
    assert empezo.wait(10)
    c.cancelar(tarea)
    soltar.set()
    assert esperar(c, tarea)["estado"] == "cancelada"
    assert _en_editor(obra) == []


@requiere_arial
def test_capturar_un_simbolo_no_deja_copias(obra):
    plano = plano_de_texto(_texto(obra, A), 0, obra / "editor")
    (obra / "trabajo").mkdir()
    armar_hoja(plano, obra / "trabajo")
    assert _en_editor(obra) == []


# --- dos hojas con imágenes distintas (Componer.bat) ----------------------------------------------

@requiere_arial
def test_dos_hojas_con_imagenes_distintas_no_se_pisan_la_copia(obra):
    texto = _texto(obra, A, B)
    ruta = obra / "editor" / "Obra.json"
    ruta.write_text(texto, encoding="utf-8")
    originales = {(obra / "qgis" / n).read_bytes() for n in (A, B)}
    componer_archivo_proyecto(ruta, obra / "uno.pdf")
    copias = list((obra / "editor").glob("Obra_localizacion*.png"))
    assert len(copias) == 2 and {r.read_bytes() for r in copias} == originales
    # Sin los originales y con las hojas en otro orden: cada una encuentra la suya.
    datos = json.loads(texto)
    datos["hojas"].reverse()
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    shutil.rmtree(obra / "qgis")
    r = componer_archivo_proyecto(ruta, obra / "dos.pdf")
    assert [h.resultado.localizacion.px_original for h in r.hojas] == [(700, 500), (900, 600)]
    assert all(h.resultado.localizacion.origen == "copia" for h in r.hojas)


@requiere_arial
def test_la_misma_imagen_en_dos_hojas_es_una_sola_copia_con_el_nombre_de_siempre(obra):
    ruta = obra / "editor" / "Obra.json"
    ruta.write_text(_texto(obra, A, A), encoding="utf-8")
    componer_archivo_proyecto(ruta, obra / "uno.pdf")
    assert _en_editor(obra) == ["Obra.json", "Obra_localizacion.png"]


@requiere_arial
def test_sin_original_ni_copia_dice_que_copia_falta(obra):
    ruta = obra / "editor" / "Obra.json"
    ruta.write_text(_texto(obra, A, None), encoding="utf-8")
    with pytest.raises(ProyectoNoComponible, match=r"no hay una copia «Obra_localizacion_[0-9a-f]{8}\.png»"):
        componer_archivo_proyecto(ruta, obra / "uno.pdf")


def test_la_copia_de_antes_sirve_al_agregar_otra_imagen_y_no_se_confunde(tmp_path):
    """Una copia con el nombre común (de cuando había una imagen) vale para SU imagen; para otra del
    mismo tamaño en bytes, no."""
    plano = tmp_path / "Obra.json"
    a = png(tmp_path / A, 900, 600)
    va = valor(a, tmp_path)
    vb = {"archivo": B, "bytes": va["bytes"], "modificado": "2001-01-01T00:00:00"}
    preparar(CAMPO, va, plano, False)  # deja Obra_localizacion.png
    a.unlink()
    r = preparar(CAMPO, va, plano, False, otros=[va, vb])
    assert r.origen == "copia" and r.archivo.name == "Obra_localizacion.png"
    with pytest.raises(LocalizacionInvalida, match="no se encontró"):
        preparar(CAMPO, vb, plano, False, otros=[va, vb])


def test_la_copia_propia_sirve_al_volver_a_una_sola_imagen(tmp_path):
    plano = tmp_path / "Obra.json"
    a, b = png(tmp_path / A, 900, 600), png(tmp_path / B, 700, 500)
    va, vb = valor(a, tmp_path), valor(b, tmp_path)
    preparar(CAMPO, va, plano, False, otros=[va, vb])
    a.unlink()
    assert preparar(CAMPO, va, plano, False, otros=[va]).origen == "copia"


def test_un_plano_temporal_sin_nombre_no_deja_ni_usa_copias(tmp_path):
    plano = tmp_path / "Obra.json"
    a = png(tmp_path / A, 900, 600)
    va = valor(a, tmp_path)
    assert preparar(CAMPO, va, plano, False, copias_de=()).copia is None
    assert not list(tmp_path.glob("*_localizacion*"))
    preparar(CAMPO, va, plano, False)
    a.unlink()
    with pytest.raises(LocalizacionInvalida) as e:
        preparar(CAMPO, va, plano, False, copias_de=())
    assert "una copia" not in str(e.value) and "Vuelva a cargarla" in str(e.value)


# --- el original movido: el botón hace lo mismo que Componer.bat ------------------------------------

def _guardar(obra, texto, carpeta="editor"):
    ruta = obra / carpeta / "Obra.json"
    ruta.parent.mkdir(exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")
    return ruta


def _boton(obra, texto, archivo="Obra.json", hoja=None) -> dict:
    """«Componer PDF»; el nombre del PDF no es el del plano."""
    c = composicion(obra)
    return esperar(c, c.componer(texto, "Entrega 1", hoja, archivo=archivo)["tarea"]["id"])


def _tamanos(pdf) -> list[set]:
    """Los tamaños en píxeles de las imágenes de cada página."""
    with pymupdf.open(pdf) as doc:
        return [{(i[2], i[3]) for i in page.get_images(full=True)} for page in doc]


@requiere_arial
@pytest.mark.parametrize("carpeta", ["editor", "planos"])
def test_original_movido_el_boton_y_el_bat_usan_la_copia_y_avisan(obra, carpeta, capsys):
    texto = _texto(obra, A)
    ruta = _guardar(obra, texto, carpeta)
    assert main(["componer", str(ruta), "--salida", str(obra / "uno.pdf")]) == 0  # deja la copia
    shutil.rmtree(obra / "qgis")
    antes = _en_editor(obra)
    capsys.readouterr()
    assert main(["componer", str(ruta), "--salida", str(obra / "dos.pdf")]) == 0
    aviso = "se usó la copia «Obra_localizacion.png»"
    salida = capsys.readouterr().out
    assert aviso in salida[salida.index("Advertencias ("):]
    foto = _boton(obra, texto)
    assert foto["estado"] == "terminada", foto["error"]
    assert any(aviso in a["texto"] and a["hoja"] == 0 for a in foto["resultado"]["avisos"])
    assert (900, 600) in _tamanos(foto["resultado"]["pdf"])[0]
    assert _en_editor(obra) == antes  # el botón no deja nada


@requiere_arial
@pytest.mark.parametrize("hoja", [None, 0, 1])
def test_con_dos_imagenes_el_boton_toma_la_copia_de_cada_hoja(obra, hoja):
    texto = _texto(obra, A, B)
    componer_archivo_proyecto(_guardar(obra, texto), obra / "uno.pdf")
    shutil.rmtree(obra / "qgis")
    foto = _boton(obra, texto, hoja=hoja)
    assert foto["estado"] == "terminada", foto["error"]
    paginas, tamanos = _tamanos(foto["resultado"]["pdf"]), [(900, 600), (700, 500)]
    esperados = tamanos if hoja is None else [tamanos[hoja]]
    assert [t & set(tamanos) for t in paginas] == [{t} for t in esperados]


@requiere_arial
def test_la_copia_de_siempre_que_quedo_con_la_otra_imagen_no_se_usa(obra):
    """Un plano compuesto antes del arreglo: las dos hojas escribían Obra_localizacion.png y quedó la
    de la última (B). A la hoja 1 (A) no le sirve: se pide recargarla, nunca sale la de B."""
    texto = _texto(obra, A, B)
    ruta = _guardar(obra, texto)
    shutil.copy2(obra / "qgis" / B, obra / "editor" / "Obra_localizacion.png")
    shutil.rmtree(obra / "qgis")
    with pytest.raises(ProyectoNoComponible) as e:
        componer_archivo_proyecto(ruta, obra / "uno.pdf")
    mensaje = _boton(obra, texto)["error"]["mensaje"]
    for m in (str(e.value), mensaje):
        assert "Hoja 1 de 2" in m and "a.png" in m and "Vuelva a cargarla" in m
        assert "Hoja 2 de 2" not in m  # la hoja 2 sí encuentra la suya
    foto = _boton(obra, texto, hoja=1)
    assert foto["estado"] == "terminada", foto["error"]
    assert (700, 500) in _tamanos(foto["resultado"]["pdf"])[0]


@requiere_arial
@pytest.mark.parametrize("archivo", [None, "../Obra.json"])
def test_sin_un_nombre_de_plano_valido_no_se_busca_copia_y_compone_igual(obra, archivo):
    texto = _texto(obra, A)
    componer_archivo_proyecto(_guardar(obra, texto), obra / "uno.pdf")
    assert _boton(obra, texto, archivo=archivo)["estado"] == "terminada"
    shutil.rmtree(obra / "qgis")
    foto = _boton(obra, texto, archivo=archivo)
    assert foto["estado"] == "fallida" and "Vuelva a cargarla" in foto["error"]["mensaje"]
