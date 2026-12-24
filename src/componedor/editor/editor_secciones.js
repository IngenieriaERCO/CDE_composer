/*
 * Editor de planos — secciones plegables que se abren solas («Rosas de 8 puntas» y «Ortofoto»).
 *
 * Cerrada si está vacía y abierta si tiene algo. Lo que el usuario abra o cierre a mano se respeta mientras el
 * editor esté abierto, con dos excepciones: al agregar algo (`abrir`) y cuando aparece un error nuevo, una sección
 * que estaba cerrada se vuelve a abrir. No se guarda en el plano.
 *
 * Navegador (window.EditorSecciones) y Node (module.exports).
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) module.exports = api;
  else raiz.EditorSecciones = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  /** `detalles`: el <details> de la sección, con su <summary>. Devuelve {ajustar, abrir}. */
  function crear(detalles) {
    let elegido = null; // lo que eligió el usuario: true, false o null (nada todavía)
    let errorVisto = null;
    // El clic (también Enter o Espacio) llega antes de que el navegador la abra o la cierre.
    detalles.querySelector("summary").addEventListener("click", () => { elegido = !detalles.open; });

    function abrir() {
      if (elegido === false) elegido = null;
      detalles.open = true;
    }

    /** `lleno`: la sección tiene algo. `error`: el texto del error que muestra, o null. */
    function ajustar(lleno, error) {
      const nuevo = !!error && error !== errorVisto;
      errorVisto = error || null;
      if (nuevo) abrir();
      else detalles.open = elegido !== null ? elegido : !!lleno || !!error;
    }

    return { ajustar, abrir };
  }

  return { crear };
});
