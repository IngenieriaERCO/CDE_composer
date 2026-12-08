"""Cuadro de título por detalle: nombre por defecto, lectura del plano, medidas y dónde va."""

import json
from pathlib import Path

import pytest

from componedor.configuracion import ConfigInvalida, leer_config_titulos
from componedor.etiquetas_escala import DetalleParaEtiqueta, colocar, colocar_etiquetas
from componedor.fuente import cargar_fuente
from componedor.titulo_detalle import (
    ALTURA_MM,
    INTERLINEA_MM,
    TituloDetalle,
    leer_titulo,
    nombre_por_defecto,
    tamano_cuadro,
    titulo_para_guardar,
)
from conftest import ARIAL, requiere_arial

AREA = (22.7, 22.7, 662.4, 571.3)
TILDES = {"CIMENTACION": "CIMENTACIÓN", "UBICACION": "UBICACIÓN", "SUBESTACION": "SUBESTACIÓN"}


@pytest.fixture(scope="module")
def fuente():
    return cargar_fuente(ARIAL)


# --- nombre por defecto ------------------------------------------------------------------------

def test_nombre_sin_prefijo_con_espacios_y_sufijos():
    assert nombre_por_defecto("001_01_PLANTA_GENERAL.dxf") == "PLANTA GENERAL"
    assert nombre_por_defecto("012_11_PLANTA_REJILLAS_PARTE_1.DXF") == "PLANTA REJILLAS PARTE 1"
    assert nombre_por_defecto("003_04_PLANTA_UBICACION_SUBESTACION_GD_02") == \
        "PLANTA UBICACION SUBESTACION GD 02"
    # Sin el prefijo NNN_NN_ (o solo con un número) se deja todo.
    assert nombre_por_defecto("Corte_a-a.dxf") == "CORTE A-A"
    assert nombre_por_defecto("7_VISTA.dxf") == "7 VISTA"


@pytest.mark.parametrize("nombre", [
    "001_01_PLANTA_GENERAL_1-500_pb4a909_t",      # CTB derivada, sin transparencia
    "001_01_PLANTA_GENERAL_1-500_p7a663f_t",      # CTB V2
    "001_01_PLANTA_GENERAL_1-500_pb4a909",        # con transparencia
    "001_01_PLANTA_GENERAL_1-500_t",              # sin CTB
    "001_01_PLANTA_GENERAL_1-500",
    "001_01_PLANTA_GENERAL_1-12.5_p7a663f_t",     # escala con decimales
    "001_01_PLANTA_GENERAL_1-500_pb4a909_t_2",    # id repetido (otra ventana)
    "001_01_PLANTA_GENERAL_3fa9c2_1-500_pb4a909_t",  # nombre recortado: hash antes de la escala
])
def test_nombre_sin_el_sufijo_del_paquete(nombre):
    assert nombre_por_defecto(nombre) == "PLANTA GENERAL"


def test_el_sufijo_del_nombre_se_deja():
    # Sin «_1-N» no es sufijo de paquete: se deja («GD 02», una palabra «T» o «PB4A909»); la escala
    # sola sí se quita («A-A» queda).
    assert nombre_por_defecto("003_04_SUBESTACION_GD_02") == "SUBESTACION GD 02"
    assert nombre_por_defecto("010_02_CORTE_A-A_1-50") == "CORTE A-A"
    assert nombre_por_defecto("010_02_VIGA_T") == "VIGA T"
    assert nombre_por_defecto("010_02_TIPO_pb4a909_t") == "TIPO PB4A909 T"


def test_nombre_con_correcciones_de_tildes():
    assert nombre_por_defecto("004_05_PLANTA_DE_CIMENTACION_01.dxf", TILDES) == \
        "PLANTA DE CIMENTACIÓN 01"
    assert nombre_por_defecto("003_04_PLANTA_UBICACION_SUBESTACION_GD_02.dxf", TILDES) == \
        "PLANTA UBICACIÓN SUBESTACIÓN GD 02"
    # Solo palabras enteras: «CIMENTACIONES» no se toca.
    assert nombre_por_defecto("001_01_CIMENTACIONES", TILDES) == "CIMENTACIONES"


def test_config_de_correcciones(tmp_path):
    ruta = tmp_path / "componedor.json"
    ruta.write_text(json.dumps({"version": 1, "titulos": {"correcciones": {"seccion": "Sección"}}}),
                    encoding="utf-8")
    assert leer_config_titulos(ruta) == {"SECCION": "SECCIÓN"}
    ruta.write_text(json.dumps({"version": 1}), encoding="utf-8")
    assert leer_config_titulos(ruta) == {}
    assert leer_config_titulos(None) == {}
    ruta.write_text(json.dumps({"version": 1, "titulos": {"correcciones": {"A B": "C"}, "otra": 1}}),
                    encoding="utf-8")
    with pytest.raises(ConfigInvalida) as e:
        leer_config_titulos(ruta)
    assert "titulos.otra: clave desconocida" in str(e.value)
    assert "titulos.correcciones.A B: se esperaba una palabra" in str(e.value)


def test_el_componedor_json_del_repositorio_tiene_correcciones():
    correcciones = leer_config_titulos(Path(__file__).resolve().parents[1] / "componedor.json")
    assert correcciones["CIMENTACION"] == "CIMENTACIÓN" and correcciones["SECCION"] == "SECCIÓN"


# --- lectura del plano -------------------------------------------------------------------------

def test_leer_titulo_valido_y_de_vuelta():
    errores = []
    t = leer_titulo({"texto": "  Planta  de cimentación ", "marco": False,
                     "desplazamiento_mm": [1.5, -2]}, "detalles[0]", errores)
    assert errores == []
    assert t == TituloDetalle("Planta de cimentación", False, (1.5, -2.0))
    assert titulo_para_guardar(t) == {"texto": "Planta de cimentación", "marco": False,
                                      "desplazamiento_mm": [1.5, -2.0]}
    t = leer_titulo({"texto": "VISTA"}, "d", errores)
    assert t == TituloDetalle("VISTA", True, None) and titulo_para_guardar(t) == {"texto": "VISTA", "marco": True}


@pytest.mark.parametrize("valor, mensaje", [
    ("PLANTA", "detalles[0].titulo: se esperaba"),
    ({"texto": ""}, "detalles[0].titulo.texto: se esperaba el nombre"),
    ({"texto": "A\nB"}, "detalles[0].titulo.texto: va en una sola línea"),
    ({"texto": "X" * 121}, "detalles[0].titulo.texto: tiene 121 caracteres"),
    ({"texto": "A", "marco": "sí"}, "detalles[0].titulo.marco: se esperaba true o false"),
    ({"texto": "A", "desplazamiento_mm": [1]}, "detalles[0].titulo.desplazamiento_mm"),
    ({"texto": "A", "desplazamiento_mm": [1, True]}, "detalles[0].titulo.desplazamiento_mm"),
    ({"texto": "A", "color": "rojo"}, "detalles[0].titulo.color: clave desconocida"),
])
def test_leer_titulo_invalido(valor, mensaje):
    errores = []
    assert leer_titulo(valor, "detalles[0]", errores) is None
    assert any(e.startswith(mensaje) for e in errores), errores


# --- medidas y colocación ----------------------------------------------------------------------

@requiere_arial
def test_medidas_como_el_original(fuente):
    # PRGD, hoja 3: «PLANTA DE CIMENTACIÓN / ESC: 1:35», marco de 8,42 mm de alto.
    ancho, alto = tamano_cuadro(["PLANTA DE CIMENTACIÓN", "ESC: 1:35"], fuente)
    assert alto == pytest.approx(1.4 + 2.0 + 10 / 3 + 1.7) and abs(alto - 8.42) < 0.05
    assert ancho == pytest.approx(fuente.ancho_mm("PLANTA DE CIMENTACIÓN", 2.0) + 6.0)
    assert tamano_cuadro(["VISTA"], fuente)[1] == pytest.approx(1.4 + 2.0 + 1.7)


@requiere_arial
def test_titulo_debajo_centrado_con_nombre_y_escala(fuente):
    d = DetalleParaEtiqueta("a", (100.0, 200.0, 300.0, 260.0), 35.0,
                            titulo=TituloDetalle("Planta de cimentación"))
    textos, avisos, cuadros = colocar([d], AREA, [], fuente)
    (t,), (c,) = textos, cuadros
    assert avisos == [] and t.ruta == "titulo_detalle.a" and t.altura_mm == ALTURA_MM
    assert [l.texto for l in t.lineas] == ["PLANTA DE CIMENTACIÓN", "ESC: 1:35"]
    ancho, alto = tamano_cuadro(["PLANTA DE CIMENTACIÓN", "ESC: 1:35"], fuente)
    assert c.rect == pytest.approx((200 - ancho / 2, 197 - alto, 200 + ancho / 2, 197.0))
    assert c.marco and t.celda_mm == c.rect
    # Cada línea centrada; la primera con sus mayúsculas a 1,4 mm del borde superior.
    for linea in t.lineas:
        assert linea.base_mm[0] + linea.ancho_mm / 2 == pytest.approx(200)
    assert t.lineas[0].base_mm[1] == pytest.approx(197 - 1.4 - 2.0)
    assert t.lineas[0].base_mm[1] - t.lineas[1].base_mm[1] == pytest.approx(INTERLINEA_MM)
    assert t.lineas[1].base_mm[1] == pytest.approx(c.rect[1] + 1.7)


@requiere_arial
def test_titulo_sin_escala_es_una_linea_y_nunca_dos_escalas(fuente):
    d = DetalleParaEtiqueta("a", (100.0, 200.0, 300.0, 260.0), 35.0, con_etiqueta=False,
                            titulo=TituloDetalle("VISTA", marco=False))
    textos, avisos, cuadros = colocar([d], AREA, [], fuente)
    assert [l.texto for l in textos[0].lineas] == ["VISTA"] and not cuadros[0].marco
    con = DetalleParaEtiqueta("b", (100.0, 300.0, 300.0, 360.0), 35.0, titulo=TituloDetalle("VISTA"))
    textos, _, _ = colocar([con], AREA, [], fuente)
    assert [t.ruta for t in textos] == ["titulo_detalle.b"]  # sin la etiqueta ESC suelta


@requiere_arial
def test_titulo_encima_si_debajo_no_cabe_y_aviso_si_tampoco(fuente):
    d = DetalleParaEtiqueta("a", (100.0, 25.0, 300.0, 100.0), 50.0, titulo=TituloDetalle("VISTA"))
    (t,), avisos, (c,) = colocar([d], AREA, [], fuente)
    assert avisos == [] and c.rect[1] == pytest.approx(103.0)
    rosa = ("rosa_vientos", (100.0, 100.0, 300.0, 140.0))
    textos, avisos, cuadros = colocar([d], AREA, [rosa], fuente)
    assert textos == [] and cuadros == []
    assert avisos == ["Advertencia: no se dibujó el título «VISTA» del detalle 'a': no cabe a 3 mm "
                      "de su dibujo (debajo: se sale del área de dibujo; encima: se monta sobre "
                      "'rosa_vientos'). Muévalo a mano o mueva el detalle."]


@requiere_arial
def test_titulo_movido_a_mano_va_donde_se_dejo(fuente):
    titulo = TituloDetalle("VISTA", desplazamiento_mm=(-50.0, 10.0))
    d = DetalleParaEtiqueta("a", (100.0, 200.0, 300.0, 260.0), 50.0, titulo=titulo)
    (_,), avisos, (c,) = colocar([d], AREA, [], fuente)
    ancho, alto = tamano_cuadro(["VISTA", "ESC: 1:50"], fuente)
    assert avisos == []
    assert c.rect == pytest.approx((150 - ancho / 2, 207 - alto, 150 + ancho / 2, 207.0))
    # Encima de otro dibujo: se dibuja igual y se avisa.
    otro = DetalleParaEtiqueta("b", (120.0, 150.0, 180.0, 205.0), 50.0, con_etiqueta=False)
    textos, avisos, cuadros = colocar([d, otro], AREA, [], fuente)
    assert [c.id for c in cuadros] == ["a"]
    assert avisos == ["Advertencia: el título «VISTA» del detalle 'a' se monta sobre el dibujo de 'b'."]
    # Fuera del área: no se dibuja.
    fuera = DetalleParaEtiqueta("a", (100.0, 200.0, 300.0, 260.0), 50.0,
                                titulo=TituloDetalle("VISTA", desplazamiento_mm=(0.0, -180.0)))
    textos, avisos, cuadros = colocar([fuera], AREA, [], fuente)
    assert textos == [] and cuadros == []
    assert "se sale del área de dibujo. Muévalo dentro del área" in avisos[0]


@requiere_arial
def test_la_etiqueta_esc_de_otro_detalle_no_pisa_el_titulo(fuente):
    a = DetalleParaEtiqueta("a", (100.0, 100.0, 300.0, 150.0), 50.0, titulo=TituloDetalle("VISTA"))
    # b: debajo se sale del área y encima pisaría el título de a.
    b = DetalleParaEtiqueta("b", (100.0, 24.0, 300.0, 86.0), 50.0)
    textos, avisos, _ = colocar([a, b], AREA, [], fuente)
    assert [t.ruta for t in textos] == ["titulo_detalle.a"]
    assert "encima: se monta sobre el título de 'a'" in avisos[0]


@requiere_arial
def test_caracter_que_la_letra_no_tiene(fuente):
    d = DetalleParaEtiqueta("a", (100.0, 200.0, 300.0, 260.0), 50.0, titulo=TituloDetalle("PLANTA ☃"))
    textos, avisos, cuadros = colocar([d], AREA, [], fuente)
    assert textos == [] and cuadros == [] and "la letra no tiene ☃" in avisos[0]


@requiere_arial
def test_sin_titulo_todo_como_antes(fuente):
    d = DetalleParaEtiqueta("a", (100.0, 200.0, 300.0, 260.0), 1000.0)
    textos, avisos, cuadros = colocar([d], AREA, [], fuente)
    assert cuadros == [] and (textos, avisos) == colocar_etiquetas([d], AREA, [], fuente)
    assert textos[0].ruta == "etiqueta_escala.a" and textos[0].altura_mm == 2.5
