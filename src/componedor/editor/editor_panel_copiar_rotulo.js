/*
 * Editor de planos — el cuadro «Copiar el rótulo a todas las hojas…» (Fase 14). Las reglas están en
 * editor_ambito.js. window.EditorPanelCopiarRotulo.abrir() (lo usa editor_panel_rotulo.js).
 */
(function () {
  "use strict";

  const A = window.EditorAmbito;
  const F = window.EditorFormularios;
  const UI = () => window.EditorUI;
  const DATOS = JSON.parse(document.getElementById("datos-editor").textContent);
  const DEF = DATOS.rotulo ? DATOS.rotulo.definicion : null;

  function nodo(nombre, atributos, texto) {
    const n = document.createElement(nombre);
    for (const [k, v] of Object.entries(atributos || {})) n.setAttribute(k, v);
    if (texto !== undefined) n.textContent = texto; // nunca HTML
    return n;
  }

  function cuadro(id, titulo) {
    const viejo = document.getElementById(id);
    if (viejo) viejo.remove();
    const d = nodo("dialog", { class: "dialogo-rotulo", id });
    const cuerpo = nodo("div");
    d.append(nodo("h3", {}, titulo), cuerpo);
    d.addEventListener("close", () => d.remove());
    document.body.appendChild(d);
    d.showModal();
    return { d, cuerpo };
  }

  const boton = (texto, accion, clase) => {
    const b = nodo("button", { type: "button", ...(clase ? { class: clase } : {}) }, texto);
    b.addEventListener("click", accion);
    return b;
  };

  const etiqueta = (campo) => ({ firmas: "Firmas (nombre, matrícula, firma y fecha)", revisiones: "Revisiones", notas: "Notas",
    convenciones: "Convenciones", localizacion_imagen: "Imagen de localización",
    titulo: "Proyecto (renglones 2 y 3 del título)" })[campo] || F.ETIQUETAS[campo] || campo;

  function abrir() {
    const hojas = UI().hojasRotulo();
    const fuente = hojas.find((h) => h.activa);
    const destinos = hojas.filter((h) => !h.activa);
    const dif = A.diferencias(fuente.rotulo, destinos, DEF);
    const { d, cuerpo } = cuadro("dialogo-copiar", "Copiar el rótulo de «" + fuente.nombre + "» a todas las hojas");
    const p = (texto, clase) => cuerpo.appendChild(nodo("p", clase ? { class: clase } : {}, texto));
    const nombres = (l) => (l.length === destinos.length ? "todas las demás" : l.join(", "));
    for (const n of dif.dobles) p("«" + n + "»: su título parece ocupar dos renglones; se deja como está.", "aviso-matricula");
    if (dif.fuenteDoble) p("El título de «" + fuente.nombre + "» parece ocupar dos renglones: el proyecto no se copia.", "aviso-matricula");
    if (!dif.campos.length) {
      p("Las otras hojas ya tienen lo mismo: no hay nada que copiar.");
      cuerpo.appendChild(boton("Cerrar", () => d.close()));
      return;
    }
    p("Solo lo del proyecto. No toca el título del plano, las convenciones, el No. PLANO, HOJA ni DE de cada hoja.");
    const lista = nodo("ul", { id: "lista-copiar" });
    for (const c of dif.campos) {
      const li = nodo("li", {}, etiqueta(c.campo) + (c.vacia ? " (está VACÍO aquí: se vaciará)" : "") + " → " + nombres(c.cambian));
      if (c.pierden.length) li.appendChild(nodo("div", { class: "aviso-matricula" }, "Se reemplaza algo distinto en: " + nombres(c.pierden)));
      lista.appendChild(li);
    }
    cuerpo.appendChild(lista);
    const copiar = boton("Copiar", () => {
      const n = UI().copiarRotulo((h) => A.cambiosPara(fuente.rotulo, h, DEF, dif));
      d.close();
      UI().mensaje("Rótulo copiado a " + n + " hoja(s). Guarde el plano." + (dif.dobles.length
        ? " Título sin tocar en: " + dif.dobles.join(", ") + "." : ""), dif.dobles.length ? "aviso" : "ok");
    }, "principal");
    // Las firmas en imagen, con su aviso aparte: equivalen a firmar todas las hojas.
    if (dif.firmas && dif.campos.some((c) => c.campo === "firmas")) {
      const l = nodo("label", { class: "aviso-firmas" });
      const c = nodo("input", { type: "checkbox", id: "acepta-firmas" });
      copiar.disabled = true;
      c.addEventListener("change", () => { copiar.disabled = !c.checked; });
      l.append(c, " Hay " + dif.firmas + " firma(s) en imagen: se pondrán en " + destinos.length + " hoja(s) más. Es como firmarlas. " +
        "Estoy de acuerdo.");
      cuerpo.appendChild(l);
    }
    const botones = nodo("div", { class: "botones" });
    botones.append(copiar, boton("Cancelar", () => d.close()));
    cuerpo.appendChild(botones);
  }

  window.EditorPanelCopiarRotulo = { abrir };
})();
