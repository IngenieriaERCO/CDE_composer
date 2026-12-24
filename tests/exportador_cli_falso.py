"""`cde-exporter cad extract-modelspace` FALSO para las pruebas de `recortar-simbolo`.

Se lanza como el de verdad (`python exportador_cli_falso.py cad extract-modelspace DXF
--output-prefix P --window ... --scale 1:N ...`) y deja P.pdf, P.manifest.json y P.txt.

El «DXF» es un JSON:

    {"mm_por_unidad": 1000,
     "entidades": [{"tipo": "LWPOLYLINE", "capa": "A", "caja": [x0, y0, x1, y1]},   (CAD)
                   {"tipo": "TEXT", "capa": "T", "texto": "C1", "punto": [x, y],
                    "altura": 2.0}],                                 (altura en CAD; por defecto 2)
     "imagen": false,            # pone una imagen en el PDF
     "mascara": false,           # pdf.drawing.mask
     "no_recortadas": 0,         # selection.clip.not_clipped
     "escala_no_garantizada": false,
     "falla": null}              # termina con código 2 y este mensaje en stderr

Como el real: recorta cada rectángulo en el borde de la ventana; `--layers` y `--exclude-layers`
eligen capas (sin distinguir mayúsculas); cada texto se dibuja como trazo (una raya) y va
también en la capa de texto invisible del PDF, como el real: Helvetica con tamaño = altura de
mayúscula / 0,718 (así la altura se recupera del tamaño); el margen es `--margin-mm`.
"""

import argparse
import json
import sys
from pathlib import Path

import pymupdf

PT = 72 / 25.4


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("grupo")
    p.add_argument("orden")
    p.add_argument("drawing", type=Path)
    p.add_argument("--output-prefix", type=Path, required=True)
    p.add_argument("--window", type=float, nargs=4, required=True)
    p.add_argument("--scale", required=True)
    p.add_argument("--margin-mm", type=float, default=5.0)
    p.add_argument("--layers", default="")
    p.add_argument("--exclude-layers", default="")
    p.add_argument("--plot-style", default=None)
    p.add_argument("--no-print-transparency", action="store_true")
    p.add_argument("--overwrite", action="store_true")
    a = p.parse_args(argv)
    if (a.grupo, a.orden) != ("cad", "extract-modelspace"):
        print("orden desconocida", file=sys.stderr)
        return 2
    if not a.scale.startswith("1:"):
        print(f"escala inválida: {a.scale}", file=sys.stderr)
        return 2
    spec = json.loads(a.drawing.read_text(encoding="utf-8"))
    if spec.get("falla"):
        print(spec["falla"], file=sys.stderr)
        return 2
    n = float(a.scale[2:])
    k = spec.get("mm_por_unidad", 1000) / n  # mm de papel por unidad CAD
    m = a.margin_mm
    x0, y0, x1, y1 = a.window
    solo = {c.lower() for c in a.layers.split(",") if c}
    fuera = {c.lower() for c in a.exclude_layers.split(",") if c}

    def se_ve(capa: str) -> bool:
        return (not solo or capa.lower() in solo) and capa.lower() not in fuera

    def pag(x, y):  # punto CAD → pt de la página (arriba-izquierda)
        return ((x - x0) * k + m) * PT, ((y1 - y) * k + m) * PT

    doc = pymupdf.open()
    page = doc.new_page(width=((x1 - x0) * k + 2 * m) * PT, height=((y1 - y0) * k + 2 * m) * PT)
    filas: dict[tuple[str, str], int] = {}
    for e in spec.get("entidades", []):
        if not se_ve(e["capa"]):
            continue
        if "caja" in e:
            cx0, cy0 = max(e["caja"][0], x0), max(e["caja"][1], y0)
            cx1, cy1 = min(e["caja"][2], x1), min(e["caja"][3], y1)
            if cx1 <= cx0 or cy1 <= cy0:
                continue
            a_ = pag(cx0, cy1)
            b_ = pag(cx1, cy0)
            page.draw_rect(pymupdf.Rect(*a_, *b_), color=(0, 0, 0), width=0.2)
        else:
            x, y = e["punto"]
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                continue
            px, py = pag(x, y)
            page.draw_line((px, py), (px + 3, py), color=(0, 0, 0), width=0.2)
            tamano_pt = e.get("altura", 2.0) * k * PT / 0.718
            page.insert_text((px, py), e["texto"], fontsize=tamano_pt, fontname="helv", render_mode=3)
        clave = (e["tipo"], e["capa"])
        filas[clave] = filas.get(clave, 0) + 1
    if spec.get("imagen"):
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 2, 2), False)
        page.insert_image(pymupdf.Rect(2, 2, 4, 4), pixmap=pix)
    prefijo = a.output_prefix
    prefijo.parent.mkdir(parents=True, exist_ok=True)
    doc.save(prefijo.with_suffix(".pdf"))
    # Como el real: sin --plot-style, la V2 por defecto; "ninguna", sin CTB.
    ctb = a.plot_style or "CTB_ERCO_V2.ctb"
    estilo = (None if ctb.strip().casefold() == "ninguna"
              else {"name": Path(ctb).name, "sha256": "f" * 64})
    manifiesto = {
        "manifest_version": "1.5",
        "units": {"name": "m", "millimeters_per_unit": spec.get("mm_por_unidad", 1000)},
        "scale": {"requested": a.scale, "denominator": n,
                  "physical_scale_guaranteed": not spec.get("escala_no_garantizada", False)},
        "selection": {"kind": "modelspace", "window": a.window,
                      "layers": sorted(solo), "exclude_layers": sorted(fuera),
                      "clip": {"not_clipped": [{"handle": "1"}] * spec.get("no_recortadas", 0)}},
        "entities": {"by_layer": [{"entity_type": t, "layer": c, "status": "conserved",
                                   "count": v} for (t, c), v in sorted(filas.items())]},
        "pdf": {"drawing": {"mask": {"kind": "rect"} if spec.get("mascara") else None}},
        "validation": {"status": "complete"},
        "notices": {"counts": {"critical": 0}},
        "options": {"plot_style": estilo, "print_transparency": not a.no_print_transparency},
    }
    prefijo.with_suffix(".manifest.json").write_text(json.dumps(manifiesto), encoding="utf-8")
    prefijo.with_suffix(".txt").write_text("paquete falso\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
