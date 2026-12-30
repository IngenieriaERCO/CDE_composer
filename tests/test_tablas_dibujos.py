"""Tablas de Excel con dibujos (lote D): qué cae en el rango (tablas_dibujos.py) y cómo salen al componer
(tablas_hoja.py, componer.py). Libros inventados; Excel es el proceso falso de test_tablas_con_excel.py."""

import re
import zipfile

import pymupdf
import pytest
from openpyxl.chart import BarChart, Reference
from openpyxl.drawing.image import Image
from PIL import Image as Foto
from test_tablas import cuadro, libro, obra, requiere_narrow, _proyecto  # noqa: F401 - `obra` es una fixture
from test_tablas_con_excel import excel_falso, guardadas_propias  # noqa: F401 - fixtures

from componedor import cli, tablas_hoja
from componedor.componer import PlanoNoComponible, componer_plano
from componedor.componer_proyecto import componer_archivo_proyecto
from componedor.formato import cargar_formato
from componedor.plano_proyecto import leer_proyecto
from componedor.tablas_dibujos import Dibujo, aviso_fuera, dentro_y_fuera, dibujos_de
from componedor.tablas_excel import leer_tabla
from componedor.tablas_pdf import cargar_fuentes, maquetar_tabla, tabla_a_pdf

NS = ('xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" '
      'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"')


def _foto(carpeta):
    Foto.new("RGB", (64, 40), (200, 30, 30)).save(carpeta / "foto.png")
    return Image(str(carpeta / "foto.png"))


def _con_foto(ruta, celda="B3"):
    def armar(ws, wb):
        cuadro(ws)
        ws.add_image(_foto(ruta.parent), celda)
    return libro(ruta, armar)


def _cambiar(ruta, cambios: dict):
    """Reescribe partes del .xlsx: {parte: función(texto) o texto nuevo}."""
    with zipfile.ZipFile(ruta) as z:
        partes = {n: z.read(n) for n in z.namelist()}
    for parte, valor in cambios.items():
        partes[parte] = (valor(partes[parte].decode("utf-8")) if callable(valor) else valor).encode("utf-8")
    with zipfile.ZipFile(ruta, "w") as z:
        for n, b in partes.items():
            z.writestr(n, b)
    return ruta


def _ancla(desde, hasta, dentro='<xdr:sp><xdr:nvSpPr><xdr:cNvPr id="2" name="x"/></xdr:nvSpPr></xdr:sp>'):
    punto = lambda n, p: (f"<xdr:{n}><xdr:col>{p[0]}</xdr:col><xdr:colOff>{p[1]}</xdr:colOff>"  # noqa: E731
                          f"<xdr:row>{p[2]}</xdr:row><xdr:rowOff>{p[3]}</xdr:rowOff></xdr:{n}>")
    return f"<xdr:twoCellAnchor>{punto('from', desde)}{punto('to', hasta)}{dentro}</xdr:twoCellAnchor>"


def _con_anclas(ruta, *anclas):
    _con_foto(ruta)
    return _cambiar(ruta, {"xl/drawings/drawing1.xml": f"<xdr:wsDr {NS}>{''.join(anclas)}</xdr:wsDr>"})


def _con_imagen_en_celda(ruta, celda="B3", tipo="_localImage"):
    """Como lo guarda Excel 365: #VALUE! con `vm`, y la cadena metadata → rdrichvalue → estructura."""
    libro(ruta, cuadro)
    principal = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rico = "http://schemas.microsoft.com/office/spreadsheetml/2017/richdata"
    return _cambiar(ruta, {
        "xl/worksheets/sheet1.xml": lambda t: re.sub(
            rf'<c r="{celda}"([^>]*?)(?: t="\w+")?>.*?</c>', rf'<c r="{celda}"\1 t="e" vm="1"><v>#VALUE!</v></c>', t),
        "xl/metadata.xml": f'<metadata {principal} xmlns:x="{rico}"><metadataTypes count="1"><metadataType '
                           f'name="XLRICHVALUE"/></metadataTypes><futureMetadata name="XLRICHVALUE" count="1"><bk><extLst>'
                           f'<ext uri="u"><x:rvb i="0"/></ext></extLst></bk></futureMetadata><valueMetadata count="1">'
                           f'<bk><rc t="1" v="0"/></bk></valueMetadata></metadata>',
        "xl/richData/rdrichvalue.xml": f'<rvData xmlns="{rico}" count="1"><rv s="0"><v>0</v></rv></rvData>',
        "xl/richData/rdrichvaluestructure.xml": f'<rvStructures xmlns="{rico}" count="1"><s t="{tipo}"/></rvStructures>',
    })


# --- qué dibujos hay y dónde ----------------------------------------------------------------------------------

def test_sin_dibujos_no_hay_nada(tmp_path):
    assert dibujos_de(libro(tmp_path / "t.xlsx", cuadro), "Sheet") == []


def test_imagen_y_grafico(tmp_path):
    def armar(ws, wb):
        cuadro(ws)
        g = BarChart()
        g.add_data(Reference(ws, min_col=2, min_row=3, max_row=4))
        ws.add_chart(g, "F2")
        ws.add_image(_foto(tmp_path), "B3")
    grafico, imagen = sorted(dibujos_de(libro(tmp_path / "t.xlsx", armar), "Sheet"), key=lambda d: d.tipo)
    assert grafico.tipo == "gráfico" and grafico.celdas[:2] == (6, 2) and grafico.celdas[2] > 8
    assert imagen == Dibujo("imagen", (2, 3, 2, 4))  # 64 × 40 píxeles: una columna y dos filas de 15 pt


def test_solo_los_de_su_hoja(tmp_path):
    def armar(ws, wb):
        cuadro(ws)
        otra = wb.create_sheet("Otra")
        otra["A1"] = 1
        otra.add_image(_foto(tmp_path), "A1")
    ruta = libro(tmp_path / "t.xlsx", armar)
    assert dibujos_de(ruta, "Sheet") == [] and len(dibujos_de(ruta, "Otra")) == 1


def test_el_que_termina_en_el_borde_no_ocupa_la_siguiente(tmp_path):
    ruta = _con_anclas(tmp_path / "t.xlsx", _ancla((3, 0, 0, 0), (5, 0, 4, 0)), _ancla((3, 0, 0, 0), (5, 1, 4, 1)))
    a, b = dibujos_de(ruta, "Sheet")
    assert a.celdas == (4, 1, 5, 4) and b.celdas == (4, 1, 6, 5)
    assert not a.toca((1, 1, 3, 9)) and a.toca((5, 4, 9, 9)) and not a.toca((6, 1, 9, 9))


def test_ocultos_no_y_lapiz_una_sola_vez(tmp_path):
    lapiz = _ancla((0, 0, 0, 0), (1, 5, 1, 5), '<mc:AlternateContent><mc:Choice><xdr:contentPart><xdr:nvContentPartPr>'
                   '<xdr:cNvPr id="3" name="l"/></xdr:nvContentPartPr></xdr:contentPart></mc:Choice><mc:Fallback>'
                   '<xdr:pic/></mc:Fallback></mc:AlternateContent>')
    oculto = _ancla((0, 0, 0, 0), (1, 5, 1, 5), '<xdr:sp><xdr:cNvPr id="4" name="o" hidden="1"/></xdr:sp>')
    envuelta = f"<mc:AlternateContent><mc:Choice>{_ancla((2, 0, 2, 0), (3, 5, 3, 5))}</mc:Choice><mc:Fallback>" \
               f"{_ancla((2, 0, 2, 0), (3, 5, 3, 5))}</mc:Fallback></mc:AlternateContent>"
    assert [d.tipo for d in dibujos_de(_con_anclas(tmp_path / "t.xlsx", lapiz, oculto, envuelta), "Sheet")] == [
        "lápiz", "forma"]


def test_posicion_ilegible_cuenta_en_cualquier_rango(tmp_path):
    (d,) = dibujos_de(_con_anclas(tmp_path / "t.xlsx", _ancla(("x", 0, 0, 0), (1, 0, 1, 0))), "Sheet")
    assert d.toca((1, 1, 1, 1)) and d.toca((500, 500, 501, 501))


def test_imagen_dentro_de_una_celda(tmp_path):
    assert dibujos_de(_con_imagen_en_celda(tmp_path / "t.xlsx"), "Sheet") == [Dibujo("imagen en celda", (2, 3, 2, 3))]


def test_un_error_de_formula_no_es_una_imagen(tmp_path):
    assert dibujos_de(_con_imagen_en_celda(tmp_path / "t.xlsx", tipo="_error"), "Sheet") == []


# --- al componer ----------------------------------------------------------------------------------------------

def _plano(obra, **tabla):  # noqa: F811
    return _proyecto(obra, [{"id": "T1", "archivo": "tabla.xlsx", "centro_mm": [450, 150], "ancho_mm": 150, **tabla}])


@requiere_narrow
def test_sin_dibujos_en_el_rango_sale_como_siempre_y_sin_excel(obra, excel_falso):  # noqa: F811
    """Con una foto FUERA del rango: ni se llama a Excel, y el dibujo es el mismo de tablas_pdf.py."""
    pedidos = excel_falso()
    _con_foto(obra / "tabla.xlsx", "H20")
    plano = leer_proyecto(_plano(obra)).hojas[0].plano
    zona = cargar_formato(obra / "formato.json").zonas["area_dibujo"]
    (t,), errores, avisos = tablas_hoja.preparar_tablas(plano, zona, [])
    fuentes = cargar_fuentes()
    m = maquetar_tabla(leer_tabla(obra / "tabla.xlsx"), 150, fuentes)
    with tabla_a_pdf(m, fuentes) as esperado:
        assert t.documento[0].read_contents() == esperado[0].read_contents()
    assert t.maquetada is not None and t.imagenes == 0 and errores == [] and pedidos() == []
    assert avisos == [f"Tabla 'T1': {a}" for a in m.avisos] + [
        "Tabla 'T1': 1 imagen o dibujo queda fuera del rango A1:C5 y no sale en el plano: si lo necesita, amplíe el rango."]


def test_dentro_y_fuera_del_rango(tmp_path):
    _con_foto(tmp_path / "t.xlsx", "H20")
    assert [len(x) for x in dentro_y_fuera(tmp_path / "t.xlsx", "Sheet", "A1:C5")] == [0, 1]
    dentro, fuera = dentro_y_fuera(tmp_path / "t.xlsx", "Sheet", "A1:M40")
    assert len(dentro) == 1 and aviso_fuera(fuera, "A1:M40") == []
    assert aviso_fuera(dentro * 2, "A1:C5") == [
        "2 imágenes o dibujos quedan fuera del rango A1:C5 y no salen en el plano: si los necesita, amplíe el rango."]


def test_tabla_pdf_sin_excel_dice_que_faltan_los_dibujos(tmp_path, capsys):
    _con_foto(tmp_path / "t.xlsx")
    assert cli.main(["tabla-pdf", str(tmp_path / "t.xlsx"), "--salida", str(tmp_path / "s.pdf")]) == 0
    assert "Trae 1 imagen(es) o dibujo(s) que aquí no salen: use --con-excel." in capsys.readouterr().out


@requiere_narrow
@pytest.mark.parametrize("armar", [_con_foto, _con_imagen_en_celda])
def test_con_dibujos_sale_la_de_excel_en_el_mismo_sitio(obra, excel_falso, armar):  # noqa: F811
    pedidos = excel_falso()
    plano = leer_proyecto(_plano(obra)).hojas[0].plano
    antes = componer_plano(plano, obra / "antes.pdf").tablas[0]
    armar(obra / "tabla.xlsx")
    r = componer_plano(plano, obra / "salida.pdf")
    assert r.tablas[0][1] == pytest.approx(antes[1])
    assert [(p["hoja"], p["rango"]) for p in pedidos()] == [("Sheet", "A1:C5")]
    with pymupdf.open(obra / "salida.pdf") as doc:
        texto = doc[0].get_text()
        assert "INVENTADO" in texto and "CUADRO DE PRUEBA" not in texto and "#VALUE!" not in texto
    assert not any("todavía no se dibujan" in a for a in r.advertencias)
    componer_plano(plano, obra / "otra.pdf")
    assert len(pedidos()) == 1  # guardada: Excel no se abre otra vez


@requiere_narrow
def test_una_foto_de_la_tabla_no_se_toma_por_un_detalle_rasterizado(obra, excel_falso, tmp_path):  # noqa: F811
    from test_tablas_con_excel import _pdf_de_excel

    _pdf_de_excel(tmp_path / "f.pdf")
    _con_foto(obra / "tabla.xlsx")
    with pymupdf.open(tmp_path / "f.pdf") as doc:
        doc[0].insert_image(pymupdf.Rect(60, 60, 100, 90), filename=str(obra / "foto.png"))
        doc.save(tmp_path / "con_foto.pdf")
    excel_falso(f"shutil.copy({str(tmp_path / 'con_foto.pdf')!r}, pedido['salida']); print(json.dumps({{'listo': True}}))")
    componer_plano(leer_proyecto(_plano(obra)).hojas[0].plano, obra / "salida.pdf")
    with pymupdf.open(obra / "salida.pdf") as doc:
        assert any(i["width"] == 64 for i in doc[0].get_image_info())


SIN_EXCEL = "print(json.dumps({'error': 'sin_excel', 'mensaje': 'Excel no está instalado en este equipo'}))"


@requiere_narrow
def test_sin_excel_no_se_compone_y_dice_que_tabla_y_por_que(obra, excel_falso):  # noqa: F811
    excel_falso(SIN_EXCEL)
    _con_foto(obra / "tabla.xlsx")
    with pytest.raises(PlanoNoComponible, match="tabla 'T1': tiene imágenes o dibujos.*Excel no está instalado"):
        componer_plano(leer_proyecto(_plano(obra)).hojas[0].plano, obra / "salida.pdf")
    assert not (obra / "salida.pdf").exists()


@requiere_narrow
def test_si_se_sale_del_area_no_se_abre_excel(obra, excel_falso):  # noqa: F811
    pedidos = excel_falso()
    _con_foto(obra / "tabla.xlsx")
    with pytest.raises(PlanoNoComponible, match="tabla 'T1'"):
        componer_plano(leer_proyecto(_plano(obra, centro_mm=[650, 150])).hojas[0].plano, obra / "salida.pdf")
    assert pedidos() == []


@requiere_narrow
def test_el_bat_y_el_boton_dan_lo_mismo(obra, excel_falso, capsys):  # noqa: F811
    """Componer.bat (la orden `componer`) y «Componer PDF» (componer_archivo_proyecto): igual con Excel y sin él."""
    from componedor.cli import main

    _con_foto(obra / "tabla.xlsx")
    ruta = _plano(obra)
    excel_falso()
    assert main(["componer", str(ruta), "--salida", str(obra / "bat.pdf")]) == 0
    componer_archivo_proyecto(ruta, obra / "boton.pdf", formato=obra / "formato.json")
    imagen = lambda p: pymupdf.open(p)[0].get_pixmap(dpi=60).samples  # noqa: E731
    assert imagen(obra / "bat.pdf") == imagen(obra / "boton.pdf")
    capsys.readouterr()

    excel_falso(SIN_EXCEL)
    _con_foto(obra / "tabla.xlsx", "A2")  # otro libro: no está guardado
    assert main(["componer", str(ruta), "--salida", str(obra / "bat2.pdf")]) != 0
    del_bat = capsys.readouterr().err
    with pytest.raises(ValueError) as e:
        componer_archivo_proyecto(ruta, obra / "boton2.pdf", formato=obra / "formato.json")
    motivo = "tabla 'T1': tiene imágenes o dibujos, y esos solo los puede convertir Excel. «tabla.xlsx» no se pudo"
    assert motivo in del_bat and motivo in str(e.value)
    assert not (obra / "bat2.pdf").exists() and not (obra / "boton2.pdf").exists()
