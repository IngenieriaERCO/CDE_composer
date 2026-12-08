"""Rosas de 8 puntas de la hoja (proyecto versión 10, R3): conversión del DXF, lectura, dibujo y componer."""

import json
import math
from pathlib import Path

import pymupdf
import pytest
from conftest import (
    RECT_CAD,
    crear_paquete_real,
    crear_plantilla_sintetica,
    escribir_formato,
)

from componedor.componer import PlanoNoComponible, componer_plano
from componedor.formato import FormatoInvalido, cargar_formato
from componedor.plano_proyecto import leer_proyecto
from componedor.rosa_detalle import (
    GeometriaRosaInvalida,
    RosaColocada,
    RosaDetalle,
    caja_en_papel,
    cargar_geometria,
    colocar_rosas,
    giro_de,
    leer_rosas,
    problemas_de_detalles,
    transformacion,
)
from componedor.rosa_dxf import (
    FUENTE_ROSA,
    RosaDxfInvalida,
    caja_geometria,
    convertir,
    convertir_archivo,
    leer_dxf,
    puntos_arco,
    texto_json,
)
from componedor.rosa_pdf import (
    _arco_bezier,
    dibujar_rosa_detalle,
    peso_rosa_detalle,
    verificar_rosa_detalle,
)
from componedor.ventana_pdf import limites_por_puntos

RAIZ = Path(__file__).resolve().parents[1]
GEOMETRIA = RAIZ / "formatos" / "rosa_8_puntas.json"
ALTO = 594.0
HAY_FUENTE = Path(FUENTE_ROSA).is_file()


# --- un DXF sintético: estrella de 4 puntas girada 2°, un arco, un triángulo sombreado y una «N» --------

def _grupos(*pares) -> str:
    return "".join(f"{c}\n{v}\n" for c, v in pares)


def _dxf(*entidades: str) -> str:
    return _grupos((0, "SECTION"), (2, "HEADER"), (0, "ENDSEC"), (0, "SECTION"), (2, "ENTITIES")) + \
        "".join(entidades) + _grupos((0, "ENDSEC"), (0, "EOF"))


def _girar(x, y, grados=2.0, centro=(100.0, 50.0), radio=10.0):
    a = math.radians(grados)
    return (centro[0] + radio * (x * math.cos(a) - y * math.sin(a)),
            centro[1] + radio * (x * math.sin(a) + y * math.cos(a)))


def _polilinea(puntos, cerrada=False) -> str:
    pares = [(0, "LWPOLYLINE"), (90, len(puntos)), (70, 1 if cerrada else 0)]
    for x, y in puntos:
        pares += [(10, x), (20, y)]
    return _grupos(*pares)


def _arco(desde=0.0, hasta=90.0) -> str:
    return _grupos((0, "ARC"), (10, 100.0), (20, 50.0), (40, 5.0), (50, desde), (51, hasta))


def _hatch(puntos, tipo="SOLID") -> str:
    pares = [(0, "HATCH"), (2, tipo), (91, 1), (92, 2), (72, 0), (73, 1), (93, len(puntos))]
    for x, y in puntos:
        pares += [(10, x), (20, y)]
    return _grupos(*pares)


def _texto_n() -> str:
    # «N» centrada abajo (72 = 1, 73 = 1) sobre la punta norte, girada como la estrella.
    x, y = _girar(0, 1.2)
    return _grupos((0, "TEXT"), (10, x - 1), (20, y), (40, 2.0), (1, "N"), (50, 2.0), (72, 1), (11, x),
                   (21, y), (73, 1))


def _estrella():
    return [_girar(0, 1), _girar(0.2, 0.2), _girar(1, 0), _girar(0.2, -0.2), _girar(0, -1),
            _girar(-0.2, -0.2), _girar(-1, 0), _girar(-0.2, 0.2)]


def _dxf_rosa(con_letra=True) -> str:
    triangulo = [_girar(0, 0), _girar(0, 1), _girar(0.2, 0.2)]
    return _dxf(_polilinea(_estrella(), cerrada=True), _arco(), _hatch(triangulo),
                *([_texto_n()] if con_letra else []))


def test_leer_dxf_saca_lineas_arcos_rellenos_y_textos():
    geo = leer_dxf(_dxf_rosa())
    assert len(geo["lineas"]) == 1 and len(geo["lineas"][0]) == 9  # cerrada: vuelve al primero
    assert geo["arcos"] == [{"centro": (100.0, 50.0), "radio": 5.0, "desde": 0.0, "hasta": 90.0}]
    assert len(geo["rellenos"]) == 1 and len(geo["rellenos"][0]) == 3
    assert geo["textos"][0]["texto"] == "N" and geo["textos"][0]["h"] == 1


@pytest.mark.parametrize("entidad, mensaje", [
    (_grupos((0, "CIRCLE"), (10, 0), (20, 0), (40, 1)), "entidades no soportadas en la rosa: CIRCLE"),
    (_grupos((0, "LWPOLYLINE"), (90, 2), (10, 0), (20, 0), (42, 0.5), (10, 1), (20, 1)), "bulge"),
    (_hatch([(0, 0), (1, 0), (0, 1)], tipo="ANSI31"), "no es sólido"),
])
def test_leer_dxf_rechaza_lo_que_no_sabe_dibujar(entidad, mensaje):
    with pytest.raises(RosaDxfInvalida, match=mensaje):
        leer_dxf(_dxf(_polilinea([(0, 0), (0, 1)]), entidad))


def test_leer_dxf_sin_lineas_ni_arcos():
    with pytest.raises(RosaDxfInvalida, match="no trae líneas ni arcos"):
        leer_dxf(_dxf())


def test_convertir_endereza_centra_y_escala():
    geo = convertir(_dxf_rosa(con_letra=False), Path(FUENTE_ROSA), "prueba.dxf")
    assert geo["version"] == 1 and geo["origen"]["archivo"] == "prueba.dxf"
    assert geo["origen"]["enderezada_grados"] == pytest.approx(-2.0, abs=1e-5)  # lo que se le gira
    estrella = geo["lineas"][0]
    assert estrella[0] == pytest.approx([0.0, 1.0], abs=1e-6)  # la punta norte, exacta arriba
    assert estrella[2] == pytest.approx([1.0, 0.0], abs=1e-6)
    (arco,) = geo["arcos"]
    assert arco["centro"] == pytest.approx([0, 0], abs=1e-6) and arco["radio"] == 0.5
    assert (arco["desde"], arco["hasta"]) == pytest.approx((358.0, 88.0))  # el arco gira con la estrella
    assert geo["caja"] == pytest.approx([-1, -1, 1, 1], abs=1e-6)
    assert geo["diametro_por_defecto_mm"] == 39.0  # el lado (2) ocupa 39 mm


@pytest.mark.skipif(not HAY_FUENTE, reason="falta la fuente Bodoni (BOD_R.TTF) de Windows")
def test_convertir_pone_la_letra_como_contorno_sobre_la_punta_norte():
    geo = convertir(_dxf_rosa(), Path(FUENTE_ROSA))
    (letra,) = geo["letras"]
    assert letra["texto"] == "N" and {op[0] for op in letra["trazos"]} <= {"m", "l", "c", "h"}
    xs = [op[k] for op in letra["trazos"] for k in range(1, len(op), 2)]
    ys = [op[k] for op in letra["trazos"] for k in range(2, len(op), 2)]
    assert (min(xs) + max(xs)) / 2 == pytest.approx(0, abs=0.06)  # centrada sobre el eje norte
    assert 1.15 < min(ys) < max(ys) < 1.45  # encima de la punta, de altura ~0,2 (la del texto)


def test_convertir_archivo_escribe_un_json_legible(tmp_path):
    (tmp_path / "r.dxf").write_text(_dxf_rosa(con_letra=False), encoding="utf-8")
    geo = convertir_archivo(tmp_path / "r.dxf", tmp_path / "r.json", Path(FUENTE_ROSA))
    crudo = (tmp_path / "r.json").read_bytes()
    assert b"\r" not in crudo and json.loads(crudo) == json.loads(texto_json(geo))
    assert cargar_geometria(tmp_path / "r.json")["lineas"] == geo["lineas"]


def test_la_geometria_de_erco_esta_derecha_y_completa():
    geo = cargar_geometria(GEOMETRIA)
    assert len(geo["lineas"]) == 38 and len(geo["arcos"]) == 8 and len(geo["rellenos"]) == 8
    assert sorted(letra["texto"] for letra in geo["letras"]) == ["E", "N", "S", "W"]
    norte = max((p for linea in geo["lineas"] for p in linea), key=lambda p: p[1])
    assert norte == pytest.approx([0, 1], abs=1e-6)
    assert caja_geometria(geo) == pytest.approx(tuple(geo["caja"]), abs=1e-5)
    lado = max(geo["caja"][2] - geo["caja"][0], geo["caja"][3] - geo["caja"][1])
    assert lado * geo["diametro_por_defecto_mm"] / 2 == pytest.approx(39, abs=0.1)


def test_cargar_geometria_avisa_lo_que_falta(tmp_path):
    with pytest.raises(GeometriaRosaInvalida, match="no se encontró"):
        cargar_geometria(tmp_path / "no.json")
    (tmp_path / "v2.json").write_text('{"version": 2}', encoding="utf-8")
    with pytest.raises(GeometriaRosaInvalida, match="versión 1"):
        cargar_geometria(tmp_path / "v2.json")
    (tmp_path / "corta.json").write_text('{"version": 1, "lineas": []}', encoding="utf-8")
    with pytest.raises(GeometriaRosaInvalida, match="le falta «arcos»"):
        cargar_geometria(tmp_path / "corta.json")


def test_puntos_arco_recorre_antihorario_y_pasa_el_cero():
    puntos = puntos_arco({"centro": [0, 0], "radio": 1, "desde": 350, "hasta": 10})
    assert puntos[0] == pytest.approx((math.cos(math.radians(350)), math.sin(math.radians(350))))
    assert puntos[-1] == pytest.approx((math.cos(math.radians(10)), math.sin(math.radians(10))))
    assert all(x > 0.98 for x, _ in puntos)  # el camino corto, por el Este


# --- leer las rosas de la hoja -------------------------------------------------------------------------

def test_leer_rosas_sueltas_y_de_detalle():
    problemas = []
    rosas = leer_rosas([{"centro_mm": [100, 200], "giro_grados": 15},
                        {"centro_mm": [300, 200], "detalle": "via", "ajuste_grados": 1.3, "diametro_mm": 20}],
                       problemas)
    assert problemas == []
    assert rosas == (RosaDetalle((100.0, 200.0), None, 15.0),
                     RosaDetalle((300.0, 200.0), 20.0, 0.0, "via", 1.3))


@pytest.mark.parametrize("rosa, mensaje", [
    ({"centro_mm": [1]}, "rosas[0].centro_mm: se esperaba [x, y]"),
    ({"centro_mm": [1, 2], "diametro_mm": 0}, "rosas[0].diametro_mm"),
    ({"centro_mm": [1, 2], "diametro_mm": 301}, "rosas[0].diametro_mm"),
    ({"centro_mm": [1, 2], "giro_grados": 400}, "rosas[0].giro_grados"),
    ({"centro_mm": [1, 2], "detalle": "a", "giro_grados": 5}, "use \"ajuste_grados\""),
    ({"centro_mm": [1, 2], "ajuste_grados": 1}, "una suelta lleva \"giro_grados\""),
    ({"centro_mm": [1, 2], "detalle": ""}, "rosas[0].detalle"),
    ({"centro_mm": [1, 2], "color": "rojo"}, "rosas[0].color: campo no reconocido"),
    ("rosa", "rosas[0]: se esperaba un objeto"),
])
def test_leer_rosas_avisa_cada_problema(rosa, mensaje):
    problemas = []
    assert leer_rosas([rosa], problemas) == ()
    assert any(mensaje in p for p in problemas), problemas


def test_leer_rosas_que_no_es_lista():
    problemas = []
    assert leer_rosas({"centro_mm": [1, 2]}, problemas) == () and "se esperaba una lista" in problemas[0]


def test_problemas_de_detalles_y_giro_de():
    rosas = (RosaDetalle((0, 0)), RosaDetalle((0, 0), detalle="a", ajuste_grados=1.0),
             RosaDetalle((0, 0), detalle="z"))
    assert problemas_de_detalles(rosas, {"a"}) == ["rosas[2].detalle: 'z' no es un detalle de esta hoja"]
    assert giro_de(rosas[1], {"a": 59.4}) == pytest.approx(60.4)
    assert giro_de(rosas[1], {}) == 1.0  # sin ventana: solo el ajuste
    assert giro_de(RosaDetalle((0, 0), giro_grados=7), {"a": 59.4}) == 7


def test_colocar_rosas_usa_el_diametro_por_defecto():
    geo = {"diametro_por_defecto_mm": 26.4}
    (a, b) = colocar_rosas((RosaDetalle((1, 2)), RosaDetalle((3, 4), 50.0, detalle="d", ajuste_grados=2)),
                           geo, {"d": 10.0})
    assert a == RosaColocada(0, (1, 2), 26.4, 0.0) and b == RosaColocada(1, (3, 4), 50.0, 12.0)


def test_transformacion_gira_antihorario_y_escala_al_radio():
    t = transformacion((100, 200), 40, 90)
    assert t(0, 1) == pytest.approx((80, 200))  # el norte, girado 90° antihorario, mira al Oeste
    assert transformacion((0, 0), 40, 0)(1, 0) == pytest.approx((20, 0))


def test_caja_en_papel_sin_giro_y_girada():
    geo = cargar_geometria(GEOMETRIA)
    x0, y0, x1, y1 = caja_en_papel(geo, RosaColocada(0, (200, 300), 26.4, 0))
    assert max(x1 - x0, y1 - y0) == pytest.approx(39, abs=0.1)
    g = caja_en_papel(geo, RosaColocada(0, (200, 300), 26.4, 45))
    assert g[0] < 200 < g[2] and g[1] < 300 < g[3] and g != (x0, y0, x1, y1)


# --- dibujar ---------------------------------------------------------------------------------------------

def test_arco_bezier_en_tramos_de_hasta_90_grados():
    curvas = _arco_bezier({"centro": [0, 0], "radio": 1, "desde": 0, "hasta": 180})
    assert len(curvas) == 2
    assert curvas[0][0] == pytest.approx((1, 0)) and curvas[-1][3] == pytest.approx((-1, 0))
    assert len(_arco_bezier({"centro": [0, 0], "radio": 1, "desde": 0, "hasta": 0})) == 4  # vuelta entera


@pytest.mark.parametrize("giro", [0.0, 60.7])
def test_dibujar_rosa_es_vector_y_se_verifica(giro):
    geo = cargar_geometria(GEOMETRIA)
    rosa = RosaColocada(0, (300.0, 250.0), 26.4, giro)
    with pymupdf.open() as doc:
        page = doc.new_page(width=841 * 72 / 25.4, height=ALTO * 72 / 25.4)
        caja = dibujar_rosa_detalle(page, geo, rosa, ALTO)
        trazos = page.get_drawings()
        assert len(page.get_images()) == 0 and page.get_text() == ""  # contornos, no texto ni imagen
        assert peso_rosa_detalle(geo, rosa, 841, ALTO) == 2  # un trazo y un relleno
        assert {t["type"] for t in trazos} == {"s", "f"}
        assert verificar_rosa_detalle(rosa, caja, trazos, ALTO) == []
        movida = (caja[0] + 0.5, *caja[1:])
        assert "rosa 1: quedó en" in verificar_rosa_detalle(rosa, movida, trazos, ALTO)[0]
    assert limites_por_puntos(trazos, lambda x, y: (x, ALTO - y)) == pytest.approx(caja, abs=0.01)
    # La caja de los puntos emitidos casi coincide con la de la geometría (los puntos de control de los
    # arcos pueden salir un poco).
    assert caja == pytest.approx(caja_en_papel(geo, rosa), abs=0.6)


def test_verificar_rosa_sin_trazos():
    assert verificar_rosa_detalle(RosaColocada(2, (0, 0), 1, 0), (0, 0, 1, 1), [], ALTO) == [
        "rosa 3: no tiene trazos que medir"]


# --- formato, proyecto y componer ------------------------------------------------------------------------

def test_formato_a1_erco_nombra_la_geometria_de_la_rosa():
    formato = cargar_formato(RAIZ / "formatos" / "A1_ERCO.json", usar_plantilla=False)
    assert formato.rosa_detalle.resolve() == GEOMETRIA


def test_formato_rosa_detalle_debe_ser_una_ruta(tmp_path):
    escribir_formato(tmp_path / "f.json", rosa_detalle=5)
    with pytest.raises(FormatoInvalido, match="rosa_detalle"):
        cargar_formato(tmp_path / "f.json", usar_plantilla=False)


@pytest.fixture
def carpeta(tmp_path):
    escribir_formato(tmp_path / "formato.json", plantilla=crear_plantilla_sintetica(tmp_path / "r.pdf"))
    crear_paquete_real(tmp_path / "input", "a", sin_fondo=True)
    return tmp_path


def _hoja(carpeta, rosas, version=10, giro=59.4):
    detalle = {"id": "a", "manifiesto": "input/a.manifest.json",
               "ventana": {"centro_mm": [300, 300], "tamano_mm": [240, 100], "centro_cad": [(RECT_CAD[0] + RECT_CAD[2]) / 2, (RECT_CAD[1] + RECT_CAD[3]) / 2],
                           "giro_grados": giro}}
    if version < 10:
        detalle = {"id": "a", "manifiesto": "input/a.manifest.json", "posicion_mm": [100, 100]}
    datos = {"version": version, "formato": "formato.json",
             "hojas": [{"nombre": "H", "detalles": [detalle], "rosas": rosas}]}
    (carpeta / "obra.json").write_text(json.dumps(datos), encoding="utf-8")
    (hoja,) = leer_proyecto(carpeta / "obra.json").hojas
    return hoja


def test_rosas_solo_en_la_version_10_y_de_detalles_de_la_hoja(carpeta):
    hoja = _hoja(carpeta, [{"centro_mm": [100, 100]}], version=9)
    assert any("rosas: solo existe en la versión 10" in p for p in hoja.problemas)
    hoja = _hoja(carpeta, [{"centro_mm": [100, 100], "detalle": "b"}])
    assert hoja.problemas == ["rosas[0].detalle: 'b' no es un detalle de esta hoja"]
    hoja = _hoja(carpeta, [{"centro_mm": [100, 100], "detalle": "a", "ajuste_grados": 1.3}])
    assert hoja.problemas == [] and hoja.plano.rosas[0].detalle == "a"


def test_componer_dibuja_la_rosa_suelta_y_la_del_detalle(carpeta):
    hoja = _hoja(carpeta, [{"centro_mm": [80, 500]},
                           {"centro_mm": [550, 480], "detalle": "a", "ajuste_grados": 1.3}])
    r = componer_plano(hoja.plano, carpeta / "rosas.pdf")  # se verifica solo (±0,1 mm)
    assert [n for n, _ in r.rosas] == [1, 2]
    (_, caja1), (_, caja2) = r.rosas
    assert caja1[0] < 80 < caja1[2] and caja2[1] < 480 < caja2[3]
    with pymupdf.open(carpeta / "rosas.pdf") as doc:
        page = doc[0]
        rellenos = [t for t in page.get_drawings() if t["type"] == "f" and t.get("fill") == (0.0, 0.0, 0.0)]
    centros = []
    for t in rellenos:
        x0, y0, x1, y1 = t["rect"]
        centros.append(((x0 + x1) / 2 * 25.4 / 72, ALTO - (y0 + y1) / 2 * 25.4 / 72))
    assert any(abs(x - 80) < 25 and abs(y - 500) < 25 for x, y in centros)
    assert any(abs(x - 550) < 25 and abs(y - 480) < 25 for x, y in centros)


def test_la_rosa_del_detalle_gira_con_su_ventana(carpeta):
    rosa = [{"centro_mm": [550, 480], "detalle": "a", "ajuste_grados": 1.3}]
    caja_0 = componer_plano(_hoja(carpeta, rosa, giro=0).plano, carpeta / "g0.pdf").rosas[0][1]
    caja_45 = componer_plano(_hoja(carpeta, rosa, giro=45).plano, carpeta / "g45.pdf").rosas[0][1]
    geo = cargar_geometria(GEOMETRIA)
    assert caja_0 == pytest.approx(caja_en_papel(geo, RosaColocada(0, (550, 480), 26.4, 1.3)), abs=0.6)
    assert caja_45 == pytest.approx(caja_en_papel(geo, RosaColocada(0, (550, 480), 26.4, 46.3)), abs=0.6)


def test_componer_rechaza_una_rosa_fuera_del_area_de_dibujo(carpeta):
    hoja = _hoja(carpeta, [{"centro_mm": [30, 300]}])
    with pytest.raises(PlanoNoComponible, match="La rosa 1"):
        componer_plano(hoja.plano, carpeta / "fuera.pdf")


def test_componer_sin_geometria_en_el_formato(carpeta):
    escribir_formato(carpeta / "formato.json", plantilla=carpeta / "r.pdf", rosa_detalle=None)
    hoja = _hoja(carpeta, [{"centro_mm": [200, 300]}])
    with pytest.raises(PlanoNoComponible, match="clave «rosa_detalle»"):
        componer_plano(hoja.plano, carpeta / "sin.pdf")


# --- el comando convertir-rosa -----------------------------------------------------------------------------

def test_comando_convertir_rosa(tmp_path, capsys):
    from componedor.cli import main

    (tmp_path / "r.dxf").write_text(_dxf_rosa(con_letra=False), encoding="utf-8")
    salida = tmp_path / "r.json"
    assert main(["convertir-rosa", str(tmp_path / "r.dxf"), "--salida", str(salida)]) == 0
    assert "Rosa convertida: 1 líneas, 1 arcos, 1 rellenos y 0 letras" in capsys.readouterr().out
    assert cargar_geometria(salida)["version"] == 1
    assert main(["convertir-rosa", str(tmp_path / "r.dxf"), "--salida", str(salida)]) == 1  # ya existe
    assert main(["convertir-rosa", str(tmp_path / "r.dxf"), "--salida", str(salida), "--sobrescribir"]) == 0
    (tmp_path / "malo.dxf").write_text(_dxf(), encoding="utf-8")
    assert main(["convertir-rosa", str(tmp_path / "malo.dxf"), "--salida", str(tmp_path / "m.json")]) == 1
    assert "no trae líneas ni arcos" in capsys.readouterr().err
