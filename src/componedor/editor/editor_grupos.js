/*
 * Editor de planos — grupos plegables del panel «Selección» (v0.0.2, lote B).
 *
 * El panel se vuelve a armar completo con cada cambio (editor_ui.js, pintarPropiedades). Aquí está lo que debe
 * sobrevivir a eso:
 * - qué grupos están abiertos: vale para todo lo que se seleccione, mientras el editor esté abierto; al
 *   empezar, «Escala» y «Posición y medidas»;
 * - el cursor: el campo donde se está escribiendo (con lo escrito sin aplicar), el salto con Tab y el clic que
 *   coincide con un cambio (escribir una medida y pulsar enseguida un botón o el título de un grupo).
 *
 * El cursor solo se repone si el panel sigue mostrando lo mismo, y no después de un clic fuera del panel. Las
 * casillas, listas y botones usados con el ratón tampoco lo recuperan: así las flechas siguen moviendo el detalle.
 *
 * No sabe nada de detalles, tablas ni rosas: recibe los nodos ya hechos.
 * Navegador (window.EditorGrupos) y Node (module.exports).
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) module.exports = api;
  else raiz.EditorGrupos = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // En el orden en que se ven. `abierto`: cómo empieza.
  const GRUPOS = [
    { clave: "escala", titulo: "Escala", abierto: true },
    { clave: "posicion", titulo: "Posición y medidas", abierto: true },
    { clave: "ventana", titulo: "Ventana y recuadro", abierto: false },
    { clave: "ortofoto", titulo: "Ortofoto y cuadrícula", abierto: false },
    { clave: "titulo", titulo: "Título y etiqueta", abierto: false },
    { clave: "orden", titulo: "Orden", abierto: false },
  ];
  const CONTROLES = "input, select, textarea, button, summary";
  const MOVIMIENTO_CLIC_PX = 6; // más que esto entre pulsar y soltar ya no es un clic
  const NO_TEXTO = ["checkbox", "radio", "button", "submit", "range", "color", "file"];

  const esTexto = (n) => n.tagName === "TEXTAREA" || (n.tagName === "INPUT" && !NO_TEXTO.includes(n.type));

  /** El panel `panel` de la página `doc`. `despues(f)`: correr f cuando termine el evento actual. */
  function crear(doc, panel, despues) {
    const luego = despues || ((f) => setTimeout(f, 0));
    const abiertos = {};
    for (const g of GRUPOS) abiertos[g.clave] = g.abierto;

    let anterior = { objeto: null, id: null }; // lo que muestra el panel
    let afuera = true; // lo último que se pulsó fue fuera del panel
    let teclado = false; // lo último que se usó en el panel fue el teclado (no el ratón)
    let borrador = null; // el campo con algo escrito que todavía no se aplicó
    let repuesto = null; // un borrador repuesto en un campo nuevo: el navegador no sabe que está sin aplicar
    let salto = null; // Tab en curso: { desde, paso }
    let armando = false; // mientras se cambia el contenido del panel
    let pulsado = null; // control pulsado que todavía no se suelta: { nodo, clave, x, y }

    /** Los grupos que aplican: `contenido` = { escala: [nodos], … }. Uno sin nodos no sale. */
    function armar(contenido) {
      const lista = [];
      for (const g of GRUPOS) {
        const nodos = (contenido[g.clave] || []).filter(Boolean);
        if (!nodos.length) continue;
        const d = doc.createElement("details");
        d.className = "seccion grupo-seleccion";
        d.setAttribute("data-grupo", g.clave);
        d.open = abiertos[g.clave];
        const titulo = doc.createElement("summary");
        titulo.textContent = g.titulo;
        // El clic (también Enter o Espacio) llega antes de que el navegador lo abra o lo cierre.
        titulo.addEventListener("click", () => { abiertos[g.clave] = !d.open; });
        d.append(titulo, ...nodos);
        lista.push(d);
      }
      return lista;
    }

    // --- Encontrar «el mismo control» en el panel nuevo: por su id o, sin id, por su texto. ---

    const controles = () => Array.from(panel.querySelectorAll(CONTROLES));

    function nombreDe(n) {
      if (n.id) return "#" + n.id;
      if (n.tagName === "BUTTON" || n.tagName === "SUMMARY") return n.tagName + "|" + n.textContent;
      const etiqueta = n.parentNode && n.parentNode.querySelector("label");
      return n.tagName + "|" + (etiqueta ? etiqueta.textContent : "");
    }

    const buscar = (clave) => controles().find((n) => nombreDe(n) === clave) || null;

    /** Se puede enfocar: ni desactivado ni dentro de un grupo cerrado (su título sí). */
    function usable(n) {
      if (n.disabled) return false;
      const d = n.closest("details");
      return !d || d.open || n.tagName === "SUMMARY";
    }

    // --- Lo que hay que reponer, mirado justo antes de cambiar el panel. ---

    function recordar() {
      if (salto) return { salto };
      const activo = doc.activeElement;
      if (pulsado && !(activo && nombreDe(activo) === pulsado.clave)) { // el ratón va de un campo a otro control del panel
        return esTexto(pulsado.nodo) ? { clave: pulsado.clave } : null;
      }
      if (afuera || !activo || activo === panel || !panel.contains(activo)) return null;
      if (!esTexto(activo)) return teclado ? { clave: nombreDe(activo) } : null;
      return { clave: nombreDe(activo), cursor: [activo.selectionStart, activo.selectionEnd],
        borrador: borrador === activo || repuesto === activo ? activo.value : null };
    }

    function reponer(r) {
      if (r.salto) {
        const lista = controles();
        let i = lista.findIndex((n) => nombreDe(n) === r.salto.desde);
        if (i < 0) return;
        do i += r.salto.paso; while (lista[i] && !usable(lista[i]));
        if (!lista[i]) return; // sale del panel: lo hace el navegador
        lista[i].focus();
        if (esTexto(lista[i])) lista[i].select();
        return;
      }
      const n = buscar(r.clave);
      if (!n || !usable(n)) return;
      if (typeof r.borrador === "string") {
        n.value = r.borrador;
        repuesto = n;
      }
      n.focus({ preventScroll: true });
      if (r.cursor) n.setSelectionRange(r.cursor[0], r.cursor[1]);
    }

    /** Cambia el panel por `nodos`, que muestran `objeto` (con su `id`: deshacer crea otro objeto igual). */
    function pintar(objeto, id, nodos) {
      const mismo = !!objeto && (objeto === anterior.objeto || id === anterior.id);
      const r = mismo ? recordar() : null;
      if (!mismo) pulsado = null;
      anterior = { objeto, id };
      borrador = null;
      repuesto = null;
      armando = true;
      try {
        panel.replaceChildren(...nodos);
      } finally {
        armando = false;
      }
      if (r) reponer(r);
    }

    // --- Lo que hace el usuario en el panel. ---

    /** Un borrador repuesto y no tocado: el navegador no avisaría el cambio al salir o con Enter. */
    function aplicarRepuesto() {
      const n = repuesto;
      repuesto = null;
      if (n) n.dispatchEvent(new Event("change", { bubbles: true }));
    }

    panel.addEventListener("input", (ev) => {
      borrador = esTexto(ev.target) ? ev.target : null;
      repuesto = null;
    });
    panel.addEventListener("change", (ev) => { // antes que el campo, que vuelve a armar el panel
      if (armando) { // Edge avisa el cambio de un campo a medio escribir al quitarlo: no es que se haya aplicado
        ev.stopImmediatePropagation();
        return;
      }
      borrador = null;
      repuesto = null;
    }, true);
    panel.addEventListener("focusout", (ev) => { if (repuesto === ev.target) aplicarRepuesto(); });
    panel.addEventListener("keydown", (ev) => {
      afuera = false;
      teclado = true;
      if (ev.key === "Enter" && repuesto === ev.target) aplicarRepuesto();
      if (ev.key !== "Tab") return;
      const control = ev.target.closest(CONTROLES);
      if (!control) return;
      salto = { desde: nombreDe(control), paso: ev.shiftKey ? -1 : 1 };
      luego(() => { salto = null; });
    });
    doc.addEventListener("pointerdown", (ev) => {
      afuera = !panel.contains(ev.target);
      teclado = false;
      pulsado = null;
      // Un clic afuera aplica lo escrito YA, a lo que muestra el panel: ese clic puede seleccionar otra cosa.
      const escrito = borrador || repuesto;
      if (afuera && escrito && escrito === doc.activeElement) escrito.blur();
      if (afuera || ev.button !== 0) return;
      const etiqueta = ev.target.closest("label");
      const nodo = ev.target.closest(CONTROLES) || (etiqueta && etiqueta.control);
      if (nodo) pulsado = { nodo, clave: nombreDe(nodo), x: ev.clientX, y: ev.clientY };
    }, true);
    doc.addEventListener("pointerup", (ev) => {
      const p = pulsado;
      pulsado = null;
      // Si el panel se rearmó entre pulsar y soltar, el navegador pierde el clic: se le da al control nuevo.
      if (!p || panel.contains(p.nodo)) return;
      if (Math.hypot(ev.clientX - p.x, ev.clientY - p.y) > MOVIMIENTO_CLIC_PX) return;
      const n = buscar(p.clave);
      if (n && usable(n) && n.tagName !== "SELECT" && !esTexto(n)) n.click();
    }, true);
    doc.addEventListener("pointercancel", () => { pulsado = null; }, true);

    return { armar, pintar };
  }

  return { GRUPOS, crear };
});
