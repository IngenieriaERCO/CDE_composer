"""Convertir una tabla con el Excel instalado (tablas_con_excel.py y excel_com.py), sin Excel: el proceso que lo maneja
es uno falso que escribe un PDF, y los objetos de Excel, dobles. La última, con el Excel de verdad, solo si se pide."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import openpyxl
import pymupdf
import pytest

from componedor import excel_com, tablas_con_excel
from componedor.proceso_windows import ES_WINDOWS, ProcesoAjeno
from componedor.tablas_con_excel import ErrorExcel, carpeta_guardadas, tabla_de_excel

ZONA = pymupdf.Rect(18, 18, 218, 118)  # 200 × 100 pt
solo_windows = pytest.mark.skipif(not ES_WINDOWS, reason="solo Windows")


@pytest.fixture
def libro(tmp_path):
    wb = openpyxl.Workbook()
    wb.active.title = "Hoja1"
    wb.active["A1"] = "INVENTADO"
    ruta = tmp_path / "tabla de prueba.xlsx"
    wb.save(ruta)
    return ruta


@pytest.fixture(autouse=True)
def guardadas_propias(tmp_path, monkeypatch):
    monkeypatch.setattr(tablas_con_excel.temporal_local, "carpeta_temporal", lambda: tmp_path / "local" / "temporal")


def _pdf_de_excel(ruta, paginas=1, con_zona=True):
    """Como el de Excel: todo recortado al rango (con un texto y una línea que se salen de él)."""
    with pymupdf.open() as doc:
        for _ in range(paginas):
            p = doc.new_page(width=842, height=595)
            if con_zona:
                p.draw_line((0, 60), (500, 60), color=(1, 0, 0))
                p.insert_text((30, 50), "INVENTADO")
                x = p.get_contents()[0]
                r = ZONA
                recorte = f"q {r.x0} {595 - r.y1} {r.width} {r.height} re W* n\n".encode()
                doc.update_stream(x, recorte + b"\n".join(doc.xref_stream(c) for c in p.get_contents()) + b"\nQ")
                p.set_contents(x)
        doc.save(ruta)


FALSO = """
import json, shutil, sys, time
pedido = json.loads(sys.stdin.buffer.read())
with open({registro!r}, "a", encoding="utf-8") as f:
    f.write(json.dumps(pedido) + "\\n")
{cuerpo}
"""


@pytest.fixture
def excel_falso(tmp_path, monkeypatch):
    """excel_falso(cuerpo) pone un proceso falso en lugar de excel_com.py; devuelve los pedidos que recibió."""
    registro = tmp_path / "pedidos.txt"
    listo = tmp_path / "de_excel.pdf"
    _pdf_de_excel(listo)

    def poner(cuerpo=None):
        cuerpo = cuerpo or f"shutil.copy({str(listo)!r}, pedido['salida']); print(json.dumps({{'listo': True}}))"
        guion = tmp_path / "falso.py"
        guion.write_text(FALSO.format(registro=str(registro), cuerpo=cuerpo), encoding="utf-8")
        monkeypatch.setattr(tablas_con_excel, "COMANDO", (sys.executable, str(guion)))
        return lambda: ([json.loads(x) for x in registro.read_text(encoding="utf-8").splitlines()]
                        if registro.exists() else [])
    return poner


# --- la conversión ------------------------------------------------------------------------------------------

def test_da_el_rango_recortado_y_en_vector(libro, excel_falso):
    pedidos = excel_falso()
    x = tabla_de_excel(libro, "Hoja1", "$a$1:c9")
    assert x.convertida and (round(x.ancho_pt), round(x.alto_pt)) == (200, 100)
    assert pedidos()[0]["hoja"] == "Hoja1" and pedidos()[0]["rango"] == "A1:C9"
    with pymupdf.open(x.pdf) as doc:
        assert "INVENTADO" in doc[0].get_text() and doc[0].get_drawings() and not doc[0].get_images()


def test_excel_recibe_una_copia_y_no_queda_nada_temporal(libro, excel_falso):
    antes = libro.read_bytes()
    pedidos = excel_falso()
    tabla_de_excel(libro, "Hoja1", "A1:C9")
    copia = Path(pedidos()[0]["libro"])
    assert copia != libro and not copia.exists() and libro.read_bytes() == antes
    assert list(tablas_con_excel.temporal_local.carpeta_temporal().iterdir()) == []


def test_solo_convierte_si_cambia_el_libro_la_hoja_o_el_rango(libro, excel_falso):
    pedidos = excel_falso()
    tabla_de_excel(libro, "Hoja1", "A1:C9")
    os.utime(libro)  # otra fecha, mismo contenido
    assert not tabla_de_excel(libro, "Hoja1", "A1:C9").convertida and len(pedidos()) == 1
    assert tabla_de_excel(libro, "Hoja1", "A1:D9").convertida
    assert tabla_de_excel(libro, "Hoja2", "A1:C9").convertida
    wb = openpyxl.load_workbook(libro)
    wb.active["A1"] = "OTRO"
    wb.save(libro)
    assert tabla_de_excel(libro, "Hoja1", "A1:C9").convertida and len(pedidos()) == 4


def test_un_pdf_guardado_danado_se_convierte_otra_vez(libro, excel_falso):
    excel_falso()
    x = tabla_de_excel(libro, "Hoja1", "A1:C9")
    x.pdf.write_bytes(b"roto")
    assert tabla_de_excel(libro, "Hoja1", "A1:C9").convertida


def test_lo_que_no_se_usa_se_borra_y_lo_reciente_no(libro, excel_falso):
    excel_falso()
    a = tabla_de_excel(libro, "Hoja1", "A1:C9").pdf
    b = tabla_de_excel(libro, "Hoja1", "A1:C8").pdf
    viejo = time.time() - (tablas_con_excel.DIAS_SIN_USO + 1) * 86400
    os.utime(a, (viejo, viejo))
    tabla_de_excel(libro, "Hoja1", "A1:C7")
    assert not a.exists() and b.exists()


# --- cuando no se puede: un motivo claro, sin rutas y sin PDF -------------------------------------------------

def _falla(libro, codigo, texto, rango="A1:C9"):
    with pytest.raises(ErrorExcel, match=texto) as e:
        tabla_de_excel(libro, "Hoja1", rango)
    assert e.value.codigo == codigo and str(libro.parent) not in str(e.value)
    assert not list(carpeta_guardadas().glob("*")) if carpeta_guardadas().exists() else True


def test_sin_excel(libro, excel_falso):
    excel_falso("print(json.dumps({'error': 'sin_excel', 'mensaje': 'Excel no está instalado en este equipo'}))")
    _falla(libro, "sin_excel", "«tabla de prueba.xlsx».*Excel no está instalado")


def test_ocupado_se_intenta_una_vez_mas(libro, excel_falso):
    pedidos = excel_falso("print(json.dumps({'error': 'ocupado', 'mensaje': 'Excel estaba ocupado'}))")
    _falla(libro, "ocupado", "ocupado")
    assert len(pedidos()) == 2


def test_excel_colgado_se_corta(libro, excel_falso, monkeypatch):
    excel_falso("time.sleep(60)")
    monkeypatch.setattr(tablas_con_excel, "TIEMPO_S", 1.0)
    inicio = time.monotonic()
    _falla(libro, "fallo", "no respondió")
    assert time.monotonic() - inicio < 20


def test_el_proceso_se_cae(libro, excel_falso):
    excel_falso("sys.exit(3)")
    _falla(libro, "fallo", "se cerró el proceso")


def test_mas_de_una_pagina(libro, excel_falso, tmp_path):
    _pdf_de_excel(tmp_path / "dos.pdf", paginas=2)
    excel_falso(f"shutil.copy({str(tmp_path / 'dos.pdf')!r}, pedido['salida']); print(json.dumps({{'listo': True}}))")
    _falla(libro, "fallo", "demasiado grande")


def test_rango_vacio(libro, excel_falso, tmp_path):
    _pdf_de_excel(tmp_path / "nada.pdf", con_zona=False)
    excel_falso(f"shutil.copy({str(tmp_path / 'nada.pdf')!r}, pedido['salida']); print(json.dumps({{'listo': True}}))")
    _falla(libro, "fallo", "vacío")


def test_con_clave_o_danado_ni_siquiera_abre_excel(libro, excel_falso):
    pedidos = excel_falso()
    libro.write_bytes(b"\xd0\xcf\x11\xe0 cifrado")
    _falla(libro, "no_abre", "tiene clave o está cifrado")
    assert pedidos() == []


@pytest.mark.parametrize("rango", ["A1", "A:C", "A1:C9;D1", "=HOY()", "Hoja2!A1:B2"])
def test_rango_invalido(libro, excel_falso, rango):
    pedidos = excel_falso()
    _falla(libro, "fallo", "no es válido", rango)
    assert pedidos() == []


@solo_windows
def test_la_copia_conserva_la_marca_de_descargado(libro, excel_falso, tmp_path):
    marca = b"[ZoneTransfer]\r\nZoneId=3\r\n"
    Path(str(libro) + ":Zone.Identifier").write_bytes(marca)
    visto = tmp_path / "visto.bin"
    excel_falso(f"shutil.copy(pedido['libro'] + ':Zone.Identifier', {str(visto)!r}); sys.exit(1)")
    _falla(libro, "fallo", "se cerró")
    assert visto.read_bytes() == marca


# --- cerrar solo el Excel propio -----------------------------------------------------------------------------

@solo_windows
def test_proceso_ajeno_cierra_ese_y_no_otro_programa():
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        assert ProcesoAjeno.abrir(p.pid, "EXCEL.EXE") is None  # no es Excel: ni se toca
        assert ProcesoAjeno.abrir(None, "EXCEL.EXE") is None and p.poll() is None
        x = ProcesoAjeno.abrir(p.pid, Path(sys.executable).name)
        assert x is not None and x.cerrar_si_sigue(0.0)
        assert p.wait(timeout=10) == 1 and not x.cerrar_si_sigue(0.0)
        x.soltar()
        x.soltar()
    finally:
        p.kill()


class _Doble:
    """Un objeto de Excel falso: recuerda lo que se le pone."""

    def __init__(self, **kw):
        self.__dict__.update(kw)


class ErrorCom(Exception):
    def __init__(self, hresult, texto):
        super().__init__(texto)
        self.hresult, self.details = hresult, (texto, None)


class ExcelDoble(_Doble):
    def __init__(self, libros=0, visible=False, al_exportar=None, al_abrir=None):
        self.llamadas = []
        self.hoja = _Doble(PageSetup=_Doble(), Range=lambda r: _Doble(Width=300, Height=100),
                           ExportAsFixedFormat=al_exportar or (lambda *a: self.llamadas.append(("exportar", a))))
        self.abiertos = libros
        self.Workbooks = self
        self.Visible, self.UserControl, self.ActivePrinter = visible, False, "Impresora"
        self._al_abrir = al_abrir

    @property
    def Count(self):
        return self.abiertos

    def Open(self, *a):
        self.llamadas.append(("abrir", a, self.AutomationSecurity, self.EnableEvents))
        if self._al_abrir:
            raise self._al_abrir
        self.abiertos += 1
        return _Doble(Worksheets=lambda n: self.hoja, Close=self._cerrar)

    def _cerrar(self, guardar):
        self.llamadas.append(("cerrar", guardar))
        self.abiertos -= 1

    def Quit(self):
        self.llamadas.append(("salir",))


def test_abre_sin_macros_solo_lectura_y_sale_sin_guardar():
    x = ExcelDoble()
    excel_com.convertir(x, "l.xlsx", "Hoja1", "A1:C9", "s.pdf")
    assert x.llamadas == [("abrir", ("l.xlsx", 0, True), 3, False), ("exportar", (0, "s.pdf", 0, False, False)),
                          ("cerrar", False), ("salir",)]
    p = x.hoja.PageSetup
    assert (p.PrintArea, p.Orientation, p.Zoom, p.FitToPagesWide, p.FitToPagesTall) == ("A1:C9", 2, False, 1, 1)
    assert not hasattr(x, "AskToUpdateLinks") and not hasattr(x, "IgnoreRemoteRequests")  # quedarían guardadas


@pytest.mark.parametrize("kw", [{"libros": 1}, {"visible": True}])
def test_un_excel_en_uso_no_se_toca(kw):
    x = ExcelDoble(**kw)
    with pytest.raises(excel_com.Fallo) as e:
        excel_com.convertir(x, "l.xlsx", "Hoja1", "A1:C9", "s.pdf")
    assert e.value.codigo == "ocupado" and x.llamadas == []


def test_un_libro_del_usuario_que_cayo_en_este_excel_queda_abierto(capsys):
    x = ExcelDoble()
    x.hoja.ExportAsFixedFormat = lambda *a: setattr(x, "abiertos", x.abiertos + 1)
    excel_com.convertir(x, "l.xlsx", "Hoja1", "A1:C9", "s.pdf")
    assert ("salir",) not in x.llamadas and x.Visible and x.UserControl and x.DisplayAlerts and x.EnableEvents
    assert json.loads(capsys.readouterr().out) == {"ajeno": True}


def test_si_excel_falla_igual_se_cierra():
    def falla(*a):
        raise ErrorCom(-2146827284, "No se puede guardar C:\\Users\\alguien\\x.pdf")
    x = ExcelDoble(al_exportar=falla)
    with pytest.raises(excel_com.Fallo) as e:
        excel_com.convertir(x, "l.xlsx", "Hoja1", "A1:C9", "s.pdf")
    assert e.value.codigo == "fallo" and "alguien" not in str(e.value) and x.llamadas[-1] == ("salir",)


def test_llamada_rechazada_es_ocupado():
    x = ExcelDoble(al_abrir=ErrorCom(-2147418111, "La llamada fue rechazada"))
    with pytest.raises(excel_com.Fallo) as e:
        excel_com.convertir(x, "l.xlsx", "Hoja1", "A1:C9", "s.pdf")
    assert e.value.codigo == "ocupado"


def test_sin_impresora():
    class SinPagina(_Doble):
        @property
        def PageSetup(self):
            raise ErrorCom(-2146827284, "No hay impresoras")
    x = ExcelDoble()
    x.hoja, x.ActivePrinter = SinPagina(), ""
    with pytest.raises(excel_com.Fallo, match="impresora instalada") as e:
        excel_com.convertir(x, "l.xlsx", "Hoja1", "A1:C9", "s.pdf")
    assert e.value.codigo == "sin_impresora"


def test_excel_sin_instalar(monkeypatch):
    cliente = pytest.importorskip("comtypes.client")
    error = OSError()
    error.winerror = -2147221005

    def no_hay(*a, **kw):
        raise error
    monkeypatch.setattr(cliente, "CreateObject", no_hay)
    with pytest.raises(excel_com.Fallo, match="no está instalado") as e:
        excel_com.crear_excel()
    assert e.value.codigo == "sin_excel"


# --- la orden tabla-pdf y el Excel de verdad -----------------------------------------------------------------

def test_orden_tabla_pdf_con_excel(libro, excel_falso, tmp_path, capsys):
    from componedor.cli import main

    excel_falso()
    salida = tmp_path / "salida.pdf"
    assert main(["tabla-pdf", str(libro), "--con-excel", "--rango", "A1:C9", "--salida", str(salida)]) == 0
    assert salida.is_file() and "convertida ahora" in capsys.readouterr().out


def test_orden_tabla_pdf_sin_excel_lo_dice(libro, excel_falso, tmp_path, capsys):
    from componedor.cli import main

    excel_falso("print(json.dumps({'error': 'sin_excel', 'mensaje': 'Excel no está instalado en este equipo'}))")
    salida = tmp_path / "salida.pdf"
    assert main(["tabla-pdf", str(libro), "--con-excel", "--salida", str(salida)]) != 0
    assert "Excel no está instalado" in capsys.readouterr().err and not salida.exists()


@pytest.mark.skipif(os.environ.get("COMPONEDOR_EXCEL_REAL") != "1",
                    reason="abre el Excel instalado: COMPONEDOR_EXCEL_REAL=1 para correrla")
def test_con_el_excel_de_verdad(tmp_path):
    """Imagen sobre las celdas y gráfico, inventados; sin bordes en las celdas de afuera."""
    from openpyxl.chart import BarChart, Reference
    from openpyxl.drawing.image import Image
    from PIL import Image as Foto

    Foto.new("RGB", (60, 40), (200, 30, 30)).save(tmp_path / "foto.png")
    wb = openpyxl.Workbook()
    ws = wb.active
    for f, v in enumerate([3, 5, 2], start=1):
        ws.append([f"P{f}", v])
    grafico = BarChart()
    grafico.add_data(Reference(ws, min_col=2, min_row=1, max_row=3))
    ws.add_chart(grafico, "D6")
    ws.add_image(Image(str(tmp_path / "foto.png")), "D1")
    ruta = tmp_path / "real.xlsx"
    wb.save(ruta)
    x = tabla_de_excel(ruta, ws.title, "A1:L25")
    with pymupdf.open(x.pdf) as doc:
        assert "P2" in doc[0].get_text() and len(doc[0].get_images()) == 1 and len(doc[0].get_drawings()) > 3
    esperado = 12 * 64 * 0.75  # 12 columnas de 64 píxeles
    assert abs(x.ancho_pt / esperado - 1) < 0.12
