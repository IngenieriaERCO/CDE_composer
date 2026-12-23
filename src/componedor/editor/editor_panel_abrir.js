/*
 * Editor de planos — los botones «Abrir» y «Guardar» de la barra y el explorador de SharePoint.
 *
 * «Abrir» pregunta qué (plano, bloque, tabla u ortofoto) y de dónde. «Este equipo» pulsa el botón
 * de siempre de esa función (quedan ocultos en la barra: su lógica y sus avisos no cambian).
 * «SharePoint» abre el explorador: sitios y carpetas, búsqueda o un enlace pegado; el servidor
 * descarga lo elegido y se entrega a la misma función. «Guardar»: en este equipo o en una carpeta
 * de SharePoint. La lógica está en editor_sharepoint.js; todos los textos van con textContent.
 *
 * F5, R1b: el explorador abre donde se quedó la última vez para ese tipo: la carpeta del último bloque (o
 * de la última tabla) que se abrió; la primera vez, el último sitio visitado. Lo recuerda el servidor
 * (carpetas.json de este equipo) con las migas que se mandan al traer el archivo.
 *
 * F5, R2a: «Guardar ▸ SharePoint» abre en la carpeta del plano (si vino de SharePoint); si no, en la carpeta de
 * entregables del proyecto (deducida de sus «sp:») o en la última donde se guardó. Encima del mismo archivo va con
 * su eTag (If-Match): si cambió (412) o ya existe (409), «Guardar como copia» / «Reemplazar de todos modos» /
 * «Cancelar». Sin conexión, el plano queda en la carpeta del editor y se avisa.
 *
 * F5, R2b: casilla «Subir también el PDF» (marcada si el último «Componer PDF» es de este mismo plano). Si el PDF no
 * está al día: «Componer y guardar los dos» / «Guardar solo el plano» / «Cancelar». Antes de subir se revisan los dos
 * (una sola pregunta; la copia lleva el mismo nombre nuevo para los dos). Primero el plano, después el PDF por partes
 * en el servidor, con su avance; si el PDF falla, el plano queda guardado y se ofrece «Reintentar subida».
 *
 * window.EditorPanelAbrir: lo que usa «Componer PDF ▸ SharePoint» (editor_panel_destino_pdf.js): elegir una carpeta con
 * este mismo explorador, seguir la subida de un PDF y «Reintentar subida».
 */
(function () {
  "use strict";

  const S = window.EditorServidor;
  const P = window.EditorSharePoint;
  const conexion = S.detectar(window.location);
  const cliente = conexion ? S.crearCliente(conexion, window.fetch.bind(window)) : null;
  const UI = () => window.EditorUI;
  const SIN_SERVIDOR = "Para usar SharePoint, abra el editor con «Abrir editor.bat».";
  const VACIA = "No se ve nada aquí. Si su permiso está solo en subcarpetas, pegue el enlace de la " +
    "carpeta o use «Buscar».";

  function nodo(nombre, atributos, texto) {
    const n = document.createElement(nombre);
    for (const [k, v] of Object.entries(atributos || {})) n.setAttribute(k, v);
    if (texto !== undefined) n.textContent = texto; // nunca HTML: los nombres vienen de SharePoint
    return n;
  }

  function boton(texto, alPulsar, atributos) {
    const b = nodo("button", Object.assign({ type: "button" }, atributos || {}), texto);
    b.addEventListener("click", alPulsar);
    return b;
  }

  function dialogoNuevo(clase, titulo, alCerrar) {
    const d = nodo("dialog", { class: clase, id: clase });
    const cabeza = nodo("div", { class: "cabeza-dialogo" });
    cabeza.append(nodo("h3", {}, titulo), boton("Cerrar", () => d.close()));
    d.appendChild(cabeza);
    d.addEventListener("close", () => {
      d.remove();
      if (alCerrar) alCerrar();
    });
    document.body.appendChild(d);
    d.showModal();
    return d;
  }

  // ---------------------------------------------------------------------------------------
  // Los dos menús.
  // ---------------------------------------------------------------------------------------

  function menuAbrir() {
    const d = dialogoNuevo("dialogo-menu", "Abrir");
    for (const [tipo, t] of Object.entries(P.TIPOS)) {
      if (!t.boton) continue; // la imagen de localización y las notas se eligen en su panel
      const original = document.getElementById(t.boton);
      const listo = !original.hidden && !original.disabled;
      const local = boton("Este equipo", () => { d.close(); original.click(); },
        { "data-tipo": tipo, "data-origen": "local" });
      local.disabled = !listo;
      local.title = listo ? "" : original.title || "No disponible en este momento.";
      const nube = boton("SharePoint", () => { d.close(); explorar(tipo, "abrir"); },
        { "data-tipo": tipo, "data-origen": "sharepoint" });
      nube.disabled = !cliente || (tipo !== "plano" && !listo);
      nube.title = !cliente ? SIN_SERVIDOR : nube.disabled ? local.title : "";
      const fila = nodo("div", { class: "fila-menu" });
      const texto = nodo("div", { class: "texto-menu" });
      texto.append(nodo("strong", {}, t.titulo), nodo("span", { class: "dato" }, t.detalle));
      fila.append(texto, local, nube);
      d.appendChild(fila);
    }
  }

  function menuGuardar() {
    const local = () => document.getElementById("btn-guardar").click();
    if (!cliente) return local(); // sin servidor no hay SharePoint: se guarda como siempre
    const d = dialogoNuevo("dialogo-menu", "Guardar plano");
    const fila = nodo("div", { class: "fila-menu" });
    const texto = nodo("div", { class: "texto-menu" });
    texto.append(nodo("strong", {}, "¿Dónde?"), nodo("span", { class: "dato" }, "Ctrl+S guarda en este equipo."));
    fila.append(texto, boton("Este equipo", () => { local(); d.close(); }, { "data-origen": "local" }),
      boton("SharePoint", () => { d.close(); explorar("plano", "guardar"); }, { "data-origen": "sharepoint" }));
    d.appendChild(fila);
  }

  // ---------------------------------------------------------------------------------------
  // El explorador de SharePoint.
  // ---------------------------------------------------------------------------------------

  const INICIO = { clase: "sitios", texto: "Sitios" };
  let pila = [INICIO]; // dónde se quedó (mientras la página esté abierta; bloques y tablas: carpetas.json)
  let x = null; // {dialogo, cuerpo, cuenta, tipo, modo, pestana, turno, descarga, inicio}

  /** modo: "abrir" o "guardar" (tipo "plano"). `elegir` ({camino, alElegir, alCerrar}): como "guardar", pero solo se
   *  elige una carpeta (la del PDF de «Componer PDF»); no se guarda nada. */
  function explorar(tipo, modo, elegir) {
    const titulo = elegir ? "Elegir la carpeta del PDF en SharePoint" : modo === "guardar" ? "Guardar el plano en SharePoint"
      : "Abrir desde SharePoint: " + P.TIPOS[tipo].titulo.toLowerCase();
    const dialogo = dialogoNuevo("dialogo-sharepoint", titulo, () => {
      if (x && x.descarga) cliente.cancelarDescarga(x.descarga).catch(() => {});
      x = null;
      if (elegir) elegir.alCerrar();
    });
    const cuenta = nodo("div", { class: "cuenta-sharepoint dato" });
    const cuerpo = nodo("div", { class: "cuerpo-sharepoint" });
    dialogo.append(cuenta, cuerpo);
    x = { dialogo, cuerpo, cuenta, tipo, modo, pestana: "explorar", turno: 0, descarga: null, inicio: false,
      elegir: elegir || null };
    revisarSesion();
  }

  /** Dónde empezar: bloques, tablas, imagen y notas, la carpeta del último que se abrió; si no hay, el último sitio
   *  visitado (en esta página o el que recuerda el servidor), o «Sitios». Plano y ortofoto: donde se quedó
   *  en esta página; la primera vez, el último sitio. */
  async function prepararInicio(este) {
    if (este.inicio) return;
    este.inicio = true;
    if (este.modo === "guardar") return inicioDeGuardado(este);
    const propio = ["bloque", "tabla", "imagen", "notas"].includes(este.tipo);
    if (!propio && pila.length > 1) return;
    let camino = [];
    try {
      camino = P.pilaDesde((await cliente.sharepoint("inicio", { tipo: este.tipo })).camino);
    } catch (err) {
      // sin carpetas.json no pasa nada
    }
    if (x !== este) return;
    const sitioDeAqui = pila.filter((n) => n.clase === "sitio").pop();
    const deCarpeta = camino.length && camino[camino.length - 1].clase === "carpeta";
    if (propio && !deCarpeta && sitioDeAqui) camino = [sitioDeAqui];
    if (camino.length || propio) pila = [INICIO].concat(camino);
  }

  /** Guardar (R2a): la carpeta del plano abierto; si no vino de SharePoint, la que propone el servidor (entregables
   *  del proyecto, la última donde se guardó o el último sitio). */
  async function inicioDeGuardado(este) {
    let camino = este.elegir ? P.pilaDesde(este.elegir.camino) : P.pilaOrigen(UI().origenSp());
    if (!camino.length) {
      try {
        const plano = JSON.parse(UI().textoPlano());
        const r = await cliente.sharepoint("propuesta", { referencias: P.referenciasParaPropuesta(plano) });
        camino = P.pilaDesde(r.camino);
      } catch (err) {
        camino = []; // se queda donde estaba
      }
    }
    if (x === este && camino.length) pila = [INICIO].concat(camino);
  }

  const aviso = (texto, clase) => nodo("div", { class: clase || "dato" }, texto);

  async function revisarSesion() {
    const este = x;
    este.cuerpo.replaceChildren(aviso("Revisando la sesión…"));
    let e;
    try {
      e = await cliente.sharepoint("estado");
    } catch (err) {
      e = { disponible: false, motivo: err.message };
    }
    if (x !== este) return;
    if (e.sin_conexion && este.modo === "guardar" && !este.elegir) { // R2a: sin conexión, una copia en este equipo
      const texto = UI().textoPlano();
      return guardarSinConexion(texto, P.nombreDeGuardado(UI().nombreParaGuardar()) || "plano.json",
        este.dialogo, P.pdfVigente(ultimoPdf(), texto));
    }
    if (!e.disponible) return este.cuerpo.replaceChildren(aviso(e.motivo, "error-sharepoint"));
    if (!e.cuenta) return pintarEntrada(e.motivo);
    const salir = boton("Cerrar sesión", async () => {
      try {
        await cliente.sharepoint("salir", {});
      } catch (err) {
        return UI().mensaje(err.message, "error");
      }
      pila = [INICIO];
      if (x === este) revisarSesion();
    });
    este.cuenta.replaceChildren(nodo("span", {}, "Sesión: " + e.cuenta + " "), salir);
    await prepararInicio(este);
    if (x === este) pintar();
  }

  function pintarEntrada(motivo) {
    const este = x;
    este.cuenta.replaceChildren();
    const texto = aviso("Inicie sesión con su cuenta de Microsoft. Verá lo que su cuenta puede ver.");
    const entrar = boton("Iniciar sesión", async () => {
      entrar.disabled = true;
      texto.textContent = "Termine de iniciar sesión en la ventana del navegador que se abrió…";
      try {
        await cliente.sharepoint("entrar", {});
      } catch (err) {
        if (x === este) pintarEntrada(err.message);
        return;
      }
      if (x === este) revisarSesion();
    }, { class: "principal" });
    este.cuerpo.replaceChildren(texto, ...(motivo ? [aviso(motivo, "error-sharepoint")] : []), entrar);
  }

  /** Las pestañas y el contenido de la que está activa. */
  function pintar() {
    const pestanas = nodo("div", { class: "pestanas-sharepoint", role: "tablist" });
    const lista = x.modo === "guardar"
      ? [["explorar", "Explorar"], ["enlace", "Pegar enlace"]]
      : [["explorar", "Explorar"], ["buscar", "Buscar"], ["enlace", "Pegar enlace"]];
    for (const [id, texto] of lista) {
      pestanas.appendChild(boton(texto, () => { x.pestana = id; pintar(); },
        { role: "tab", "data-pestana": id, "aria-selected": String(x.pestana === id) }));
    }
    const zona = nodo("div", { class: "zona-sharepoint" });
    x.cuerpo.replaceChildren(pestanas, zona);
    x.turno += 1;
    if (x.pestana === "buscar") pintarBuscar(zona);
    else if (x.pestana === "enlace") pintarEnlace(zona);
    else pintarExplorar(zona);
  }

  /** Pide algo y pinta la respuesta, salvo que ya se haya cambiado de sitio. */
  async function pedirEn(caja, peticion, alLlegar) {
    const este = x;
    const turno = ++este.turno;
    caja.replaceChildren(aviso("Consultando SharePoint…"));
    try {
      const r = await peticion();
      if (x === este && este.turno === turno) alLlegar(r);
    } catch (err) {
      if (x !== este || este.turno !== turno) return;
      if (err.estadoHttp === 401) return pintarEntrada(err.message);
      caja.replaceChildren(aviso(err.message, "error-sharepoint"));
    }
  }

  function fila(icono, nombre, dato, alPulsar) {
    const li = nodo("li", {});
    const b = boton("", alPulsar);
    b.append(nodo("span", { class: "icono" }, icono), nodo("span", { class: "nombre" }, nombre),
      nodo("span", { class: "dato" }, dato || ""));
    li.appendChild(b);
    return li;
  }

  function filaEntrada(entrada, conUbicacion) {
    if (entrada.es_carpeta) {
      return fila("📁", entrada.nombre, "", () => {
        pila = pila.concat({ clase: "carpeta", drive: entrada.drive, item: entrada.id, texto: entrada.nombre });
        pintar();
      });
    }
    const dato = [conUbicacion ? entrada.donde : "", P.tamanoTexto(entrada.tamano)].filter(Boolean).join(" · ");
    return fila("📄", entrada.nombre, dato, () => traer(entrada));
  }

  function pintarExplorar(zona) {
    const nivel = pila[pila.length - 1];
    const migas = nodo("nav", { class: "migas" });
    pila.forEach((n, i) => {
      migas.appendChild(boton(n.texto, () => { pila = pila.slice(0, i + 1); pintar(); }));
    });
    const caja = nodo("div", { class: "lista-sharepoint" });
    zona.append(migas);
    if (nivel.clase === "sitios") {
      const filtro = nodo("input", { type: "search", placeholder: "Nombre del sitio", autocomplete: "off" });
      filtro.value = nivel.filtro || "";
      filtro.addEventListener("keydown", (ev) => { if (ev.key === "Enter") cargar(); });
      const barra = nodo("div", { class: "barra-sharepoint" });
      barra.append(filtro, boton("Buscar sitio", () => cargar()));
      zona.append(barra);
      const cargar = () => {
        nivel.filtro = filtro.value.trim();
        pedirEn(caja, () => cliente.sharepoint("sitios", { texto: nivel.filtro }), (r) => {
          const ul = nodo("ul", {});
          for (const s of r.sitios) {
            ul.appendChild(fila("🏢", s.nombre, s.ruta, () => {
              pila = pila.concat({ clase: "sitio", id: s.id, texto: s.nombre });
              pintar();
            }));
          }
          caja.replaceChildren(r.sitios.length ? ul : aviso("No se encontraron sitios."));
        });
      };
      zona.append(caja);
      cargar();
    } else if (nivel.clase === "sitio") {
      zona.append(caja);
      pedirEn(caja, () => cliente.sharepoint("bibliotecas", { sitio: nivel.id }), (r) => {
        const ul = nodo("ul", {});
        for (const b of r.bibliotecas) {
          ul.appendChild(fila("📚", b.nombre, "", () => {
            pila = pila.concat({ clase: "carpeta", drive: b.id, item: null, texto: b.nombre });
            pintar();
          }));
        }
        caja.replaceChildren(r.bibliotecas.length ? ul : aviso("El sitio no tiene bibliotecas visibles."));
      });
    } else {
      zona.append(caja);
      if (x.modo === "guardar") zona.append(x.elegir ? barraElegir(nivel) : barraGuardar(nivel));
      const soloCarpetas = x.modo === "guardar";
      pedirEn(caja, () => cliente.sharepoint("carpeta", { drive: nivel.drive, item: nivel.item }), (r) => {
        const vistas = P.visibles(r.entradas, x.tipo || "plano", soloCarpetas);
        const ul = nodo("ul", {});
        for (const e of vistas) ul.appendChild(filaEntrada(e));
        const vacio = !r.entradas.length ? VACIA : soloCarpetas ? "No hay subcarpetas."
          : "Aquí no hay carpetas ni " + P.TIPOS[x.tipo].extensiones.join(" / ") + ".";
        caja.replaceChildren(vistas.length ? ul : aviso(vacio));
      });
      return;
    }
    if (x.modo === "guardar") zona.append(aviso("Entre en una carpeta de una biblioteca para guardar."));
  }

  function pintarBuscar(zona) {
    const entrada = nodo("input", { type: "search", placeholder: "Parte del nombre o del proyecto", autocomplete: "off" });
    entrada.value = x.busqueda || "";
    const caja = nodo("div", { class: "lista-sharepoint" });
    const buscar = () => {
      x.busqueda = entrada.value.trim();
      pedirEn(caja, () => cliente.sharepoint("buscar", { texto: x.busqueda, tipo: x.tipo }), (r) => {
        const ul = nodo("ul", {});
        for (const e of r.entradas) ul.appendChild(filaEntrada(e, true));
        caja.replaceChildren(r.entradas.length ? ul : aviso("Sin resultados."));
      });
    };
    entrada.addEventListener("keydown", (ev) => { if (ev.key === "Enter") buscar(); });
    const barra = nodo("div", { class: "barra-sharepoint" });
    barra.append(entrada, boton("Buscar", buscar));
    zona.append(barra, aviso("Busca " + P.TIPOS[x.tipo].extensiones.join(" / ") + " en todo lo que su cuenta puede ver."), caja);
    entrada.focus();
  }

  function pintarEnlace(zona) {
    const entrada = nodo("input", { type: "url", placeholder: "Enlace de una carpeta o de un archivo de SharePoint", autocomplete: "off" });
    const caja = nodo("div", { class: "lista-sharepoint" });
    const ir = () => {
      const url = entrada.value.trim();
      if (!url) return;
      pedirEn(caja, () => cliente.sharepoint("enlace", { url }), (r) => {
        const e = r.entrada;
        if (e.es_carpeta) {
          pila = [INICIO, { clase: "carpeta", drive: e.drive, item: e.id, texto: e.nombre }];
          x.pestana = "explorar";
          return pintar();
        }
        if (x.modo === "guardar") {
          return caja.replaceChildren(aviso("Ese enlace es de un archivo: pegue el de una carpeta.", "error-sharepoint"));
        }
        if (!P.sirve(e.nombre, x.tipo)) {
          return caja.replaceChildren(aviso("«" + e.nombre + "» no es " + P.TIPOS[x.tipo].detalle + ".", "error-sharepoint"));
        }
        traer(e);
      });
    };
    entrada.addEventListener("keydown", (ev) => { if (ev.key === "Enter") ir(); });
    const barra = nodo("div", { class: "barra-sharepoint" });
    barra.append(entrada, boton("Ir", ir));
    zona.append(barra, caja);
    entrada.focus();
  }

  // ---------------------------------------------------------------------------------------
  // Traer un archivo y entregarlo a su función.
  // ---------------------------------------------------------------------------------------

  const espera = (ms) => new Promise((ok) => setTimeout(ok, ms));

  async function traer(entrada) {
    const este = x;
    const { tipo } = este;
    este.turno += 1;
    const barra = nodo("progress", { max: "100" });
    const texto = aviso("Descargando «" + entrada.nombre + "»…");
    este.cuerpo.replaceChildren(texto, barra, boton("Cancelar", () => este.dialogo.close()));
    let fin;
    try {
      const panelDxf = window.EditorPanelDxf;
      const estilo = tipo === "bloque" && panelDxf && panelDxf.estiloPedido ? panelDxf.estiloPedido() : undefined;
      // Desde «Explorar», las migas llevan a la carpeta del archivo: el servidor las recuerda para la próxima vez.
      const camino = este.pestana === "explorar" ? P.caminoDe(pila) : null;
      const r = await cliente.sharepoint("traer", { drive: entrada.drive, item: entrada.id, tipo, estilo, camino });
      este.descarga = r.descarga;
      do {
        await espera(400);
        if (x !== este) return; // cerraron el cuadro: ya se canceló
        fin = await cliente.descargaSharePoint(r.descarga);
        const p = P.porcentaje(fin.bytes, fin.total);
        if (p !== null) barra.value = p;
        texto.textContent = "Descargando «" + fin.nombre + "»: " + P.tamanoTexto(fin.bytes) + " de " + P.tamanoTexto(fin.total);
      } while (fin.estado === "en_curso");
    } catch (err) {
      fin = { estado: "fallida", error: err.message };
    }
    if (x !== este) return;
    este.descarga = null;
    if (fin.estado !== "terminada") {
      este.cuerpo.replaceChildren(aviso(fin.error || "Se canceló la descarga.", "error-sharepoint"), boton("Volver", () => pintar()));
      return;
    }
    entregar(tipo, fin.resultado, este.dialogo);
  }

  function entregar(tipo, r, dialogo) {
    if (tipo === "plano" && UI().hayCambios() && !window.confirm("Hay cambios sin guardar. ¿Abrir otro plano de todos modos?")) {
      return dialogo.close();
    }
    dialogo.close();
    if (tipo === "plano") {
      if (UI().abrirTexto(r.texto, r.nombre)) {
        UI().ponerOrigenSp(r.origen); // R2a: «Guardar» lo pondrá encima, con su eTag
        UI().ponerOrigenPdf(r.origen_pdf); // R2b: su PDF hermano, para subirlo encima con If-Match
        if (UI().viejo() && window.EditorPanelHojas) window.EditorPanelHojas.ofrecerIndice();
      }
    } else if (tipo === "bloque") {
      window.EditorPanelBloques.seguir(r);
    } else if (tipo === "tabla") {
      window.EditorPanelTablas.abrirArchivo(r.archivo);
    } else if (tipo === "imagen") {
      window.EditorPanelLocalizacion.usarSharePoint(r);
    } else if (tipo === "notas") {
      window.EditorPanelNotasArchivo.mostrar(r);
    } else {
      window.EditorPanelOrtofoto.usar(r);
    }
  }

  // ---------------------------------------------------------------------------------------
  // Guardar en SharePoint.
  // ---------------------------------------------------------------------------------------

  /** Elegir la carpeta del PDF: solo el botón (el nombre ya se escribió en «Componer PDF»). */
  function barraElegir(nivel) {
    const barra = nodo("div", { class: "barra-sharepoint guardar-sharepoint" });
    barra.append(nodo("span", { class: "dato" }, "El PDF quedará en «" + nivel.texto + "»."),
      boton("Usar esta carpeta", () => {
        const { dialogo, elegir } = x;
        elegir.alElegir(P.caminoDe(pila));
        dialogo.close();
      }, { class: "principal", id: "btn-usar-carpeta" }));
    return barra;
  }

  /** El explorador para elegir una carpeta: sus migas, o null si se cerró. No cambia dónde abren «Abrir» y «Guardar». */
  function elegirCarpeta(camino) {
    return new Promise((listo) => {
      const antes = pila;
      let elegida = null;
      explorar("plano", "guardar", { camino, alElegir: (c) => { elegida = c; },
        alCerrar: () => { pila = antes; listo(elegida); } });
    });
  }

  function barraGuardar(nivel) {
    const barra = nodo("div", { class: "barra-sharepoint guardar-sharepoint" });
    const nombre = nodo("input", { type: "text", "aria-label": "Nombre del archivo", autocomplete: "off" });
    nombre.value = UI().nombreParaGuardar();
    // R2b: el PDF va junto al plano. Marcada si el último «Componer PDF» es de este mismo plano.
    const casilla = nodo("input", { type: "checkbox", id: "subir-pdf-sharepoint" });
    const vigente = P.pdfVigente(ultimoPdf(), UI().textoPlano());
    // Si «Componer PDF ▸ SharePoint» ya subió ese PDF, va desmarcada: no se sube dos veces (se puede marcar).
    const subido = vigente && window.EditorPanelDestinoPdf ? window.EditorPanelDestinoPdf.subidoDe(ultimoPdf().tarea) : null;
    casilla.checked = vigente && !subido;
    const guardar = boton("Guardar aquí", async () => {
      const archivo = P.nombreDeGuardado(nombre.value);
      if (!archivo) return UI().mensaje("Escriba el nombre del archivo.", "error");
      guardar.disabled = true;
      try {
        await guardarEn(nivel, archivo, casilla.checked, P.caminoDe(pila), x);
      } finally {
        guardar.disabled = false;
      }
    }, { class: "principal" });
    const etiqueta = nodo("label", { class: "casilla-pdf-sharepoint" });
    etiqueta.append(casilla, document.createTextNode(" Subir también el PDF"));
    barra.append(nodo("label", {}, "Nombre"), nombre, etiqueta, guardar);
    if (subido) {
      barra.append(nodo("div", { class: "nota-pdf-subido", id: "nota-pdf-subido" }, window.EditorDestinoPdf.textoCasilla(subido)));
    }
    return barra;
  }

  const ultimoPdf = () => (window.EditorPanelComponer && window.EditorPanelComponer.ultimoPdf
    ? window.EditorPanelComponer.ultimoPdf() : null);

  /** «Guardar aquí»: el plano y, si `conPdf`, su PDF con el mismo nombre (.pdf) en la misma carpeta. `este`: el
   *  explorador abierto (se cierra al terminar). */
  async function guardarEn(nivel, archivo, conPdf, camino, este) {
    let texto = UI().textoPlano();
    if (conPdf && !P.pdfVigente(ultimoPdf(), texto)) {
      const eleccion = await window.EditorDialogo.preguntar(P.preguntaPdfViejo(!!(window.EditorPanelComponer &&
        window.EditorPanelComponer.estado && window.EditorPanelComponer.estado())));
      if (eleccion !== "componer" && eleccion !== "plano") return;
      if (eleccion === "plano") {
        conPdf = false;
      } else {
        if (este) este.dialogo.close(); // la composición se ve en su panel
        este = null;
        await window.EditorPanelComponer.componer({ sinDestino: true }); // va junto al plano: no pregunta dónde
        texto = UI().textoPlano();
        if (!P.pdfVigente(ultimoPdf(), texto)) {
          return UI().mensaje("El PDF no quedó compuesto: no se guardó nada en SharePoint.", "error");
        }
      }
    }
    // Referencias locales y copia del plano de antes: los mismos avisos que al guardar en este equipo.
    const previo = await UI().antesDeGuardar(texto, archivo);
    if (!previo.seguir) return;
    const tarea = conPdf ? ultimoPdf().tarea : null;
    let r;
    try {
      r = conPdf ? await subirConPdf(nivel, archivo, texto, camino) : await subir(nivel, archivo, texto, camino, false);
    } catch (err) {
      if (err.estadoHttp === 503) return guardarSinConexion(texto, archivo, este && este.dialogo, conPdf);
      return UI().mensaje("No se guardó en SharePoint: " + err.message, "error");
    }
    if (!r) return; // «Cancelar»: no se guardó nada
    const carpeta = (r.origen && r.origen.carpeta_texto) || nivel.texto;
    UI().ponerOrigenSp(Object.assign({}, r.origen, { carpeta_texto: carpeta }));
    UI().guardadoFuera(r.nombre, texto);
    if (este) este.dialogo.close();
    const linea = previo.linea ? "\n- " + previo.linea : "";
    if (!conPdf) {
      return UI().mensaje("Plano guardado en SharePoint: «" + r.nombre + "» en «" + carpeta + "»." + linea,
        previo.linea ? "aviso" : "ok");
    }
    // El PDF, después del plano: con el nombre que quedó (el de la copia, si fue copia).
    const pdf = destinoPdf(nivel, r.nombre, r.reemplazarPdf === true);
    await subirPdf(nivel, carpeta, r.nombre, Object.assign(pdf, { tarea }), linea, camino);
  }

  /** Dónde va el PDF del plano `plano`: encima del que conoce el editor (If-Match), o nuevo en la carpeta. */
  function destinoPdf(nivel, plano, reemplazar) {
    const nombre = P.nombrePdf(plano);
    const conocido = UI().origenPdf();
    const pdf = { drive: nivel.drive, carpeta: nivel.item || "root", nombre };
    if (P.mismoArchivo(conocido, nivel, nombre)) Object.assign(pdf, { item: conocido.item, etag: conocido.etag });
    if (reemplazar) {
      pdf.reemplazar = true;
      delete pdf.etag; // sin If-Match: el PDF de este equipo va encima
    }
    return pdf;
  }

  /** El plano cuando va con su PDF: primero revisa los dos en la carpeta; si alguno cambió o ya existe, una sola
   *  pregunta para los dos. La respuesta del servidor (con `reemplazarPdf` si se eligió reemplazar), o null. */
  async function subirConPdf(nivel, archivo, texto, camino) {
    const carpeta = nivel.item || "root";
    const revision = await cliente.sharepoint("revisar_destino", { drive: nivel.drive, carpeta,
      archivos: P.archivosParaRevisar(nivel, archivo, UI().origenSp(), UI().origenPdf()) });
    if (!revision.conflictos.length) return subir(nivel, archivo, texto, camino, true);
    const eleccion = await window.EditorDialogo.preguntar(P.preguntaConflictoPar(revision.conflictos));
    if (eleccion === "copia") return guardarCopia(nivel, archivo, texto, camino, true);
    if (eleccion !== "reemplazar") return null;
    const r = await subirReemplazando(nivel, archivo, texto, camino);
    return Object.assign(r, { reemplazarPdf: true });
  }

  function cuerpoPlano(nivel, archivo, texto, camino) {
    const origen = UI().origenSp();
    const cuerpo = { drive: nivel.drive, carpeta: nivel.item || "root", nombre: archivo, texto, camino };
    if (P.mismoArchivo(origen, nivel, archivo)) Object.assign(cuerpo, { item: origen.item, etag: origen.etag });
    return cuerpo;
  }

  function subirReemplazando(nivel, archivo, texto, camino) {
    const igual = Object.assign(cuerpoPlano(nivel, archivo, texto, camino), { reemplazar: true });
    delete igual.etag; // sin If-Match: su versión va encima
    return cliente.sharepoint("guardar", igual);
  }

  /** Sube el plano: encima del mismo archivo con su eTag (If-Match), o a la carpeta sin pisar. Si cambió en
   *  SharePoint (412) o ya existe (409), pregunta (con el PDF, por los dos). La respuesta del servidor, o null. */
  async function subir(nivel, archivo, texto, camino, conPdf) {
    try {
      return await cliente.sharepoint("guardar", cuerpoPlano(nivel, archivo, texto, camino));
    } catch (err) {
      if (err.estadoHttp !== 412 && err.estadoHttp !== 409) throw err;
      const pregunta = conPdf ? P.preguntaConflictoPar([archivo]) : P.preguntaConflicto(archivo, err.estadoHttp);
      const eleccion = await window.EditorDialogo.preguntar(pregunta);
      if (eleccion === "reemplazar") {
        const r = await subirReemplazando(nivel, archivo, texto, camino);
        return conPdf ? Object.assign(r, { reemplazarPdf: true }) : r;
      }
      if (eleccion === "copia") return guardarCopia(nivel, archivo, texto, camino, conPdf);
      return null;
    }
  }

  /** «Guardar como copia»: propone el siguiente nombre libre (_v2, _v3…; con el PDF, libre para los dos) en una
   *  casilla editable; si el nombre ya existe, lo dice y vuelve a preguntar. La respuesta del servidor, o null. */
  async function guardarCopia(nivel, archivo, texto, camino, conPdf) {
    const carpeta = nivel.item || "root";
    let propuesto = archivo;
    try {
      propuesto = (await cliente.sharepoint("nombre_libre", { drive: nivel.drive, carpeta, nombre: archivo,
        con_pdf: conPdf === true })).nombre;
    } catch (err) {
      if (err.estadoHttp === 503) throw err; // sin conexión: copia en este equipo
    }
    let error = "";
    for (;;) {
      const r = await window.EditorDialogo.preguntar({ id: "dialogo-copia-sharepoint", titulo: "Guardar como copia",
        texto: "Se guarda una copia en «" + nivel.texto + "»" + (conPdf ? ", el plano y su PDF con el mismo nombre" : "") +
          "; el otro archivo de SharePoint no se toca.",
        campo: { etiqueta: "Nombre", valor: propuesto, id: "nombre-copia-sharepoint" }, error,
        botones: [{ texto: "Guardar la copia", valor: true, principal: true, id: "btn-guardar-copia-ok" },
          { texto: "Cancelar", valor: false, id: "btn-cancelar-copia-sharepoint" }] });
      if (!r || !r.valor) return null;
      const nombre = P.nombreDeGuardado(r.texto);
      propuesto = r.texto;
      if (!nombre) {
        error = "Escriba el nombre del archivo.";
        continue;
      }
      if (conPdf) {
        const revision = await cliente.sharepoint("revisar_destino", { drive: nivel.drive, carpeta,
          archivos: [{ nombre: P.nombrePdf(nombre), etag: null }] });
        if (revision.conflictos.length) {
          error = "Ya existe «" + P.nombrePdf(nombre) + "» en esa carpeta: escriba otro nombre.";
          continue;
        }
      }
      try {
        return await cliente.sharepoint("guardar", { drive: nivel.drive, carpeta, nombre, texto, camino });
      } catch (err) {
        if (err.estadoHttp !== 409) throw err;
        error = "Ya existe «" + nombre + "» en esa carpeta: escriba otro nombre.";
      }
    }
  }

  // ---------------------------------------------------------------------------------------
  // El PDF (R2b): subida por partes en el servidor; aquí, el avance y el final.
  // ---------------------------------------------------------------------------------------

  const esperar = (ms) => new Promise((listo) => setTimeout(listo, ms));

  /** Empieza a subir un PDF y sigue su avance hasta el final: {estado, resultado, error, codigo}. */
  async function seguirSubida(pdf, decir) {
    try {
      const { subida } = await cliente.sharepoint("subir_pdf", pdf);
      decir(P.textoSubida(pdf.nombre, 0, 0));
      for (;;) {
        const fin = await cliente.subidaSharePoint(subida);
        if (fin.estado !== "en_curso") return fin;
        decir(P.textoSubida(pdf.nombre, fin.bytes, fin.total));
        await esperar(400);
      }
    } catch (err) {
      return { estado: "fallida", error: err.message, codigo: err.estadoHttp };
    }
  }

  /** Sube el PDF compuesto (`pdf.tarea`) y sigue su avance. Si falla, el plano ya quedó guardado: se ofrece
   *  «Reintentar subida» (solo mientras el editor esté abierto; no hay cola en disco). */
  async function subirPdf(nivel, carpeta, plano, pdf, linea, camino) {
    quitarReintento();
    const fin = await seguirSubida(pdf, (texto) => UI().mensaje(texto, "aviso"));
    if (fin.estado === "terminada") {
      UI().ponerOrigenPdf(Object.assign({}, fin.resultado.origen, { carpeta_texto: carpeta }));
      return UI().mensaje("Plano y PDF guardados en SharePoint: «" + plano + "» y «" + fin.resultado.nombre +
        "» en «" + carpeta + "»." + linea, linea ? "aviso" : "ok");
    }
    if (fin.codigo === 412 || fin.codigo === 409) { // cambió entre la revisión y el final de la subida
      const eleccion = await window.EditorDialogo.preguntar(P.preguntaConflictoPar([pdf.nombre]));
      if (eleccion === "reemplazar") {
        return subirPdf(nivel, carpeta, plano, Object.assign(destinoPdf(nivel, plano, true), { tarea: pdf.tarea }), linea, camino);
      }
      if (eleccion === "copia") { // el mismo nombre nuevo para los dos: el plano otra vez, con el nombre de la copia
        let r;
        try {
          r = await guardarCopia(nivel, plano, UI().textoPlano(), camino, true);
        } catch (err) {
          return UI().mensaje("No se guardó la copia en SharePoint: " + err.message, "error");
        }
        if (!r) return UI().mensaje("El plano quedó guardado en SharePoint; el PDF no se subió.", "aviso");
        UI().ponerOrigenSp(Object.assign({}, r.origen, { carpeta_texto: carpeta }));
        UI().guardadoFuera(r.nombre, UI().textoPlano());
        return subirPdf(nivel, carpeta, r.nombre, Object.assign(destinoPdf(nivel, r.nombre, false), { tarea: pdf.tarea }),
          linea, camino);
      }
      return UI().mensaje("El plano quedó guardado en SharePoint; el PDF no se subió.", "aviso");
    }
    ofrecerReintento("El plano quedó guardado en SharePoint, pero el PDF no se subió: " + (fin.error || "error desconocido."),
      () => subirPdf(nivel, carpeta, plano, pdf, linea, camino));
  }

  function quitarReintento() {
    const viejo = document.getElementById("reintento-subida-pdf");
    if (viejo) viejo.remove();
  }

  /** Aviso que no se va solo, con «Reintentar subida» y «Descartar». Solo en memoria. */
  function ofrecerReintento(texto, reintentar) {
    quitarReintento();
    document.getElementById("mensaje").hidden = true;
    const caja = nodo("div", { id: "reintento-subida-pdf", class: "reintento-subida", role: "alert" });
    caja.append(nodo("p", {}, texto),
      boton("Reintentar subida", () => { quitarReintento(); reintentar(); }, { class: "principal", id: "btn-reintentar-subida" }),
      boton("Descartar", quitarReintento, { id: "btn-descartar-subida" }));
    document.body.appendChild(caja);
  }

  /** Sin conexión (R2a): el plano queda en la carpeta del editor (sin pisar otro archivo) y se avisa. No hay cola.
   *  Con el PDF (R2b): el PDF sigue en resultados\, donde lo dejó «Componer PDF». */
  async function guardarSinConexion(texto, archivo, dialogo, conPdf) {
    let r;
    try {
      r = await cliente.copiaLocal(archivo, texto);
    } catch (err) {
      return UI().mensaje("No hay conexión con SharePoint, y tampoco se pudo guardar en este equipo: " + err.message, "error");
    }
    if (dialogo) dialogo.close();
    UI().mensaje(P.textoSinConexion(r.archivo) + (conPdf ? "\nEl PDF sigue en la carpeta " + carpetaDelPdf() + " de este equipo." : ""),
      "aviso");
  }

  /** «resultados», o la otra carpeta que se eligió en «Componer PDF». */
  function carpetaDelPdf() {
    const foto = window.EditorPanelComponer && window.EditorPanelComponer.estado && window.EditorPanelComponer.estado();
    const r = foto && foto.resultado;
    return r && r.otra_carpeta ? "«" + r.carpeta + "»" : "resultados";
  }

  if (cliente) window.EditorPanelAbrir = { explorar: (tipo) => explorar(tipo, "abrir"), elegirCarpeta, seguirSubida, ofrecerReintento, quitarReintento };

  document.getElementById("btn-menu-abrir").addEventListener("click", menuAbrir);
  document.getElementById("btn-menu-guardar").addEventListener("click", menuGuardar);
})();
