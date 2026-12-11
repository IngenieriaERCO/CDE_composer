"""La verificación de la hoja guardada (componer._verificar) lee los trazos UNA vez y los comparten
los símbolos, las muestras, el reparto por detalle y el marco. Sin el parámetro `trazos`, las
tres funciones siguen leyendo como antes; con él, el resultado es el mismo."""
import pymupdf
from conftest import requiere_arial
from test_muestras_leyenda import MEZCLA
from test_simbolos import _plano, biblioteca, entorno  # noqa: F401 (fixtures)

from componedor import componer as modulo_componer
from componedor.componer import componer_plano
from componedor.formato import cargar_formato
from componedor.muestras_leyenda import verificar_muestras
from componedor.plantilla import buscar_marco
from componedor.simbolos import verificar_simbolos


def _contar_lecturas(monkeypatch):
    """Cuenta las llamadas a get_drawings dentro de _verificar y fuera de ella."""
    cuenta = {"dentro": 0, "fuera": 0}
    dentro = [False]
    original_leer = pymupdf.Page.get_drawings

    def leer(self, *a, **k):
        cuenta["dentro" if dentro[0] else "fuera"] += 1
        return original_leer(self, *a, **k)

    original_verificar = modulo_componer._verificar

    def verificar(*a, **k):
        dentro[0] = True
        try:
            return original_verificar(*a, **k)
        finally:
            dentro[0] = False

    monkeypatch.setattr(pymupdf.Page, "get_drawings", leer)
    monkeypatch.setattr(modulo_componer, "_verificar", verificar)
    return cuenta


@requiere_arial
def test_una_sola_lectura_de_trazos_al_verificar_la_hoja(entorno, monkeypatch):  # noqa: F811
    cuenta = _contar_lecturas(monkeypatch)
    r = componer_plano(_plano(entorno, MEZCLA), entorno / "p.pdf")
    # Antes eran 4 (símbolos, muestras, reparto por detalle y marco); ahora una.
    assert cuenta["dentro"] == 1
    assert [s.posicion for s in r.simbolos] == [1, 4] and len(r.muestras) == 4
    assert r.advertencias == []


@requiere_arial
def test_sin_trazos_leen_como_antes_y_con_trazos_dan_lo_mismo(entorno, monkeypatch):  # noqa: F811
    r = componer_plano(_plano(entorno, MEZCLA), entorno / "p.pdf")
    formato = cargar_formato(entorno / "formato.json")
    with pymupdf.open(entorno / "p.pdf") as doc:
        page = doc[0]
        trazos = page.get_drawings()
        cuenta = _contar_lecturas(monkeypatch)
        sin = (verificar_simbolos(page, r.simbolos, formato.alto_mm),
               verificar_muestras(page, r.muestras, formato.alto_mm),
               buscar_marco(page, formato))
        assert cuenta["fuera"] == 3  # cada una lee la hoja, como antes
        con = (verificar_simbolos(page, r.simbolos, formato.alto_mm, trazos),
               verificar_muestras(page, r.muestras, formato.alto_mm, trazos),
               buscar_marco(page, formato, trazos))
        assert cuenta["fuera"] == 3  # con los trazos dados, ninguna vuelve a leer
        assert sin == con
        assert page.get_drawings() == trazos  # ninguna modificó los trazos compartidos
