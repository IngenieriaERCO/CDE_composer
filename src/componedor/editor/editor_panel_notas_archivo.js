/*
 * Editor de planos — «Cargar notas de un archivo» (v0.0.2, lote A), dentro del panel «Notas». Solo pantalla: las reglas
 * están en editor_notas.js (cargadas) y la lectura del .txt en el servidor (notas_archivo.py).
 *
 * - «Desde este equipo…»: el cuadro nativo del servidor; el editor no manda ninguna ruta. «Desde SharePoint…»: el
 *   explorador de «Abrir», solo .txt.
 * - Se ven las notas del último .txt cargado, cada una con su casilla: marcarla la COPIA como texto al final de «Notas
 *   del plano»; desmarcarla la saca. «Agregar todas» agrega las que falten. Una que ya está no se repite.
 * - El plano no guarda el archivo, ni su nombre ni su ruta. La lista de aquí solo vive mientras el editor esté abierto.
 *
 * editor_panel_notas.js vuelve a armar su panel en cada cambio y llama `pintar(contexto)`, con contexto = {caja, items,
 * archivos, catalogo, editable, cambiarLista}. Este módulo va después del servidor: al cargarse se pinta solo.
 *
 * window.EditorPanelNotasArchivo = { pintar, mostrar({nombre, notas, avisos}) }
 */
(function (raiz) {
  "use strict";

  const N = raiz.EditorNotas;
  const S = raiz.EditorServidor;
  const conexion = S ? S.detectar(raiz.location) : null;
  const cliente = conexion ? S.crearCliente(conexion, raiz.fetch.bind(raiz)) : null;
  const vista = { cargadas: null, error: null, ocupado: false };
  let ctx = null;

  function nodo(nombre, atributos, texto) {
    const n = document.createElement(nombre);
    for (const [k, v] of Object.entries(atributos || {})) n.setAttribute(k, v);
    if (texto !== undefined) n.textContent = texto; // nunca HTML: el texto viene de un archivo
    return n;
  }

  function boton(texto, id, alPulsar, apagado, ayuda) {
    const b = nodo("button", { type: "button", id, title: ayuda || "" }, texto);
    b.disabled = !!apagado;
    b.addEventListener("click", alPulsar);
    return b;
  }

  function filaNota(nota) {
    const e = N.estadoCargada(ctx.items, nota, ctx.archivos, ctx.catalogo);
    const fila = nodo("label", { class: "nota-catalogo" + (e.enArchivos ? " incluida" : "") });
    const casilla = nodo("input", { type: "checkbox" });
    casilla.checked = e.indice >= 0;
    casilla.disabled = !ctx.editable || e.enArchivos;
    casilla.title = e.enArchivos ? "Ya está en el plano: viene de «archivos»"
      : e.indice >= 0 ? "Quitar del plano" : "Agregar al plano (al final de la lista)";
    casilla.addEventListener("change", () => ctx.cambiarLista(casilla.checked
      ? N.agregarCargadas(ctx.items, [nota], ctx.archivos, ctx.catalogo) : N.quitar(ctx.items, e.indice)));
    const texto = nodo("div", { class: "texto-nota" });
    texto.appendChild(nodo("div", {}, nota.texto));
    if (e.enArchivos) texto.appendChild(nodo("div", { class: "etiqueta-incluida" }, "ya incluida desde archivos"));
    for (const v of nota.vinetas) texto.appendChild(nodo("div", { class: "vineta" }, "• " + v));
    fila.append(casilla, texto);
    return fila;
  }

  function pintar(contexto) {
    if (contexto) ctx = contexto;
    if (!ctx) return;
    const s = nodo("details", { class: "seccion", id: "seccion-notas-archivo" });
    s.open = true;
    s.appendChild(nodo("summary", {}, "Cargar notas de un archivo"));
    const apagado = !cliente || !ctx.editable || vista.ocupado;
    const ayuda = cliente ? "Un .txt con una nota por línea; «- » es una viñeta de la nota anterior"
      : "Abra el editor con «Abrir editor.bat»";
    const botones = nodo("div", { class: "botones" });
    botones.append(boton(vista.ocupado ? "Eligiendo archivo…" : "Desde este equipo…", "btn-cargar-notas", elegir, apagado, ayuda),
      boton("Desde SharePoint…", "btn-notas-sharepoint", () => raiz.EditorPanelAbrir.explorar("notas"),
        apagado || !raiz.EditorPanelAbrir, ayuda));
    s.appendChild(botones);
    if (vista.error) s.appendChild(nodo("div", { class: "aviso-ortofoto error", id: "error-notas-archivo" }, vista.error));
    const c = vista.cargadas;
    if (c) {
      for (const a of c.avisos) s.appendChild(nodo("div", { class: "aviso-ortofoto aviso" }, a));
      const estados = c.notas.map((n) => N.estadoCargada(ctx.items, n, ctx.archivos, ctx.catalogo));
      const faltan = estados.filter((e) => e.indice < 0 && !e.enArchivos).length;
      s.appendChild(nodo("div", { class: "archivo-notas", id: "archivo-notas-cargadas" }, "«" + c.nombre + "»: " + c.notas.length +
        " nota(s), " + (c.notas.length - faltan) + " en el plano"));
      const acciones = nodo("div", { class: "botones" });
      acciones.append(boton("Agregar todas", "btn-agregar-notas", () => ctx.cambiarLista(
        N.agregarCargadas(ctx.items, c.notas, ctx.archivos, ctx.catalogo)), !ctx.editable || !faltan,
      faltan ? "Agrega las que faltan, en su orden" : "Todas están en el plano"),
      boton("Cerrar lista", "btn-cerrar-notas", () => { vista.cargadas = null; pintar(); }, false, "Las notas del plano no cambian"));
      s.appendChild(acciones);
      for (const n of c.notas) s.appendChild(filaNota(n));
    }
    ctx.caja.replaceChildren(s);
  }

  /** Muestra las notas de un .txt recién leído (de este equipo o de SharePoint). */
  function mostrar(cargadas) {
    vista.cargadas = cargadas;
    vista.error = null;
    pintar();
  }

  async function elegir() {
    if (vista.ocupado) return;
    vista.ocupado = true;
    vista.error = null;
    pintar();
    try {
      const r = await cliente.elegirNotas();
      if (r.cargadas) vista.cargadas = r.cargadas;
    } catch (err) {
      vista.error = err.message;
    }
    vista.ocupado = false;
    pintar();
  }

  raiz.EditorPanelNotasArchivo = { pintar, mostrar };
  const primero = raiz.EditorPanelNotas && raiz.EditorPanelNotas.contexto;
  if (primero) pintar(primero());
})(typeof self !== "undefined" ? self : this);
