/*
 * Editor de planos — un cuadro de pregunta con botones propios (F5, R1b): «Usar la versión actual» / «Cancelar»
 * (decisión B), «Usar el nuevo» / «No usarlo» (decisión C) y «Guardar igual» / «Cancelar» (referencias locales).
 * El navegador solo tiene confirm() con «Aceptar» y «Cancelar»: aquí cada botón dice lo que hace.
 *
 * window.EditorDialogo.preguntar({titulo, texto, lista, nota, botones: [{texto, valor, principal, id}]})
 *   → promesa del `valor` del botón elegido; Esc (o cerrar) da el del último botón (el que no hace nada).
 * Con `campo: {etiqueta, valor, id}` (F5, R2a: el nombre de «Guardar como copia») hay una casilla editable y la
 * promesa da {valor, texto}; `error` es una línea en rojo (p. ej. «Ya existe…»).
 * Todo el texto va con textContent: los nombres vienen del plano y de SharePoint.
 */
(function () {
  "use strict";

  function nodo(nombre, atributos, texto) {
    const n = document.createElement(nombre);
    for (const [k, v] of Object.entries(atributos || {})) n.setAttribute(k, v);
    if (texto !== undefined) n.textContent = texto;
    return n;
  }

  function preguntar(opciones) {
    const o = opciones || {};
    const botones = o.botones && o.botones.length ? o.botones : [{ texto: "Aceptar", valor: true }];
    const porDefecto = botones[botones.length - 1].valor;
    return new Promise((listo) => {
      const dialogo = nodo("dialog", { class: "dialogo-bloque dialogo-pregunta", id: o.id || "dialogo-pregunta" });
      let valor = porDefecto;
      dialogo.appendChild(nodo("h3", {}, o.titulo || "Componedor"));
      if (o.texto) dialogo.appendChild(nodo("p", { class: "texto-pregunta" }, o.texto));
      if (o.lista && o.lista.length) {
        const ul = nodo("ul", { class: "lista-pregunta" });
        o.lista.forEach((t) => ul.appendChild(nodo("li", {}, t)));
        dialogo.appendChild(ul);
      }
      let casilla = null;
      if (o.campo) {
        const etiqueta = nodo("label", { class: "campo-pregunta" }, (o.campo.etiqueta || "Nombre") + " ");
        casilla = nodo("input", { type: "text", autocomplete: "off", id: o.campo.id || "campo-pregunta" });
        casilla.value = o.campo.valor || "";
        etiqueta.appendChild(casilla);
        dialogo.appendChild(etiqueta);
      }
      if (o.error) dialogo.appendChild(nodo("p", { class: "error-pregunta error-sharepoint" }, o.error));
      if (o.nota) dialogo.appendChild(nodo("p", { class: "nota-pregunta" }, o.nota));
      const fila = nodo("div", { class: "botones" });
      for (const b of botones) {
        const boton = nodo("button", Object.assign({ type: "button" }, b.id ? { id: b.id } : {},
          b.principal ? { class: "principal" } : {}), b.texto);
        boton.addEventListener("click", () => {
          valor = b.valor;
          dialogo.close();
        });
        fila.appendChild(boton);
      }
      dialogo.appendChild(fila);
      dialogo.addEventListener("close", () => {
        dialogo.remove();
        listo(casilla ? { valor, texto: casilla.value } : valor);
      });
      document.body.appendChild(dialogo);
      dialogo.showModal();
      if (casilla) casilla.select();
    });
  }

  window.EditorDialogo = { preguntar };
})();
