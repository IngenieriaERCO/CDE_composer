/*
 * Editor de planos — buscador de «Detalles disponibles» (panel izquierdo, fase E1).
 *
 * Filtra las tarjetas de #catalogo por su nombre mientras se escribe: sin distinguir mayúsculas ni
 * tildes y, con varias palabras, todas deben estar en el nombre (en cualquier orden). Solo oculta
 * tarjetas (atributo hidden): no cambia el catálogo, ni lo que hay en el plano, ni los contadores
 * de «Exportar», ni «No caben» ni «Rechazados». La búsqueda no se guarda en ningún lado.
 *
 * El editor vuelve a dibujar la lista entera (pintarCatalogo, al cargar paquetes nuevos o
 * cambiados): un MutationObserver sobre #catalogo vuelve a aplicar el filtro a las tarjetas nuevas.
 * Navegador (window.EditorBuscar, se conecta solo al cargar) y Node (module.exports).
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    raiz.EditorBuscar = api;
    if (raiz.document) api.conectar(raiz.document, raiz.MutationObserver);
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  /** Minúsculas, sin tildes (á → a, ñ → n) y con los espacios juntos. */
  function normalizar(texto) {
    return String(texto === undefined || texto === null ? "" : texto)
      .normalize("NFD").replace(/[̀-ͯ]/g, "")
      .toLowerCase().replace(/\s+/g, " ").trim();
  }

  /** Las palabras de la búsqueda, ya normalizadas ([] si está vacía). */
  function palabras(consulta) {
    const n = normalizar(consulta);
    return n ? n.split(" ") : [];
  }

  /** ¿Están todas las palabras de la búsqueda en el nombre? Sin palabras: sí. */
  function coincide(nombre, consulta) {
    const n = normalizar(nombre);
    return palabras(consulta).every((p) => n.includes(p));
  }

  /** Oculta (hidden) las tarjetas de `lista` cuyo nombre no coincide. Devuelve {visibles, total}. */
  function filtrar(lista, consulta) {
    const tarjetas = Array.from(lista.querySelectorAll(".tarjeta"));
    let visibles = 0;
    for (const t of tarjetas) {
      const nombre = t.querySelector(".nombre");
      const si = coincide(nombre ? nombre.textContent : "", consulta);
      if (t.hidden !== !si) t.hidden = !si;
      if (si) visibles += 1;
    }
    return { visibles, total: tarjetas.length };
  }

  /** El contador pequeño: «N de M». */
  function textoContador(r) {
    return r.visibles + " de " + r.total;
  }

  /** Conecta el cuadro de búsqueda con la lista. Devuelve {aplicar, limpiar} o null si falta algo. */
  function conectar(documento, Observador) {
    const pedir = (id) => documento.getElementById(id);
    const campo = pedir("buscar-detalle");
    const borrar = pedir("btn-limpiar-busqueda");
    const contador = pedir("contador-busqueda");
    const lista = pedir("catalogo");
    const ninguno = pedir("sin-coincidencias");
    if (!campo || !borrar || !contador || !lista || !ninguno) return null;

    function aplicar() {
      const activa = palabras(campo.value).length > 0;
      const r = filtrar(lista, campo.value);
      borrar.hidden = !campo.value;
      contador.hidden = !activa;
      contador.textContent = activa ? textoContador(r) : "";
      ninguno.hidden = !(activa && r.total > 0 && r.visibles === 0);
      return r;
    }
    function limpiar() {
      campo.value = "";
      return aplicar();
    }

    campo.addEventListener("input", aplicar);
    campo.addEventListener("keydown", (ev) => {
      if (ev.key !== "Escape") return;
      ev.preventDefault();
      limpiar();
    });
    borrar.addEventListener("click", () => {
      limpiar();
      campo.focus();
    });
    // Solo los hijos directos (las tarjetas que pinta el editor): cambiar «hidden» no lo dispara.
    if (Observador) new Observador(aplicar).observe(lista, { childList: true });
    aplicar();
    return { aplicar, limpiar };
  }

  return { normalizar, palabras, coincide, filtrar, textoContador, conectar };
});
