"""Tablas de Excel (T1 y T2): leer el .xlsx, formatos de número, dibujarlas en PDF como vector y
ponerlas en el plano (versión 9). Todos los Excel se crean aquí, con datos inventados."""

import datetime as dt
import json
from pathlib import Path

import openpyxl
import pymupdf
import pytest
from conftest import ARIAL, ZONA_A1, crear_paquete_real, crear_plantilla_sintetica, escribir_formato, rotulo_a1
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.styles.colors import Color

from componedor.componer import PlanoNoComponible, componer_plano
from componedor.configuracion import ConfigInvalida, ConfigTablas, leer_config_tablas
from componedor.plano_proyecto import ProyectoInvalido, leer_proyecto
from componedor.plano_tablas import leer_tablas
from componedor.tablas_excel import FACTOR_FILA, MM_POR_ANCHO, PT_A_MM, TablaInvalida, leer_tabla
from componedor.tablas_formato import formatear
from componedor.tablas_pdf import cargar_fuentes, maquetar_tabla, tabla_a_pdf, verificar_tabla

ARIAL_NARROW = Path("C:/Windows/Fonts/ARIALN.TTF")
requiere_narrow = pytest.mark.skipif(not (ARIAL_NARROW.is_file() and ARIAL.is_file()),
                                     reason="Arial Narrow no está instalada")
FINO = Side(style="thin")
CAJA = Border(left=FINO, right=FINO, top=FINO, bottom=FINO)


def libro(ruta: Path, armar) -> Path:
    wb = openpyxl.Workbook()
    armar(wb.active, wb)
    wb.save(ruta)
    return ruta


def cuadro(ws, wb=None):
    """Un cuadro de cantidades inventado: título combinado, encabezados, datos, una fila oculta."""
    ws["A1"] = "CUADRO DE PRUEBA"
    ws.merge_cells("A1:C1")
    ws["A1"].font = Font(bold=True, size=11)
    ws["A1"].alignment = Alignment(horizontal="center")
    ws["A1"].fill = PatternFill("solid", fgColor=Color(theme=0, tint=-0.15))
    for c, t in zip("ABC", ["ITEM", "LONGITUD\n(m)", "PESO"]):
        ws[f"{c}2"] = t
        ws[f"{c}2"].alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.append(["R1", 1.5, 44.1336])
    ws.append(["R2", 2.25, 1234.5])
    ws.append(["OCULTA", 9, 9])
    ws.row_dimensions[5].hidden = True
    ws["C3"].number_format = "0.000"
    ws["C4"].number_format = "#,##0.00"
    for fila in ws["A1:C5"]:
        for x in fila:
            x.border = CAJA
    ws.column_dimensions["A"].width = 12
    ws.column_dimensions["B"].width = 10
    ws.column_dimensions["C"].width = 14
    ws.row_dimensions[2].height = 30


# --- formatos de número -------------------------------------------------------------------------

@pytest.mark.parametrize("valor, codigo, esperado", [
    (44.133600000000008, "General", "44,1336"), (3.0, "General", "3"), (2201273.788, "General", "2201273,788"),
    (0.60000000000000009, "General", "0,6"), (1234.5, "#,##0.00", "1.234,50"), (44.13, "0.000", "44,130"),
    (0.5, "0%", "50%"), (-3.5, "0.0;(0.0)", "(3,5)"), (0, "0.0;-0.0;\"-\"", "-"), (7, '0" und"', "7 und"),
    (1234567, "#,##0", "1.234.567"), (2.5, "0.##", "2,5"), (True, "General", "VERDADERO"), ("A500-GR.B", "@", "A500-GR.B"),
    (None, "General", ""), (dt.date(2026, 12, 2), "dd/mm/yyyy", "02/12/2026"),
])
def test_formatear(valor, codigo, esperado):
    assert formatear(valor, codigo) == (esperado, None)


def test_formato_desconocido_se_avisa_y_sale_general():
    texto, aviso = formatear(1.5, "# ?/?")
    assert texto == "1,5" and "no reconocido" in aviso
    assert formatear(1234.5, "#,##0.0", decimal=".", miles=",")[0] == "1,234.5"


# --- leer ---------------------------------------------------------------------------------------

def test_leer_un_cuadro(tmp_path):
    t = leer_tabla(libro(tmp_path / "c.xlsx", cuadro))
    assert (t.hoja, t.hojas, t.rango) == ("Sheet", ["Sheet"], "A1:C5")
    assert t.anchos_mm == pytest.approx([12 * MM_POR_ANCHO, 10 * MM_POR_ANCHO, 14 * MM_POR_ANCHO])
    assert len(t.altos_mm) == 4  # la fila 5 está oculta
    assert t.altos_mm[1] == pytest.approx(30 * PT_A_MM * FACTOR_FILA)
    textos = {(c.fila, c.col): c for c in t.celdas}
    assert textos[(1, 1)].texto == "CUADRO DE PRUEBA" and textos[(1, 1)].negrita
    assert textos[(1, 1)].rect_mm[2] == pytest.approx(sum(t.anchos_mm))  # combinada de A a C
    assert textos[(2, 2)].texto == "LONGITUD\n(m)" and textos[(2, 2)].ajustar
    assert textos[(3, 3)].texto == "44,134" and textos[(3, 3)].horizontal == "der"  # número: a la derecha
    assert textos[(4, 3)].texto == "1.234,50" and textos[(3, 1)].horizontal == "izq"  # texto: a la izquierda
    assert all(c.texto != "OCULTA" for c in t.celdas)
    gris = t.rellenos[0]
    assert gris.color == pytest.approx((0.85, 0.85, 0.85), abs=0.01)  # blanco del tema, 15 % más oscuro
    # Bordes: ninguno por dentro de la combinada A1:C1 (solo su contorno).
    y_titulo = t.altos_mm[0]
    verticales_titulo = [s for s in t.segmentos if s.p0[0] == s.p1[0] and s.p0[1] < y_titulo - 1e-6]
    assert sorted(s.p0[0] for s in verticales_titulo) == pytest.approx([0, sum(t.anchos_mm)])


def test_rango_hoja_y_area_de_impresion(tmp_path):
    def armar(ws, wb):
        cuadro(ws)
        ws["H20"].fill = PatternFill("solid", fgColor="00FF00")  # una marca suelta, sin texto ni bordes
        otra = wb.create_sheet("Coordenadas")
        otra["B2"] = "NORTE"
        otra["B2"].border = CAJA
        wb.create_sheet("Escondida").sheet_state = "hidden"
    ruta = libro(tmp_path / "c.xlsx", armar)
    t = leer_tabla(ruta)
    assert t.rango == "A1:C5" and t.hojas == ["Sheet", "Coordenadas"]
    assert any("H20: relleno fuera de la tabla" in a for a in t.avisos)
    assert leer_tabla(ruta, hoja="Coordenadas").rango == "B2:B2"
    assert leer_tabla(ruta, rango="A1:B3").rango == "A1:B3"
    wb = openpyxl.load_workbook(ruta)
    wb["Sheet"].print_area = "A2:C4"
    wb.save(ruta)
    assert leer_tabla(ruta).rango == "A2:C4"


@pytest.mark.parametrize("pedido, texto", [
    ({"hoja": "No existe"}, "no tiene la hoja"), ({"rango": "ZZ"}, "dos esquinas"), ({"rango": "A1:?"}, "no es válido"),
])
def test_pedidos_que_no_valen(tmp_path, pedido, texto):
    with pytest.raises(TablaInvalida, match=texto):
        leer_tabla(libro(tmp_path / "c.xlsx", cuadro), **pedido)


def test_archivos_que_no_valen(tmp_path):
    (tmp_path / "roto.xlsx").write_text("no es un excel", encoding="utf-8")
    for ruta, texto in ((tmp_path / "no.xlsx", "No se encontró"), (tmp_path / "roto.xlsx", "No se pudo leer"),
                        (tmp_path / "x.xls", "no es un .xlsx")):
        if ruta.suffix == ".xls":
            ruta.write_bytes(b"x")
        with pytest.raises(TablaInvalida, match=texto):
            leer_tabla(ruta)
    with pytest.raises(TablaInvalida, match="vacía"):
        leer_tabla(libro(tmp_path / "vacio.xlsx", lambda ws, wb: None))


def test_avisos_de_lectura(tmp_path):
    def armar(ws, wb):
        ws["A1"] = "=1+1"  # fórmula sin valor guardado (openpyxl no calcula)
        ws["A2"] = "ACERO          PESO"
        ws["A2"].alignment = Alignment(text_rotation=90)
        ws["A3"] = "x"
        ws["A3"].border = Border(bottom=Side(style="double"))
    t = leer_tabla(libro(tmp_path / "a.xlsx", armar))
    texto = " | ".join(t.avisos)
    assert "fórmula(s) sin valor guardado" in texto and "varios espacios seguidos" in texto
    assert "girado 90°" in texto and "bordes dobles" in texto


# --- dibujar ------------------------------------------------------------------------------------

@requiere_narrow
def test_tabla_a_pdf_vector_y_verificada(tmp_path):
    t = leer_tabla(libro(tmp_path / "c.xlsx", cuadro))
    fuentes = cargar_fuentes()
    m = maquetar_tabla(t, 90, fuentes)
    assert m.ancho_mm == pytest.approx(90) and m.alto_mm == pytest.approx(t.alto_mm * 90 / t.ancho_mm)
    ruta = tmp_path / "t.pdf"
    with tabla_a_pdf(m, fuentes) as doc:
        doc.save(ruta)
    with pymupdf.open(ruta) as doc:
        page = doc[0]
        assert not page.get_images() and page.get_drawings()  # vector, sin imágenes
        texto = page.get_text()
        assert "CUADRO DE PRUEBA" in texto and "1.234,50" in texto and "OCULTA" not in texto
        assert verificar_tabla(page, m, (0, 0), "c") == []
        # Si la tabla no está donde se dice, la verificación lo ve.
        assert verificar_tabla(page, m, (20, 0), "c")


@requiere_narrow
def test_texto_que_no_cabe_se_achica_y_letra_chica_se_avisa(tmp_path):
    def armar(ws, wb):
        ws["A1"] = "UN TEXTO MUCHO MÁS LARGO QUE SU CELDA"
        ws["A1"].alignment = Alignment(horizontal="center")
        ws["B1"] = "ocupada"
        ws.column_dimensions["A"].width = 6
    t = leer_tabla(libro(tmp_path / "l.xlsx", armar))
    fuentes = cargar_fuentes()
    m = maquetar_tabla(t, None, fuentes)
    (texto,) = [x for x in m.textos if x.ref == "A1"]
    assert texto.reduccion < 1 and any("no cabe en su celda: se escribió al" in a for a in m.avisos)
    chica = maquetar_tabla(t, t.ancho_mm * 0.5, fuentes)
    assert chica.letra_min_mm < 2 and any("letra más chica" in a for a in chica.avisos)


@requiere_narrow
def test_texto_sin_ajustar_invade_las_celdas_vacias(tmp_path):
    def armar(ws, wb):
        ws["A1"] = "TÍTULO LARGO QUE SIGUE A LA DERECHA"
        ws["G1"] = "fin"
        ws.column_dimensions["A"].width = 6
    t = leer_tabla(libro(tmp_path / "d.xlsx", armar))
    (celda,) = [c for c in t.celdas if c.col == 1]
    assert celda.libre_mm[1] == pytest.approx(sum(t.anchos_mm[:6]))  # hasta antes de G1
    m = maquetar_tabla(t, None, cargar_fuentes())
    assert all(x.reduccion == 1 for x in m.textos)


def test_sin_la_letra_de_las_tablas(tmp_path):
    config = ConfigTablas(fuentes=(("normal", tmp_path / "no.ttf"),))
    with pytest.raises(TablaInvalida, match="Arial Narrow"):
        cargar_fuentes(config)


def test_config_tablas(tmp_path):
    ruta = tmp_path / "c.json"
    ruta.write_text(json.dumps({"version": 1, "formato": "f.json"}), encoding="utf-8")
    assert leer_config_tablas(ruta) == ConfigTablas() and leer_config_tablas(None) == ConfigTablas()
    ruta.write_text(json.dumps({"version": 1, "tablas": {"separador_decimal": ".", "separador_miles": ",",
                                                         "fuentes": {"normal": "x.ttf"}}}), encoding="utf-8")
    c = leer_config_tablas(ruta)
    assert (c.separador_decimal, c.separador_miles, c.fuente("normal")) == (".", ",", tmp_path / "x.ttf")
    ruta.write_text(json.dumps({"version": 1, "tablas": {"separador_decimal": ",", "separador_miles": ",",
                                                         "otra": 1}}), encoding="utf-8")
    with pytest.raises(ConfigInvalida, match="no pueden ser el mismo") as e:
        leer_config_tablas(ruta)
    assert "tablas.otra" in str(e.value)


# --- el plano (versión 9) -----------------------------------------------------------------------

def test_leer_tablas_del_plano(tmp_path):
    problemas = []
    bien = {"id": "T1", "archivo": "t.xlsx", "centro_mm": [300, 200], "ancho_mm": 120, "hoja": "Hoja1"}
    (t,) = leer_tablas([bien], tmp_path, problemas)
    assert problemas == [] and t.archivo == tmp_path / "t.xlsx" and t.rango is None
    for malo, texto in (({**bien, "ancho_mm": 1}, "ancho_mm"), ({**bien, "archivo": "t.csv"}, ".xlsx"),
                        ({**bien, "centro_mm": [1]}, "centro_mm"), ({**bien, "otro": 1}, "no reconocido")):
        p = []
        assert leer_tablas([malo], tmp_path, p) == () and texto in p[0]
    p = []
    leer_tablas([bien, bien], tmp_path, p)
    assert "repetido" in p[0]


def _proyecto(carpeta, tablas, version=9, detalles=()):
    datos = {"version": version, "formato": "formato.json",
             "hojas": [{"nombre": "Hoja 1", "detalles": list(detalles), "rotulo": {"titulo": "PLANTA"}, "tablas": tablas}]}
    ruta = carpeta / "obra.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    return ruta


def test_tablas_solo_en_la_version_9(tmp_path):
    ruta = _proyecto(tmp_path, [{"id": "T1", "archivo": "t.xlsx", "centro_mm": [300, 200], "ancho_mm": 120}], version=8)
    (hoja,) = leer_proyecto(ruta).hojas
    assert hoja.plano is None and "solo existe en la versión 9" in hoja.problemas[0]
    ruta = _proyecto(tmp_path, [{"id": "T1", "archivo": "t.xlsx", "centro_mm": [300, 200], "ancho_mm": 120}])
    assert leer_proyecto(ruta).hojas[0].plano.tablas[0].id == "T1"
    with pytest.raises(ProyectoInvalido):
        (tmp_path / "x.json").write_text(json.dumps({"version": 10, "hojas": []}), encoding="utf-8")
        leer_proyecto(tmp_path / "x.json")


@pytest.fixture
def obra(tmp_path):
    escribir_formato(tmp_path / "formato.json", plantilla=crear_plantilla_sintetica(tmp_path / "r.pdf"),
                     rotulo=rotulo_a1(fuente={"archivo": str(ARIAL)}))
    crear_paquete_real(tmp_path / "input", "a")
    libro(tmp_path / "tabla.xlsx", cuadro)
    return tmp_path


@requiere_narrow
def test_componer_con_una_tabla(obra):
    detalle = {"id": "a", "manifiesto": "input/a.manifest.json", "posicion_mm": [30, 300]}
    ruta = _proyecto(obra, [{"id": "T1", "archivo": "tabla.xlsx", "centro_mm": [450, 150], "ancho_mm": 150,
                             "sha256": "0" * 64}], detalles=[detalle])
    plano = leer_proyecto(ruta).hojas[0].plano
    r = componer_plano(plano, obra / "salida.pdf")
    ((ident, rect, letra),) = r.tablas
    assert ident == "T1" and rect[2] - rect[0] == pytest.approx(150) and letra > 2
    assert any("cambió desde que se puso" in a for a in r.advertencias)
    with pymupdf.open(obra / "salida.pdf") as doc:
        assert "CUADRO DE PRUEBA" in doc[0].get_text() and "44,134" in doc[0].get_text()


@requiere_narrow
def test_componer_una_tabla_bajada_de_sharepoint_con_solo_su_nombre(obra):
    """El plano guarda solo «local.xlsx»: no está junto al plano; está en la carpeta local del equipo."""
    from componedor import sharepoint_local
    local = sharepoint_local.carpeta_local("tabla")
    local.mkdir(parents=True)
    (local / "local.xlsx").write_bytes((obra / "tabla.xlsx").read_bytes())
    ruta = _proyecto(obra, [{"id": "T1", "archivo": "local.xlsx", "centro_mm": [450, 150], "ancho_mm": 150}])
    r = componer_plano(leer_proyecto(ruta).hojas[0].plano, obra / "salida.pdf")
    assert [i for i, *_ in r.tablas] == ["T1"]
    with pymupdf.open(obra / "salida.pdf") as doc:
        assert "CUADRO DE PRUEBA" in doc[0].get_text()


@requiere_narrow
def test_tabla_que_se_sale_no_se_compone(obra):
    ruta = _proyecto(obra, [{"id": "T1", "archivo": "tabla.xlsx", "centro_mm": [650, 150], "ancho_mm": 150}])
    with pytest.raises(PlanoNoComponible, match="tabla 'T1'"):
        componer_plano(leer_proyecto(ruta).hojas[0].plano, obra / "salida.pdf")
    ruta = _proyecto(obra, [{"id": "T1", "archivo": "sub/no_esta.xlsx", "centro_mm": [300, 150], "ancho_mm": 150}])
    with pytest.raises(PlanoNoComponible, match="No se encontró el Excel"):
        componer_plano(leer_proyecto(ruta).hojas[0].plano, obra / "salida.pdf")
    # Solo el nombre (bajada de SharePoint) y no está en este equipo: el aviso claro.
    ruta = _proyecto(obra, [{"id": "T1", "archivo": "no_esta.xlsx", "centro_mm": [300, 150], "ancho_mm": 150}])
    with pytest.raises(PlanoNoComponible, match="«no_esta.xlsx» no está en este equipo: ábrala de nuevo desde SharePoint"):
        componer_plano(leer_proyecto(ruta).hojas[0].plano, obra / "salida.pdf")


@requiere_narrow
def test_tabla_y_detalle_que_se_pisan_avisan(obra):
    detalle = {"id": "a", "manifiesto": "input/a.manifest.json", "posicion_mm": [30, 300]}
    ruta = _proyecto(obra, [{"id": "T1", "archivo": "tabla.xlsx", "centro_mm": [60, 330], "ancho_mm": 60}],
                     detalles=[detalle])
    r = componer_plano(leer_proyecto(ruta).hojas[0].plano, obra / "salida.pdf")
    assert any("se pisa con el detalle 'a'" in a for a in r.advertencias)
    assert ZONA_A1  # (el área de dibujo del formato sintético es la del A1)
