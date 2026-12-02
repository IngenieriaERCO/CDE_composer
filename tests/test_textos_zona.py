"""La escala del dibujo de una zona: la orden `texts` del trabajador (protocolo 1.3, §4.3)."""

import pytest

from componedor.previa_zona import PedidoZonaInvalido
from componedor.textos_zona import RespuestaTextosInvalida, leer_textos, pedido_textos
from componedor.trabajador import admite_textos

ZONA = [0.0, 0.0, 10.0, 10.0]


# --- pedido y respuesta, sin trabajador ---------------------------------------------------

def test_pedido():
    assert pedido_textos("s-1", ZONA, None, ["COTAS"]) == {
        "session": "s-1", "zone": ZONA, "layers": None, "exclude_layers": ["COTAS"],
        "include_hidden_layers": None, "max_texts": 200}
    for args, texto in (((None,), "Falta «zona»"), (([1, 2, 3],), "«zona» debe ser"),
                        ((ZONA, ["0"], ["COTAS"]), "no las dos")):
        with pytest.raises(PedidoZonaInvalido, match=texto):
            pedido_textos("s-1", *args)


def _respuesta(candidatos, propuesta=None):
    return {"total": 4, "scale_candidates": candidatos, "proposed_scale": propuesta, "seconds": 0.2}


def _c(escala, veces, eje=None, texto="ESC 1:10", capa="TEXTOS"):
    return {"scale": escala, "denominator": float(escala.split(":")[1]), "axis": eje, "count": veces,
            "sources": [{"text": texto, "x": 1.0, "y": 2.0, "layer": capa, "handle": "1A"}] * 5}


def test_leer_una_varias_ninguna():
    una = leer_textos(_respuesta([_c("1:10", 1)], "1:10"))
    assert una["propuesta"] == 10.0 and una["total"] == 4
    assert una["candidatos"] == [{"escala": "1:10", "n": 10.0, "eje": None, "veces": 1, "fuentes": [
        {"texto": "ESC 1:10", "x": 1.0, "y": 2.0, "capa": "TEXTOS"}] * 3}]  # hasta 3 fuentes
    varias = leer_textos(_respuesta([_c("1:10", 11), _c("1:20", 5)]))
    assert varias["propuesta"] is None and [c["n"] for c in varias["candidatos"]] == [10.0, 20.0]
    ejes = leer_textos(_respuesta([_c("1:1000", 1, "H"), _c("1:100", 1, "V")]))
    assert ejes["propuesta"] is None and [c["eje"] for c in ejes["candidatos"]] == ["H", "V"]
    assert leer_textos(_respuesta([]))["candidatos"] == []
    # Una propuesta con eje, o con más de una escala, no se toma (el editor pide elegir).
    assert leer_textos(_respuesta([_c("1:10", 1, "H")], "1:10"))["propuesta"] is None


@pytest.mark.parametrize("datos, texto", [
    ([], "no es un objeto"),
    ({"scale_candidates": None}, "debe ser una lista"),
    ({"scale_candidates": [{"scale": "1:10"}]}, "debe traer scale, denominator y count"),
])
def test_respuesta_que_no_vale(datos, texto):
    with pytest.raises(RespuestaTextosInvalida, match=texto):
        leer_textos(datos)


@pytest.mark.parametrize("version, si", [("1.3", True), ("1.4", True), ("1.2", False), ("1.0", False), (None, False)])
def test_admite_textos(version, si):
    assert admite_textos({"protocol_version": version} if version else None) is si
