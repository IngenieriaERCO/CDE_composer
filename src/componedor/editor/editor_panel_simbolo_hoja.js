/*
 * Editor de planos — «Sacar convención de la hoja» (panel Convenciones). La lógica está en
 * editor_simbolo_hoja.js; la captura la hace el servidor (/api/simbolos/hoja, simbolo_hoja.py).
 *
 * 1. El botón pone el lienzo en modo captura: cursor en cruz (como Impr Pant). Se arrastra un
 *    rectángulo sobre la hoja (rótulo y marco incluidos) y se ve su tamaño en mm. Esc cancela.
 * 2. Al soltar, el servidor arma la hoja como está (sin ortofoto) y recorta lo de dentro, literal
 *    (vector, con su texto). El cuadro muestra la vista previa dentro del contorno de la casilla de
 *    Convenciones y los avisos: trazos cortados, palabras cortadas, ortofoto omitida, letra pequeña.
 * 3. Id y descripción; «Guardar en la biblioteca». Si el id existe, pregunta antes de reemplazar (el
 *    viejo va a _para_borrar). Guardado: aparece en «Convenciones › Símbolos disponibles» sin
 *    regenerar el editor. El plano no cambia.
 * Al abrir el editor, la lista de símbolos se pone al día con la biblioteca del servidor.
 */
(function () {
  "use strict";

  const S = window.EditorServidor;
  const SH = window.EditorSimboloHoja;
  const conexion = S.detectar(window.location);
  const UI = () => window.EditorUI;
  const cliente = conexion ? S.crearCliente(conexion, window.fetch.bind(window)) : null;
  const PX_POR_MM = 20; // los PNG de los símbolos (datos_rotulo_editor.PX_POR_MM_SIMBOLOS)
  const K = 9; // px de pantalla por mm de papel en la vista previa
  const INSTRUCCION = "Dibuje un rectángulo sobre la hoja (arrastre con el botón izquierdo). Esc cancela.";
  let dialogo = null;
  let biblioteca = null; // {de_prueba, carpeta} de la biblioteca del servidor
  let captura = null; // modo captura: {lienzo, inicio, rect, capa}
  // {rect, hoja, fase, preparado, id, descripcion, mensaje, guardado, guardando}
  let e = null;

  function nodo(nombre, atributos, texto) {
    const n = document.createElement(nombre);
    for (const [k, v] of Object.entries(atributos || {})) n.setAttribute(k, v);
    if (texto !== undefined) n.textContent = texto; // nunca HTML: los textos vienen de la hoja
    return n;
  }

  // ---------------------------------------------------------------------------------------
  // Modo captura: cruz, rectángulo con medidas, Esc
  // ---------------------------------------------------------------------------------------

  function empezarCaptura() {
    if (captura || !UI()) return;
    const lienzo = UI().lienzo();
    captura = { lienzo, inicio: null, rect: null, capa: null };
    lienzo.svg.classList.add("capturando");
    lienzo.svg.addEventListener("pointerdown", alBajar, true);
    lienzo.svg.addEventListener("pointermove", alMover, true);
    lienzo.svg.addEventListener("pointerup", alSoltar, true);
    lienzo.svg.addEventListener("pointercancel", cancelar, true);
    document.addEventListener("keydown", alTecla, true);
    botonCaptura().setAttribute("aria-pressed", "true");
    UI().mensaje(INSTRUCCION);
  }

  function terminarCaptura() {
    if (!captura) return;
    const svg = captura.lienzo.svg;
    svg.classList.remove("capturando");
    svg.removeEventListener("pointerdown", alBajar, true);
    svg.removeEventListener("pointermove", alMover, true);
    svg.removeEventListener("pointerup", alSoltar, true);
    svg.removeEventListener("pointercancel", cancelar, true);
    document.removeEventListener("keydown", alTecla, true);
    if (captura.capa) captura.capa.remove();
    botonCaptura().setAttribute("aria-pressed", "false");
    const caja = document.getElementById("mensaje"); // la instrucción ya no hace falta
    if (caja && caja.textContent === INSTRUCCION) caja.hidden = true;
    captura = null;
  }

  function cancelar() {
    if (!captura) return;
    terminarCaptura();
    if (UI()) UI().mensaje("Captura cancelada.");
  }

  function alTecla(ev) {
    if (ev.key !== "Escape") return;
    ev.preventDefault();
    ev.stopImmediatePropagation(); // que el editor no haga además lo suyo con Esc
    cancelar();
  }

  function punto(ev) {
    const p = captura.lienzo.puntoPapel(ev);
    return { x: p.x, y: p.y };
  }

  function alBajar(ev) {
    if (ev.button !== 0) return; // la rueda y el botón del medio siguen moviendo la vista
    ev.preventDefault();
    ev.stopImmediatePropagation(); // nada de arrastrar detalles ni seleccionar mientras se captura
    captura.inicio = punto(ev);
    captura.rect = null;
    try {
      captura.lienzo.svg.setPointerCapture(ev.pointerId);
    } catch (err) {
      // sin captura del puntero: igual funciona mientras el cursor quede en la hoja
    }
  }

  function alMover(ev) {
    if (!captura.inicio) return;
    ev.stopImmediatePropagation();
    const l = captura.lienzo;
    captura.rect = SH.rectDe(captura.inicio, punto(ev), l.anchoMm, l.altoMm);
    dibujarRect();
  }

  function alSoltar(ev) {
    if (!captura.inicio || ev.button !== 0) return;
    ev.stopImmediatePropagation();
    const l = captura.lienzo;
    const rect = SH.rectDe(captura.inicio, punto(ev), l.anchoMm, l.altoMm);
    captura.inicio = null;
    if (!SH.valido(rect)) {
      if (captura.capa) captura.capa.remove();
      captura.capa = null;
      UI().mensaje("El rectángulo es muy pequeño (cada lado de al menos " + SH.LADO_MINIMO_MM +
        " mm). Vuelva a dibujarlo o pulse Esc.");
      return;
    }
    terminarCaptura();
    abrir(rect);
  }

  /** El rectángulo (línea discontinua) y su tamaño en mm, en el SVG de la hoja. */
  function dibujarRect() {
    const l = captura.lienzo;
    if (!captura.capa || !captura.capa.isConnected) {
      captura.capa = document.createElementNS(l.svg.namespaceURI, "g");
      captura.capa.setAttribute("class", "captura-hoja");
      captura.capa.setAttribute("id", "captura-hoja");
      captura.capa.append(document.createElementNS(l.svg.namespaceURI, "rect"), document.createElementNS(l.svg.namespaceURI, "text"));
      l.svg.appendChild(captura.capa);
    }
    const r = l.rectPapelAPantalla(captura.rect);
    const [marco, texto] = captura.capa.children;
    marco.setAttribute("x", r.x);
    marco.setAttribute("y", r.y);
    marco.setAttribute("width", Math.max(r.ancho, 0));
    marco.setAttribute("height", Math.max(r.alto, 0));
    // La letra y el trazo, del mismo tamaño en la pantalla con cualquier zoom.
    const ctm = l.svg.getScreenCTM();
    const pxPantalla = ctm && ctm.a ? 1 / ctm.a : 1;
    marco.setAttribute("stroke-width", 1.5 * pxPantalla);
    marco.setAttribute("stroke-dasharray", (6 * pxPantalla) + " " + (4 * pxPantalla));
    texto.setAttribute("x", r.x);
    texto.setAttribute("y", r.y - 4 * pxPantalla);
    texto.setAttribute("font-size", 13 * pxPantalla);
    texto.textContent = SH.medidas(captura.rect);
  }

  // ---------------------------------------------------------------------------------------
  // El cuadro: capturar, vista previa, guardar
  // ---------------------------------------------------------------------------------------

  function armar() {
    dialogo = nodo("dialog", { class: "dialogo-simbolo", id: "dialogo-simbolo" });
    const cabeza = nodo("div", { class: "cabeza-simbolo" });
    cabeza.append(nodo("h3", { id: "titulo-dialogo-simbolo" }, "Sacar convención de la hoja"));
    const cerrar = nodo("button", { type: "button", id: "btn-cerrar-simbolo" }, "Cerrar");
    cerrar.addEventListener("click", () => dialogo.close());
    cabeza.append(cerrar);
    dialogo.append(cabeza, nodo("div", { class: "cuerpo-simbolo", id: "cuerpo-simbolo" }));
    document.body.appendChild(dialogo);
    // «close» llega después de cerrar: si ya se volvió a abrir (otra captura), no se toca su estado.
    dialogo.addEventListener("close", () => { if (!dialogo.open) e = null; });
  }

  function abrir(rect) {
    if (!dialogo) armar();
    e = { rect, hoja: UI().hojaActiva(), fase: "capturando", preparado: null, id: "", descripcion: "",
      mensaje: "", guardado: null, guardando: false };
    pintar();
    dialogo.showModal();
    capturar();
  }

  async function capturar() {
    const actual = e;
    if (!actual) return;
    actual.fase = "capturando";
    actual.mensaje = "";
    pintar();
    try {
      const r = await cliente.capturarSimbolo(SH.cuerpoCaptura(UI().textoPlano(), actual.hoja, actual.rect, UI().archivo()));
      if (e !== actual) return; // se cerró mientras tanto
      actual.fase = "preparado";
      actual.preparado = r.preparado;
    } catch (err) {
      if (e !== actual) return;
      actual.fase = "error";
      actual.mensaje = err.message;
    }
    pintar();
  }

  async function guardar(reemplazar) {
    const actual = e;
    const problema = SH.revisarId(actual.id) || (actual.descripcion.trim() ? null
      : "Escriba la descripción (el texto que va junto al símbolo en Convenciones).");
    if (problema) {
      actual.mensaje = problema;
      pintar();
      return;
    }
    actual.mensaje = "";
    actual.guardando = true;
    pintar();
    try {
      const r = await cliente.guardarSimbolo({ token: actual.preparado.token, id: actual.id,
        descripcion: actual.descripcion.trim(), reemplazar: !!reemplazar });
      actual.guardando = false;
      if (e !== actual) return;
      if (r.existe) {
        actual.fase = "existe";
        actual.mensaje = r.mensaje;
      } else {
        actual.fase = "guardado";
        actual.guardado = r;
        poner([r.simbolo]);
      }
    } catch (err) {
      actual.guardando = false;
      if (e !== actual) return;
      actual.mensaje = err.message;
    }
    pintar();
  }

  /** Pone los símbolos en la lista del editor y avisa (Convenciones y la vista previa del rótulo). */
  function poner(simbolos) {
    const ui = UI();
    const lista = ui && ui.simbolos ? ui.simbolos() : null;
    if (!lista) return;
    if (SH.fusionar(lista, simbolos) && ui.simbolosCambiaron) ui.simbolosCambiaron();
  }

  function pintar() {
    if (!dialogo || !e) return;
    const cuerpo = document.getElementById("cuerpo-simbolo");
    const filas = [nodo("div", { class: "medida", id: "region-simbolo" }, "Región de la hoja: " + SH.medidas(e.rect) +
      ". Se guarda tal cual se ve (vector, con su texto), a la escala que llena la casilla de Convenciones.")];
    if (biblioteca) {
      filas.push(nodo("div", { class: "medida" + (biblioteca.de_prueba ? " biblioteca-prueba" : ""), id: "biblioteca-simbolos" },
        "Biblioteca: " + biblioteca.carpeta + (biblioteca.de_prueba ? " (de PRUEBA)" : "")));
    }
    if (e.fase === "capturando") {
      filas.push(nodo("div", { class: "estado-simbolo", id: "estado-simbolo" },
        "Armando la hoja y recortando… (la primera vez tarda unos segundos; después, mientras el plano no cambie, es rápido)"));
    } else if (e.fase === "error") {
      filas.push(nodo("div", { class: "error-simbolo", id: "error-simbolo" }, e.mensaje));
      filas.push(botones([["Dibujar otro rectángulo", otra, { atributos: { id: "btn-otra-captura" } }]]));
    } else if (e.fase === "preparado" || e.fase === "existe") {
      filas.push(...filasPreparado());
    } else if (e.fase === "guardado") {
      filas.push(...filasGuardado());
    }
    cuerpo.replaceChildren(...filas);
  }

  function otra() {
    dialogo.close();
    empezarCaptura();
  }

  function botones(lista) {
    const caja = nodo("div", { class: "botones" });
    for (const [texto, accion, opciones] of lista) {
      const b = nodo("button", Object.assign({ type: "button" }, (opciones && opciones.atributos) || {}), texto);
      if (opciones && opciones.deshabilitado) b.disabled = true;
      b.addEventListener("click", accion);
      caja.append(b);
    }
    return caja;
  }

  function filasPreparado() {
    const p = e.preparado;
    const filas = [];
    // La casilla útil (contorno) con el símbolo centrado, a K px por mm.
    const casilla = nodo("div", { class: "casilla-simbolo", id: "previa-simbolo" });
    casilla.style.width = (p.casilla_mm[0] * K) + "px";
    casilla.style.height = (p.casilla_mm[1] * K) + "px";
    const img = nodo("img", { alt: "Vista previa del símbolo", id: "img-previa-simbolo" });
    img.src = p.previa.data_url;
    // El símbolo se guarda a tamaño real; componer lo reduce para que entre en la casilla.
    const f = SH.escalaPrevia(p, PX_POR_MM, K);
    img.style.width = (p.previa.ancho_px * f) + "px";
    img.style.height = (p.previa.alto_px * f) + "px";
    casilla.append(img);
    filas.push(nodo("div", { class: "subtitulo" }, "Vista previa (el contorno es la casilla de Convenciones)"), casilla,
      nodo("div", { class: "medida", id: "resumen-simbolo" }, SH.resumen(p) + "."));
    const avisos = SH.avisos(p);
    if (avisos.length) {
      const lista = nodo("ul", { class: "avisos-simbolo", id: "avisos-simbolo" });
      for (const a of avisos) lista.append(nodo("li", { class: "aviso-simbolo" + (a.ilegible ? " ilegible" : "") }, a.texto));
      filas.push(lista);
    }
    const filaId = nodo("div", { class: "fila" });
    filaId.append(nodo("label", { for: "id-simbolo" }, "Id"));
    const id = nodo("input", { type: "text", id: "id-simbolo", spellcheck: "false", placeholder: "p. ej. paneles_solares" });
    id.value = e.id;
    id.readOnly = e.fase === "existe"; // mientras se pregunta por ESTE id, no se cambia
    // Escrito a mano, el id no se toca; si se vacía, se vuelve a proponer de la descripción.
    id.addEventListener("input", () => { e.id = id.value.trim(); e.idEscrito = e.id !== ""; });
    filaId.append(id);
    const filaD = nodo("div", { class: "fila" });
    filaD.append(nodo("label", { for: "descripcion-simbolo" }, "Descripción"));
    const desc = nodo("input", { type: "text", id: "descripcion-simbolo", placeholder: "p. ej. PANELES SOLARES" });
    desc.value = e.descripcion;
    desc.addEventListener("input", () => {
      e.descripcion = desc.value;
      // Mientras no se escriba el id a mano, se propone a partir de la descripción.
      if (!e.idEscrito && e.fase !== "existe") {
        e.id = SH.idSugerido(desc.value);
        id.value = e.id;
      }
    });
    filaD.append(desc);
    filas.push(filaD, filaId);
    if (e.mensaje) filas.push(nodo("div", { class: e.fase === "existe" ? "aviso-simbolo" : "error-simbolo", id: "mensaje-simbolo" }, e.mensaje));
    if (e.fase === "existe") {
      filas.push(botones([
        ["Reemplazar", () => guardar(true), { atributos: { id: "btn-reemplazar-simbolo", class: "principal" } }],
        ["Cambiar el id", () => {
          e.fase = "preparado";
          e.mensaje = "";
          e.idEscrito = true;
          pintar();
          document.getElementById("id-simbolo").focus();
        }],
      ]));
    } else {
      filas.push(botones([
        ["Guardar en la biblioteca", () => guardar(false),
          { deshabilitado: !!e.guardando, atributos: { id: "btn-guardar-simbolo", class: "principal" } }],
        ["Dibujar otro rectángulo", otra, { atributos: { id: "btn-otra-captura" } }],
      ]));
    }
    return filas;
  }

  function filasGuardado() {
    const g = e.guardado;
    const filas = [nodo("div", { class: "ok-simbolo", id: "simbolo-guardado" }, "Símbolo «" + g.simbolo.id +
      "» guardado en la biblioteca. Ya aparece en «Convenciones › Símbolos disponibles» para marcarlo.")];
    if (g.movidos && g.movidos.length) {
      filas.push(nodo("div", { class: "medida" }, "El anterior se movió a: " + g.movidos.join(", ")));
    }
    filas.push(botones([
      ["Sacar otra", otra, { atributos: { id: "btn-sacar-otra" } }],
      ["Cerrar", () => dialogo.close(), { atributos: { class: "principal" } }],
    ]));
    return filas;
  }

  function botonCaptura() {
    return document.getElementById("btn-sacar-convencion");
  }

  // El botón (estático en editor.html, panel Convenciones).
  const boton = botonCaptura();
  const info = document.getElementById("info-sacar-convencion");
  if (boton) {
    if (!cliente) {
      boton.disabled = true;
      if (info) info.textContent = "Necesita el servidor local: abra el editor con «Abrir editor.bat».";
    }
    boton.addEventListener("click", () => (captura ? cancelar() : empezarCaptura()));
  }

  // Al abrir: la lista del editor al día con la biblioteca del servidor.
  if (cliente) {
    cliente.simbolos().then((r) => {
      biblioteca = { de_prueba: !!r.de_prueba, carpeta: r.carpeta };
      if (info && biblioteca.de_prueba) info.textContent = "Biblioteca de PRUEBA: " + biblioteca.carpeta;
      poner(r.simbolos);
    }).catch(() => {}); // sin biblioteca: la captura lo dirá al guardar
  }

  window.EditorPanelSimboloHoja = { empezarCaptura, cancelar };
})();
