"""`componer` con rótulo, etiquetas de escala y rosa movible (subfase 4.1).

Plantilla sintética con una «rosa» (cuadro, diagonal y la letra N) en X 612..652, Y 51..91,
la sección "rotulo" de A1_ERCO.json (campos medidos del rótulo v2) y Arial. Paquete sintético:
página 260 x 120 mm, dibujo X +37,3..+237,3, Y +21,3..+101,3, escala 1:50.
"""

import json

import pymupdf
import pytest

from componedor.cli import main
from componedor.componer import PlanoNoComponible, componer_plano
from componedor.plano import leer_plano
from componedor.transformaciones import rect_papel_a_pdf
from conftest import (
    ARIAL,
    crear_paquete_real,
    crear_plantilla_sintetica,
    escribir_formato,
    requiere_arial,
    rotulo_a1,
)

pytestmark = requiere_arial
ROSA = (612.0, 51.0, 652.0, 91.0)


@pytest.fixture
def entorno(tmp_path):
    plantilla = crear_plantilla_sintetica(tmp_path / "rotulo.pdf", elementos_mm=[ROSA],
                                          letra_en_elementos="N")
    escribir_formato(tmp_path / "formato.json", plantilla=plantilla,
                     elementos_plantilla=[{"nombre": "rosa_vientos", "rect_mm": list(ROSA)}],
                     rotulo=rotulo_a1(fuente={"archivo": str(ARIAL)}))
    crear_paquete_real(tmp_path / "input", "a")  # con fondo blanco (paquete antiguo)
    crear_paquete_real(tmp_path / "input", "s", sin_fondo=True)
    return tmp_path


def _plano(carpeta, detalles, version=2, **extra):
    datos = {"version": version, "formato": "formato.json", "detalles": [
        {"id": i, "manifiesto": f"input/{p}.manifest.json", "posicion_mm": list(pos), **op}
        for i, p, pos, *resto in detalles for op in [resto[0] if resto else {}]], **extra}
    ruta = carpeta / "plano.json"
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    return leer_plano(ruta)


def _texto_pdf(ruta):
    with pymupdf.open(ruta) as doc:
        return doc[0].get_text()


def _trazos_en(ruta, rect_mm):
    caja = rect_papel_a_pdf((rect_mm[0] - 1, rect_mm[1] - 1, rect_mm[2] + 1, rect_mm[3] + 1), 594.0)
    with pymupdf.open(ruta) as doc:
        return sum(caja.contains(d["rect"]) for d in doc[0].get_drawings())


ROTULO = {
    "titulo": "PLANTA GENERAL Y PERFIL",
    "este": "4.876.543,21", "norte": "2.012.345,67",
    "revisiones": [{"ver": "A", "fecha": "2026-10-20", "descripcion": "REVISIÓN INTERNA"},
                   {"ver": "0", "fecha": "2026-11-06", "descripcion": "EMISIÓN"}],
    "firmas": {"dibujo": {"nombre": "LÍBER Á. PEÑÓN", "fecha": "2026-11-06"}},
    "hoja": 1, "de": 2, "no_plano": "ERCO-PSF-CIV-PL-0001",
}


def test_rotulo_completo_y_etiquetas(entorno):
    plano = _plano(entorno, [("d1", "a", (40, 300)), ("d2", "s", (40, 100))], rotulo=ROTULO)
    r = componer_plano(plano, entorno / "p.pdf")
    assert r.advertencias == []
    assert r.rotulo["escala"] == "1:50" and r.rotulo["rev"] == "0"  # 0 = emisión final
    texto = _texto_pdf(entorno / "p.pdf")
    for esperado in ["PLANTA GENERAL Y PERFIL", "4.876.543,21", "REVISIÓN INTERNA", "EMISIÓN",
                     "LÍBER Á. PEÑÓN", "ERCO-PSF-CIV-PL-0001", "DEFINIR", "1:50", "ESC: 1:50"]:
        assert esperado in texto, esperado
    assert texto.count("ESC: 1:50") == 2 and r.etiquetas == ["d1", "d2"]
    assert not list(entorno.glob(".*.componiendo.pdf"))


def test_rev_es_la_de_mayor_orden(entorno):
    rotulo = dict(ROTULO, revisiones=[{"ver": "B", "fecha": "1"}, {"ver": "0", "fecha": "2"},
                                      {"ver": "A", "fecha": "3"}])
    r = componer_plano(_plano(entorno, [("d1", "a", (40, 300))], rotulo=rotulo), entorno / "p.pdf")
    assert r.rotulo["rev"] == "0"  # 0 + A + B: manda la emisión final


def test_rev_sin_emision_final_es_la_mayor_letra(entorno):
    rotulo = dict(ROTULO, revisiones=[{"ver": "B", "fecha": "1"}, {"ver": "A", "fecha": "2"}])
    r = componer_plano(_plano(entorno, [("d1", "a", (40, 300))], rotulo=rotulo), entorno / "p.pdf")
    assert r.rotulo["rev"] == "B"


def test_rev_sin_revisiones_queda_vacia(entorno):
    rotulo = {k: v for k, v in ROTULO.items() if k != "revisiones"}
    r = componer_plano(_plano(entorno, [("d1", "a", (40, 300))], rotulo=rotulo), entorno / "p.pdf")
    assert r.rotulo["rev"] == ""


def test_plano_version_1_lleva_defectos_calculados_y_etiquetas(entorno):
    r = componer_plano(_plano(entorno, [("d1", "a", (40, 300))], version=1), entorno / "p.pdf")
    assert r.rotulo["localizacion_escala"] == "DEFINIR" and r.rotulo["escala"] == "1:50"
    assert r.rotulo["rev"] == "" and r.etiquetas == ["d1"]
    assert r.rosa is not None and r.rosa.destino == ROSA  # en su sitio


def test_texto_que_no_cabe_error_claro_y_sin_pdf(entorno):
    rotulo = dict(ROTULO, no_plano="ERCO-PSF-CIV-PL-0001-" * 8)
    with pytest.raises(PlanoNoComponible) as e:
        componer_plano(_plano(entorno, [("d1", "a", (40, 300))], rotulo=rotulo), entorno / "p.pdf")
    mensaje = str(e.value)
    assert mensaje.startswith("No se compone el plano. El rótulo tiene 1 problema:\n- campo "
                              "'no_plano': «ERCO-PSF-CIV-PL-0001-ERCO")
    assert "y la celda permite 114.9 mm (altura 2.5 mm)" in mensaje
    assert not (entorno / "p.pdf").exists() and not list(entorno.glob(".*.componiendo.pdf"))


def test_cada_texto_dentro_de_su_celda_en_el_pdf(entorno, monkeypatch):
    # Con las celdas reales, todo pasa; si la celda esperada de 'no_plano' termina 0,3 mm
    # antes del final de su texto, la verificación del PDF guardado lo detecta: error claro
    # y no queda PDF (ni temporal).
    from dataclasses import replace

    from componedor import componer as modulo
    plano = _plano(entorno, [("d1", "a", (40, 300))], rotulo=ROTULO)
    r = componer_plano(plano, entorno / "ok.pdf")
    assert r.rotulo["no_plano"] == "ERCO-PSF-CIV-PL-0001"

    original = modulo.preparar_rotulo

    def con_celda_corta(*args, **kwargs):
        preparado = original(*args, **kwargs)
        preparado.textos = [
            replace(t, celda_mm=(t.celda_mm[0], t.celda_mm[1],
                                 t.lineas[0].base_mm[0] + t.lineas[0].ancho_mm - 0.3,
                                 t.celda_mm[3])) if t.ruta == "no_plano" else t
            for t in preparado.textos]
        return preparado

    monkeypatch.setattr(modulo, "preparar_rotulo", con_celda_corta)
    with pytest.raises(PlanoNoComponible) as e:
        componer_plano(plano, entorno / "p.pdf")
    mensaje = str(e.value)
    assert mensaje.startswith("La verificación del PDF compuesto falló; no se generó el plano:")
    assert "- texto 'no_plano': «ERCO-PSF-CIV-PL-0001» se sale de su celda X 690.90 a" in mensaje
    assert "mm por la derecha (medido en el PDF:" in mensaje
    assert not (entorno / "p.pdf").exists() and not list(entorno.glob(".*.componiendo.pdf"))


def test_la_etiqueta_esc_lleva_su_caja_como_celda(entorno, monkeypatch):
    from componedor import componer as modulo
    escritos = []
    original = modulo.escribir_textos

    def espia(page, textos, fuente, alto):
        escritos.extend(textos)
        return original(page, textos, fuente, alto)

    monkeypatch.setattr(modulo, "escribir_textos", espia)
    componer_plano(_plano(entorno, [("d1", "s", (40, 300))]), entorno / "p.pdf")
    (etiqueta,) = [t for t in escritos if t.ruta == "etiqueta_escala.d1"]
    x0, y0, x1, y1 = etiqueta.celda_mm
    base = etiqueta.lineas[0].base_mm
    assert x0 == pytest.approx(base[0]) and x1 == pytest.approx(base[0] + etiqueta.lineas[0].ancho_mm)
    assert y0 < base[1] < base[1] + 2.5 < y1  # con descenso y ascenso de la fuente


def test_etiqueta_que_no_cabe_es_advertencia_y_se_puede_quitar(entorno):
    # Tres detalles apilados sin fondo: dibujos Y 47,3..127,3 / 131,3..211,3 / 214,3..294,3.
    # La etiqueta de d1 no cabe debajo (pisa el dibujo de d0) ni encima (pisa el de d2).
    detalles = [("d0", "s", (40, 26)), ("d1", "s", (40, 110)), ("d2", "s", (40, 193))]
    r = componer_plano(_plano(entorno, detalles), entorno / "p.pdf")
    assert r.etiquetas == ["d0", "d2"]
    assert r.advertencias == [
        "Advertencia: no se dibujó la etiqueta «ESC: 1:50» del detalle 'd1': no cabe a 3 mm de "
        "su dibujo (debajo: se monta sobre el dibujo de 'd0'; encima: se monta sobre el dibujo "
        "de 'd2'). Mueva el detalle o ponga \"etiqueta_escala\": false."]
    detalles[1] = ("d1", "s", (40, 110), {"etiqueta_escala": False})
    r = componer_plano(_plano(entorno, detalles), entorno / "p.pdf", sobrescribir=True)
    assert r.advertencias == [] and r.etiquetas == ["d0", "d2"]


# --- rosa de los vientos -----------------------------------------------------------------------

def test_rosa_movida_advertencias_con_su_posicion_nueva(entorno):
    # d1 en X 400..660, Y 40..160: su dibujo (X 437,3..637,3, Y 61,3..141,3) cubre el sitio
    # ORIGINAL de la rosa; la rosa se movió a X 100..140, Y 450..490, debajo del dibujo de d2.
    detalles = [("d1", "s", (400, 40)), ("d2", "s", (40, 420))]
    plano = _plano(entorno, detalles, rosa_vientos={"posicion_mm": [100, 450]})
    r = componer_plano(plano, entorno / "p.pdf")
    assert r.advertencias == [
        "ADVERTENCIA MUY FUERTE: el dibujo 'd2' se monta sobre 'rosa_vientos' de la plantilla "
        "(40.0 x 40.0 mm): sus líneas quedarán encima."]
    assert r.rosa.destino == (100.0, 450.0, 140.0, 490.0)
    assert _trazos_en(entorno / "p.pdf", ROSA) == 0  # el sitio viejo, vacío (d1 no tiene trazos ahí)
    with pymupdf.open(entorno / "p.pdf") as doc:
        assert "N" in [w[4] for w in doc[0].get_text("words")]


def test_rosa_oculta_no_avisa_y_no_se_dibuja(entorno):
    plano = _plano(entorno, [("d1", "a", (400, 40))], rosa_vientos={"visible": False})
    r = componer_plano(plano, entorno / "p.pdf")
    assert r.advertencias == [] and r.rosa.destino is None
    assert "N" not in [w for w in _texto_pdf(entorno / "p.pdf").split()]


def test_rosa_en_su_sitio_avisa_como_siempre(entorno):
    r = componer_plano(_plano(entorno, [("d1", "a", (400, 40))]), entorno / "p.pdf")
    assert r.advertencias == [
        "ADVERTENCIA MUY FUERTE: el dibujo 'd1' se monta sobre 'rosa_vientos' de la plantilla "
        "(25.3 x 29.7 mm); además su fondo blanco lo tapa."]


def test_rosa_fuera_del_area_es_error(entorno):
    plano = _plano(entorno, [("d1", "a", (40, 300))], rosa_vientos={"posicion_mm": [640, 60]})
    with pytest.raises(PlanoNoComponible, match=r"rosa_vientos.posicion_mm: La rosa de los vientos "
                                                r"\(40\.0 x 40\.0 mm\) no cabe en la zona "
                                                r"'area_dibujo' .*se pasa 17\.6 mm por la derecha\. "
                                                r"La rosa debe quedar completa"):
        componer_plano(plano, entorno / "p.pdf")
    assert not (entorno / "p.pdf").exists()


def test_rosa_en_un_formato_sin_rosa_es_error(entorno):
    escribir_formato(entorno / "formato.json", plantilla=entorno / "rotulo.pdf")
    plano = _plano(entorno, [("d1", "a", (40, 300))], rosa_vientos={"visible": False})
    with pytest.raises(PlanoNoComponible, match="rosa_vientos: el formato no declara el elemento"):
        componer_plano(plano, entorno / "p.pdf")


def test_cli_resume_rosa_y_rotulo(entorno, capsys):
    _plano(entorno, [("d1", "a", (40, 300))], rotulo=ROTULO,
           rosa_vientos={"posicion_mm": [100, 450]})
    assert main(["componer", str(entorno / "plano.json"), "--salida", str(entorno / "p.pdf")]) == 0
    out = capsys.readouterr().out
    assert "Rosa de los vientos: movida: esquina inferior izquierda (100.00, 450.00) mm." in out
    assert "ESCALA 1:50, REV. 0." in out
    assert "Etiquetas \"ESC: 1:N\": 1 (d1)." in out
    assert "cada texto está en su sitio (±0,1 mm) y dentro de su celda." in out


# --- notas (4.2a) y HOJA / DE ------------------------------------------------------------------

def _notas_txt(carpeta, nombre, lineas):
    (carpeta / nombre).write_text("\n".join(lineas) + "\n", encoding="utf-8")


def test_notas_desde_txt_y_adicionales_en_el_pdf(entorno, capsys):
    _notas_txt(entorno, "generales.txt", ["# notas generales", "", "LAS COTAS ESTÁN EN METROS.",
                                          "2. LAS ELEVACIONES ESTÁN REFERIDAS AL DATUM."])
    rotulo = dict(ROTULO, notas={"archivos": ["generales.txt"],
                                 "adicionales": ["VER PLANO ERCO-PSF-CIV-PL-0002."]})
    _plano(entorno, [("d1", "a", (40, 300))], rotulo=rotulo)
    assert main(["componer", str(entorno / "plano.json"), "--salida", str(entorno / "p.pdf")]) == 0
    out = capsys.readouterr().out
    assert "Notas: 3 nota(s) en 3 línea(s), a 1.8 mm." in out
    assert "traía su propio número «2.»; se quitó" in out  # advertencia, no error
    texto = _texto_pdf(entorno / "p.pdf")
    for esperado in ["1.", "LAS COTAS ESTÁN EN METROS.", "2.", "LAS ELEVACIONES ESTÁN REFERIDAS",
                     "3.", "VER PLANO ERCO-PSF-CIV-PL-0002."]:
        assert esperado in texto, esperado


def test_notas_con_vinetas_en_el_pdf(entorno, capsys):
    _notas_txt(entorno, "drenaje.txt", ["LAS ALCANTARILLAS SERÁN:", "- DE CONCRETO REFORZADO.",
                                        "- CON PENDIENTE MÍNIMA DEL 2 %.", "OTRA NOTA."])
    rotulo = dict(ROTULO, notas={"archivos": ["drenaje.txt"], "adicionales": [
        {"texto": "LOS MATERIALES CUMPLIRÁN:", "vinetas": ["NORMA A.", "NORMA B."]}]})
    _plano(entorno, [("d1", "a", (40, 300))], rotulo=rotulo)
    assert main(["componer", str(entorno / "plano.json"), "--salida", str(entorno / "p.pdf")]) == 0
    assert "Notas: 3 nota(s) en 7 línea(s), a 1.8 mm." in capsys.readouterr().out
    texto = _texto_pdf(entorno / "p.pdf")
    assert texto.count("•") == 4  # 2 viñetas del txt y 2 de la adicional, sin número
    for linea in ["1. LAS ALCANTARILLAS SERÁN:", "• DE CONCRETO REFORZADO.", "2. OTRA NOTA.",
                  "3. LOS MATERIALES CUMPLIRÁN:", "• NORMA B."]:
        assert linea in texto, linea
    assert "\n4. " not in texto


def test_vineta_antes_de_una_nota_error_sin_pdf(entorno):
    _notas_txt(entorno, "mal.txt", ["- VIÑETA SUELTA.", "NOTA."])
    plano = _plano(entorno, [("d1", "a", (40, 300))], rotulo={"notas": {"archivos": ["mal.txt"]}})
    with pytest.raises(PlanoNoComponible, match=r"la línea 1 de 'mal.txt' es una viñeta"):
        componer_plano(plano, entorno / "p.pdf")
    assert not (entorno / "p.pdf").exists()


def test_notas_que_no_caben_error_sin_pdf(entorno):
    _notas_txt(entorno, "muchas.txt", [f"NOTA DE PRUEBA NÚMERO {i}." for i in range(1, 70)])
    plano = _plano(entorno, [("d1", "a", (40, 300))], rotulo={"notas": {"archivos": ["muchas.txt"]}})
    with pytest.raises(PlanoNoComponible) as e:
        componer_plano(plano, entorno / "p.pdf")
    m = str(e.value)
    assert m.startswith("No se compone el plano. El rótulo tiene 1 problema:\n- campo 'notas': "
                        "69 notas (69 líneas a 1.5 mm (la mínima permitida)) ocupan ")
    assert "no caben desde la nota" in m and "(muchas.txt, línea " in m
    assert not (entorno / "p.pdf").exists() and not list(entorno.glob(".*.componiendo.pdf"))


def test_notas_que_se_reducen_avisan(entorno):
    _notas_txt(entorno, "varias.txt", [f"NOTA DE PRUEBA NÚMERO {i}." for i in range(1, 41)])
    plano = _plano(entorno, [("d1", "a", (40, 300))], rotulo={"notas": {"archivos": ["varias.txt"]}})
    r = componer_plano(plano, entorno / "p.pdf")
    assert r.notas.reducido_desde == 1.8 and 1.5 <= r.notas.altura_mm < 1.8
    assert (f"Advertencia: en el rótulo, las notas se escribieron a {r.notas.altura_mm:.1f} mm "
            f"de altura (pedida 1.8 mm) para que quepan en su celda.") in r.advertencias


def test_hoja_y_de_con_el_mismo_centro_en_el_pdf(entorno):
    r = componer_plano(_plano(entorno, [("d1", "a", (40, 300))], rotulo=dict(ROTULO, hoja=1, de=12)),
                       entorno / "p.pdf")
    assert r.rotulo["hoja"] == "1" and r.rotulo["de"] == "12"
    with pymupdf.open(entorno / "p.pdf") as doc:
        k = 25.4 / 72
        centros = {w[4]: (w[0] + w[2]) / 2 * k for w in doc[0].get_text("words")
                   if w[4] in ("1", "12") and w[0] * k > 805}
    assert centros["1"] == pytest.approx(centros["12"], abs=0.1)
    assert centros["1"] == pytest.approx((812.9 + 827.4) / 2, abs=0.1)


# --- cuadro de título por detalle ----------------------------------------------------------------

def _marcos(ruta):
    with pymupdf.open(ruta) as doc:
        return [d for d in doc[0].get_drawings()
                if d.get("type") == "fs" and tuple(d.get("fill") or ()) == (1.0, 1.0, 1.0)
                and abs((d.get("width") or 0) - 0.254 * 72 / 25.4) < 1e-3]


def test_cuadro_de_titulo_en_el_pdf(entorno, capsys):
    titulo = {"titulo": {"texto": "Planta de cimentación"}}
    plano = _plano(entorno, [("d1", "s", (40, 300), titulo), ("d2", "s", (40, 100))], rotulo=ROTULO)
    r = componer_plano(plano, entorno / "p.pdf")
    assert r.advertencias == [] and r.titulos == ["d1"] and r.etiquetas == ["d2"]
    texto = _texto_pdf(entorno / "p.pdf")
    # Texto real (se puede buscar), en mayúsculas, y una sola escala por detalle.
    assert "PLANTA DE CIMENTACIÓN\nESC: 1:50" in texto and texto.count("ESC: 1:50") == 2
    (marco,) = _marcos(entorno / "p.pdf")
    # Dibujo de d1: X 77,3..277,3, Y 321,3..401,3 → marco centrado en X 177,3, su tope a 3 mm.
    x0, y0, x1, y1 = marco["rect"]
    alto_hoja = 594.0 * 72 / 25.4
    assert (x0 + x1) / 2 * 25.4 / 72 == pytest.approx(177.3, abs=0.01)
    assert (alto_hoja - y0) * 25.4 / 72 == pytest.approx(318.3, abs=0.01)
    assert (y1 - y0) * 25.4 / 72 == pytest.approx(1.4 + 2.0 + 10 / 3 + 1.7, abs=0.01)
    assert tuple(marco["color"]) == (0.0, 0.0, 0.0)
    with pymupdf.open(entorno / "p.pdf") as doc:  # nada se rasteriza (solo el logo del rótulo)
        assert not any(pymupdf.Rect(i["bbox"]).intersects(marco["rect"])
                       for i in doc[0].get_image_info())
    assert main(["componer", str(entorno / "plano.json"), "--salida", str(entorno / "q.pdf")]) == 0
    assert "Cuadros de título: 1 (d1)." in capsys.readouterr().out


def test_cuadro_de_titulo_sin_marco_ni_escala(entorno):
    op = {"titulo": {"texto": "VISTA", "marco": False}, "etiqueta_escala": False}
    r = componer_plano(_plano(entorno, [("d1", "s", (40, 300), op)]), entorno / "p.pdf")
    assert r.advertencias == [] and r.titulos == ["d1"] and r.etiquetas == []
    texto = _texto_pdf(entorno / "p.pdf")
    assert "VISTA" in texto and "ESC:" not in texto
    assert _marcos(entorno / "p.pdf") == []


def test_cuadro_de_titulo_movido_y_sobre_otro_detalle(entorno):
    # d1 encima de d0 (dibujos Y 131,3..211,3 y Y 47,3..127,3): movido 60 mm hacia abajo, su
    # cuadro queda sobre el dibujo de d0: se dibuja igual y se avisa.
    op = {"titulo": {"texto": "VISTA", "desplazamiento_mm": [0, -60]}}
    detalles = [("d0", "s", (40, 26), {"etiqueta_escala": False}), ("d1", "s", (40, 110), op)]
    r = componer_plano(_plano(entorno, detalles), entorno / "p.pdf")
    assert r.titulos == ["d1"]
    assert r.advertencias == ["Advertencia: el título «VISTA» del detalle 'd1' se monta sobre el "
                              "dibujo de 'd0'."]
    (marco,) = _marcos(entorno / "p.pdf")
    alto_hoja = 594.0 * 72 / 25.4
    assert (alto_hoja - marco["rect"].y0) * 25.4 / 72 == pytest.approx(131.3 - 3 - 60, abs=0.01)


def test_cuadro_de_titulo_en_un_plano_version_1_es_error(entorno):
    from componedor.plano import PlanoInvalido
    with pytest.raises(PlanoInvalido) as e:
        _plano(entorno, [("d1", "s", (40, 300), {"titulo": {"texto": "A"}})], version=1)
    assert "titulo" in str(e.value)
