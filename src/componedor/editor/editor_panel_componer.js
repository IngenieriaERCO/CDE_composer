/*
 * Editor de planos — botón «Componer PDF» (F1) y su caja: barra de avance por etapas, «Cancelar»,
 * el resultado con «Abrir PDF» y «Abrir carpeta», los bloques pendientes con «Exportar todas» y, si
 * Windows no deja guardar el PDF (abierto en Acrobat), otro nombre sin volver a componer. La lógica
 * está en editor_componer.js; el servidor, en componer_editor.py.
 *
 * Los avisos de la composición van al panel Advertencias, debajo de los del editor, en su propia
 * lista («Al componer el PDF», #avisos-componer): el editor repinta la suya a cada cambio y no la toca.
 *
 * window.EditorPanelComponer = { componer, estado } (estado: la última foto, para las pruebas).
 */
(function () {
  "use strict";

  const S = window.EditorServidor;
  const C = window.EditorComponer;
  const boton = document.getElementById("btn-componer-pdf");
  const UI = () => window.EditorUI;
  if (!boton || !S || !C) return;

  function nodo(nombre, atributos, texto) {
    const n = document.createElement(nombre);
    for (const [k, v] of Object.entries(atributos || {})) n.setAttribute(k, v);
    if (texto !== undefined) n.textContent = texto; // nunca HTML: los textos vienen del servidor y del plano
    return n;
  }

  const conexion = S.detectar(window.location);
  if (!conexion) {
    boton.disabled = true;
    boton.title = "Para componer el PDF desde aquí, abra el editor con «Abrir editor.bat» (o arrastre el " +
      "plano guardado sobre Componer.bat).";
    window.EditorPanelComponer = { componer: () => {}, estado: () => null };
    return;
  }
  const cliente = S.crearCliente(conexion, window.fetch.bind(window));
  boton.disabled = false;
  boton.title = "Componer el PDF de todas las hojas tal como están en pantalla (guardado o no). Queda en la " +
    "carpeta de resultados; nunca reemplaza un PDF anterior.";

  const caja = nodo("div", { id: "caja-componer", class: "caja-componer", role: "dialog", "aria-label": "Componer PDF" });
  caja.hidden = true;
  document.body.appendChild(caja);

  // Avisos de la última composición, en el panel Advertencias (debajo de los del editor).
  const tituloAvisos = nodo("h3", { class: "titulo-avisos-componer" }, "Al componer el PDF");
  const listaAvisos = nodo("ul", { id: "avisos-componer", class: "advertencias avisos-componer" });
  tituloAvisos.hidden = listaAvisos.hidden = true;
  const advertencias = document.getElementById("advertencias");
  if (advertencias && advertencias.parentNode) {
    advertencias.parentNode.insertBefore(listaAvisos, advertencias.nextSibling);
    advertencias.parentNode.insertBefore(tituloAvisos, listaAvisos);
  }

  const x = { foto: null, inicio: 0, reloj: null };
  const enMarcha = () => !!x.foto && !S.FINALES.includes(x.foto.estado);

  function ponerAvisos(textos) {
    listaAvisos.replaceChildren(...textos.map((t) => nodo("li", { class: "aviso" }, t)));
    tituloAvisos.hidden = listaAvisos.hidden = !textos.length;
  }

  function botones(lista) {
    const fila = nodo("div", { class: "botones" });
    for (const [texto, accion, atributos] of lista) {
      const b = nodo("button", Object.assign({ type: "button" }, atributos || {}), texto);
      b.addEventListener("click", accion);
      fila.appendChild(b);
    }
    return fila;
  }

  function mostrar(titulo, partes, clase) {
    caja.className = "caja-componer" + (clase ? " " + clase : "");
    caja.replaceChildren(nodo("div", { class: "nombre" }, titulo), ...partes);
    caja.hidden = false;
  }

  function cerrar() {
    if (enMarcha()) return;
    caja.hidden = true;
  }

  // --- en marcha ---------------------------------------------------------------------------------

  function pintarEnMarcha() {
    const f = x.foto;
    const e = C.etapa(f);
    const barra = nodo("progress", { max: String(e.total) });
    barra.value = Math.max(0, e.numero - 0.5); // a mitad de la etapa en curso
    const cancelar = nodo("button", { type: "button", id: "btn-cancelar-componer" },
      f.cancelando ? "Cancelando…" : "Cancelar");
    cancelar.disabled = !!f.cancelando;
    cancelar.title = "La composición no se puede cortar a la mitad: se descarta en cuanto termine (no queda PDF).";
    cancelar.addEventListener("click", async () => {
      try {
        x.foto = await cliente.cancelarComposicion(f.id);
      } catch (err) {
        UI() && UI().mensaje(err.message, "error");
      }
      pintarEnMarcha();
    });
    const fila = nodo("div", { class: "botones" });
    fila.appendChild(cancelar);
    mostrar("Componer PDF", [nodo("div", { class: "dato", id: "avance-componer" },
      C.textoAvance(f, (Date.now() - x.inicio) / 1000)), barra, fila], "en-marcha");
  }

  // --- al terminar --------------------------------------------------------------------------------

  function pintarTerminada(f) {
    const r = f.resultado;
    const avisos = C.avisosPorHoja(r.avisos);
    ponerAvisos(avisos);
    const partes = [nodo("div", { class: "dato ok", id: "resultado-componer" }, C.textoResultado(r)),
      nodo("div", { class: "dato ruta" }, r.carpeta),
      botones([
        ["Abrir PDF", () => abrir(f.id, "pdf"), { id: "btn-abrir-pdf", class: "principal" }],
        ["Abrir carpeta", () => abrir(f.id, "carpeta"), { id: "btn-abrir-carpeta-pdf" }],
        ["Cerrar", cerrar, { id: "btn-cerrar-componer" }],
      ])];
    mostrar("PDF listo", partes, avisos.length ? "con-avisos" : "terminada");
    UI() && UI().mensaje(C.textoResultado(r), avisos.length ? "aviso" : "ok");
  }

  async function abrir(id, que) {
    try {
      await cliente.abrirComposicion(id, que);
    } catch (err) {
      UI() && UI().mensaje(err.message, "error");
    }
  }

  function pintarPendientes(lista) {
    const P = window.EditorPanelDxf;
    const puede = !!(P && P.exportarTodas);
    const partes = [
      nodo("div", { class: "dato aviso" }, "No se compone: hay bloques sin exportar (componer necesita su " +
        "paquete vectorial). Expórtelos y vuelva a pulsar «Componer PDF»."),
      nodo("ul", { class: "pendientes-componer" }),
      botones([
        ["Exportar todas", () => {
          caja.hidden = true;
          P.exportarTodas();
          UI() && UI().mensaje("Exportando los bloques pendientes (el avance está en el panel izquierdo). Cuando " +
            "termine, pulse otra vez «Componer PDF».", "aviso");
        }, Object.assign({ id: "btn-componer-exportar", class: "principal" }, puede ? {} : { disabled: "" })],
        ["Cerrar", cerrar, { id: "btn-cerrar-componer" }],
      ])];
    partes[1].replaceChildren(...C.textoPendientes(lista).map((t) => nodo("li", {}, t)));
    mostrar("Bloques sin exportar", partes, "pendientes");
  }

  function pintarBloqueado(f) {
    const e = f.error || {};
    const campo = nodo("input", { type: "text", id: "nombre-pdf-componer", "aria-label": "Otro nombre para el PDF" });
    campo.value = e.nombre_propuesto || "";
    const partes = [nodo("div", { class: "dato error" }, C.textoError(f)),
      nodo("label", { class: "campo-nombre" }, "Otro nombre: "),
      botones([
        ["Guardar con este nombre", async () => {
          try {
            x.foto = await cliente.renombrarComposicion(f.id, campo.value);
          } catch (err) {
            x.foto = Object.assign({}, f, { error: Object.assign({}, e, { mensaje: err.message }) });
          }
          terminar();
        }, { id: "btn-guardar-nombre-pdf", class: "principal" }],
        ["Descartar", async () => {
          try {
            await cliente.cancelarComposicion(f.id);
          } catch (err) { /* ya no estaba: nada que descartar */ }
          caja.hidden = true;
        }, { id: "btn-descartar-componer" }],
      ])];
    partes[1].appendChild(campo);
    mostrar("No se pudo guardar el PDF", partes, "fallida");
  }

  function terminar() {
    const f = x.foto;
    boton.removeAttribute("aria-busy");
    if (f.estado === "terminada") return pintarTerminada(f);
    if (f.estado === "cancelada") {
      mostrar("Componer PDF", [nodo("div", { class: "dato" }, "Cancelado: no se guardó ningún PDF."),
        botones([["Cerrar", cerrar, { id: "btn-cerrar-componer" }]])], "cancelada");
      return undefined;
    }
    const e = f.error || {};
    if (e.codigo === "PENDIENTES") return pintarPendientes(e.pendientes || []);
    if (e.codigo === "PDF_BLOQUEADO") return pintarBloqueado(f);
    mostrar("No se compuso el PDF", [nodo("div", { class: "dato error" }, C.textoError(f)),
      botones([["Cerrar", cerrar, { id: "btn-cerrar-componer" }]])], "fallida");
    return undefined;
  }

  // --- el botón ------------------------------------------------------------------------------------

  async function seguir(foto) {
    x.foto = foto;
    x.inicio = Date.now();
    boton.setAttribute("aria-busy", "true");
    ponerAvisos([]);
    pintarEnMarcha();
    x.reloj = setInterval(() => enMarcha() && pintarEnMarcha(), 1000);
    try {
      x.foto = await S.seguirTarea({ tarea: (id) => cliente.composicion(id) }, foto.id, (f) => {
        x.foto = f;
        if (enMarcha()) pintarEnMarcha();
      }, 500);
    } catch (err) {
      x.foto = { id: foto.id, estado: "fallida", error: { mensaje: err.message } };
    } finally {
      clearInterval(x.reloj);
    }
    terminar();
  }

  async function componer() {
    if (enMarcha()) {
      caja.hidden = false; // ya hay una: se vuelve a mostrar su avance
      return;
    }
    const ui = UI();
    if (!ui) return;
    const pendientes = C.pendientes(ui.hojasParaExportar());
    if (pendientes.length) {
      pintarPendientes(pendientes);
      return;
    }
    let r;
    try {
      r = await cliente.componer(C.cuerpo(ui.textoPlano(), C.nombrePdf(ui.archivo()), null));
    } catch (err) {
      mostrar("No se empezó a componer", [nodo("div", { class: "dato error" }, err.message),
        botones([["Cerrar", cerrar, { id: "btn-cerrar-componer" }]])], "fallida");
      return;
    }
    await seguir(r.tarea);
  }

  boton.addEventListener("click", componer);
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && !caja.hidden && !enMarcha()) cerrar();
  });

  window.EditorPanelComponer = { componer, estado: () => x.foto };
})();
