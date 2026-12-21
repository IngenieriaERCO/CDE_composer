/*
 * Editor de planos — «Componer PDF»: el cuadro que pregunta el nombre del PDF y dónde dejarlo, y la subida a
 * SharePoint. La lógica está en editor_destino_pdf.js; la caja y la composición, en editor_panel_componer.js.
 *
 * «Este equipo»: la carpeta de resultados, u otra con «Cambiar carpeta…» (el cuadro de Windows lo abre el servidor; aquí
 * solo llegan un id y el texto para mostrarla: el editor nunca manda rutas). Avisa si la sincroniza OneDrive.
 * «SharePoint»: el PDF se compone igual en resultados (queda de respaldo) y después se sube una copia. Se propone la
 * carpeta de entregables del proyecto; si no se puede deducir, hay que elegirla. Si el PDF ya existe allí, SIEMPRE se
 * pregunta (los tres botones de R2b). Si la subida falla, «Reintentar subida».
 * La última elección se recuerda mientras la página esté abierta (la carpeta de SharePoint, solo para el mismo proyecto).
 *
 * window.EditorPanelDestinoPdf = { preguntar, subir, subidoDe }
 *   preguntar(caja, {nombre, sinNombre}) → {nombre, destino} o null si se canceló. `caja`: {mostrar, ocultar, botones,
 *     fila, alPreguntar} de editor_panel_componer.js. destino: {tipo: "equipo", carpeta: id | null} o {tipo: "sharepoint",
 *     drive, item, texto, camino}.
 *   subir(destino, nombre, tarea, resultado, decir) → sube el PDF de esa composición; `decir(texto, clase)`: el avance.
 *   subidoDe(tarea) → {nombre, carpeta} si el PDF de esa composición ya se subió (la casilla de «Guardar»), o null.
 */
(function () {
  "use strict";

  const S = window.EditorServidor;
  const C = window.EditorComponer;
  const D = window.EditorDestinoPdf;
  const P = window.EditorSharePoint;
  const conexion = S && S.detectar(window.location);
  if (!conexion || !C || !D || !P) return;
  const cliente = S.crearCliente(conexion, window.fetch.bind(window));
  const UI = () => window.EditorUI;
  const A = () => window.EditorPanelAbrir;

  function nodo(nombre, atributos, texto) {
    const n = document.createElement(nombre);
    for (const [k, v] of Object.entries(atributos || {})) n.setAttribute(k, v);
    if (texto !== undefined) n.textContent = texto; // nunca HTML: rutas y nombres vienen del equipo y de SharePoint
    return n;
  }

  // La última elección, en la memoria de la página: tipo; local {id, texto, aviso}; sp {clave, destino}.
  const ultima = { tipo: "equipo", local: null, sp: null };
  const subidos = new Map(); // id de la composición → {nombre, carpeta}

  // --- el cuadro -----------------------------------------------------------------------------------

  function preguntar(caja, opciones) {
    return new Promise((listo) => {
      const e = { tipo: ultima.tipo, local: ultima.local, sp: null, propuesta: null, estadoSp: "", ocupado: false,
        cerrado: false };
      const campo = nodo("input", { type: "text", id: "nombre-nuevo-pdf", "aria-label": "Nombre del PDF",
        maxlength: String(C.MAX_NOMBRE), autocomplete: "off" });
      campo.value = opciones.nombre || "";
      const ruta = nodo("div", { class: "dato ruta", id: "carpeta-pdf" });
      const aviso = nodo("div", { class: "dato aviso", id: "aviso-carpeta-pdf" });
      const error = nodo("div", { class: "dato error", id: "error-nombre-pdf", role: "alert" });
      error.hidden = true;
      const cambiar = nodo("button", { type: "button", id: "btn-cambiar-carpeta-pdf" }, "Cambiar carpeta…");
      const radios = [];

      const fin = (valor) => {
        if (e.cerrado) return;
        e.cerrado = true;
        caja.alPreguntar(null);
        listo(valor);
      };
      const decir = (texto) => {
        error.textContent = texto;
        error.hidden = !texto;
      };

      function pintar() {
        if (e.cerrado) return;
        const local = e.tipo === "equipo";
        const cual = local ? (e.local ? e.local.texto : "resultados") : e.sp ? e.sp.texto : e.estadoSp || "sin elegir";
        ruta.textContent = "Carpeta: " + cual;
        aviso.textContent = local ? (e.local && e.local.aviso) || ""
          : "También queda una copia en la carpeta resultados de este equipo.";
        aviso.className = local ? "dato aviso" : "dato ruta";
        aviso.hidden = !aviso.textContent;
        cambiar.disabled = e.ocupado;
        radios.forEach((r) => { r.disabled = e.ocupado; });
      }

      async function mirarLocal() {
        if (e.local) return;
        try {
          e.local = await cliente.carpetaResultados();
        } catch (err) {
          // sin la ruta se muestra «resultados»: no impide componer
        }
        pintar();
      }

      async function mirarSharePoint() {
        if (e.sp || e.estadoSp) return;
        e.estadoSp = "consultando SharePoint…";
        pintar();
        let estado = "sin elegir";
        try {
          const s = await cliente.sharepoint("estado");
          if (s.sin_conexion) estado += " (no hay conexión con SharePoint)";
          else if (!s.disponible) estado += " (" + s.motivo + ")";
          else if (!s.cuenta) estado += ": pulse «Cambiar carpeta…» para iniciar sesión";
          else {
            e.propuesta = await cliente.sharepoint("propuesta",
              { referencias: P.referenciasParaPropuesta(JSON.parse(UI().textoPlano())) });
            estado += ": no se pudo deducir la carpeta de entregables de este plano";
          }
        } catch (err) {
          estado += " (" + err.message + ")";
        }
        if (!e.sp) e.sp = D.carpetaInicial(e.propuesta, UI().archivo(), ultima.sp);
        e.estadoSp = estado;
        pintar();
      }

      function elegirTipo(tipo) {
        e.tipo = tipo;
        decir("");
        pintar();
        if (tipo === "equipo") mirarLocal();
        else mirarSharePoint();
      }

      cambiar.addEventListener("click", async () => {
        if (e.ocupado) return;
        decir("");
        e.ocupado = true;
        pintar();
        try {
          if (e.tipo === "equipo") {
            const r = await cliente.cambiarCarpetaPdf(e.local ? e.local.id : null);
            if (r.carpeta) e.local = r.carpeta;
          } else {
            const camino = await A().elegirCarpeta(e.sp ? e.sp.camino : null);
            const elegida = camino && D.destinoDe(camino);
            if (elegida) e.sp = elegida;
          }
        } catch (err) {
          decir(err.message);
        }
        e.ocupado = false;
        pintar();
      });

      async function aceptar() {
        if (e.ocupado || e.cerrado) return undefined;
        const v = C.validarNombrePdf(campo.value);
        if (!v.ok) return decir(v.error);
        const local = e.tipo === "equipo";
        if (!local && !e.sp) return decir("Elija la carpeta de SharePoint con «Cambiar carpeta…».");
        const carpeta = local && e.local ? e.local.id : null;
        const sp = e.sp;
        e.ocupado = true;
        try {
          await cliente.revisarNombrePdf(v.nombre, carpeta); // la ruta completa en su carpeta
        } catch (err) {
          e.ocupado = false;
          return decir(err.message);
        }
        if (e.cerrado) return undefined; // Esc mientras se revisaba
        ultima.tipo = local ? "equipo" : "sharepoint";
        ultima.local = e.local;
        if (!local) ultima.sp = { clave: D.clave(e.propuesta, UI().archivo()), destino: sp };
        return fin({ nombre: v.nombre, destino: local ? { tipo: "equipo", carpeta } : Object.assign({ tipo: "sharepoint" }, sp) });
      }

      const cancelar = () => {
        if (e.cerrado) return;
        caja.ocultar();
        fin(null);
      };

      const opcion = (tipo, id, texto) => {
        const radio = nodo("input", { type: "radio", name: "destino-pdf", id, value: tipo });
        radio.checked = e.tipo === tipo;
        radio.addEventListener("change", () => elegirTipo(tipo));
        radios.push(radio);
        const etiqueta = nodo("label", { class: "opcion-destino" });
        etiqueta.appendChild(radio);
        etiqueta.appendChild(nodo("span", {}, texto));
        return etiqueta;
      };

      campo.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter") aceptar();
      });
      caja.alPreguntar(cancelar);
      const etiqueta = nodo("label", { class: "campo-nombre" }, "Nombre del PDF: ");
      etiqueta.appendChild(campo);
      const destinos = nodo("div", { class: "destinos-pdf", role: "radiogroup", "aria-label": "Dónde dejar el PDF" });
      destinos.appendChild(opcion("equipo", "destino-pdf-equipo", "Este equipo"));
      destinos.appendChild(opcion("sharepoint", "destino-pdf-sharepoint", "SharePoint"));
      const partes = [etiqueta, nodo("div", { class: "dato" }, "¿Dónde dejar el PDF?"), destinos, ruta, aviso,
        caja.fila([cambiar]), error,
        caja.botones([["Componer", aceptar, { id: "btn-componer-con-nombre", class: "principal" }],
          ["Cancelar", cancelar, { id: "btn-cancelar-nombre-pdf" }]])];
      if (opciones.sinNombre) {
        partes.unshift(nodo("div", { class: "dato" }, "El plano todavía no tiene nombre. ¿Cómo se llamará el PDF? (Es solo " +
          "el nombre del PDF: el plano no se guarda ni cambia de nombre.)"));
      }
      caja.mostrar("Componer PDF", partes, "nombre");
      elegirTipo(e.tipo);
      if (campo.focus) campo.focus();
    });
  }

  // --- la subida a SharePoint ------------------------------------------------------------------------

  async function existe(destino, archivo) {
    const r = await cliente.sharepoint("revisar_destino", { drive: destino.drive, carpeta: destino.item || "root",
      archivos: [{ nombre: archivo, etag: null }] });
    return r.conflictos.length > 0;
  }

  /** Otro nombre para la copia: propone el siguiente libre (_v2, _v3…), editable. «x.pdf», o null si se canceló. */
  async function nombreDeCopia(destino, archivo) {
    let propuesto = (await cliente.sharepoint("nombre_libre", { drive: destino.drive, carpeta: destino.item || "root",
      nombre: archivo })).nombre;
    let error = "";
    for (;;) {
      const r = await window.EditorDialogo.preguntar({ id: "dialogo-copia-sharepoint", titulo: "Guardar como copia",
        texto: "Se sube el PDF con otro nombre a «" + destino.texto + "»; el que ya está en SharePoint no se toca.",
        campo: { etiqueta: "Nombre", valor: propuesto, id: "nombre-copia-sharepoint" }, error,
        botones: [{ texto: "Guardar la copia", valor: true, principal: true, id: "btn-guardar-copia-ok" },
          { texto: "Cancelar", valor: false, id: "btn-cancelar-copia-sharepoint" }] });
      if (!r || !r.valor) return null;
      propuesto = r.texto;
      const v = C.validarNombrePdf(r.texto);
      if (!v.ok) {
        error = v.error;
        continue;
      }
      if (!(await existe(destino, v.nombre + ".pdf"))) return v.nombre + ".pdf";
      error = "Ya existe «" + v.nombre + ".pdf» en esa carpeta: escriba otro nombre.";
    }
  }

  /** Revisa la carpeta y, si el PDF ya existe, pregunta. true: se puede subir (completa `pedido`); false: «Cancelar». */
  async function revisar(destino, pedido) {
    if (!pedido.hayOtro && !(await existe(destino, pedido.archivo))) return true;
    const eleccion = await window.EditorDialogo.preguntar(D.preguntaConflicto(pedido.archivo));
    if (eleccion === "reemplazar") {
      pedido.reemplazar = true;
      return true;
    }
    if (eleccion !== "copia") return false;
    const otro = await nombreDeCopia(destino, pedido.archivo);
    if (!otro) return false;
    pedido.archivo = otro;
    return true;
  }

  function subir(destino, nombre, tarea, resultado, decir) {
    A().quitarReintento();
    // Lo que ya se respondió: al reintentar tras un corte no se vuelve a preguntar.
    const pedido = { archivo: nombre + ".pdf", reemplazar: false, revisado: false, hayOtro: false };
    return intentar(destino, pedido, tarea, resultado, decir);
  }

  async function intentar(destino, pedido, tarea, resultado, decir) {
    const local = resultado.archivo;
    let fin;
    for (;;) {
      try {
        if (!pedido.revisado) {
          decir("Revisando la carpeta de SharePoint…", "ruta");
          if (!(await revisar(destino, pedido))) {
            decir(D.textoNoSubido(local), "aviso");
            UI().mensaje(D.textoNoSubido(local), "aviso");
            return false;
          }
          pedido.revisado = true;
        }
        const cuerpo = { tarea, drive: destino.drive, carpeta: destino.item || "root", nombre: pedido.archivo };
        if (pedido.reemplazar) cuerpo.reemplazar = true;
        fin = await A().seguirSubida(cuerpo, (texto) => decir(texto, "ruta"));
      } catch (err) {
        fin = { estado: "fallida", error: err.message, codigo: err.estadoHttp };
      }
      if (fin.estado === "terminada" || fin.codigo !== 409 || pedido.reemplazar || !pedido.revisado) break;
      pedido.hayOtro = true; // alguien puso uno con ese nombre mientras subía: se pregunta otra vez
      pedido.revisado = false;
    }
    if (fin.estado !== "terminada") {
      const texto = D.textoFallo(local, fin.error);
      decir(texto, "error");
      A().ofrecerReintento(texto, () => intentar(destino, pedido, tarea, resultado, decir));
      return false;
    }
    const puesto = fin.resultado.nombre;
    const origen = fin.resultado.origen;
    subidos.set(tarea, { nombre: puesto, carpeta: destino.texto });
    // Si es el PDF que va junto al plano abierto, «Guardar» conoce ya su versión nueva.
    const plano = UI().origenSp();
    if (plano && P.mismoArchivo(origen, { drive: plano.drive, item: plano.en_raiz ? null : plano.carpeta },
      P.nombrePdf(plano.nombre))) {
      UI().ponerOrigenPdf(Object.assign({}, origen, { carpeta_texto: destino.texto }));
    }
    decir(D.textoSubido(puesto, destino.texto), "ok");
    UI().mensaje(D.textoSubido(puesto, destino.texto) + " También queda en este equipo: «" + local + "».", "ok");
    return true;
  }

  window.EditorPanelDestinoPdf = { preguntar, subir, subidoDe: (tarea) => subidos.get(tarea) || null };
})();
