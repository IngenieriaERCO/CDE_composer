/*
 * Editor de planos — botón «Componer PDF» (F1) y su caja: barra de avance por etapas, «Cancelar»,
 * el resultado con «Abrir PDF» y «Abrir carpeta», los bloques pendientes con «Exportar todas» y, si
 * Windows no deja guardar el PDF (abierto en Acrobat), otro nombre sin volver a componer. La lógica
 * está en editor_componer.js; el servidor, en componer_editor.py.
 *
 * F2 (etapa 1): con bloques o zonas sin exportar, el botón primero los exporta con la cola de «Exportar
 * todas» (EditorPanelDxf.exportarTodas: lo que ya está exportado o en la caché del exportador no se
 * vuelve a hacer) y, si todo salió bien, compone. La caja muestra «Exportando N de M…» y luego los pasos
 * de la composición; «Cancelar» detiene la cola (lo ya exportado queda en el plano). Si un bloque falla,
 * no se compone: se dice cuáles y por qué. La exportación corre en esta página: si se cierra el
 * navegador a mitad, no sigue (lo ya exportado está en la caché y se reutiliza la próxima vez).
 *
 * Plano sin nombre (nunca guardado): antes de exportar o componer, un cuadro corto pide el nombre del PDF
 * (campo, «Componer» y «Cancelar»; Enter y Esc). Se revisa aquí (EditorComponer.validarNombrePdf) y en el
 * servidor (POST /api/componer/nombre: que la ruta completa no pase de 260 caracteres). Es solo el nombre
 * del PDF: el plano no se guarda ni cambia de nombre. Cancelar el cuadro no hace nada.
 *
 * Dónde dejarlo: con editor_panel_destino_pdf.js, ese cuadro sale siempre (nombre y destino: este equipo o SharePoint).
 * El PDF se compone igual; si va a SharePoint, después se sube una copia. «Componer y guardar los dos» (R2b) llama a
 * componer({ sinDestino: true }): no pregunta dónde (va junto al plano) ni sube nada por su cuenta.
 *
 * DXF que cambiaron (F2, etapa 2): antes de exportar, pregunta otra vez (EditorPanelRevisarDxf.revisar). Si
 * el DXF de algún detalle cambió desde que se exportó, no compone: los lista y ofrece «Componer de todos
 * modos» y «Cancelar». Los «no verificados» (solo en la nube, no encontrados) no detienen.
 *
 * Los avisos de la composición van al panel Advertencias, debajo de los del editor, en su propia
 * lista («Al componer el PDF», #avisos-componer): el editor repinta la suya a cada cambio y no la toca.
 *
 * window.EditorPanelComponer = { componer, estado, ultimoPdf } (estado: la última foto, para las pruebas;
 * ultimoPdf: {tarea, texto} de la última composición terminada, para subir su PDF junto al plano, F5 R2b).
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
    window.EditorPanelComponer = { componer: () => {}, estado: () => null, ultimoPdf: () => null };
    return;
  }
  const cliente = S.crearCliente(conexion, window.fetch.bind(window));
  boton.disabled = false;
  boton.title = "Componer el PDF de todas las hojas tal como están en pantalla (guardado o no). Pregunta dónde " +
    "dejarlo (este equipo o SharePoint); en este equipo nunca reemplaza un PDF anterior.";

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

  // preguntando: la función que cierra el cuadro abierto (nombre del PDF o DXF cambiados), para Esc.
  const x = { foto: null, inicio: 0, reloj: null, exportando: null, revisando: false, preguntando: null,
    ultimoNombre: "", elegido: null };
  const enMarcha = () => x.revisando || !!x.exportando || (!!x.foto && !S.FINALES.includes(x.foto.estado));
  const P = () => window.EditorPanelDxf;
  const RV = () => window.EditorPanelRevisarDxf;
  const R = () => window.EditorRevisarDxf;
  const DP = () => window.EditorPanelDestinoPdf;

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
    const subida = nodo("div", { class: "dato", id: "estado-subida-pdf" });
    subida.hidden = true;
    const partes = [nodo("div", { class: "dato ok", id: "resultado-componer" }, C.textoResultado(r)),
      nodo("div", { class: "dato ruta" }, r.carpeta), subida,
      botones([
        ["Abrir PDF", () => abrir(f.id, "pdf"), { id: "btn-abrir-pdf", class: "principal" }],
        ["Abrir carpeta", () => abrir(f.id, "carpeta"), { id: "btn-abrir-carpeta-pdf" }],
        ["Cerrar", cerrar, { id: "btn-cerrar-componer" }],
      ])];
    mostrar("PDF listo", partes, avisos.length ? "con-avisos" : "terminada");
    UI() && UI().mensaje(C.textoResultado(r), avisos.length ? "aviso" : "ok");
    const env = x.enviado;
    if (env && env.tarea === f.id && env.destino && env.destino.tipo === "sharepoint" && !env.subida) {
      env.subida = true; // una sola vez por composición
      DP().subir(env.destino, env.nombre, f.id, r, (texto, clase) => {
        subida.textContent = texto;
        subida.className = "dato " + (clase || "");
        subida.hidden = false;
      });
    }
  }

  async function abrir(id, que) {
    try {
      await cliente.abrirComposicion(id, que);
    } catch (err) {
      UI() && UI().mensaje(err.message, "error");
    }
  }

  // Solo cuando no se pueden exportar desde aquí (sin el panel del DXF) o si, después de exportar, el
  // servidor todavía encuentra alguno sin exportar.
  function pintarPendientes(lista) {
    const puede = !!(P() && P().exportarTodas);
    const partes = [
      nodo("div", { class: "dato aviso" }, "No se compone: hay bloques sin exportar (componer necesita su " +
        "paquete vectorial)." + (puede ? " Pulse «Componer PDF» otra vez: los exporta y compone." : "")),
      nodo("ul", { class: "pendientes-componer" }),
      botones([
        ["Exportar y componer", () => componer({ elegido: x.elegido }), Object.assign({ id: "btn-componer-exportar", class: "principal" },
          puede ? {} : { disabled: "" })],
        ["Cerrar", cerrar, { id: "btn-cerrar-componer" }],
      ])];
    partes[1].replaceChildren(...C.textoPendientes(lista).map((t) => nodo("li", {}, t)));
    mostrar("Bloques sin exportar", partes, "pendientes");
  }

  // --- plano sin nombre: el nombre del PDF ----------------------------------------------------------

  /** El nombre elegido, o null si se canceló. */
  function pedirNombre(inicial) {
    return new Promise((listo) => {
      const campo = nodo("input", { type: "text", id: "nombre-nuevo-pdf", "aria-label": "Nombre del PDF",
        maxlength: String(C.MAX_NOMBRE), autocomplete: "off" });
      campo.value = inicial || "";
      const aviso = nodo("div", { class: "dato error", id: "error-nombre-pdf", role: "alert" });
      aviso.hidden = true;
      let hecho = false;
      const fin = (valor) => {
        if (hecho) return;
        hecho = true;
        x.preguntando = null;
        listo(valor);
      };
      const decir = (texto) => {
        aviso.textContent = texto;
        aviso.hidden = false;
      };
      const aceptar = async () => {
        const v = C.validarNombrePdf(campo.value);
        if (!v.ok) return decir(v.error);
        try {
          await cliente.revisarNombrePdf(v.nombre); // la ruta completa en la carpeta de resultados
        } catch (err) {
          return decir(err.message);
        }
        return fin(v.nombre);
      };
      const cancelar = () => {
        caja.hidden = true;
        fin(null);
      };
      campo.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter") aceptar();
      });
      x.preguntando = cancelar;
      const etiqueta = nodo("label", { class: "campo-nombre" }, "Nombre del PDF: ");
      etiqueta.appendChild(campo);
      mostrar("Componer PDF", [
        nodo("div", { class: "dato" }, "El plano todavía no tiene nombre. ¿Cómo se llamará el PDF? (Es solo el " +
          "nombre del PDF: el plano no se guarda ni cambia de nombre.)"),
        etiqueta, aviso,
        botones([["Componer", aceptar, { id: "btn-componer-con-nombre", class: "principal" }],
          ["Cancelar", cancelar, { id: "btn-cancelar-nombre-pdf" }]])], "nombre");
      if (campo.focus) campo.focus();
    });
  }

  // --- F2 (etapa 2): DXF que cambiaron desde que se exportaron ---------------------------------------

  /** Pregunta otra vez al servidor (el plano pudo cambiar). Los cambiados, o [] si no se pudo revisar
   *  (entonces se compone: «no verificado» no detiene). */
  async function revisarDxf() {
    x.revisando = true;
    mostrar("Componer PDF", [nodo("div", { class: "dato", id: "avance-componer" },
      "Revisando si cambió el DXF de algún detalle…")], "en-marcha");
    try {
      return R().cambiados(R().vigentes(await RV().revisar(), UI().hojasParaExportar()));
    } finally {
      x.revisando = false;
    }
  }

  /** true: «Componer de todos modos»; false: «Cancelar» (o Esc). */
  function confirmarCambiados(cambiados) {
    return new Promise((listo) => {
      let hecho = false;
      const fin = (valor) => {
        if (hecho) return;
        hecho = true;
        x.preguntando = null;
        if (!valor) caja.hidden = true;
        listo(valor);
      };
      x.preguntando = () => fin(false);
      const lista = nodo("ul", { class: "pendientes-componer", id: "dxf-cambiados-componer" });
      lista.replaceChildren(...cambiados.map((i) => nodo("li", {}, R().textoConfirmar(i))));
      mostrar("DXF que cambiaron", [
        nodo("div", { class: "dato aviso" }, "No se compone todavía: " + (cambiados.length === 1 ? "1 DXF cambió"
          : cambiados.length + " DXF cambiaron") + " desde que se exportaron sus detalles. El PDF saldría con el " +
          "dibujo viejo:"),
        lista,
        nodo("div", { class: "dato" }, "Para usar el dibujo nuevo, quite esos detalles y cárguelos otra vez desde " +
          "el DXF nuevo («Advertencias» dice cuáles)."),
        botones([["Componer de todos modos", () => fin(true), { id: "btn-componer-de-todos-modos" }],
          ["Cancelar", () => fin(false), { id: "btn-cancelar-dxf-cambiados", class: "principal" }]])], "pendientes");
    });
  }

  // --- F2: exportar lo pendiente antes de componer -----------------------------------------------

  function pintarExportando() {
    const e = x.exportando;
    if (!e) return;
    const cola = P().estadoTodas ? P().estadoTodas() : null;
    const activa = cola && cola.enMarcha ? cola : null;
    // Cancelar mientras se abrían los DXF: en cuanto arranca la cola, se le pide que pare.
    if (e.cancelado && activa && !activa.cancelando && P().cancelarTodas) P().cancelarTodas();
    const barra = nodo("progress", { max: String(activa ? Math.max(activa.total, 1) : 1) });
    if (activa) barra.value = activa.hecho;
    else barra.removeAttribute("value"); // sin valor: barra «trabajando» mientras se abren los DXF
    const cancelar = nodo("button", { type: "button", id: "btn-cancelar-componer" },
      e.cancelado ? "Cancelando…" : "Cancelar");
    cancelar.disabled = e.cancelado;
    cancelar.title = "Termina el bloque que se está exportando y no empieza los siguientes; no se compone (lo ya " +
      "exportado queda en el plano).";
    cancelar.addEventListener("click", () => {
      e.cancelado = true;
      if (P().cancelarTodas) P().cancelarTodas();
      pintarExportando();
    });
    const fila = nodo("div", { class: "botones" });
    fila.appendChild(cancelar);
    mostrar("Componer PDF", [
      nodo("div", { class: "dato", id: "avance-componer" },
        C.textoExportando(activa, (Date.now() - e.inicio) / 1000, e.total)),
      barra,
      nodo("div", { class: "dato ruta" }, "Después: componer el PDF."),
      fila], "en-marcha exportando");
  }

  function pintarFallasExportar(r) {
    const lista = nodo("ul", { class: "pendientes-componer", id: "fallas-exportar-componer" });
    lista.replaceChildren(...C.textoProblemas(r.problemas).map((t) => nodo("li", {}, t)));
    mostrar("No se compuso el PDF", [
      nodo("div", { class: "dato error" }, "No se compone: " + r.problemas.length + " bloque(s) no se pudieron " +
        "exportar" + (r.exportados ? " (" + r.exportados + " sí, y quedan en el plano)" : "") + ". Corrija lo que " +
        "dice cada uno y vuelva a pulsar «Componer PDF»."),
      lista,
      botones([["Cerrar", cerrar, { id: "btn-cerrar-componer" }]])], "fallida");
  }

  /** Exporta lo pendiente. true si se exportó todo y se puede componer. */
  async function exportarPendientes(pendientes) {
    const e = x.exportando = { inicio: Date.now(), total: C.contarPendientes(pendientes), cancelado: false };
    boton.setAttribute("aria-busy", "true");
    ponerAvisos([]);
    pintarExportando();
    const reloj = setInterval(pintarExportando, 300);
    let cola = null;
    let error = null;
    try {
      cola = await P().exportarTodas();
    } catch (err) {
      error = err;
    } finally {
      clearInterval(reloj);
      x.exportando = null;
      boton.removeAttribute("aria-busy");
    }
    if (error || !cola) {
      mostrar("No se compuso el PDF", [nodo("div", { class: "dato error" }, error ? error.message
        : "Ya se está exportando con «Exportar todas las hojas». Espere a que termine (el avance está en el panel " +
          "del DXF) y vuelva a pulsar «Componer PDF»."),
      botones([["Cerrar", cerrar, { id: "btn-cerrar-componer" }]])], "fallida");
      return false;
    }
    const r = C.resumenExportacion(cola, e.cancelado);
    if (r.cancelado) {
      mostrar("Componer PDF", [nodo("div", { class: "dato" }, C.textoCanceladoExportar(r)),
        botones([["Cerrar", cerrar, { id: "btn-cerrar-componer" }]])], "cancelada");
      return false;
    }
    if (!r.ok) {
      pintarFallasExportar(r);
      return false;
    }
    return true;
  }

  function pintarBloqueado(f) {
    const e = f.error || {};
    const campo = nodo("input", { type: "text", id: "nombre-pdf-componer", "aria-label": "Otro nombre para el PDF" });
    campo.value = e.nombre_propuesto || "";
    const guardar = (enResultados) => async () => {
      try {
        x.foto = await cliente.renombrarComposicion(f.id, campo.value, enResultados);
      } catch (err) {
        x.foto = Object.assign({}, f, { error: Object.assign({}, e, { mensaje: err.message }) });
      }
      terminar();
    };
    const partes = [nodo("div", { class: "dato error" }, C.textoError(f)),
      nodo("label", { class: "campo-nombre" }, "Otro nombre: "),
      botones([
        ["Guardar con este nombre", guardar(false), { id: "btn-guardar-nombre-pdf", class: "principal" }],
        ...(e.otra_carpeta ? [["Guardar en resultados", guardar(true), { id: "btn-guardar-en-resultados" }]] : []),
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

  /** El cuadro de nombre y destino: {nombre, destino}, o null si se canceló. Para el mismo plano, el último nombre. */
  async function pedirDestino(archivo) {
    const delPlano = C.nombrePdf(archivo);
    const fila = (nodos) => {
      const f = nodo("div", { class: "botones" });
      nodos.forEach((n) => f.appendChild(n));
      return f;
    };
    const r = await DP().preguntar({ mostrar, botones, fila, ocultar: () => { caja.hidden = true; },
      alPreguntar: (cancelar) => { x.preguntando = cancelar; } },
    { nombre: x.elegido && x.elegido.archivo === archivo ? x.elegido.nombre : delPlano, sinNombre: !delPlano });
    if (r) x.elegido = Object.assign({ archivo }, r);
    return r;
  }

  /** opciones: `sinDestino` (R2b: no pregunta dónde ni sube) o `elegido` (lo que ya se respondió en el cuadro). */
  async function componer(opciones) {
    const o = opciones || {};
    if (enMarcha()) {
      caja.hidden = false; // ya hay una: se vuelve a mostrar su avance
      return;
    }
    if (x.preguntando) { // un cuadro (nombre del PDF o DXF cambiados) ya está abierto
      caja.hidden = false;
      return;
    }
    const ui = UI();
    if (!ui) return;
    let nombre = C.nombrePdf(ui.archivo());
    let destino = null; // null: resultados, como siempre
    if (DP() && !o.sinDestino) {
      const r = o.elegido || await pedirDestino(ui.archivo());
      if (!r) return;
      ({ nombre, destino } = r);
    } else if (!nombre) { // nunca se guardó: se pregunta ANTES de exportar, para no esperar a ciegas
      nombre = await pedirNombre(x.ultimoNombre);
      if (nombre === null) return;
      x.ultimoNombre = nombre;
    }
    // Decisión B (F5): un DXF de SharePoint que cambió y del que solo está la versión actual no se exporta en
    // silencio. Va ANTES de «DXF cambió» (después ya no aparece como cambiado).
    const PP = window.EditorPanelPreparar;
    if (PP) {
      x.preguntando = true;
      let b;
      try {
        b = await PP.confirmarVersionActual();
      } catch (err) {
        b = { seguir: false };
        ui.mensaje("No se pudo usar la versión actual del DXF: " + err.message, "error");
      } finally {
        x.preguntando = false;
      }
      if (!b.seguir) return;
    }
    let cambiados = [];
    if (RV() && RV().revisar && R()) {
      try {
        cambiados = await revisarDxf();
      } catch (err) {
        cambiados = []; // no se pudo revisar: se compone (el servidor dirá si algo falla)
      }
    }
    if (cambiados.length && !(await confirmarCambiados(cambiados))) return;
    let pendientes = C.pendientes(ui.hojasParaExportar());
    if (pendientes.length) {
      if (!P() || !P().exportarTodas) {
        pintarPendientes(pendientes);
        return;
      }
      if (!(await exportarPendientes(pendientes))) return;
      pendientes = C.pendientes(UI().hojasParaExportar());
      if (pendientes.length) { // no debería pasar: la cola los pidió todos
        pintarPendientes(pendientes);
        return;
      }
    }
    let r;
    const texto = UI().textoPlano();
    try {
      r = await cliente.componer(C.cuerpo(texto, nombre, null, PP ? PP.avisos() : [],
        destino && destino.tipo === "equipo" ? destino.carpeta : null, UI().archivo()));
    } catch (err) {
      mostrar("No se empezó a componer", [nodo("div", { class: "dato error" }, err.message),
        botones([["Cerrar", cerrar, { id: "btn-cerrar-componer" }]])], "fallida");
      return;
    }
    x.enviado = { tarea: r.tarea.id, texto, destino, nombre }; // R2b: de qué texto es el PDF de esta composición
    await seguir(r.tarea);
  }

  boton.addEventListener("click", () => componer());
  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "Escape" || caja.hidden || enMarcha()) return;
    if (document.querySelector && document.querySelector("dialog[open]")) return; // ese Esc es del otro cuadro
    if (x.preguntando) x.preguntando();
    else cerrar();
  });

  /** {tarea, texto} de la última composición que terminó con su PDF (también después de «otro nombre»), o null. */
  const ultimoPdf = () => (x.enviado && x.foto && x.foto.id === x.enviado.tarea && x.foto.estado === "terminada"
    ? { tarea: x.enviado.tarea, texto: x.enviado.texto } : null);

  window.EditorPanelComponer = { componer, estado: () => x.foto, ultimoPdf };
})();
