/*
 * Editor de planos — «¿cambió el DXF de algún detalle?» (F2, etapa 2): la lógica, sin pantalla. Funciona
 * en el navegador (window.EditorRevisarDxf) y en Node (module.exports), para probarla desde pytest.
 *
 * El servidor (POST /api/dxf/revisar, revisar_dxf.py) devuelve los DXF que no están iguales:
 * [{dxf, estado: "cambiado" | "no_verificado", motivo, detalles: [{hoja, nombre_hoja, id}]}]
 * (`hoja`: índice desde 0). Aquí se escriben los avisos, se quitan los detalles que ya no están en el
 * plano (el usuario quitó el viejo) y se arman, por hoja, los id que hay que marcar en «En el plano».
 * Nada de esto cambia ni re-exporta el plano: solo avisa.
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    raiz.EditorRevisarDxf = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const CAMBIADO = "cambiado";
  const NO_VERIFICADO = "no_verificado";

  /** "Hoja 2 («Cortes»)" (la hoja llega desde 0). */
  function nombreHoja(d) {
    const nombre = d.nombre_hoja !== undefined ? d.nombre_hoja : d.nombreHoja;
    return "Hoja " + (Number(d.hoja) + 1) + (nombre ? " («" + nombre + "»)" : "");
  }

  /** Los detalles agrupados por hoja: "Hoja 1 («Planta»): B1, B2; Hoja 2: X". */
  function textoLugar(detalles) {
    const grupos = [];
    for (const d of detalles || []) {
      const g = grupos.find((x) => x.hoja === d.hoja);
      if (g) g.ids.push(d.id);
      else grupos.push({ hoja: d.hoja, titulo: nombreHoja(d), ids: [d.id] });
    }
    grupos.sort((a, b) => a.hoja - b.hoja);
    return grupos.map((g) => g.titulo + ": " + g.ids.join(", ")).join("; ");
  }

  /** Solo los detalles que siguen en el plano (hojas de EditorUI.hojasParaExportar); los DXF sin ninguno
   *  se van. Sin `hojas` (no se sabe), todo queda igual. */
  function vigentes(lista, hojas) {
    if (!Array.isArray(hojas)) return (lista || []).slice();
    const hay = new Set();
    hojas.forEach((h, i) => ((h && h.colocaciones) || []).forEach((c) =>
      hay.add((h.indice !== undefined ? h.indice : i) + "\u0000" + c.id)));
    return (lista || []).map((item) => Object.assign({}, item, {
      detalles: (item.detalles || []).filter((d) => hay.has(d.hoja + "\u0000" + d.id)),
    })).filter((item) => item.detalles.length);
  }

  const cambiados = (lista) => (lista || []).filter((i) => i.estado === CAMBIADO);
  const noVerificados = (lista) => (lista || []).filter((i) => i.estado === NO_VERIFICADO);

  /** El aviso de un DXF, para «Advertencias». */
  function textoAviso(item) {
    const lugar = textoLugar(item.detalles);
    if (item.estado === CAMBIADO) {
      return "El DXF «" + item.dxf + "» cambió desde que se exportó (" + item.motivo + "). " + lugar +
        ". Quite el detalle viejo y cárguelo de nuevo desde el DXF nuevo; el editor no lo cambia solo.";
    }
    return "No se pudo revisar si cambió el DXF «" + item.dxf + "»: " + item.motivo + ". " + lugar + ".";
  }

  const INSTRUCCION = "Quite el detalle viejo y agréguelo de nuevo."; // una vez, encima de la lista

  /** El mismo aviso, corto: lo que se ve en la lista (el completo sale al dejar el ratón encima). */
  function textoCorto(item) {
    const lugar = textoLugar(item.detalles) + ".";
    if (item.estado === CAMBIADO) return "«" + item.dxf + "» cambió. " + lugar;
    const nombre = "«" + item.dxf + "» ";
    const motivo = item.motivo.startsWith(nombre) ? item.motivo.slice(nombre.length) : item.motivo; // sin repetirlo
    return "«" + item.dxf + "»: sin revisar, " + motivo + ". " + lugar;
  }

  /** Para la caja de «Componer PDF»: una línea por DXF cambiado. */
  function textoConfirmar(item) {
    return "«" + item.dxf + "»: " + textoLugar(item.detalles);
  }

  /** {indiceHoja: {id: aviso}} de los CAMBIADOS, para marcarlos en «En el plano». */
  function marcasPorHoja(lista) {
    const marcas = {};
    for (const item of cambiados(lista)) {
      for (const d of item.detalles || []) {
        (marcas[d.hoja] = marcas[d.hoja] || {})[d.id] = "El DXF «" + item.dxf + "» cambió desde que se exportó: " +
          item.motivo + ".";
      }
    }
    return marcas;
  }

  /** ¿La línea de «En el plano» es la del detalle `id`? (empieza con «id (» o «id ·»). */
  function esLineaDe(texto, id) {
    return typeof texto === "string" && (texto.startsWith(id + " (") || texto.startsWith(id + " · "));
  }

  /** Una huella de los detalles del plano (hoja + id), para saber si hay que volver a revisar. */
  function huellaDetalles(hojas) {
    return (hojas || []).map((h, i) => (h.indice !== undefined ? h.indice : i) + ":" +
      ((h && h.colocaciones) || []).map((c) => c.id).join("|")).join("/");
  }

  return { CAMBIADO, NO_VERIFICADO, textoLugar, vigentes, cambiados, noVerificados, textoAviso, textoCorto, INSTRUCCION, textoConfirmar,
    marcasPorHoja, esLineaDe, huellaDetalles };
});
