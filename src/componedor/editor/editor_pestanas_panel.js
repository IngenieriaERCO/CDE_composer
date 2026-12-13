/*
 * Editor de planos — pestañas «Selección» y «Rótulo» del panel derecho (fase E2c).
 *
 * Solo muestra u oculta las dos secciones que ya existen (#seccion-seleccion y #seccion-rotulo); no
 * toca lo que cada panel dibuja dentro. La pestaña inactiva lleva la clase «oculta» (editor.css):
 * invisible y sin alto, pero sigue en la página con su ancho, así las cajas de texto que crecen
 * solas (Título, Notas, Revisiones, Firmas) se miden bien aunque se dibujen con la pestaña cerrada.
 * Con display:none medirían 0 y quedarían aplastadas al abrirla.
 *
 * Cambia con clic y, con el foco en una pestaña, con las flechas ← → (y Inicio / Fin), como un
 * grupo de pestañas normal (WAI-ARIA: solo la activa entra en el orden del Tab).
 * Al abrir el editor queda «Selección». El editor pasa solo a «Selección» al seleccionar algo nuevo
 * (editor_ui.js, pintarPropiedades → mostrar("seleccion")).
 *
 * Etapa 2:
 * - Cada pestaña recuerda hasta dónde estaba desplazado el panel y lo repone al volver a ella.
 * - La pestaña «Selección» muestra cuántas advertencias hay (las de #advertencias): un observador
 *   sobre la lista, como el buscador; no toca el código que las dibuja.
 * Navegador (window.EditorPestanasPanel, se conecta solo al cargar) y Node (module.exports).
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    raiz.EditorPestanasPanel = api;
    if (raiz.document) {
      const control = api.conectar(raiz.document, raiz.MutationObserver);
      if (control) {
        api.mostrar = control.mostrar;
        api.activa = control.activa;
      }
    }
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const INICIAL = "seleccion";

  /** Pestaña a la que lleva una tecla desde la posición `i` de `n` (null: la tecla no es de pestañas). */
  function destinoTecla(tecla, i, n) {
    if (!n) return null;
    if (tecla === "ArrowRight") return (i + 1) % n;
    if (tecla === "ArrowLeft") return (i - 1 + n) % n;
    if (tecla === "Home") return 0;
    if (tecla === "End") return n - 1;
    return null;
  }

  /** Cuántas advertencias hay en la lista (sus <li>, sin «Sin advertencias.», que lleva la clase «ninguna»). */
  function contarAdvertencias(lista) {
    if (!lista) return 0;
    return [...lista.children].filter((li) => !(li.classList && li.classList.contains("ninguna"))).length;
  }

  /** Texto del contador de la pestaña («» si no hay advertencias) y su descripción. */
  function textoContador(n) {
    if (!n) return { texto: "", titulo: "" };
    return { texto: String(n), titulo: n === 1 ? "1 advertencia" : n + " advertencias" };
  }

  /**
   * Conecta las pestañas de `documento` (las de .pestanas-panel con role="tab"). Devuelve
   * { mostrar(nombre, enfocar), activa(), contarAvisos() } o null si la página no las tiene.
   * `Observador` (MutationObserver) es opcional: sin él, el contador se pone solo al conectar.
   */
  function conectar(documento, Observador) {
    const lista = documento.querySelector(".pestanas-panel");
    if (!lista) return null;
    const pestanas = [...lista.querySelectorAll('[role="tab"]')];
    if (!pestanas.length) return null;
    const seccion = (p) => documento.getElementById(p.getAttribute("aria-controls"));
    // El que se desplaza es el panel entero (<aside class="panel derecha">): una posición por pestaña.
    const desplazable = lista.closest ? lista.closest(".panel") : null;
    const posiciones = {};
    let actual = null;

    /** Deja activa la pestaña `nombre` (data-pestana). Devuelve true si existe. */
    function mostrar(nombre, enfocar) {
      const elegida = pestanas.find((p) => p.dataset.pestana === nombre);
      if (!elegida) return false;
      const cambia = actual !== nombre;
      if (cambia && actual !== null && desplazable) posiciones[actual] = desplazable.scrollTop;
      for (const p of pestanas) {
        const si = p === elegida;
        p.setAttribute("aria-selected", si ? "true" : "false");
        p.tabIndex = si ? 0 : -1;
        const s = seccion(p);
        if (s) {
          s.classList.toggle("oculta", !si);
          s.setAttribute("aria-hidden", si ? "false" : "true");
        }
      }
      if (cambia && desplazable) desplazable.scrollTop = posiciones[nombre] || 0;
      actual = nombre;
      if (enfocar) elegida.focus();
      return true;
    }

    for (const p of pestanas) {
      p.addEventListener("click", () => mostrar(p.dataset.pestana));
      p.addEventListener("keydown", (ev) => {
        const j = destinoTecla(ev.key, pestanas.indexOf(p), pestanas.length);
        if (j === null) return;
        ev.preventDefault();
        mostrar(pestanas[j].dataset.pestana, true);
      });
    }

    // Contador de advertencias en «Selección» (el texto de la pestaña no cambia: va en data-avisos y lo pinta el CSS).
    const avisos = documento.getElementById("advertencias");
    const conAvisos = pestanas.find((p) => p.dataset.pestana === "seleccion");
    function contarAvisos() {
      if (!conAvisos) return 0;
      const n = contarAdvertencias(avisos);
      const t = textoContador(n);
      if (n) {
        conAvisos.setAttribute("data-avisos", t.texto);
        conAvisos.setAttribute("aria-description", t.titulo);
        conAvisos.setAttribute("title", t.titulo);
      } else {
        for (const a of ["data-avisos", "aria-description", "title"]) conAvisos.removeAttribute(a);
      }
      return n;
    }
    if (avisos && Observador) new Observador(contarAvisos).observe(avisos, { childList: true });
    contarAvisos();

    mostrar(INICIAL);
    return { mostrar, activa: () => actual, contarAvisos };
  }

  return { INICIAL, destinoTecla, contarAdvertencias, textoContador, conectar };
});
