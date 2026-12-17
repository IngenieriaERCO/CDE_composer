"""Un símbolo de convenciones recortado de una región de un DXF (etapa 4, subfase 1).

Casi todo con un Exportador simulado (tests/exportador_cli_falso.py); una prueba usa el
`cde-exporter` de verdad con una región pequeña de VIA_PLANTA (se salta si no están)."""

import json
import shutil
import sys
from pathlib import Path

import pymupdf
import pytest
from conftest import requiere_arial
from test_biblioteca_simbolos import CONVENCIONES, _dibujos
from test_simbolos import _plano, biblioteca, entorno  # noqa: F401 (fixtures)

from componedor.cli import main
from componedor.componer import componer_plano
from componedor.formato import cargar_formato
from componedor.simbolo_dxf import (
    PT_POR_MM,
    SimboloNoGuardado,
    casilla_util,
    recortar_simbolo,
)
from componedor.simbolos import MARGEN_MM, cargar_biblioteca

FALSO = (sys.executable, str(Path(__file__).parent / "exportador_cli_falso.py"))
CASILLA = (19.0, 8.1)
VENTANA = (100.0, 200.0, 140.0, 210.0)  # 40 × 10 m
FECHA = "2026-12-10"
RAIZ = Path(__file__).resolve().parents[1]
VIA_PLANTA = RAIZ / "data" / "input" / "bloques" / "VIA_PLANTA.dxf"
FILA_PANELES = (4705931.0, 2201165.6, 4705966.5, 2201173.4)  # una fila de paneles (*U251)
SE_SINTETICA = (4706079.0, 2201271.5, 4706094.0, 2201280.5)  # bloque «SE Sintetica», con texto


def _dxf(ruta: Path, entidades=None, **spec) -> Path:
    if entidades is None:  # dos rectángulos; el segundo se sale de la ventana y se recorta
        entidades = [{"tipo": "LWPOLYLINE", "capa": "A", "caja": [105, 202, 120, 208]},
                     {"tipo": "LWPOLYLINE", "capa": "B", "caja": [125, 201, 150, 209]}]
    ruta.write_text(json.dumps({"entidades": entidades, **spec}), encoding="utf-8")
    return ruta


def _recortar(carpeta: Path, dxf: Path, ident="panel", **kw):
    kw.setdefault("fecha", FECHA)
    kw.setdefault("para_borrar", carpeta / "_para_borrar")
    casilla = kw.pop("casilla", CASILLA)
    return recortar_simbolo(dxf, kw.pop("ventana", VENTANA), ident, kw.pop("descripcion", "PANEL"),
                            carpeta / "simbolos" / "indice.json", FALSO, casilla, **kw)


def _sin_cambios(carpeta: Path) -> bool:
    return not (carpeta / "simbolos").exists()


# --- guardar ------------------------------------------------------------------------------------

def test_sale_vector_sin_imagenes_ni_texto_y_llena_la_casilla(tmp_path):
    informe = _recortar(tmp_path, _dxf(tmp_path / "a.dxf"))
    assert informe.ruta_pdf == tmp_path / "simbolos" / "biblioteca" / "panel.pdf"
    with pymupdf.open(informe.ruta_pdf) as doc:
        page = doc[0]
        assert doc.page_count == 1 and page.get_images(full=True) == []
        assert page.get_text("words") == []
        dibujos = page.get_drawings()
        assert len(dibujos) == informe.trazos == 2
        ancho, alto = informe.tamano_mm
        assert page.rect.width / PT_POR_MM == pytest.approx(ancho + 2 * MARGEN_MM, abs=0.01)
        assert page.rect.height / PT_POR_MM == pytest.approx(alto + 2 * MARGEN_MM, abs=0.01)
    # Escala exacta: el dibujo llena el ancho o el alto de la casilla, sin pasarse.
    assert max(ancho / CASILLA[0], alto / CASILLA[1]) == pytest.approx(1, abs=0.002)
    assert ancho <= CASILLA[0] + 0.1 and alto <= CASILLA[1] + 0.1
    assert informe.pasadas >= 2
    datos = json.loads((tmp_path / "simbolos" / "indice.json").read_text(encoding="utf-8"))
    (entrada,) = datos["simbolos"]
    assert datos["version"] == 2 and entrada["id"] == "panel" and entrada["tipo"] == "vector"
    assert entrada["descripcion"] == "PANEL" and entrada["fecha"] == FECHA
    assert entrada["trazos"] == 2 and entrada["margen_mm"] == MARGEN_MM
    origen = entrada["origen"]
    assert origen["clase"] == "dxf_zona" and origen["dxf"] == "a.dxf"
    assert origen["ventana_cad"] == list(VENTANA) and origen["escala"].startswith("1:")
    assert len(origen["sha256"]) == 64 and "excluir_capas" not in origen
    # La biblioteca lo lee como un símbolo más.
    simbolo = cargar_biblioteca(tmp_path / "simbolos" / "indice.json").simbolos["panel"]
    assert simbolo.trazos == 2


def test_el_dxf_solo_se_lee(tmp_path):
    dxf = _dxf(tmp_path / "a.dxf")
    antes = dxf.read_bytes()
    _recortar(tmp_path, dxf)
    assert dxf.read_bytes() == antes


@requiere_arial
def test_cabe_en_la_casilla_al_componer(entorno):  # noqa: F811
    formato = cargar_formato(entorno / "formato.json", usar_plantilla=False)
    casilla = casilla_util(formato)
    recortar_simbolo(_dxf(entorno / "a.dxf"), VENTANA, "recorte", "RECORTE",
                     entorno / "simbolos" / "indice.json", FALSO, casilla, fecha=FECHA)
    resultado = componer_plano(_plano(entorno, [{"simbolo": "recorte"}]), entorno / "con.pdf")
    (colocado,) = resultado.simbolos  # componer verifica trazos y caja en la casilla
    assert colocado.simbolo.id == "recorte"
    assert colocado.escala == pytest.approx(1, abs=0.003)  # entra sin reducirlo


@requiere_arial
def test_un_plano_que_no_lo_usa_queda_identico(entorno):  # noqa: F811
    antes = componer_plano(_plano(entorno, CONVENCIONES), entorno / "antes.pdf")
    casilla = casilla_util(cargar_formato(entorno / "formato.json", usar_plantilla=False))
    recortar_simbolo(_dxf(entorno / "a.dxf"), VENTANA, "recorte", "RECORTE",
                     entorno / "simbolos" / "indice.json", FALSO, casilla, fecha=FECHA)
    despues = componer_plano(_plano(entorno, CONVENCIONES), entorno / "despues.pdf")
    assert _dibujos(entorno / "despues.pdf") == _dibujos(entorno / "antes.pdf")
    assert [s.simbolo.id for s in despues.simbolos] == [s.simbolo.id for s in antes.simbolos]
    assert despues.advertencias == antes.advertencias


# --- texto: entra tal cual (recorte literal), con aviso de tamaño ------------------------------

TEXTO = {"tipo": "TEXT", "capa": "ROTULOS", "texto": "C1", "punto": [110, 205]}
RECT_A = {"tipo": "LWPOLYLINE", "capa": "A", "caja": [105, 202, 120, 208]}


def test_el_texto_entra_al_simbolo_tal_cual_y_avisa_la_letra_mas_pequena(tmp_path):
    chica = {**TEXTO, "tipo": "MTEXT", "texto": "C2", "capa": "Notas", "punto": [112, 204], "altura": 0.4}
    informe = _recortar(tmp_path, _dxf(tmp_path / "a.dxf", [RECT_A, TEXTO, chica]))
    k = 1000 / informe.denominador  # mm de papel por m del dibujo, a la escala final
    t = informe.texto
    assert t.lineas == 2 and t.capas == ["Notas", "ROTULOS"]
    assert t.altura_min_mm == pytest.approx(0.4 * k, rel=0.01)  # la de C2, no la de C1 (2 m)
    assert t.ilegible and "probablemente ilegible" in t.aviso() and "0,8 mm" in t.aviso()
    with pymupdf.open(informe.ruta_pdf) as doc:  # literal: los trazos del texto y su capa invisible
        page = doc[0]
        assert len(page.get_drawings()) == informe.trazos == 3 and page.get_images(full=True) == []
        assert sorted(w[4] for w in page.get_text("words")) == ["C1", "C2"]
    datos = json.loads((tmp_path / "simbolos" / "indice.json").read_text(encoding="utf-8"))
    assert "excluir_capas" not in datos["simbolos"][0]["origen"]


def test_texto_legible_sin_aviso_de_ilegible(tmp_path):
    informe = _recortar(tmp_path, _dxf(tmp_path / "a.dxf", [RECT_A, TEXTO]))
    assert informe.texto.altura_min_mm == pytest.approx(2.0 * 1000 / informe.denominador, rel=0.01)
    assert informe.texto.altura_min_mm > 0.8 and not informe.texto.ilegible
    assert "ilegible" not in informe.texto.aviso()


def test_quitar_capas_es_voluntario(tmp_path):
    dxf = _dxf(tmp_path / "a.dxf", [RECT_A, TEXTO, {**RECT_A, "capa": "ROTULOS", "caja": [106, 203, 108, 204]}])
    informe = _recortar(tmp_path, dxf, excluir_capas=["ROTULOS"])  # también se va el dibujo de esa capa
    assert informe.texto is None and informe.trazos == 1
    datos = json.loads((tmp_path / "simbolos" / "indice.json").read_text(encoding="utf-8"))
    assert datos["simbolos"][0]["origen"]["excluir_capas"] == ["ROTULOS"]


def test_texto_sin_capa_invisible_no_inventa_la_altura():
    from componedor.simbolo_dxf import medir_texto
    manifiesto = {"entities": {"by_layer": [{"entity_type": "MTEXT", "layer": "T", "count": 1}]}}
    with pymupdf.open() as doc:
        t = medir_texto(doc.new_page(), manifiesto)
    assert t.altura_min_mm is None and not t.ilegible
    assert "no se pudo medir" in t.aviso() and "capa de texto invisible" in t.aviso()
    with pymupdf.open() as doc:
        assert medir_texto(doc.new_page(), {}) is None


@requiere_arial
def test_un_simbolo_con_texto_se_compone(entorno):  # noqa: F811
    casilla = casilla_util(cargar_formato(entorno / "formato.json", usar_plantilla=False))
    recortar_simbolo(_dxf(entorno / "a.dxf", [RECT_A, TEXTO]), VENTANA, "con_texto", "CON TEXTO",
                     entorno / "simbolos" / "indice.json", FALSO, casilla, fecha=FECHA)
    resultado = componer_plano(_plano(entorno, [{"simbolo": "con_texto"}]), entorno / "con.pdf")
    (colocado,) = resultado.simbolos  # componer verifica trazos y caja en la casilla
    assert colocado.escala == pytest.approx(1, abs=0.003)


# --- otros rechazos -----------------------------------------------------------------------

@pytest.mark.parametrize("spec, mensaje", [
    ({"imagen": True}, "imagen"),
    ({"mascara": True}, "máscara"),
    ({"no_recortadas": 2}, "2 entidad(es) no se pudieron recortar"),
    ({"escala_no_garantizada": True}, "no garantiza la escala"),
    ({"falla": "DXF ilegible"}, "DXF ilegible"),
])
def test_lo_que_no_sirve_como_simbolo_se_rechaza(tmp_path, spec, mensaje):
    with pytest.raises(SimboloNoGuardado, match=mensaje.replace("(", r"\(").replace(")", r"\)")):
        _recortar(tmp_path, _dxf(tmp_path / "a.dxf", **spec))
    assert _sin_cambios(tmp_path)


def test_region_vacia_o_mal_dada(tmp_path):
    with pytest.raises(SimboloNoGuardado, match="nada dibujado"):
        _recortar(tmp_path, _dxf(tmp_path / "a.dxf", []))
    with pytest.raises(SimboloNoGuardado, match="xmax > xmin"):
        _recortar(tmp_path, _dxf(tmp_path / "a.dxf"), ventana=(140, 200, 100, 210))
    with pytest.raises(SimboloNoGuardado, match="solo letras"):
        _recortar(tmp_path, _dxf(tmp_path / "a.dxf"), ident="con espacio")
    assert _sin_cambios(tmp_path)


def test_indice_version_1_pide_migrar(tmp_path):
    (tmp_path / "simbolos").mkdir()
    (tmp_path / "simbolos" / "indice.json").write_text('{"version": 1}', encoding="utf-8")
    with pytest.raises(SimboloNoGuardado, match="migrar-simbolos"):
        _recortar(tmp_path, _dxf(tmp_path / "a.dxf"))


# --- id que ya existe -------------------------------------------------------------------------

def test_un_id_que_ya_existe_no_se_sobrescribe_sin_reemplazar(tmp_path):
    _recortar(tmp_path, _dxf(tmp_path / "a.dxf"), descripcion="VIEJO")
    pdf = tmp_path / "simbolos" / "biblioteca" / "panel.pdf"
    indice = tmp_path / "simbolos" / "indice.json"
    pdf_viejo, indice_viejo = pdf.read_bytes(), indice.read_text(encoding="utf-8")
    otro = _dxf(tmp_path / "b.dxf", [{"tipo": "LWPOLYLINE", "capa": "A", "caja": [101, 201, 139, 209]}])
    with pytest.raises(SimboloNoGuardado, match="Ya hay un símbolo «panel».*no se sobrescribe"):
        _recortar(tmp_path, otro, descripcion="NUEVO")
    assert pdf.read_bytes() == pdf_viejo and indice.read_text(encoding="utf-8") == indice_viejo
    assert not (tmp_path / "_para_borrar").exists()
    # Con reemplazar: lo viejo se MUEVE a _para_borrar/simbolos_<fecha>/ y queda una sola entrada.
    informe = _recortar(tmp_path, otro, descripcion="NUEVO", reemplazar=True)
    (carpeta,) = (tmp_path / "_para_borrar").iterdir()
    assert carpeta.name.startswith("simbolos_")
    assert (carpeta / "panel.pdf").read_bytes() == pdf_viejo
    assert (carpeta / "indice.json").read_text(encoding="utf-8") == indice_viejo
    assert sorted(informe.movidos) == sorted([carpeta / "panel.pdf", carpeta / "indice.json"])
    datos = json.loads(indice.read_text(encoding="utf-8"))
    assert [(s["id"], s["descripcion"]) for s in datos["simbolos"]] == [("panel", "NUEVO")]
    assert pdf.read_bytes() != pdf_viejo


def test_otro_id_se_agrega_al_final_sin_tocar_los_demas(tmp_path):
    _recortar(tmp_path, _dxf(tmp_path / "a.dxf"), ident="uno")
    pdf_uno = (tmp_path / "simbolos" / "biblioteca" / "uno.pdf").read_bytes()
    _recortar(tmp_path, _dxf(tmp_path / "a.dxf"), ident="dos")
    datos = json.loads((tmp_path / "simbolos" / "indice.json").read_text(encoding="utf-8"))
    assert [s["id"] for s in datos["simbolos"]] == ["uno", "dos"]
    assert (tmp_path / "simbolos" / "biblioteca" / "uno.pdf").read_bytes() == pdf_uno


# --- la orden de la línea de comandos ----------------------------------------------------------

def test_orden_recortar_simbolo(entorno, capsys):  # noqa: F811
    config = entorno / "componedor.json"
    (entorno / "resultados").mkdir(exist_ok=True)
    config.write_text(json.dumps({
        "version": 1, "formato": "formato.json",
        "editor": {"paquetes": "input", "salida": "editor"},
        "componer": {"resultados": "resultados"},
        "exportador": {"comando": list(FALSO), "trabajo": "trabajo", "estilo_impresion": None}}),
        encoding="utf-8")
    dxf = _dxf(entorno / "a.dxf", [{"tipo": "LWPOLYLINE", "capa": "A", "caja": [105, 202, 120, 208]},
                                   TEXTO])
    args = ["recortar-simbolo", str(dxf), "--ventana", *map(str, VENTANA), "--id", "recorte",
            "--descripcion", "RECORTE", "--config", str(config)]
    assert main(args) == 0  # con texto también se guarda (literal), con el aviso del tamaño
    salida = capsys.readouterr().out
    assert "Símbolo «recorte» guardado" in salida and "Aviso: El recorte trae texto" in salida
    simbolo = cargar_biblioteca(entorno / "simbolos" / "indice.json").simbolos["recorte"]
    casilla = casilla_util(cargar_formato(entorno / "formato.json", usar_plantilla=False))
    assert max(simbolo.tamano_mm[0] / casilla[0], simbolo.tamano_mm[1] / casilla[1]) == \
        pytest.approx(1, abs=0.002)


# --- con el Exportador de verdad ----------------------------------------------------------------

@pytest.mark.skipif(shutil.which("cde-exporter") is None or not VIA_PLANTA.is_file(),
                    reason="hace falta cde-exporter y data/input/bloques/VIA_PLANTA.dxf")
def test_region_de_via_planta_con_el_exportador_real(tmp_path):
    from componedor.ctb_exportador import carpeta_ctb_del_exportador
    from componedor.estilos_impresion import elegir

    formato = cargar_formato(RAIZ / "formatos" / "A1_ERCO.json", usar_plantilla=False)
    casilla = casilla_util(formato)
    estilo = elegir(carpeta_ctb_del_exportador(("cde-exporter",)), "CTB_ERCO_V2.ctb")
    antes = VIA_PLANTA.stat()
    informe = recortar_simbolo(VIA_PLANTA, FILA_PANELES, "paneles", "PANELES SOLARES",
                               tmp_path / "simbolos" / "indice.json", ("cde-exporter",), casilla,
                               estilo=estilo, imprimir_transparencia=False, fecha=FECHA)
    with pymupdf.open(informe.ruta_pdf) as doc:
        page = doc[0]
        assert page.get_images(full=True) == [] and page.get_text("words") == []
        assert len(page.get_drawings()) == informe.trazos > 0
    ancho, alto = informe.tamano_mm
    assert max(ancho / casilla[0], alto / casilla[1]) == pytest.approx(1, abs=0.002)
    assert ancho <= casilla[0] + 0.1 and alto <= casilla[1] + 0.1
    datos = json.loads((tmp_path / "simbolos" / "indice.json").read_text(encoding="utf-8"))
    assert datos["simbolos"][0]["origen"]["ctb"] == "CTB_ERCO_V2.ctb"
    assert informe.texto is None  # la fila de paneles no trae texto
    # SE Sintetica: su texto (capa 0-Detalles, que también dibuja) ahora entra tal cual, con aviso.
    se = recortar_simbolo(VIA_PLANTA, SE_SINTETICA, "se_sintetica", "SUBESTACIÓN",
                          tmp_path / "simbolos" / "indice.json", ("cde-exporter",), casilla,
                          estilo=estilo, imprimir_transparencia=False, fecha=FECHA)
    assert se.texto is not None and "0-Detalles" in se.texto.capas
    # 0,0147 m de letra (la del DXF) a la escala final, con la altura de mayúscula de la fuente.
    assert se.texto.altura_min_mm == pytest.approx(0.0147081 * 1000 / se.denominador, rel=0.08)
    assert se.texto.ilegible
    despues = VIA_PLANTA.stat()  # VIA_PLANTA solo se leyó
    assert (despues.st_size, despues.st_mtime_ns) == (antes.st_size, antes.st_mtime_ns)
