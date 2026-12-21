/*
 * Editor de planos — dónde dejar el PDF de «Componer PDF»: la lógica, sin pantalla. Funciona en el navegador
 * (window.EditorDestinoPdf) y en Node (module.exports), para probarla desde pytest.
 *
 *   textoCamino(camino)        → «Proyecto / 02_Entregables» (las migas, sin «Sitios»).
 *   destinoDe(camino)          → {drive, item, texto, camino} de unas migas que terminan en una carpeta, o null.
 *   clave(propuesta, archivo)  → de qué proyecto es la carpeta: la de entregables deducida o, sin ella, el plano.
 *   carpetaInicial(propuesta, archivo, recordada) → la carpeta de SharePoint que se muestra al abrir el cuadro: la que
 *       se eligió en esta sesión para ESTE proyecto; si no, su carpeta de entregables; si no se dedujo, null (hay que
 *       elegirla: la última que se usó puede ser de otro proyecto).
 *   preguntaConflicto(nombre)  → el cuadro cuando el PDF ya existe en SharePoint (siempre se pregunta).
 *   textoSubido, textoNoSubido, textoFallo, textoCasilla → lo que se dice al terminar.
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    raiz.EditorDestinoPdf = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const sinSitios = (camino) => (camino || []).filter((n) => n && n.clase !== "sitios");
  const textoCamino = (camino) => sinSitios(camino).map((n) => n.texto).join(" / ");

  function destinoDe(camino) {
    const limpio = sinSitios(camino);
    const n = limpio[limpio.length - 1];
    if (!n || n.clase !== "carpeta" || typeof n.drive !== "string" || !n.drive) return null;
    return { drive: n.drive, item: n.item || null, texto: textoCamino(limpio), camino: limpio };
  }

  const deEntregables = (propuesta) => (propuesta && propuesta.motivo === "entregables" ? destinoDe(propuesta.camino) : null);

  function clave(propuesta, archivo) {
    const d = deEntregables(propuesta);
    return d ? "carpeta:" + d.drive + ":" + (d.item || "") : "plano:" + (archivo || "");
  }

  function carpetaInicial(propuesta, archivo, recordada) {
    if (recordada && recordada.destino && recordada.clave === clave(propuesta, archivo)) return recordada.destino;
    return deEntregables(propuesta);
  }

  function preguntaConflicto(nombre) {
    return {
      id: "dialogo-conflicto-sharepoint",
      titulo: "Ya existe ese PDF en SharePoint",
      texto: "Ya existe «" + nombre + "» en esa carpeta.",
      nota: "«Guardar como copia» sube este PDF con otro nombre. «Reemplazar de todos modos» lo pone encima; SharePoint " +
        "conserva el anterior en su historial. Con «Cancelar» no se sube: queda en este equipo.",
      botones: [{ texto: "Guardar como copia", valor: "copia", principal: true, id: "btn-guardar-copia" },
        { texto: "Reemplazar de todos modos", valor: "reemplazar", id: "btn-reemplazar-igual" },
        { texto: "Cancelar", valor: "cancelar", id: "btn-cancelar-conflicto" }],
    };
  }

  const textoSubido = (nombre, carpeta) => "PDF subido a SharePoint: «" + nombre + "» en «" + carpeta + "».";
  const textoNoSubido = (local) => "El PDF no se subió a SharePoint. Queda en este equipo: «" + local + "».";
  const textoFallo = (local, error) => "El PDF está listo en este equipo («" + local + "»), pero no se subió a " +
    "SharePoint: " + (error || "error desconocido.");
  const textoCasilla = (subido) => "Este PDF ya se subió: «" + subido.nombre + "» en «" + subido.carpeta + "».";

  return { textoCamino, destinoDe, clave, carpetaInicial, preguntaConflicto, textoSubido, textoNoSubido, textoFallo,
    textoCasilla };
});
