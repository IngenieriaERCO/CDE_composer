/*
 * Varias hojas de un proyecto (plano versión 7, «Nueva hoja a partir de esta»): lógica sin
 * pantalla, la misma en el navegador y en las pruebas de Node.
 *
 * Un plano.json por hoja, en la carpeta del editor, y un índice <proyecto>.hojas.json con sus
 * nombres en orden (hojas_proyecto.py). La hoja nueva copia lo del PROYECTO del rótulo (la
 * clasificación está en el formato; editor_ambito.js, Fase 14); el título del plano queda vacío y
 * los automáticos (hoja, de, número) salen solos. Las convenciones se copian «por revisar»
 * ("copiado_de": {"hoja", "revisar"}) hasta que el usuario las cambie. El área de dibujo queda
 * vacía: sin detalles, bloques ni zonas. La ortofoto se copia (ningún detalle la usa todavía).
 */
(function (raiz, fabrica) {
  "use strict";
  if (typeof module === "object" && module.exports) {
    module.exports = fabrica(require("./editor_ambito.js"));
  } else {
    raiz.EditorHojas = fabrica(raiz.EditorAmbito);
  }
})(typeof self !== "undefined" ? self : this, function (A) {
  "use strict";

  const clonar = (v) => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));

  /** {campo: "hoja_actual" | "total_hojas" | "numero_siguiente"} de la definición del rótulo. */
  function camposAutomaticos(definicion) {
    const salida = {};
    const campos = (definicion && definicion.campos) || {};
    for (const [nombre, c] of Object.entries(campos)) if (c && c.tipo === "texto" && c.automatico) salida[nombre] = c.automatico;
    return salida;
  }

  /**
   * La hoja nueva a partir del objeto plano.json de la actual: {plano, revisar}. Copia formato,
   * plantilla, rosa, ortofoto y lo del proyecto del rótulo (editor_ambito.js); detalles vacíos.
   */
  function planoNuevaHoja(actual, archivoActual, definicion, otrosProyectos) {
    const { rotulo, revisar } = A.rotuloNueva(actual.rotulo, definicion, otrosProyectos);
    const plano = { version: 7, formato: actual.formato };
    if ("plantilla" in actual) plano.plantilla = actual.plantilla;
    plano.detalles = [];
    if (actual.ortofoto) plano.ortofoto = clonar(actual.ortofoto);
    if (actual.rosa_vientos !== undefined) plano.rosa_vientos = clonar(actual.rosa_vientos);
    plano.rotulo = rotulo;
    plano.copiado_de = { hoja: archivoActual, revisar };
    return { plano, revisar };
  }

  /** Los campos por revisar que el usuario todavía no cambió: `original` = {campo: valor al
   *  abrir}, `valor(campo)` = el de ahora. */
  function porRevisar(revisar, original, valor) {
    return (revisar || []).filter((c) => JSON.stringify(valor(c)) === JSON.stringify(original[c]));
  }

  /** «copiado_de» leído de un plano versión 7, o null si no vale. */
  function leerCopiado(valor, errores) {
    if (valor === undefined) return null;
    const ok = valor && typeof valor === "object" && !Array.isArray(valor) && typeof valor.hoja === "string" &&
      valor.hoja.trim() && (valor.revisar === undefined || (Array.isArray(valor.revisar) &&
        valor.revisar.every((c) => typeof c === "string" && c.trim()))) &&
      Object.keys(valor).every((k) => k === "hoja" || k === "revisar");
    if (!ok) {
      errores.push("copiado_de: se esperaba {\"hoja\": \"<plano.json>\", \"revisar\": [campos del rótulo]}.");
      return null;
    }
    return { hoja: valor.hoja, revisar: (valor.revisar || []).slice() };
  }

  return { camposAutomaticos, planoNuevaHoja, porRevisar, leerCopiado };
});
