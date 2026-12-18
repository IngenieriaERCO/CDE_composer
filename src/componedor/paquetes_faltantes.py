"""Detalles exportados cuyo paquete no está en ESTE equipo, pero que se pueden volver a exportar (F5: origen
del detalle exportado).

Un proyecto versión 12 abierto en otro equipo trae detalles exportados («manifiesto» en `data\\input` del equipo
que los exportó) que aquí no existen. Si el detalle salió de una zona («origen»: {"zona": …}) de un DXF de
SharePoint (su copia está en la caché de este equipo), el editor lo vuelve a exportar desde la caché: `componer`
no exporta, solo dice qué hacer. Los demás siguen con el error de siempre (no se encontró el manifiesto).
"""

from componedor.cache_sharepoint import es_de_la_cache


def por_volver_a_exportar(plano) -> list[str]:
    """Los ids de los detalles de `plano` sin su paquete en este equipo que salieron de una zona de un DXF de
    SharePoint (se pueden volver a exportar desde la caché)."""
    zonas = {z.nombre: z for z in plano.zonas}
    dxfs = {d.id: d for d in plano.dxf}
    faltan = []
    for d in plano.detalles:
        z = zonas.get(d.zona) if d.zona else None
        dxf = dxfs.get(z.dxf) if z else None
        if dxf is not None and es_de_la_cache(dxf.archivo) and not d.manifiesto.is_file():
            faltan.append(d.id)
    return faltan


def texto_sin_paquete(ids: list[str]) -> str:
    return (f"No se compone el plano: {len(ids)} detalle(s) no están exportados en este equipo:\n"
            + "\n".join(f"- «{i}»" for i in ids)
            + "\nAbra el plano en el editor y use «Componer PDF» (los vuelve a exportar desde la caché de SharePoint).")
