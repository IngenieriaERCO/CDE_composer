"""La coherencia lee los trazos del PDF una sola vez y anota si trae el fondo blanco de página
(lo usa el editor), sin cambiar nada de lo que ya devolvía: el subcomando `paquetes` sale igual."""

import pymupdf

from componedor.cli import main
from componedor.coherencia import verificar_paquete
from componedor.comprobacion_dibujo import tiene_fondo_de_pagina
from componedor.paquete import localizar_paquetes
from conftest import crear_paquete_real


def _paquete(carpeta):
    (p,) = localizar_paquetes(carpeta)
    return p


def test_anota_si_trae_fondo_de_pagina(tmp_path):
    crear_paquete_real(tmp_path / "con", "con")
    crear_paquete_real(tmp_path / "sin", "sin", sin_fondo=True)
    for carpeta, esperado in (("con", True), ("sin", False)):
        p = _paquete(tmp_path / carpeta)
        _, coherencia = verificar_paquete(p)
        assert coherencia.pasa
        assert coherencia.datos["tiene_fondo_de_pagina"] is esperado
        with pymupdf.open(p.ruta_pdf) as doc:  # la misma regla que la pasada aparte de antes
            assert tiene_fondo_de_pagina(doc[0]) is esperado


def test_lee_los_trazos_una_sola_vez(tmp_path, monkeypatch):
    crear_paquete_real(tmp_path, "a")
    leidas = []
    original = pymupdf.Page.get_drawings
    monkeypatch.setattr(pymupdf.Page, "get_drawings",
                        lambda self, *a, **k: leidas.append(1) or original(self, *a, **k))
    _, coherencia = verificar_paquete(_paquete(tmp_path))
    assert coherencia.pasa and len(leidas) == 1


# Salida de `paquetes --verificar` ANTES de este cambio (capturada con e4e23c1), salvo la carpeta.
ESPERADO = """Paquetes en '{carpeta}':

Prefijo    Estado    Bloque          Escala  Página (mm)      Integridad  Coherencia
---------  --------  --------------  ------  ---------------  ----------  ----------
con_fondo  completo  DETALLE_PRUEBA  1:50    260.00 x 120.00  OK          OK
corrido    completo  DETALLE_PRUEBA  1:50    260.00 x 120.00  OK          FALLA
girado     completo  DETALLE_PRUEBA  1:50    260.00 x 120.00  OK          FALLA
sin_fondo  completo  DETALLE_PRUEBA  1:50    260.00 x 120.00  OK          OK

Problemas de coherencia:
  corrido:
    - h) Trazos del PDF vs page_bounds_mm: los trazos del PDF no están donde dice page_bounds_mm (diferencia máx. 3.000 mm)
  girado:
    - a) Rotación de la página: incompatible: el PDF tiene /Rotate 90 y la matriz cad_to_page supone una página sin girar

4 paquete(s): 4 completo(s), 0 incompleto(s), 0 inválido(s). Integridad: 4 OK, 0 con falla. Coherencia: 2 OK, 2 con falla.
"""


def test_el_subcomando_paquetes_sale_igual(tmp_path, capsys):
    c = tmp_path / "paquetes"
    crear_paquete_real(c, "con_fondo")
    crear_paquete_real(c, "sin_fondo", sin_fondo=True)
    crear_paquete_real(c, "corrido", desplazar_dibujo_mm=(3.0, 0.0))
    crear_paquete_real(c, "girado", rotacion=90)
    assert main(["paquetes", str(c), "--verificar"]) == 1
    assert capsys.readouterr().out == ESPERADO.format(carpeta=c)
