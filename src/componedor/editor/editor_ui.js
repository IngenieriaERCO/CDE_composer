/*
 * Editor de planos — interfaz (SVG + DOM). Toda la geometría y las reglas están en
 * editor_logica.js (EditorLogica); aquí solo se dibuja y se responde al usuario.
 *
 * El lienzo SVG usa como unidades los píxeles de plantilla.png (Y hacia abajo); los mm de
 * papel (Y hacia arriba) se convierten SOLO con EditorLogica.papelAPantalla/pantallaAPapel.
 *
 * Etapa 2: además de los detalles exportados (c.detalle, c.pos = esquina inferior izquierda),
 * el plano puede tener BLOQUES de un DXF sin exportar (c.bloque, c.escala, c.centro): una caja
 * exacta con centro fijo y la vista previa PNG del trabajador (editor_bloques.js; el PNG lo
 * pide editor_panel_dxf.js). paginaDe/dibujoDe/escalaDe tratan los dos igual.
 */
(function () {
  "use strict";

  const L = window.EditorLogica;
  const B = window.EditorBloques;
  const TT = window.EditorTitulo; // cuadro de título de cada detalle
  const DATOS = JSON.parse(document.getElementById("datos-editor").textContent);
  const svg = document.getElementById("hoja");
  const NS = svg.namespaceURI; // namespace del SVG en línea (sin escribir ninguna URL)
  const ESCALA = L.escalaDeImagen(DATOS.hoja, DATOS.imagen_plantilla);
  const ZONA = L.zonaEditable(DATOS);
  const ANCHO_PX = DATOS.imagen_plantilla.ancho_px;
  const ALTO_PX = DATOS.imagen_plantilla.alto_px;
  const CATALOGO = DATOS.detalles;
  // Correcciones de tildes para el nombre que se propone al cuadro de título (componedor.json).
  const CORRECCIONES_TITULOS = DATOS.titulos_correcciones || {};
  // Rosa de los vientos (subfase 4.1): null si el formato no la declara (datos anteriores).
  const ROSA = DATOS.rosa_vientos || null;
  const ROSA_ORIGEN = ROSA ? [ROSA.rect_mm[0], ROSA.rect_mm[1]] : null;
  // Desde 2026-12-11 ya no se muestra, mueve ni oculta en el editor: un plano o una hoja nuevos la
  // llevan oculta y uno guardado conserva la suya, fija (no se selecciona ni se arrastra).
  const rosaOculta = () => ({ visible: false, pos: ROSA_ORIGEN.slice() });
  // Rótulo (subfase 4.3a): definición, catálogo de notas, símbolos y anchos de la fuente.
  // null con datos anteriores o con un formato sin sección "rotulo".
  const R = window.EditorRotulo;
  const F = window.EditorFormularios; // formularios del rótulo (4.3b)
  const V = window.EditorVistaPrevia; // vista previa del rótulo (4.3f): qué y dónde
  const LR = window.EditorLienzoRotulo; // y su dibujo en el lienzo
  const DATOS_ROTULO = DATOS.rotulo || null;
  const DEFINICION_ROTULO = DATOS_ROTULO ? DATOS_ROTULO.definicion : null;
  // proyecto.json (editor --proyecto): valores que prellenan un plano NUEVO.
  const PRELLENADO = DATOS_ROTULO ? F.valoresProyecto(DATOS_ROTULO.proyecto, DEFINICION_ROTULO) : {};

  const estado = {
    colocaciones: [], // [{id, detalle, pos: [x, y]}], en orden de apilado
    tablas: [], // tablas de Excel de la hoja (editor_tablas.js), en orden de apilado
    orden: [], // la pila: detalles y tablas juntos, de abajo hacia arriba, [{tipo, id}] (editor_pila.js)
    rosas: [], // rosas de 8 puntas de la hoja (editor_rosas.js, R3), encima de la pila
    seleccion: null, // id
    // La rosa de la hoja (la de la plantilla) empieza OCULTA en un plano nuevo (2026-12-11): la del
    // plano son las rosas de 8 puntas. Los planos guardados conservan la suya (visible: fija).
    rosa: ROSA ? rosaOculta() : null,
    // Rótulo (4.3a): modelo que conserva intacto lo que no se toca; plano abierto, para
    // guardarlo idéntico si no se cambia nada.
    rotulo: R.crearModelo(null, DEFINICION_ROTULO),
    original: null,
    // El plano tal como se abrió ({texto, version, copiado}; F5): si se guarda en la versión 12 un plano de una
    // versión anterior, el servidor deja antes una copia del original (copias_plano.py).
    planoAbierto: null,
    // De dónde vino el plano en SharePoint ({drive, item, etag, carpeta, en_raiz, carpeta_texto, nombre}; F5, R2a) o
    // null: para guardarlo ENCIMA con If-Match. Solo en memoria: no va al plano.json.
    origenSp: null,
    // Su PDF hermano en SharePoint (la misma forma; R2b) o null: para subirlo encima con If-Match. Solo en memoria.
    origenPdf: null,
    // Ortofoto del plano (versión 4): {archivo, bytes, crs, crs_dibujo, opacidad} o null. Se
    // conserva aunque el editor esté sin servidor (se guarda igual).
    ortofoto: null,
    // La carpeta del proyecto en SharePoint ({drive, carpeta, nombre}; versión 12, F5) o null. Se guarda solo si
    // algún archivo del plano es «sp:…».
    sharepoint: null,
    // La cuadrícula de coordenadas de la hoja activa (Fase 13): cada hoja tiene la suya.
    cuadricula: { visible: false, intervalo_m: null },
    // Varias hojas (versión 7): el nombre del plano.json abierto o guardado (en la carpeta del
    // editor), los campos copiados de otra hoja que faltan revisar ({hoja, revisar, valores al
    // abrir}) y los valores automáticos del rótulo (hoja, de, número de plano) del índice.
    archivo: null,
    copiado: null,
    automaticos: {},
    // Proyecto de varias hojas (plano versión 8, subfase 8b): cada pestaña guarda lo suyo
    // (CAMPOS_HOJA) y el editor trabaja siempre sobre la activa, en estos mismos campos de
    // `estado`. El DXF, la ortofoto y las vistas previas son del proyecto. `viejo`: se abrió un
    // plano de las versiones 1 a 7 (o un índice): al guardar se propone otro nombre.
    hojas: null,
    activa: 0,
    viejo: false,
    paso: 1,
    cambios: false,
    vista: { x: 0, y: 0, ancho: ANCHO_PX, alto: ALTO_PX },
  };
  R.prellenar(estado.rotulo, PRELLENADO); // plano nuevo: los datos del proyecto quedan copiados
  const P8 = window.EditorProyecto;
  const CAMPOS_HOJA = ["colocaciones", "seleccion", "rosa", "rotulo", "original", "copiado",
    "cuadricula", "tablas", "rosas", "orden"];
  const T = window.EditorTablas; // tablas de Excel (T3)
  const PL = window.EditorPila; // detalles y tablas en un solo orden (v14)
  const RS = window.EditorRosas; // rosas de 8 puntas (R3)
  const GEO_ROSA = DATOS.rosa_detalle || null; // su geometría (formato → "rosa_detalle"), o null
  const PT = () => window.EditorPanelTablas || null;
  function hojaDesdeEstado(nombre) {
    const h = { nombre, avisos: 0 };
    for (const k of CAMPOS_HOJA) h[k] = estado[k];
    return h;
  }
  estado.hojas = [hojaDesdeEstado("Hoja 1")];
  // Deshacer / rehacer (Ctrl+Z, Ctrl+Y o Ctrl+Shift+Z): cada paso es el plano entero como texto
  // (editor_deshacer.js). Fuera queda lo que no es del plano: zoom, selección, paneles.
  const HD = window.EditorDeshacer;
  const historial = HD.crear();
  let temporizadorPaso = null;
  let textoGuardado = null; // el plano como quedó en su archivo (deshacer hasta ahí: sin cambios por guardar)
  let arrastre = null; // {c, dx, dy} en mm (c: detalle o bloque), {rosa8, dx, dy} o {c, tirador: true}
  let paneo = null; // {x, y, vista} en px de pantalla
  // «Ajustar recuadro» (ver más abajo).
  const RC = window.EditorRecuadro;
  const PB = () => window.EditorPanelBloques || null;
  let ajuste = null; // {id, original (el exportado antes de volver a «por exportar») | null, cambiado}
  let toqueRecuadro = null; // {id, t, tiempo}: el último clic en un tirador del recuadro (doble clic)
  const DOBLE_CLIC_MS = 450;
  const ultimasPrevias = new Map(); // id → {previa, rect}: la última vista previa lista de cada bloque
  let ultimasAdvertencias = [];

  // ---------------------------------------------------------------------------------------
  // Utilidades
  // ---------------------------------------------------------------------------------------

  function nodoSvg(nombre, atributos, padre) {
    const nodo = document.createElementNS(NS, nombre);
    for (const [clave, valor] of Object.entries(atributos || {})) nodo.setAttribute(clave, valor);
    if (padre) padre.appendChild(nodo);
    return nodo;
  }

  function nodo(nombre, atributos, texto) {
    const n = document.createElement(nombre);
    for (const [clave, valor] of Object.entries(atributos || {})) {
      if (clave === "class") n.className = valor;
      else n.setAttribute(clave, valor);
    }
    if (texto !== undefined) n.textContent = texto;
    return n;
  }

  const mm = (v) => v.toFixed(2).replace(".", ",");
  const mm1 = (v) => v.toFixed(1).replace(".", ",");

  function rectSvg(nodoRect, rectPapel) {
    const r = L.rectPapelAPantalla(rectPapel, ESCALA);
    nodoRect.setAttribute("x", r.x);
    nodoRect.setAttribute("y", r.y);
    nodoRect.setAttribute("width", r.ancho);
    nodoRect.setAttribute("height", r.alto);
    return r;
  }

  // ---------------------------------------------------------------------------------------
  // Detalles exportados y bloques sin exportar: la misma forma para todo lo demás.
  // ---------------------------------------------------------------------------------------

  const esBloque = (c) => !!c.bloque;
  // Zona borrador (Fase 10e): un «bloque» sin exportar cuyo origen es un rectángulo del Model
  // Space (c.bloque.zona = {rect, capas, excluir, modo, desmarcadas}); su nombre es c.bloque.nombre.
  const esZona = (c) => !!(c.bloque && c.bloque.zona);
  // De «Agregar bloque» (un DXF de la carpeta de bloques, completo); por dentro es una zona.
  const BA = window.EditorBloqueArchivo;
  const esDeArchivo = (c) => !!BA && (esZona(c) || (!c.bloque && !!c.zona)) &&
    BA.esBloqueDeArchivo((c.bloque ? c.bloque.dxf : c.zona.dxf || {}).archivo, DATOS.carpeta_bloques, DATOS.dxf_junto_al_editor);
  // Lo que se ve en la hoja (Fase 11): el dibujo y el margen de la hoja (el del detalle o el de
  // componedor.json), no la página del paquete con el margen de la exportación. c.pos sigue
  // siendo la esquina de la PÁGINA del paquete (posicion_mm): el dibujo no se mueve.
  B.fijarMargenHoja(L.margenDe(null, DATOS));
  const margenDe = (c) => L.margenDe(c, DATOS);
  const paginaBloque = (c) => B.paginaMm(c.bloque.tamano_m, c.escala, B.margenHoja());
  // Un exportado con ortofoto se ve también hasta su recuadro (ventana_mm), no solo su dibujo, sin
  // salir del área: como componer (recorte_detalle.recorte_ventana).
  const conFoto = (c) => c.ortofoto === true && !!estado.ortofoto;
  const vistoDe = (c) => L.detalleRecortado(c.detalle, conFoto(c));
  // Ventana (proyecto versión 10, R2): el recuadro fijo es lo que ocupa y lo que se ve; el dibujo se
  // mueve (pan) y gira dentro. c.pos sigue siendo la esquina de la página SIN girar (sale de la ventana).
  const VV = window.EditorVentana;
  const conVentana = (c) => !esBloque(c) && !!c.ventana;
  const puedeVentana = (c) => !esBloque(c) && VV.puedeVentana(c.detalle);
  // Un pendiente de «Agregar bloque» también puede ser ventana (proyecto versión 11): su «detalle» es
  // virtual (todavía sin paquete: solo la escala) y al exportarlo se exporta la envolvente de su recuadro.
  const pendienteGirable = (c) => esBloque(c) && esDeArchivo(c) && !!kDe(c) && !!limitesDe(c);
  const detalleVentana = (c) => esBloque(c) ? VV.detalleVirtual(c.bloque.zona.rect, kDe(c), B.margenHoja()) : c.detalle;
  const paginaDe = (c) => esBloque(c) ? (c.ventana ? VV.rect(c.ventana) : B.rectCentrado(c.centro, paginaBloque(c)))
    : conVentana(c) ? VV.rect(c.ventana)
    : conFoto(c) ? L.visibleConFoto(c.detalle, c.pos, margenDe(c), ZONA) : L.visibleEnPapel(c.detalle, c.pos, margenDe(c));
  const dibujoDe = (c) => esBloque(c) ? (c.ventana ? VV.rect(c.ventana) : B.rectDibujo(c.centro, paginaBloque(c), B.margenHoja()))
    : conVentana(c) ? VV.rect(c.ventana) : L.dibujoEnPapel(c.detalle, c.pos);
  /** La ventana de un detalle; uno normal, la que muestra lo mismo que hoy (sin giro). */
  const ventanaDe = (c) => c.ventana ? VV.clonar(c.ventana) : esBloque(c) ? ventanaDePendiente(c)
    : VV.desdeColocacion(c.detalle, c.pos, paginaDe(c));
  const escalaDe = (c) => esBloque(c) ? c.escala : c.detalle.escala;
  // Un pendiente con ventana (versión 11): lo que debe caber es su recuadro, no la página del paquete.
  const estadoBloque = (c) => c.ventana ? B.estadoCaja(c.ventana.centro, c.ventana.tamano, ZONA)
    : B.estadoCaja(c.centro, paginaBloque(c), ZONA);
  const sugeridaDe = (c) => esDeArchivo(c) && c.bloque.zona.escala_dibujo ? c.bloque.zona.escala_dibujo
    : c.bloque.sugerida !== undefined && c.bloque.sugerida !== null ? c.bloque.sugerida
    : B.escalaSugerida(c.bloque.tamano_m, B.margenHoja(), ZONA, escalasDe(c));
  const escalasDe = (c) => c.bloque.escalas || B.ESCALAS;
  const P = () => window.EditorPanelDxf || null; // el panel del DXF (vista previa); null sin él
  const PO = () => window.EditorPanelOrtofoto || null; // el panel de la ortofoto; null sin él
  const O = window.EditorOrtofoto;

  /** Estado de la vista previa de un bloque: {estado, url, datos, caja_cad, mm_por_unidad, mensaje}. */
  function previaDe(c) {
    if (arrastre && arrastre.recuadro && arrastre.c === c) return arrastre.previa; // fija mientras se ajusta
    const panel = P();
    return panel ? panel.previa(c.bloque) : { estado: "sin_servidor",
      mensaje: "Vista previa: abra el editor con «Abrir editor.bat»." };
  }

  let temporizadorMensaje = null;
  function mensaje(texto, tipo) {
    const caja = document.getElementById("mensaje");
    caja.textContent = texto;
    caja.className = "mensaje " + (tipo || "");
    caja.hidden = false;
    clearTimeout(temporizadorMensaje);
    if (tipo !== "error") temporizadorMensaje = setTimeout(() => (caja.hidden = true), 6000);
  }
  document.getElementById("mensaje").addEventListener("click", (e) => (e.currentTarget.hidden = true));

  function marcarCambios() {
    estado.cambios = true;
    programarPaso();
    calcularAutomaticos(); // hoja, de y número de plano dependen de los rótulos de las hojas
    if (estado.copiado) { // un campo copiado de otra hoja que se cambió ya está revisado
      estado.copiado.revisar = window.EditorHojas.porRevisar(estado.copiado.revisar, estado.copiado.valores,
        (campo) => R.valor(estado.rotulo, campo));
    }
    programarVistaPrevia(); // el rótulo pudo cambiar (los paneles llaman aquí)
    // El aviso de «ESC: DEFINIR» de la imagen de localización depende de la escala escrita.
    const pl = window.EditorPanelLocalizacion;
    if (pl && pl.alCambiarRotulo) pl.alCambiarRotulo();
  }

  // ---------------------------------------------------------------------------------------
  // Deshacer y rehacer. Un paso se anota tras una pausa (escribir o varias flechas seguidas son
  // uno) y nunca a mitad de un arrastre. Lo escrito en disco no se deshace (ver aplicarExportado).
  // ---------------------------------------------------------------------------------------

  function programarPaso() {
    clearTimeout(temporizadorPaso);
    temporizadorPaso = setTimeout(anotarPaso, HD.PAUSA_MS);
  }

  /** Si el plano cambió desde el último paso, lo anota ya (antes de deshacer, por ejemplo). */
  function anotarPaso() {
    clearTimeout(temporizadorPaso);
    temporizadorPaso = null;
    if (arrastre) { // a mitad de un arrastre: al soltar
      temporizadorPaso = setTimeout(anotarPaso, HD.PAUSA_MS);
      return false;
    }
    return historial.anotar(textoPaso());
  }

  /** Ctrl+Z (sentido −1) o Ctrl+Y / Ctrl+Shift+Z (+1). */
  function deshacerORehacer(sentido) {
    if (arrastre) return;
    anotarPaso(); // lo último, si todavía no era un paso
    const antes = historial.actual();
    const texto = sentido < 0 ? historial.deshacer() : historial.rehacer();
    if (texto === null) {
      const corte = sentido < 0 ? historial.motivoCorte() : null;
      mensaje(sentido > 0 ? "No hay nada que rehacer." : corte ? "No se puede deshacer más: " + corte
        : "No hay nada que deshacer.", corte ? "aviso" : "");
      return;
    }
    const activa = estado.activa;
    if (!reponerPlano(texto, antes)) {
      if (sentido < 0) historial.rehacer();
      else historial.deshacer();
      return;
    }
    const hoja = estado.activa !== activa ? " (en la hoja «" + estado.hojas[estado.activa].nombre + "»)" : "";
    mensaje((sentido < 0 ? "Deshecho" : "Rehecho") + hoja + ". Quedan " + historial.pasosAtras() +
      " paso(s) para deshacer y " + historial.pasosAdelante() + " para rehacer.", "ok");
  }

  /** Pone el plano `texto` (un paso del historial) en lugar del de ahora. La vista (zoom), la selección
   *  (si el elemento sigue) y las fichas de las tablas se conservan; se muestra la hoja que cambió. */
  function reponerPlano(texto, antes) {
    const l = P8.leerProyecto(texto, DATOS);
    if (l.errores.length) {
      mensaje("No se pudo reponer el plano:\n- " + l.errores.join("\n- "), "error");
      return false;
    }
    arrastre = null;
    guardarActiva();
    const viejas = estado.hojas;
    const fichas = new Map();
    for (const h of viejas) for (const t of h.tablas || []) if (t.info) fichas.set(claveTabla(t), t);
    const { hojas } = hojasLeidas(l.hojas, fichas);
    hojas.forEach((h, i) => {
      const sel = viejas[i] && viejas[i].seleccion;
      if (sel && [...h.colocaciones, ...h.tablas, ...h.rosas].some((x) => x.id === sel)) h.seleccion = sel;
    });
    estado.hojas = hojas;
    const cambiada = HD.hojaCambiada(antes, texto);
    estado.activa = cambiada !== null ? cambiada : Math.min(estado.activa, hojas.length - 1);
    cargarActiva();
    estado.ortofoto = l.ortofoto || null;
    estado.sharepoint = l.sharepoint || null;
    calcularAutomaticos();
    if (PO() && PO().repintar) PO().repintar();
    if (window.EditorPanelLocalizacion) window.EditorPanelLocalizacion.repintar();
    pintarRotulo();
    actualizar();
    pintarPestanas();
    historial.fijarActual(textoPaso()); // por si leerlo lo normalizó: no es un paso nuevo
    estado.cambios = textoPlano() !== textoGuardado;
    return true;
  }

  const claveTabla = (t) => [t.archivo, t.hoja || "", t.rango || ""].join("|");

  // ---------------------------------------------------------------------------------------
  // Capas fijas del lienzo: plantilla, zonas bloqueadas, área de dibujo, elementos fijos.
  // ---------------------------------------------------------------------------------------

  const defs = nodoSvg("defs", {}, svg);
  const rayado = nodoSvg("pattern", { id: "rayado", width: 8, height: 8, patternUnits: "userSpaceOnUse",
    patternTransform: "rotate(45)" }, defs);
  nodoSvg("rect", { width: 8, height: 8, fill: "rgba(107,114,128,0.18)" }, rayado);
  nodoSvg("line", { x1: 0, y1: 0, x2: 0, y2: 8, stroke: "rgba(75,85,99,0.35)", "stroke-width": 3 }, rayado);

  nodoSvg("rect", { x: 0, y: 0, width: ANCHO_PX, height: ALTO_PX, fill: "#fff" }, svg);
  const fondo = nodoSvg("image", { x: 0, y: 0, width: ANCHO_PX, height: ALTO_PX,
    preserveAspectRatio: "none" }, svg);
  fondo.setAttribute("href", DATOS.imagen_plantilla.data_url);

  const capaBloqueos = nodoSvg("g", {}, svg);
  // Solo los datos `zonas` deciden qué está bloqueado: el editor no deduce nada del dibujo.
  for (const zona of DATOS.zonas) {
    if (zona.editable) continue;
    const bloqueo = nodoSvg("rect", { class: "zona-bloqueada" }, capaBloqueos);
    rectSvg(bloqueo, zona.rect_mm);
    nodoSvg("title", {}, bloqueo).textContent = zona.nombre + " (bloqueada)";
  }
  if (ZONA) rectSvg(nodoSvg("rect", { class: "zona-activa" }, svg), ZONA);

  // La rosa va debajo de los detalles, como en el PDF (es parte de la hoja base). plantilla.png
  // ya viene SIN la rosa: se dibuja solo aquí, en su posición actual.
  // La ortofoto (detrás de los detalles marcados, o extendida a toda el área) y la cuadrícula
  // de coordenadas, debajo de la rosa: la rosa nunca queda tapada por la foto (como en el PDF).
  const capaOrtofoto = nodoSvg("g", { class: "capa-ortofoto" }, svg);
  const capaCuadricula = nodoSvg("g", { class: "capa-cuadricula" }, svg);
  const capaRosa = nodoSvg("g", {}, svg);

  const capaElementos = nodoSvg("g", {}, svg);
  const nodosElementos = new Map();
  for (const el of DATOS.elementos_plantilla) {
    if (ROSA && el.nombre === L.ROSA) continue; // la rosa se dibuja en capaRosa
    const marco = nodoSvg("rect", { class: "elemento-fijo" }, capaElementos);
    const rect = rectSvg(marco, el.rect_mm);
    const etiqueta = nodoSvg("text", { class: "etiqueta-fijo", x: rect.x, y: rect.y - 3 }, capaElementos);
    etiqueta.textContent = el.nombre + " (fijo)";
    nodosElementos.set(el.nombre, marco);
  }

  // Vista previa (4.3f), en el orden de componer: los símbolos de convenciones son parte de la
  // hoja base (debajo de los detalles); textos, etiquetas «ESC» y firmas van encima.
  // La imagen de localización del rótulo (en su recuadro), debajo de los textos del rótulo.
  const capaLocalizacion = nodoSvg("g", { class: "capa-localizacion" }, svg);
  const capasVistaPrevia = { simbolos: nodoSvg("g", { class: "vp-capa" }, svg) };
  const capaFondos = nodoSvg("g", {}, svg); // «Extender»: el blanco de cada detalle sin ortofoto, debajo de la pila
  const capaDetalles = nodoSvg("g", {}, svg); // detalles y tablas, en el orden de la pila (como en componer)
  const capaRosas = nodoSvg("g", {}, svg); // las rosas de 8 puntas, encima de la pila
  capasVistaPrevia.titulos = nodoSvg("g", { class: "capa-titulos" }, svg); // cuadros de título (marco y texto)
  capasVistaPrevia.textos = nodoSvg("g", { class: "vp-capa" }, svg);
  capasVistaPrevia.etiquetas = nodoSvg("g", { class: "vp-capa" }, svg);
  capasVistaPrevia.firmas = nodoSvg("g", { class: "vp-capa" }, svg);
  capasVistaPrevia.problemas = nodoSvg("g", { class: "vp-capa vp-ayuda" }, svg);

  // ---------------------------------------------------------------------------------------
  // Vista: zoom y desplazamiento (viewBox en píxeles de la plantilla).
  // ---------------------------------------------------------------------------------------

  function aplicarVista() {
    const v = estado.vista;
    svg.setAttribute("viewBox", [v.x, v.y, v.ancho, v.alto].join(" "));
  }

  function ajustarVista() {
    const margen = 0.03;
    const caja = svg.getBoundingClientRect();
    const proporcion = caja.width && caja.height ? caja.width / caja.height : ANCHO_PX / ALTO_PX;
    let ancho = ANCHO_PX * (1 + 2 * margen);
    let alto = ALTO_PX * (1 + 2 * margen);
    if (ancho / alto > proporcion) alto = ancho / proporcion;
    else ancho = alto * proporcion;
    estado.vista = { x: (ANCHO_PX - ancho) / 2, y: (ALTO_PX - alto) / 2, ancho, alto };
    aplicarVista();
  }

  function zoom(factor, centro) {
    const v = estado.vista;
    const c = centro || { x: v.x + v.ancho / 2, y: v.y + v.alto / 2 };
    const ancho = Math.min(Math.max(v.ancho / factor, ANCHO_PX * 0.02), ANCHO_PX * 4);
    const real = v.ancho / ancho;
    estado.vista = {
      x: c.x - (c.x - v.x) / real,
      y: c.y - (c.y - v.y) / real,
      ancho: ancho,
      alto: v.alto / real,
    };
    aplicarVista();
  }

  /** Punto del evento en píxeles de la plantilla (unidades del SVG). */
  function puntoSvg(ev) {
    const p = svg.createSVGPoint();
    p.x = ev.clientX;
    p.y = ev.clientY;
    return p.matrixTransform(svg.getScreenCTM().inverse());
  }

  function puntoPapel(ev) {
    const p = puntoSvg(ev);
    return L.pantallaAPapel(p.x, p.y, ESCALA);
  }

  // ---------------------------------------------------------------------------------------
  // Detalles en el lienzo.
  // ---------------------------------------------------------------------------------------

  function colocadosParaAdvertencias() {
    return estado.colocaciones.map((c) => ({
      id: c.id,
      pagina: paginaDe(c),
      dibujo: dibujoDe(c),
      tiene_fondo: esBloque(c) ? false : c.detalle.tiene_fondo, // el exportador nuevo no pone fondo
    }));
  }

  /** Avisos de los bloques sin exportar (no caben, se salen, cuántos faltan por exportar). */
  function advertenciasBloques() {
    const lista = [];
    const bloques = estado.colocaciones.filter(esBloque);
    for (const c of bloques) {
      const e = estadoBloque(c);
      if (!e.cabe) {
        const sugerida = sugeridaDe(c);
        lista.push({ nivel: "muy_fuerte", ids: [c.id], texto: "'" + c.id + "' no cabe en el área de dibujo a " +
          B.textoEscala(c.escala) + ": sobran " + mm1(e.exceso[0]) + " × " + mm1(e.exceso[1]) + " mm" +
          (sugerida ? "; sugerida " + B.textoEscala(sugerida) : "") + ".",
        corto: "'" + c.id + "' no cabe a " + B.textoEscala(c.escala) + " (sobran " + mm1(e.exceso[0]) + " × " + mm1(e.exceso[1]) +
          " mm)" + (sugerida ? "; sugerida " + B.textoEscala(sugerida) : "") + " (no deja componer)." });
      } else if (!e.dentro) {
        lista.push({ nivel: "muy_fuerte", ids: [c.id], texto: "'" + c.id +
          "' se sale del área de dibujo: muévalo (cabe a " + B.textoEscala(c.escala) + ").",
        corto: "'" + c.id + "' se sale del área: muévalo (no deja componer)." });
      }
    }
    for (const c of bloques.filter((x) => x.faltaPaquete)) { // proyecto v12 en otro equipo (F5)
      lista.push({ nivel: "aviso", ids: [c.id], texto: "'" + c.id + "': su paquete no está en este equipo: «Componer PDF» " +
        "(o «Exportar») lo vuelve a exportar desde la caché de SharePoint" + (c.bloque.zona.estilo ? "."
          : ", con el estilo de impresión elegido en el editor (el plano no guarda el suyo)."),
      corto: "'" + c.id + "': falta su paquete; «Componer PDF» lo exporta otra vez" +
        (c.bloque.zona.estilo ? "." : ", con el estilo elegido.") });
    }
    for (const c of bloques) {
      if (!B.esNormalizada(c.escala, escalasDe(c))) {
        lista.push({ nivel: "aviso", ids: [c.id], texto: "'" + c.id + "': escala no normalizada (" +
          B.textoEscala(c.escala) + ")." });
      }
    }
    for (const c of estado.colocaciones.filter(esDeArchivo)) {
      const aviso = avisoRecuadro(c);
      if (aviso) lista.push({ nivel: "aviso", ids: [c.id], texto: "'" + c.id + "': " + aviso.charAt(0).toLowerCase() + aviso.slice(1),
        corto: "'" + c.id + "': " + avisoRecuadroCorto(c) });
    }
    const deArchivo = bloques.filter(esDeArchivo);
    const zonas = bloques.filter((c) => esZona(c) && !esDeArchivo(c));
    const soloBloques = bloques.length - zonas.length - deArchivo.length;
    if (soloBloques) {
      lista.push({ nivel: "aviso", ids: [], texto: soloBloques + " bloque(s) del DXF sin exportar: el plano " +
        "se guarda como versión 3 y «Componer PDF» los exporta antes de componer.",
      corto: soloBloques + " bloque(s) del DXF sin exportar: «Componer PDF» los exporta." });
    }
    if (deArchivo.length) {
      lista.push({ nivel: "aviso", ids: [], texto: deArchivo.length + " bloque(s) sin exportar: «Componer PDF» los " +
        "exporta antes de componer.", corto: deArchivo.length + " bloque(s) sin exportar: «Componer PDF» los exporta." });
    }
    if (zonas.length) {
      lista.push({ nivel: "aviso", ids: [], texto: zonas.length + " zona(s) borrador sin exportar: el plano " +
        "se guarda como versión 6 y «Componer PDF» las exporta antes de componer.",
      corto: zonas.length + " zona(s) sin exportar: «Componer PDF» las exporta." });
    }
    const ZE = window.EditorZonas;
    // Una zona (borrador o exportada) a otra escala que la de su dibujo: los textos cambian de tamaño.
    for (const c of estado.colocaciones) {
      const dibujo = esZona(c) ? c.bloque.zona.escala_dibujo : c.zona ? c.zona.escala_dibujo : null;
      const n = esZona(c) ? c.escala : c.detalle.escala;
      const aviso = dibujo && ZE ? ZE.avisoEscala(n, dibujo) : null;
      if (aviso) lista.push({ nivel: "aviso", ids: [c.id], texto: "'" + c.id + "': " + aviso,
        corto: "'" + c.id + "': " + ZE.avisoEscalaCorto(n, dibujo) });
    }
    for (const [a, b] of (ZE ? ZE.zonasRepetidas(estado.colocaciones) : [])) {
      lista.push({ nivel: "muy_fuerte", ids: [a, b], texto: "'" + a + "' y '" + b + "' tienen el mismo nombre y la " +
        "misma escala: serían el MISMO paquete. Cambie el nombre de una.",
      corto: "'" + a + "' y '" + b + "' tienen igual nombre y escala: cambie un nombre." });
    }
    return lista;
  }

  /** Estado de la rosa para la lógica: {visible, rect} o null (el formato no tiene rosa). */
  function rosaParaLogica() {
    if (!estado.rosa) return null;
    return { visible: estado.rosa.visible, rect: L.rectRosa(ROSA.rect_mm, estado.rosa.pos) };
  }

  function dibujarRosa(tapada) {
    capaRosa.replaceChildren();
    if (!estado.rosa || !estado.rosa.visible) return; // oculta: desaparece y la zona queda libre
    const rect = L.rectRosa(ROSA.rect_mm, estado.rosa.pos);
    // Fija: la de un plano guardado sale donde estaba; no se selecciona ni se arrastra.
    const g = nodoSvg("g", { class: "rosa" }, capaRosa);
    const r = L.rectPapelAPantalla(rect, ESCALA);
    if (ROSA.imagen && ROSA.imagen.data_url) {
      const imagen = nodoSvg("image", { x: r.x, y: r.y, width: r.ancho, height: r.alto,
        preserveAspectRatio: "none" }, g);
      imagen.setAttribute("href", ROSA.imagen.data_url);
    }
    const marco = nodoSvg("rect", { class: "elemento-fijo rosa-marco" + (tapada ? " tapado" : "") }, g);
    rectSvg(marco, rect);
    const etiqueta = nodoSvg("text", { class: "etiqueta-fijo", x: r.x, y: r.y - 3 }, g);
    etiqueta.textContent = L.ROSA + " (fija, del plano guardado)";
  }

  const ORDEN_NIVEL = { aviso: 1, fuerte: 2, muy_fuerte: 3 };

  /**
   * Para la ortofoto: por cada colocación con «Usar ortofoto», la página en la hoja y la caja CAD que la cubre
   * {id, pagina, caja, mm_por_unidad, motivo} (motivo: por qué no hay caja, o null).
   */
  const marcados = () => estado.colocaciones.filter((c) => c.ortofoto === true);
  /** «Extender a todo el layout»: vale solo con UN detalle con ortofoto (si no, recortadas), y no si su
   *  ventana está girada (la foto queda en su recuadro, como en componer). */
  const extendidaPedida = () => !!(estado.ortofoto && estado.ortofoto.extender && marcados().length === 1);
  // También un pendiente con ventana (versión 11) cuyo DXF está abierto: su foto gira con el dibujo.
  const girada = (c) => !!c.ventana && VV.girada(c.ventana) && (!esBloque(c) || !!kDe(c));
  const extendida = () => extendidaPedida() && !girada(marcados()[0]);

  /** Los detalles con ventana y «Cuadrícula» que no llevan la ortofoto: su cuadrícula va sin foto. */
  const soloCuadricula = () => estado.colocaciones.filter((c) => c.cuadricula === true && conVentana(c) &&
    !(estado.ortofoto && c.ortofoto === true));

  function cajasOrtofoto() {
    return cajasDe(marcados(), extendida());
  }

  /** Por cada colocación de `lista`: su página en la hoja y la caja CAD que la cubre (ver cajasOrtofoto). */
  function cajasDe(lista, extender) {
    return lista.map((c) => {
      // El mapeo CAD → papel es el de la página ENTERA del paquete; la foto va detrás de lo
      // que se ve (el mismo recorte que el dibujo) o, extendida, de toda el área de dibujo.
      const paginaDetalle = esBloque(c) ? paginaDe(c) : L.paginaEnPapel(c.detalle, c.pos);
      const pagina = extender ? ZONA.slice() : paginaDe(c);
      const r = { id: c.id, pagina, paginaDetalle, caja: null, mm_por_unidad: null, motivo: null };
      if (esBloque(c) && c.ventana && kDe(c)) return cajaGirada(c, r); // pendiente con ventana: como una girada
      if (esBloque(c)) {
        const p = previaDe(c);
        if (!p.caja_cad || !p.mm_por_unidad) {
          r.motivo = "sin la caja CAD del bloque: cargue su DXF";
          return r;
        }
        r.caja = O.cajaCadBloque(pagina, c.centro, B.centroCaja(p.caja_cad), B.mmPorUnidadCad(p.mm_por_unidad, c.escala));
        r.mm_por_unidad = p.mm_por_unidad;
        return r;
      }
      if (girada(c)) return cajaGirada(c, r);
      const d = c.detalle;
      if (!d.cad_a_pagina || !d.mm_por_unidad) {
        r.motivo = "el catálogo no trae su matriz CAD (vuelva a generar el editor)";
        return r;
      }
      r.caja = O.cajaCadDetalle(paginaDetalle, d.cad_a_pagina, pagina);
      r.mm_por_unidad = d.mm_por_unidad;
      if (!r.caja) r.motivo = "su dibujo está girado en la página: sin ortofoto en el editor";
      return r;
    });
  }

  /**
   * Ventana girada (R4): la foto se pide para el CUADRADO (sin girar) que cubre el recuadro con cualquier giro
   * (lado = su diagonal, centrado en él): así girar no pide otra vista previa, solo gira la imagen.
   * r.pagina: ese cuadrado (donde va la imagen, sin girar); r.girada: {centro, grados (SVG), recuadro}.
   */
  function cajaGirada(c, r) {
    const d = esBloque(c) ? Object.assign(detalleVentana(c), { mm_por_unidad: mmPorUnidadDxf(c) }) : c.detalle;
    const v = c.ventana;
    if (!VV.puedeVentana(d) || !d.mm_por_unidad) {
      r.motivo = "el catálogo no trae su matriz CAD (vuelva a generar el editor)";
      return r;
    }
    const o = VV.origenPagina(v, d);
    r.paginaDetalle = [o[0], o[1], o[0] + d.tamano_pagina_mm[0], o[1] + d.tamano_pagina_mm[1]];
    const radio = Math.hypot(v.tamano[0], v.tamano[1]) / 2;
    r.pagina = [v.centro[0] - radio, v.centro[1] - radio, v.centro[0] + radio, v.centro[1] + radio];
    r.caja = O.cajaCadDetalle(r.paginaDetalle, d.cad_a_pagina, r.pagina);
    r.mm_por_unidad = d.mm_por_unidad;
    r.girada = { centro: v.centro.slice(), grados: -VV.SIGNO_GIRO * v.giro, recuadro: VV.rect(v) };
    if (!r.caja) r.motivo = "su dibujo está girado en la página: sin ortofoto en el editor";
    return r;
  }

  /** Puntos CAD de una rejilla de n × n en el recuadro de una ventana (para su cobertura). */
  function rejillaCad(c, n) {
    const v = c.ventana;
    const [x0, y0, x1, y1] = VV.rect(v);
    const puntos = [];
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        puntos.push(VV.papelACad(v, detalleVentana(c), x0 + (x1 - x0) * (i + 0.5) / n, y0 + (y1 - y0) * (j + 0.5) / n));
      }
    }
    return puntos;
  }

  const LO = window.EditorLocalizacion;
  const CAMPO_LOCALIZACION = LO ? LO.campoImagen(DEFINICION_ROTULO) : null;

  /** La imagen de localización en su recuadro (entera, centrada, sin deformar), como componer.
   *  Si el plano la tiene pero no está cargada, un recuadro punteado con su nombre. */
  function dibujarLocalizacion() {
    capaLocalizacion.replaceChildren();
    if (!CAMPO_LOCALIZACION) return;
    const valor = R.valor(estado.rotulo, CAMPO_LOCALIZACION.nombre);
    if (!valor) return;
    const panel = window.EditorPanelLocalizacion;
    const img = panel ? panel.imagen() : null;
    if (img) {
      const r = L.rectPapelAPantalla(LO.contener(CAMPO_LOCALIZACION.rect_mm, img.px[0], img.px[1]), ESCALA);
      const n = nodoSvg("image", { x: r.x, y: r.y, width: r.ancho, height: r.alto, preserveAspectRatio: "none",
        class: "imagen-localizacion" }, capaLocalizacion);
      n.setAttribute("href", img.url);
      return;
    }
    const r = L.rectPapelAPantalla(CAMPO_LOCALIZACION.rect_mm, ESCALA);
    nodoSvg("rect", { x: r.x, y: r.y, width: r.ancho, height: r.alto, class: "localizacion-pendiente" }, capaLocalizacion);
    nodoSvg("text", { x: r.x + 4, y: r.y + 14, class: "etiqueta-fijo" }, capaLocalizacion).textContent =
      "Imagen de localización: " + String(valor.archivo).replace(/^sp:/, "").split(/[\\/]/).pop();
  }

  let ultimasCuadriculas = [];

  /** La cuadrícula de coordenadas (cuadricula.py en el PDF): líneas sobre la foto y etiquetas en
   *  la franja de afuera. También donde la foto no cubre. */
  function dibujarCuadricula() {
    capaCuadricula.replaceChildren();
    ultimasCuadriculas = [];
    const o = estado.ortofoto;
    if (!estado.cuadricula.visible || (!o && !soloCuadricula().length)) return;
    const panel = PO();
    const intervalo = estado.cuadricula.intervalo_m || (panel && panel.intervalo ? panel.intervalo() : null) || 50;
    const medir = O.medidorCuadricula(FUENTE_ROTULO);
    const altura = O.alturaCuadricula(FUENTE_ROTULO);
    const rosa = rosaParaLogica();
    const fijos = DATOS.zonas.filter((z) => !z.editable).map((z) => z.rect_mm)
      .concat(rosa && rosa.visible ? [rosa.rect] : [])
      .concat((etiquetasActuales.textos || []).map((x) => x.celda_mm).filter(Boolean));
    const C = O.CUADRICULA;
    // Las de la ortofoto y, sin foto, las de los detalles con «Cuadrícula» (como componer).
    for (const r of (o ? cajasOrtofoto() : []).concat(cajasDe(soloCuadricula(), false))) {
      if (!r.caja) continue;
      const otras = estado.colocaciones.filter((c) => c.id !== r.id).map(paginaDe);
      const k = r.mm_por_unidad / 1000;
      const g = r.girada ? cuadriculaGirada(r, k, intervalo, fijos.concat(otras), medir, altura)
        : O.cuadricula(r.pagina, r.caja.map((v) => v * k), intervalo, fijos.concat(otras),
          DATOS.marco_mm || null, medir, altura);
      g.id = r.id;
      g.intervalo_m = intervalo;
      ultimasCuadriculas.push(g);
      for (const [x0, y0, x1, y1] of g.lineas) {
        const a = L.papelAPantalla(x0, y0, ESCALA);
        const b = L.papelAPantalla(x1, y1, ESCALA);
        nodoSvg("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y, stroke: C.color,
          "stroke-width": C.grosor_mm * ESCALA.pxPorMmX, class: "linea-cuadricula" }, capaCuadricula);
      }
      for (const et of g.etiquetas) {
        const p = L.papelAPantalla(et.base[0], et.base[1], ESCALA);
        const n = nodoSvg("text", { x: p.x, y: p.y, class: "etiqueta-cuadricula", "data-eje": et.eje,
          "font-size": C.em_mm * ESCALA.pxPorMmY,
          transform: et.giro ? "rotate(-90 " + p.x + " " + p.y + ")" : "" }, capaCuadricula);
        n.textContent = et.texto;
      }
    }
  }

  /** La cuadrícula de una ventana girada: la caja CAD de las 4 esquinas del recuadro (como componer) y las
   *  líneas llevadas al papel por la ventana (pan y giro). */
  function cuadriculaGirada(r, k, intervalo, obstaculos, medir, altura) {
    const c = estado.colocaciones.find((x) => x.id === r.id);
    const v = c.ventana;
    const [x0, y0, x1, y1] = VV.rect(v);
    const d = detalleVentana(c); // un pendiente con ventana: su detalle virtual
    const cajaM = O.cajaDe([[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map(([x, y]) => VV.papelACad(v, d, x, y)))
      .map((valor) => valor * k);
    const m = d.cad_a_pagina;
    const aPapel = (e, n) => VV.paginaAPapel(v, d, ...VV.cadAPagina(m, e / k, n / k));
    return O.cuadriculaGirada(r.girada.recuadro, aPapel, cajaM, intervalo, obstaculos, DATOS.marco_mm || null, medir, altura);
  }

  /** Qué parte de lo que se ve del detalle tiene foto (0 a 1). Con giro la vista previa cubre un cuadrado más
   *  grande que el recuadro: cuenta el recuadro, con la huella de la foto en el dibujo (sin ella, la de la
   *  vista previa). */
  function coberturaDe(c, r, p) {
    return r.girada && p.foto ? O.fraccionDentro(rejillaCad(c, 24), p.foto) : p.cobertura;
  }

  /** Para el panel de la ortofoto: la cobertura de un detalle, o null si su vista previa no llegó. */
  function coberturaOrtofoto(id) {
    const panel = PO();
    const c = estado.colocaciones.find((x) => x.id === id);
    const r = cajasOrtofoto().find((x) => x.id === id);
    if (!panel || !c || !r || !r.caja) return null;
    const p = panel.previa(r.caja, r.mm_por_unidad, r.id);
    return p.estado === "lista" ? coberturaDe(c, r, p) : null;
  }

  /**
   * El aviso de cobertura de la ortofoto de un detalle con «Usar ortofoto» (null si la foto lo
   * cubre entero, si no la usa o si su vista previa no llegó todavía).
   */
  function avisoOrtofoto(c) {
    const panel = PO();
    if (!estado.ortofoto || !panel || c.ortofoto !== true) return null;
    const r = cajasOrtofoto().find((x) => x.id === c.id);
    if (!r || !r.caja) return null;
    const p = panel.previa(r.caja, r.mm_por_unidad, r.id);
    if (p.estado !== "lista") return null;
    return O.avisoCobertura(coberturaDe(c, r, p), r.caja, p.foto || null, r.mm_por_unidad);
  }

  /** Sobre la página del detalle, en el centro: el aviso corto, en ámbar (visible aunque no haya foto). */
  function pintarAvisoOrtofoto(g, c, pagina) {
    const a = avisoOrtofoto(c);
    if (!a) return;
    const r = L.rectPapelAPantalla(pagina, ESCALA);
    const marco = nodoSvg("rect", { class: "aviso-ortofoto-marco " + a.nivel, x: r.x, y: r.y, width: r.ancho,
      height: r.alto }, g);
    nodoSvg("title", {}, marco).textContent = a.largo;
    // Grande y en el centro de la página (proporcional al detalle): que se lea sin acercarse.
    const letra = Math.max(9, Math.min(r.ancho / 20, r.alto / 6, 32));
    const t = nodoSvg("text", { class: "aviso-ortofoto-hoja " + a.nivel, x: r.x + r.ancho / 2,
      y: r.y + r.alto / 2, "text-anchor": "middle", "dominant-baseline": "middle", "font-size": letra }, g);
    t.textContent = a.corto;
    nodoSvg("title", {}, t).textContent = a.largo;
  }

  /** Lo que muestra el recuadro de una ventana: {nivel, texto} o null si todo está en el paquete. */
  function avisoVentana(c) {
    const k = VV.cobertura(c.ventana, c.detalle);
    if (!k.toca) {
      return { nivel: "muy_fuerte", texto: "el recuadro de su ventana no muestra nada del dibujo: componer no lo " +
        "acepta. Mueva el dibujo dentro (Ctrl + arrastrar) o cambie el centro CAD.",
      corto: "su recuadro está vacío. Mueva el dibujo dentro, con Ctrl + arrastrar (no deja componer)." };
    }
    if (!k.completa) {
      return { nivel: "fuerte", texto: "la ventana pide dibujo que no está en el paquete: esa parte del recuadro " +
        "saldrá en blanco. Ajuste el pan, el giro o el recuadro, o vuelva a exportar el bloque con más área.",
      corto: "parte del recuadro saldrá en blanco. Ajústelo o exporte con más área." };
    }
    return null;
  }

  /** Advertencias de las ventanas: lo que no muestran y lo que componer todavía no acepta. */
  function advertenciasVentanas() {
    const lista = [];
    for (const c of estado.colocaciones.filter(conVentana)) {
      const a = avisoVentana(c);
      if (a) lista.push({ nivel: a.nivel, ids: [c.id], texto: "'" + c.id + "': " + a.texto, corto: "'" + c.id + "': " + a.corto });
    }
    if (extendidaPedida() && girada(marcados()[0])) {
      const c = marcados()[0];
      lista.push({ nivel: "aviso", ids: [c.id], texto: "«Extender a todo el layout» no se puede con una ventana " +
        "girada: la ortofoto de '" + c.id + "' queda dentro de su recuadro.",
      corto: "'" + c.id + "' está girado: no se puede «Extender a todo el layout»." });
    }
    return lista;
  }

  /** Advertencias: un detalle con «Usar ortofoto» que la foto no cubre (o cubre en parte). */
  function advertenciasOrtofoto() {
    const lista = [];
    for (const c of estado.colocaciones) {
      const a = avisoOrtofoto(c);
      if (a) lista.push({ nivel: a.nivel, ids: [c.id], texto: "'" + c.id + "': " + a.largo,
        corto: "'" + c.id + "': " + a.lista });
    }
    return lista;
  }

  function dibujarOrtofoto() {
    capaOrtofoto.replaceChildren();
    const panel = PO();
    if (!estado.ortofoto || !panel) return;
    capaOrtofoto.setAttribute("opacity", String(estado.ortofoto.opacidad));
    for (const r of cajasOrtofoto()) {
      if (!r.caja) continue;
      const p = panel.previa(r.caja, r.mm_por_unidad, r.id);
      if (p.estado !== "lista" || !p.url || !(p.cobertura > 0)) continue; // sin foto: nada
      if (r.girada) {
        ponerFotoGirada(r, p.url);
        continue;
      }
      const pantalla = L.rectPapelAPantalla(r.pagina, ESCALA);
      const imagen = nodoSvg("image", { x: pantalla.x, y: pantalla.y, width: pantalla.ancho, height: pantalla.alto,
        preserveAspectRatio: "none", class: "ortofoto", "data-id": r.id }, capaOrtofoto);
      imagen.setAttribute("href", p.url);
    }
  }

  /** La foto de una ventana girada: el cuadrado sin girar, girado como el dibujo (dibujarVentana) y
   *  recortado al recuadro (un <svg> anidado corta lo que sale de su caja). */
  function ponerFotoGirada(r, url) {
    const caja = L.rectPapelAPantalla(r.girada.recuadro, ESCALA);
    const centro = L.papelAPantalla(r.girada.centro[0], r.girada.centro[1], ESCALA);
    const cuadro = L.rectPapelAPantalla(r.pagina, ESCALA);
    const recorte = nodoSvg("svg", { x: caja.x, y: caja.y, width: caja.ancho, height: caja.alto, class: "recorte-ortofoto" },
      capaOrtofoto);
    const g = nodoSvg("g", { transform: "rotate(" + r.girada.grados + " " + (centro.x - caja.x) + " " + (centro.y - caja.y) + ")" },
      recorte);
    const imagen = nodoSvg("image", { x: cuadro.x - caja.x, y: cuadro.y - caja.y, width: cuadro.ancho, height: cuadro.alto,
      preserveAspectRatio: "none", class: "ortofoto", "data-id": r.id }, g);
    imagen.setAttribute("href", url);
  }

  /** Un elemento de la pila: ¿es una tabla? */
  const esTabla = (x) => estado.tablas.includes(x);

  /** Los detalles y las tablas de la hoja, de abajo hacia arriba: [{tipo, objeto}]. Pone la pila al día. */
  function pilaDeLaHoja() {
    const ausentes = ((estado.hojas && estado.hojas[estado.activa].ausentes) || []).map((a) => a.item.id);
    const enPila = new Set(estado.orden.filter((e) => e.tipo === PL.DETALLE).map((e) => e.id));
    estado.orden = PL.completar(estado.orden, estado.colocaciones.map((c) => c.id)
      .concat(ausentes.filter((id) => enPila.has(id))), estado.tablas.map((t) => t.id)); // los sin paquete, en su lugar
    return PL.elementos(estado.orden, estado.colocaciones, estado.tablas);
  }

  /** El blanco de «Extender» debajo de un detalle sin ortofoto: no tapa las tablas ni los detalles de abajo. */
  function pintarFondo(c, pagina) {
    if (extendida() && c.ortofoto !== true) rectSvg(nodoSvg("rect", { class: "fondo-blanco" }, capaFondos), pagina);
  }

  /** La pila entera: detalles, bloques y tablas, de abajo hacia arriba. */
  function dibujarPila(niveles) {
    capaFondos.replaceChildren();
    capaDetalles.replaceChildren();
    for (const { tipo, objeto } of pilaDeLaHoja()) {
      if (tipo === PL.TABLA) dibujarTabla(objeto, niveles);
      else dibujarDetalle(objeto, niveles);
    }
  }

  function dibujarDetalle(c, niveles) {
    const clases = ["detalle"];
    if (niveles.has(c.id)) clases.push(niveles.get(c.id));
    if (c.id === estado.seleccion) clases.push("sel");
    if (esBloque(c)) {
      dibujarBloque(c, clases);
      return;
    }
    if (conVentana(c)) {
      dibujarVentana(c, clases);
      return;
    }
    const g = nodoSvg("g", { class: clases.join(" "), "data-id": c.id }, capaDetalles);
    const pagina = paginaDe(c); // lo que se ve: el dibujo y el margen
    const r = L.rectPapelAPantalla(pagina, ESCALA);
    pintarFondo(c, pagina);
    // La miniatura es de la página entera: se pone en su sitio y se recorta a lo que se ve
    // (un <svg> anidado corta lo que sale de su caja), como el clip de componer.
    const entera = L.rectPapelAPantalla(L.paginaEnPapel(c.detalle, c.pos), ESCALA);
    const ventana = nodoSvg("svg", { x: r.x, y: r.y, width: r.ancho, height: r.alto, class: "recorte-detalle" }, g);
    const imagen = nodoSvg("image", { x: entera.x - r.x, y: entera.y - r.y, width: entera.ancho, height: entera.alto,
      preserveAspectRatio: "none" }, ventana);
    imagen.setAttribute("href", c.detalle.miniatura.data_url);
    rectSvg(nodoSvg("rect", { class: "pagina" }, g), pagina);
    rectSvg(nodoSvg("rect", { class: "dibujo" }, g), L.dibujoEnPapel(c.detalle, c.pos));
    const etiqueta = nodoSvg("text", { class: "etiqueta", x: r.x + 3, y: r.y + 11 }, g);
    etiqueta.textContent = c.id;
    pintarAvisoOrtofoto(g, c, pagina);
    g.addEventListener("pointerdown", (ev) => empezarArrastre(ev, c));
    if (c.id === estado.seleccion && puedeVentana(c)) dibujarManija(g, c);
  }

  const TIRADOR_PX = 12;

  /**
   * Un detalle con ventana: la miniatura (página entera del paquete) puesta con el pan, girada alrededor
   * del centro del recuadro y recortada a él (un <svg> anidado corta lo que sale de su caja). El
   * recuadro no gira. Seleccionado: el contorno de la página girada (lo que trae el paquete) y la manija.
   */
  function dibujarVentana(c, clases) {
    const v = c.ventana;
    const g = nodoSvg("g", { class: clases.concat("con-ventana").join(" "), "data-id": c.id }, capaDetalles);
    const recuadro = VV.rect(v);
    const r = L.rectPapelAPantalla(recuadro, ESCALA);
    const entera = L.rectPapelAPantalla(L.paginaEnPapel(c.detalle, c.pos), ESCALA);
    const centro = L.papelAPantalla(v.centro[0], v.centro[1], ESCALA);
    const caja = nodoSvg("svg", { x: r.x, y: r.y, width: r.ancho, height: r.alto, class: "recorte-detalle" }, g);
    pintarFondo(c, recuadro);
    // En la pantalla la Y va hacia abajo: un giro antihorario en el papel es negativo en el SVG.
    const grados = -VV.SIGNO_GIRO * v.giro;
    const girado = nodoSvg("g", { transform: "rotate(" + grados + " " + (centro.x - r.x) + " " + (centro.y - r.y) + ")" }, caja);
    const imagen = nodoSvg("image", { x: entera.x - r.x, y: entera.y - r.y, width: entera.ancho, height: entera.alto,
      preserveAspectRatio: "none" }, girado);
    imagen.setAttribute("href", c.detalle.miniatura.data_url);
    rectSvg(nodoSvg("rect", { class: "pagina" }, g), recuadro);
    const etiqueta = nodoSvg("text", { class: "etiqueta", x: r.x + 3, y: r.y + 11 }, g);
    etiqueta.textContent = c.id + (VV.girada(v) ? " · " + textoGiro(v.giro) + "°" : "");
    pintarAvisoOrtofoto(g, c, recuadro);
    g.addEventListener("pointerdown", (ev) => empezarArrastre(ev, c));
    if (c.id !== estado.seleccion) return;
    const puntos = VV.esquinasPagina(v, c.detalle).map(([x, y]) => L.papelAPantalla(x, y, ESCALA))
      .map((q) => q.x + "," + q.y).join(" ");
    nodoSvg("polygon", { points: puntos, class: "pagina-girada" }, g);
    dibujarManija(g, c);
  }

  /** La manija redonda para girar el dibujo: fuera del recuadro, arriba, girada con el dibujo. */
  function dibujarManija(g, c) {
    const v = ventanaDe(c);
    if (!v) return; // un pendiente cuyo DXF todavía no está abierto
    const centro = L.papelAPantalla(v.centro[0], v.centro[1], ESCALA);
    const m = VV.posicionManija(v, 2.5 * TIRADOR_PX / ESCALA.pxPorMmY);
    const pm = L.papelAPantalla(m[0], m[1], ESCALA);
    nodoSvg("line", { x1: centro.x, y1: centro.y, x2: pm.x, y2: pm.y, class: "manija-giro-linea" }, g);
    const manija = nodoSvg("circle", { cx: pm.x, cy: pm.y, r: TIRADOR_PX * 0.6, class: "manija-giro" }, g);
    nodoSvg("title", {}, manija).textContent = "Arrastre para girar el dibujo dentro del recuadro (Shift: de 5 en 5°). " +
      "Giro: " + textoGiro(v.giro) + "°";
    manija.addEventListener("pointerdown", (ev) => empezarGiro(ev, c));
  }

  const textoGiro = (g) => String(Math.round(g * 10000) / 10000).replace(".", ",");

  // ---------------------------------------------------------------------------------------
  // Tablas de Excel (T3): su caja, la vista previa encima (la dibuja el servidor igual que
  // componer) y, si está seleccionada, el tirador de la esquina para cambiar su tamaño.
  // ---------------------------------------------------------------------------------------

  const tablaSeleccionada = () => estado.tablas.find((t) => t.id === estado.seleccion) || null;

  // ---------------------------------------------------------------------------------------
  // Rosas de 8 puntas (R3): sueltas o de un detalle (giran con la ventana de su detalle, más su
  // ajuste). Vector, como en componer: un trazo (líneas y arcos) y un relleno (triángulos y letras).
  // ---------------------------------------------------------------------------------------

  const rosa8Seleccionada = () => estado.rosas.find((r) => r.uid === estado.seleccion) || null;

  /** {id del detalle: giro de su ventana} de la hoja activa. */
  function girosVentanas() {
    const giros = {};
    // También los pendientes con ventana (versión 11): su rosa gira con ellos antes de exportarlos.
    for (const c of estado.colocaciones) if (c.ventana) giros[c.id] = c.ventana.giro;
    return giros;
  }

  function dibujarRosas(niveles) {
    capaRosas.replaceChildren();
    if (!GEO_ROSA) return;
    const rutas = RS.rutasSvg(GEO_ROSA);
    const giros = girosVentanas();
    const aPantalla = (x, y) => {
      const q = L.papelAPantalla(x, y, ESCALA);
      return [q.x, q.y];
    };
    estado.rosas.forEach((r, i) => {
      const clases = ["detalle", "rosa8"];
      if (niveles.has(r.uid)) clases.push(niveles.get(r.uid));
      if (r.uid === estado.seleccion) clases.push("sel");
      const g = nodoSvg("g", { class: clases.join(" "), "data-id": r.uid }, capaRosas);
      const caja = RS.caja(r, GEO_ROSA, giros);
      rectSvg(nodoSvg("rect", { class: "pagina caja-rosa8" }, g), caja);
      const dibujo = nodoSvg("g", { transform: RS.transformSvg(r, GEO_ROSA, giros, aPantalla, ESCALA.pxPorMmX) }, g);
      nodoSvg("path", { d: rutas.trazo, class: "trazo-rosa8", "vector-effect": "non-scaling-stroke",
        "stroke-width": Math.max(0.5, GEO_ROSA.grosor_mm * ESCALA.pxPorMmX) }, dibujo);
      nodoSvg("path", { d: rutas.relleno, class: "relleno-rosa8" }, dibujo);
      const q = L.rectPapelAPantalla(caja, ESCALA);
      nodoSvg("text", { class: "etiqueta", x: q.x, y: q.y - 4 }, g).textContent = RS.nombre(r, i);
      g.addEventListener("pointerdown", (ev) => empezarArrastreRosa8(ev, r));
    });
  }

  function empezarArrastreRosa8(ev, r) {
    if (ev.button !== 0) return;
    ev.stopPropagation();
    const p = puntoPapel(ev);
    if (estado.seleccion !== r.uid) seleccionar(r.uid);
    arrastre = { rosa8: r, dx: p.x - r.centro[0], dy: p.y - r.centro[1] };
    svg.setPointerCapture(ev.pointerId);
  }

  /** Cambia una rosa (`cambios`: centro, diametro, giro, detalle, ajuste) y repinta. */
  function cambiarRosa8(r, cambios) {
    if (cambios.centro) cambios.centro = [Math.round(cambios.centro[0] * 100) / 100, Math.round(cambios.centro[1] * 100) / 100];
    Object.assign(r, cambios);
    marcarCambios();
    actualizar();
  }

  function quitarRosa8(r) {
    estado.rosas = estado.rosas.filter((x) => x !== r);
    estado.seleccion = null;
    marcarCambios();
    actualizar();
  }

  /** Pone una rosa: suelta, en el centro del área; de un detalle, junto a su recuadro (arriba a la
   *  derecha) y siempre entera dentro del área. */
  function agregarRosa8(c) {
    if (!GEO_ROSA) {
      mensaje("El formato no trae la geometría de la rosa de 8 puntas (clave «rosa_detalle»).", "error");
      return null;
    }
    const r = { uid: RS.nuevoUid(), centro: [(ZONA[0] + ZONA[2]) / 2, (ZONA[1] + ZONA[3]) / 2], diametro: null, giro: 0,
      detalle: c ? c.id : null, ajuste: 0 };
    if (c) {
      const caja = RS.caja(r, GEO_ROSA, girosVentanas());
      const lado = Math.max(caja[2] - caja[0], caja[3] - caja[1]);
      const p = paginaDe(c);
      r.centro = [p[2] + lado / 2 + 5, p[3] - lado / 2];
    }
    r.centro = RS.centroLimitado(r, GEO_ROSA, girosVentanas(), r.centro, ZONA);
    estado.rosas.push(r);
    seccionRosas.abrir();
    estado.seleccion = r.uid;
    marcarCambios();
    actualizar();
    mensaje(RS.nombre(r, estado.rosas.length - 1) + " en la hoja" + (c ? ": gira con la ventana de «" + c.id + "»" : "") +
      ". Muévala con el ratón o las flechas; + y − cambian su tamaño.", "ok");
    return r.uid;
  }

  /** Al mover el recuadro de `c` (no su dibujo): sus rosas se corren lo mismo, `d` en mm. */
  function llevarRosas(c, d) {
    RS.llevarConDetalle(estado.rosas, c.id, d, GEO_ROSA, girosVentanas(), ZONA);
  }

  /** Al quitar un detalle: sus rosas quedan sueltas, con el giro que tenían. */
  function soltarRosasDe(id) {
    const giros = girosVentanas();
    let n = 0;
    for (const r of estado.rosas) {
      if (r.detalle !== id) continue;
      r.giro = Math.round(RS.giroDe(r, giros) * 10000) / 10000;
      r.detalle = null;
      r.ajuste = 0;
      n += 1;
    }
    return n;
  }

  function campoNumeroRosa8(etiqueta, valor, id, alCambiar, titulo) {
    const f = nodo("div", { class: "fila" });
    const input = nodo("input", { type: "text", inputmode: "decimal", id, value: valor });
    if (titulo) input.title = titulo;
    input.addEventListener("change", () => {
      const v = VV.leerNumero(input.value);
      if (v === null || !alCambiar(v)) pintarPropiedades();
    });
    f.append(nodo("label", { for: id }, etiqueta), input);
    return f;
  }

  function pintarPropiedadesRosa8(r) {
    const i = estado.rosas.indexOf(r);
    const giros = girosVentanas();
    const filas = [];
    // De qué detalle es (o suelta): al cambiarlo, el giro que se ve no cambia.
    const f = nodo("div", { class: "fila" });
    const lista = nodo("select", { id: "detalle-rosa8" });
    lista.appendChild(nodo("option", { value: "" }, "(suelta)"));
    const ids = estado.colocaciones.map((c) => c.id);
    if (r.detalle && !ids.includes(r.detalle)) ids.push(r.detalle);
    for (const id of ids) lista.appendChild(nodo("option", { value: id }, id));
    lista.value = r.detalle || "";
    lista.title = "Una rosa de un detalle gira con la ventana de ese detalle (más su ajuste).";
    lista.addEventListener("change", () => {
      const actual = RS.giroDe(r, giros);
      const detalle = lista.value || null;
      const base = detalle && typeof giros[detalle] === "number" ? giros[detalle] : 0;
      const n4 = (v) => Math.round(v * 10000) / 10000;
      cambiarRosa8(r, detalle ? { detalle, ajuste: n4(actual - base), giro: 0 } : { detalle: null, giro: n4(actual), ajuste: 0 });
    });
    f.append(nodo("label", { for: "detalle-rosa8" }, "Detalle"), lista);
    filas.push(f);
    for (const [etiqueta, k] of [["Centro X (mm)", 0], ["Centro Y (mm)", 1]]) {
      filas.push(campoNumeroRosa8(etiqueta, mm(r.centro[k]), "centro-rosa8-" + k, (v) => {
        const centro = r.centro.slice();
        centro[k] = v;
        cambiarRosa8(r, { centro });
        return true;
      }));
    }
    filas.push(campoNumeroRosa8("Diámetro (mm)", mm(RS.diametroDe(r, GEO_ROSA)), "diametro-rosa8", (v) => {
      if (!(v >= RS.DIAMETRO_MINIMO_MM && v <= RS.DIAMETRO_MAXIMO_MM)) {
        mensaje("El diámetro va de " + RS.DIAMETRO_MINIMO_MM + " a " + RS.DIAMETRO_MAXIMO_MM + " mm.", "error");
        return false;
      }
      cambiarRosa8(r, { diametro: Math.round(v * 100) / 100 });
      return true;
    }, "De punta a punta de la estrella (sin las letras). Por defecto " + mm(GEO_ROSA.diametro_por_defecto_mm) +
      " mm: toda la rosa, con las letras, en unos 39 × 39 mm."));
    const enRango = (v) => {
      if (Math.abs(v) <= RS.GIRO_MAXIMO) return true;
      mensaje("El giro va de " + -RS.GIRO_MAXIMO + " a " + RS.GIRO_MAXIMO + "°.", "error");
      return false;
    };
    if (r.detalle) {
      filas.push(campoNumeroRosa8("Ajuste (°)", textoGiro(r.ajuste), "ajuste-rosa8", (v) => {
        if (!enRango(v)) return false;
        cambiarRosa8(r, { ajuste: Math.round(v * 10000) / 10000 });
        return true;
      }, "Lo que gira la rosa además de la ventana de su detalle (positivo: antihorario)."));
      const base = typeof giros[r.detalle] === "number" ? giros[r.detalle] : 0;
      filas.push(nodo("div", { class: "medida" }, "Giro en la hoja: " + textoGiro(RS.giroDe(r, giros)) + "° = ventana de «" +
        r.detalle + "» " + textoGiro(base) + "° + ajuste " + textoGiro(r.ajuste) + "°. Si gira la ventana, la rosa gira con ella."));
    } else {
      filas.push(campoNumeroRosa8("Giro (°)", textoGiro(r.giro), "giro-rosa8", (v) => {
        if (!enRango(v)) return false;
        cambiarRosa8(r, { giro: Math.round(v * 10000) / 10000 });
        return true;
      }, "Cuánto gira la rosa (positivo: antihorario). 0° = el norte hacia arriba de la hoja."));
    }
    const c = RS.caja(r, GEO_ROSA, giros);
    filas.push(nodo("div", { class: "medida" }, "Ocupa " + mm(c[2] - c[0]) + " × " + mm(c[3] - c[1]) + " mm con las letras."));
    filas.push(filaBotones([
      ["Tamaño por defecto", () => cambiarRosa8(r, { diametro: null })],
      [r.detalle ? "Ajuste 0°" : "Giro 0°", () => cambiarRosa8(r, r.detalle ? { ajuste: 0 } : { giro: 0 })]]));
    filas.push(nodo("div", { class: "medida" }, "Flechas: mover (Shift: ×10) · + y −: tamaño · Supr: quitar."));
    pintarGrupos(r, r.uid, [nodo("div", { class: "nombre" }, RS.nombre(r, i) + " · rosa de 8 puntas"), filaBotones([
      ["Que entre en el área", () => cambiarRosa8(r, { centro: RS.centroLimitado(r, GEO_ROSA, giros, r.centro, ZONA) })],
      ["Quitar", () => quitarRosa8(r)]])], { posicion: filas });
  }

  function dibujarTabla(t, niveles) {
    const clases = ["detalle", "tabla"];
    if (niveles.has(t.id)) clases.push(niveles.get(t.id));
    if (t.id === estado.seleccion) clases.push("sel");
    const g = nodoSvg("g", { class: clases.join(" "), "data-id": t.id }, capaDetalles);
    const caja = T.rect(t);
    const r = L.rectPapelAPantalla(caja, ESCALA);
    if (t.info && t.info.src) {
      const imagen = nodoSvg("image", { x: r.x, y: r.y, width: r.ancho, height: r.alto, preserveAspectRatio: "none",
        class: "previa-tabla" }, g);
      imagen.setAttribute("href", t.info.src);
    } else {
      rectSvg(nodoSvg("rect", { class: "fondo-tabla" }, g), caja);
    }
    rectSvg(nodoSvg("rect", { class: "pagina" }, g), caja);
    const s = T.escala(t);
    nodoSvg("text", { class: "etiqueta", x: r.x + 3, y: r.y - 4 }, g).textContent = t.id + " · tabla" +
      (s ? " al " + Math.round(s * 100) + " %" : "");
    const estadoTexto = t.info && t.info.error ? "No se pudo leer: " + t.info.error
      : !t.info ? (PT() && PT().disponible ? "Leyendo la tabla…" : "Sin vista previa (abra el editor con «Abrir editor.bat»).") : "";
    if (estadoTexto) nodoSvg("text", { class: "estado-bloque", x: r.x + 3, y: r.y + 14 }, g).textContent = estadoTexto;
    const deExcel = T.textoExcel(t.info); // debajo: la tabla ya se ve
    if (deExcel) nodoSvg("text", { class: "estado-bloque", x: r.x + 3, y: r.y + r.alto + 11 }, g).textContent = deExcel;
    g.addEventListener("pointerdown", (ev) => empezarArrastre(ev, t));
    if (t.id === estado.seleccion) {
      const tir = nodoSvg("rect", { class: "tirador", x: r.x + r.ancho - TIRADOR_PX / 2, y: r.y - TIRADOR_PX / 2,
        width: TIRADOR_PX, height: TIRADOR_PX }, g);
      nodoSvg("title", {}, tir).textContent = "Arrastre para agrandar o achicar la tabla (el centro no se mueve)";
      tir.addEventListener("pointerdown", (ev) => {
        if (ev.button !== 0) return;
        ev.stopPropagation();
        arrastre = { tabla: t, tirador: true };
        svg.setPointerCapture(ev.pointerId);
      });
    }
  }

  /** Empieza a arrastrar una tabla (desde empezarArrastre). */
  function tomarTabla(ev, t) {
    const p = puntoPapel(ev);
    if (estado.seleccion !== t.id) seleccionar(t.id);
    arrastre = { tabla: t, dx: p.x - t.centro[0], dy: p.y - t.centro[1] };
    svg.setPointerCapture(ev.pointerId);
  }

  function moverTabla(t, centro) {
    t.centro = [Math.round(centro[0] * 100) / 100, Math.round(centro[1] * 100) / 100];
    marcarCambios();
    actualizar();
  }

  function cambiarAnchoTabla(t, ancho) {
    if (!(ancho >= T.ANCHO_MIN_MM)) return;
    t.ancho = Math.round(ancho * 100) / 100;
    marcarCambios();
    actualizar();
  }

  function quitarTabla(t) {
    estado.tablas = estado.tablas.filter((x) => x !== t);
    estado.seleccion = null;
    marcarCambios();
    actualizar();
  }

  /** «Poner en la hoja» del cuadro «Agregar tabla»: centrada en el área de dibujo y, si no cabe a
   *  su tamaño, achicada para que entre. */
  function agregarTabla(d) {
    const usados = estado.colocaciones.map((c) => c.id).concat(estado.tablas.map((t) => t.id));
    const t = { id: T.idLibre(d.info.nombre, usados), archivo: d.archivo, hoja: d.hoja || null, rango: d.rango || null,
      sha256: d.info.sha256, centro: [(ZONA[0] + ZONA[2]) / 2, (ZONA[1] + ZONA[3]) / 2],
      ancho: T.anchoInicial(d.info.natural_mm, ZONA), alto: null, info: d.info };
    T.ponerSp(t, d.info); // de SharePoint (F5, R1b): biblioteca, id, quickXor… para el plano versión 12
    t.centro = T.centroLimitado(t, t.centro, ZONA);
    estado.tablas.push(t);
    estado.seleccion = t.id;
    marcarCambios();
    actualizar();
    const s = T.escala(t);
    mensaje("Tabla «" + t.id + "» en la hoja" + (s < 0.999 ? ", achicada al " + Math.round(s * 100) + " % para que entre" : "") +
      ". Muévala con el ratón o las flechas; el tirador de la esquina la agranda o achica.", "ok");
    return t.id;
  }

  /** «Cambiar rango…»: la misma tabla con otra hoja o rango. Conserva la escala (el % del Excel) y
   *  el centro; si así ya no entra en el área, la corre hacia dentro. */
  function cambiarRangoTabla(id, d) {
    const t = estado.tablas.find((x) => x.id === id);
    if (!t) return;
    const s = T.escala(t) || 1;
    t.archivo = d.archivo;
    t.hoja = d.hoja || null;
    t.rango = d.rango || null;
    t.sha256 = d.info.sha256;
    t.info = d.info;
    T.ponerSp(t, d.info);
    t.ancho = Math.max(T.ANCHO_MIN_MM, Math.round(d.info.natural_mm[0] * s * 100) / 100);
    t.centro = T.centroLimitado(t, t.centro, ZONA);
    estado.seleccion = t.id;
    marcarCambios();
    actualizar();
    mensaje("Tabla «" + t.id + "»: rango " + d.info.rango + (t.rango ? "" : " (automático)") + ", al " + Math.round(s * 100) + " % del Excel.", "ok");
  }

  function pintarPropiedadesTabla(t) {
    const arriba = [nodo("div", { class: "nombre" }, t.id + " · tabla de Excel")];
    const escala = [];
    const filas = [];
    arriba.push(nodo("div", { class: "medida archivo-tabla" }, t.archivo.split("/").pop() + (t.info && t.info.hoja ? " · hoja «" +
      t.info.hoja + "»" : "") + (t.info && t.info.rango ? " · " + t.info.rango : "")));
    const ancho = nodo("input", { type: "text", inputmode: "decimal", id: "ancho-tabla", value: mm(t.ancho) });
    ancho.addEventListener("change", () => {
      const v = parseFloat(ancho.value.replace(",", "."));
      if (isFinite(v)) cambiarAnchoTabla(t, v);
      else pintarPropiedades();
    });
    const fila = nodo("div", { class: "fila" });
    fila.append(nodo("label", {}, "Ancho (mm)"), ancho);
    escala.push(fila);
    const s = T.escala(t);
    const l = T.letra(t);
    escala.push(nodo("div", { class: "medida" }, "Alto " + mm(T.alto(t)) + " mm" + (s ? " · al " + Math.round(s * 100) + " % del Excel" : "") +
      (l ? " · letra más chica " + l.toFixed(2).replace(".", ",") + " mm" : "")));
    for (const [etiqueta, i] of [["Centro X (mm)", 0], ["Centro Y (mm)", 1]]) {
      const f = nodo("div", { class: "fila" });
      const input = nodo("input", { type: "text", inputmode: "decimal", value: mm(t.centro[i]) });
      input.addEventListener("change", () => {
        const v = parseFloat(input.value.replace(",", "."));
        if (!isFinite(v)) return pintarPropiedades();
        const centro = t.centro.slice();
        centro[i] = v;
        moverTabla(t, centro);
      });
      f.append(nodo("label", {}, etiqueta), input);
      filas.push(f);
    }
    escala.push(filaBotones([["Al 100 %", () => t.info && t.info.natural_mm && cambiarAnchoTabla(t, t.info.natural_mm[0])]]));
    escala.push(nodo("div", { class: "medida" }, "Teclas + y −: 10 % más grande o más chica."));
    filas.push(nodo("div", { class: "medida" }, "Flechas: mover · Supr: quitar."));
    // El rango define el tamaño de la tabla: va con sus medidas.
    filas.push(filaBotones([
      ["Cambiar rango…", () => { if (PT() && PT().disponible) PT().abrir(t); else mensaje("Para cambiar el rango, abra el editor con «Abrir editor.bat».", "error"); }],
      ["Volver a leer el Excel", () => { if (PT()) PT().cargarInfo(t); }]]));
    arriba.push(filaBotones([
      ["Centrar", () => moverTabla(t, [(ZONA[0] + ZONA[2]) / 2, (ZONA[1] + ZONA[3]) / 2])],
      ["Que entre en el área", () => {
        if (t.info && t.info.natural_mm) t.ancho = T.anchoInicial(t.info.natural_mm, ZONA);
        moverTabla(t, T.centroLimitado(t, t.centro, ZONA));
      }],
      ["Quitar", () => quitarTabla(t)]]));
    pintarGrupos(t, t.id, arriba, { escala, posicion: filas, orden: [filaOrden(t)] });
  }

  /** Un bloque sin exportar: su caja exacta, la vista previa encima y, si está seleccionado,
   *  el tirador de la esquina superior derecha para cambiar la escala. */
  function dibujarBloque(c, clases) {
    if (c.ventana) {
      dibujarBloqueVentana(c, clases);
      return;
    }
    const e = estadoBloque(c);
    clases.push("bloque");
    if (!e.cabe || !e.dentro) clases.push("no-cabe");
    const g = nodoSvg("g", { class: clases.join(" "), "data-id": c.id }, capaDetalles);
    const pagina = paginaDe(c);
    const r = L.rectPapelAPantalla(pagina, ESCALA);
    pintarFondo(c, pagina);
    const previa = previaDe(c);
    const vista = imagenDeBloque(c, previa);
    if (vista) {
      const k = B.mmPorUnidadCad(vista.previa.mm_por_unidad, c.escala);
      const rect = L.rectPapelAPantalla(B.imagenEnPapel(vista.previa.datos, B.centroCaja(vista.previa.caja_cad),
        vista.centro, k), ESCALA);
      // Un bloque de «Agregar bloque» se ve recortado a su recuadro (como lo recorta la exportación).
      const padre = esDeArchivo(c) ? nodoSvg("svg", { x: r.x, y: r.y, width: r.ancho, height: r.alto, class: "recorte-detalle" }, g) : g;
      const dx = padre === g ? 0 : r.x;
      const dy = padre === g ? 0 : r.y;
      const imagen = nodoSvg("image", { x: rect.x - dx, y: rect.y - dy, width: rect.ancho, height: rect.alto,
        preserveAspectRatio: "none", class: "previa-bloque" + (vista.vieja ? " vieja" : "") }, padre);
      imagen.setAttribute("href", vista.previa.url);
    }
    rectSvg(nodoSvg("rect", { class: "pagina" }, g), pagina);
    rectSvg(nodoSvg("rect", { class: "dibujo" }, g), dibujoDe(c));
    nodoSvg("text", { class: "etiqueta", x: r.x + 3, y: r.y + 11 }, g).textContent =
      c.id + " · " + B.textoEscala(c.escala) + (esDeArchivo(c) ? " · bloque (sin exportar)" : esZona(c) ? " · zona borrador (sin exportar)" : " · vista previa (sin exportar)");
    if (esZona(c)) g.classList.add("zona-borrador");
    const estadoTexto = !e.cabe ? "no cabe: sobran " + mm1(e.exceso[0]) + " × " + mm1(e.exceso[1]) + " mm" +
      (sugeridaDe(c) ? "; sugerida " + B.textoEscala(sugeridaDe(c)) : "")
      : !e.dentro ? "se sale del área de dibujo"
        : previa.estado === "pidiendo" ? "Pidiendo vista previa…"
          : previa.estado === "lista" ? "" : previa.mensaje || "";
    if (estadoTexto) {
      nodoSvg("text", { class: "estado-bloque", x: r.x + 3, y: r.y + r.alto - 4 }, g).textContent = estadoTexto;
    } else {
      pintarAvisoOrtofoto(g, c, pagina);
    }
    g.addEventListener("pointerdown", (ev) => empezarArrastre(ev, c));
    if (c.id === estado.seleccion && ajuste && ajuste.id === c.id) {
      g.classList.add("ajustando");
      for (const q of RC.puntos(pagina)) {
        const pp = L.rectPapelAPantalla([q.x, q.y, q.x, q.y], ESCALA);
        const t = nodoSvg("rect", { class: "tirador recuadro", "data-tirador": q.t, x: pp.x - TIRADOR_PX / 2, y: pp.y - TIRADOR_PX / 2,
          width: TIRADOR_PX, height: TIRADOR_PX, style: "cursor: " + q.cursor }, g);
        nodoSvg("title", {}, t).textContent = "Arrastre para ver más o menos del dibujo (la escala no cambia); " +
          "doble clic: ese lado hasta el borde del área de dibujo";
        t.addEventListener("pointerdown", (ev) => empezarRecuadro(ev, c, q.t));
      }
    } else if (c.id === estado.seleccion) {
      const t = nodoSvg("rect", { class: "tirador", x: r.x + r.ancho - TIRADOR_PX / 2, y: r.y - TIRADOR_PX / 2,
        width: TIRADOR_PX, height: TIRADOR_PX }, g);
      nodoSvg("title", {}, t).textContent = "Arrastre para cambiar la escala (el centro no se mueve)";
      t.addEventListener("pointerdown", (ev) => empezarTirador(ev, c));
      if (pendienteGirable(c)) dibujarManija(g, c); // girarlo lo vuelve ventana (versión 11)
    }
  }

  /**
   * Un pendiente con ventana (versión 11): la vista previa del bloque completo puesta con el pan, girada
   * alrededor del centro del recuadro y recortada a él, como dibujarVentana. Seleccionado: el contorno
   * del bloque completo (girado) y la manija, o los 8 tiradores del recuadro con «Ajustar recuadro».
   */
  function dibujarBloqueVentana(c, clases) {
    const v = c.ventana;
    const e = estadoBloque(c);
    clases.push("bloque", "zona-borrador", "con-ventana");
    if (!e.cabe || !e.dentro) clases.push("no-cabe");
    const g = nodoSvg("g", { class: clases.join(" "), "data-id": c.id }, capaDetalles);
    const recuadro = VV.rect(v);
    const r = L.rectPapelAPantalla(recuadro, ESCALA);
    pintarFondo(c, recuadro);
    const previa = previaDe(c);
    const vista = imagenDeBloque(c, previa);
    if (vista) {
      // La imagen sin girar: el centro de su caja CAD cae donde lo pone el pan; después se gira.
      const k = B.mmPorUnidadCad(vista.previa.mm_por_unidad, c.escala);
      const cc = B.centroCaja(vista.previa.caja_cad);
      const centro = [v.centro[0] + k * (cc[0] - v.centro_cad[0]), v.centro[1] + k * (cc[1] - v.centro_cad[1])];
      const rect = L.rectPapelAPantalla(B.imagenEnPapel(vista.previa.datos, cc, centro, k), ESCALA);
      const pc = L.papelAPantalla(v.centro[0], v.centro[1], ESCALA);
      const caja = nodoSvg("svg", { x: r.x, y: r.y, width: r.ancho, height: r.alto, class: "recorte-detalle" }, g);
      const girado = nodoSvg("g", { transform: "rotate(" + (-VV.SIGNO_GIRO * v.giro) + " " + (pc.x - r.x) + " " +
        (pc.y - r.y) + ")" }, caja);
      const imagen = nodoSvg("image", { x: rect.x - r.x, y: rect.y - r.y, width: rect.ancho, height: rect.alto,
        preserveAspectRatio: "none", class: "previa-bloque" + (vista.vieja ? " vieja" : "") }, girado);
      imagen.setAttribute("href", vista.previa.url);
    }
    rectSvg(nodoSvg("rect", { class: "pagina" }, g), recuadro);
    nodoSvg("text", { class: "etiqueta", x: r.x + 3, y: r.y + 11 }, g).textContent = c.id + " · " +
      B.textoEscala(c.escala) + (VV.girada(v) ? " · " + textoGiro(v.giro) + "°" : "") + " · bloque (sin exportar)";
    const estadoTexto = !e.cabe ? "el recuadro no cabe: sobran " + mm1(e.exceso[0]) + " × " + mm1(e.exceso[1]) + " mm"
      : !e.dentro ? "se sale del área de dibujo"
        : previa.estado === "pidiendo" ? "Pidiendo vista previa…" : previa.estado === "lista" ? "" : previa.mensaje || "";
    if (estadoTexto) nodoSvg("text", { class: "estado-bloque", x: r.x + 3, y: r.y + r.alto - 4 }, g).textContent = estadoTexto;
    g.addEventListener("pointerdown", (ev) => empezarArrastre(ev, c));
    if (c.id !== estado.seleccion) return;
    const k = kDe(c);
    if (k) {
      const puntos = VV.esquinasPagina(v, detalleVentana(c)).map(([x, y]) => L.papelAPantalla(x, y, ESCALA))
        .map((q) => q.x + "," + q.y).join(" ");
      nodoSvg("polygon", { points: puntos, class: "pagina-girada" }, g);
    }
    if (ajuste && ajuste.id === c.id) {
      g.classList.add("ajustando");
      for (const q of RC.puntos(recuadro)) {
        const pp = L.rectPapelAPantalla([q.x, q.y, q.x, q.y], ESCALA);
        const t = nodoSvg("rect", { class: "tirador recuadro", "data-tirador": q.t, x: pp.x - TIRADOR_PX / 2, y: pp.y - TIRADOR_PX / 2,
          width: TIRADOR_PX, height: TIRADOR_PX, style: "cursor: " + q.cursor }, g);
        nodoSvg("title", {}, t).textContent = "Arrastre para cambiar el recuadro (el dibujo no se mueve ni gira); " +
          "doble clic: ese lado hasta el borde del área de dibujo";
        t.addEventListener("pointerdown", (ev) => empezarRecuadroVentana(ev, c, q.t));
      }
    } else if (k) {
      dibujarManija(g, c);
    }
  }

  /** Un tirador del recuadro de un pendiente con ventana (doble clic: ese lado hasta el borde). */
  function empezarRecuadroVentana(ev, c, t) {
    if (ev.button !== 0) return;
    ev.stopPropagation();
    const ahora = Date.now();
    const doble = toqueRecuadro && toqueRecuadro.id === c.id && toqueRecuadro.t === t && ahora - toqueRecuadro.tiempo < DOBLE_CLIC_MS;
    toqueRecuadro = doble ? null : { id: c.id, t, tiempo: ahora };
    if (doble) {
      fijarVentana(c, VV.ladoAlBorde(c.ventana, detalleVentana(c), t, ZONA));
      return;
    }
    const p = puntoPapel(ev);
    arrastre = { c, recuadroVentana: t, inicio: [p.x, p.y], ventana: VV.clonar(c.ventana) };
    svg.setPointerCapture(ev.pointerId);
  }

  function arrastrarRecuadroVentana(a, p) {
    const d = [p.x - a.inicio[0], p.y - a.inicio[1]];
    const v = VV.ajustarLado(a.ventana, detalleVentana(a.c), a.recuadroVentana, d, { paso: estado.paso, zona: ZONA });
    if (!VV.igual(v, a.ventana)) toqueRecuadro = null; // se movió: ya no es la mitad de un doble clic
    fijarVentana(a.c, v);
  }

  // ---------------------------------------------------------------------------------------
  // «Ajustar recuadro» de un bloque de «Agregar bloque»: los 8 tiradores mueven los lados del
  // recuadro (la zona del Model Space) sin cambiar la escala; el dibujo no se mueve en la hoja.
  // Lógica en editor_recuadro.js.
  // ---------------------------------------------------------------------------------------


  /** La imagen a mostrar: la vista previa de hoy o, mientras llega la nueva, la última (con su
   *  rect: se pone donde estaba el dibujo). {previa, centro, vieja} o null. */
  function imagenDeBloque(c, previa) {
    const rect = esZona(c) ? c.bloque.zona.rect : null;
    const valida = (x) => x && x.estado === "lista" && x.caja_cad && x.mm_por_unidad;
    if (arrastre && arrastre.recuadro && arrastre.c === c && valida(previa)) {
      return { previa, centro: centroDeRect(c, arrastre.previaRect), vieja: true };
    }
    if (valida(previa)) {
      if (rect) ultimasPrevias.set(c.id, { previa, rect: rect.slice(), dxf: c.bloque.dxf.sha256 });
      return { previa, centro: c.centro, vieja: false };
    }
    const u = rect ? ultimasPrevias.get(c.id) : null;
    if (u && u.dxf === c.bloque.dxf.sha256) return { previa: u.previa, centro: centroDeRect(c, u.rect), vieja: true };
    return null;
  }

  /** Mm (reales) por unidad del DXF de un pendiente (null si su DXF no está abierto). */
  function mmPorUnidadDxf(c) {
    const cat = PB() ? PB().catalogo(c.bloque.dxf) : null;
    return (cat && cat.unidades && cat.unidades.mm_por_unidad) || null;
  }

  /** Mm de papel por unidad CAD de un bloque de archivo (null si su DXF no está abierto). */
  function kDe(c, dxf) {
    const cat = PB() ? PB().catalogo(dxf || c.bloque.dxf) : null;
    const mmU = cat && cat.unidades && cat.unidades.mm_por_unidad;
    return mmU ? B.mmPorUnidadCad(mmU, esBloque(c) ? c.escala : c.detalle.escala) : null;
  }

  /** Dónde cae en la hoja el centro de otro rect CAD del mismo bloque. */
  function centroDeRect(c, rect) {
    const k = kDe(c);
    return k ? RC.nuevoCentro(c.centro, c.bloque.zona.rect, rect, k) : c.centro;
  }

  /** Los límites del recuadro: {caja (el bloque completo), tinta} o null. */
  const limitesDe = (c) => (PB() ? PB().limites(esBloque(c) ? c.bloque.dxf : c.zona.dxf) : null);

  /** Hasta dónde puede llegar el recuadro (rect CAD): el borde del área de dibujo, con el margen. */
  function limiteRecuadro(c, k, base) {
    return RC.limiteDeArea(base ? base.rect : c.bloque.zona.rect, base ? base.centro : c.centro, k, ZONA, B.margenHoja());
  }

  /** Lo que avisa el recuadro si va más allá del bloque completo ("" si no). */
  function avisoAfuera(c) {
    const l = limitesDe(c);
    const rect = esBloque(c) ? (esZona(c) ? c.bloque.zona.rect : null) : c.zona ? c.zona.rect : null;
    return l && rect ? RC.avisoAfuera(RC.afuera(rect, l.caja), c.ortofoto === true && !!estado.ortofoto) : "";
  }

  /** Lo que avisa el recuadro de un bloque de archivo si corta el dibujo ("" si no). */
  function avisoRecuadro(c) {
    const l = limitesDe(c);
    const rect = esBloque(c) ? (esZona(c) ? c.bloque.zona.rect : null) : c.zona ? c.zona.rect : null;
    return l && rect ? RC.avisoCortes(RC.cortes(rect, l.tinta)) : "";
  }

  /** El mismo aviso, corto y con los milímetros de papel que corta por cada lado. */
  function avisoRecuadroCorto(c) {
    const l = limitesDe(c);
    const rect = esBloque(c) ? (esZona(c) ? c.bloque.zona.rect : null) : c.zona ? c.zona.rect : null;
    return l && rect ? RC.avisoCortesCorto(rect, l.tinta, kDe(c, esBloque(c) ? null : c.zona.dxf)) : "";
  }

  /** Un bloque exportado vuelve a ser un bloque por exportar (en el mismo lugar), para ajustarlo. */
  function aBorrador(c) {
    const z = c.zona;
    const cat = PB() ? PB().catalogo(z.dxf) : null;
    const mmU = cat && cat.unidades && cat.unidades.mm_por_unidad;
    if (!mmU) return null;
    const n = { id: c.id, escala: c.detalle.escala, bloque: null,
      centro: [c.pos[0] + c.detalle.tamano_pagina_mm[0] / 2, c.pos[1] + c.detalle.tamano_pagina_mm[1] / 2] };
    n.bloque = datosZona({ rect: z.rect, capas: z.capas, excluir: z.excluir, modo: z.modo, desmarcadas: z.desmarcadas,
      escala_dibujo: z.escala_dibujo }, cat, mmU, c.id);
    n.bloque.dxf = z.dxf;
    if (typeof c.margen === "number") n.margen = c.margen;
    if (c.etiqueta_escala === false) n.etiqueta_escala = false;
    if (c.ortofoto === true) n.ortofoto = true;
    if (c.titulo) n.titulo = c.titulo;
    if (c.ventana) { // con su ventana (pan y giro): no se pierde al ajustar el recuadro
      n.ventana = VV.clonar(c.ventana);
      n.centro = c.ventana.centro.slice();
      if (c.cuadricula === true) n.cuadricula = true;
      const l = limitesDe(n);
      if (l) fijarZonaPendiente(n, l.caja); // la vista previa del bloque completo (cualquier giro)
      return n;
    }
    // Pegado al borde del área, el centro recalculado puede quedar millonésimas de mm afuera
    // (coordenadas CAD grandes): se deja dentro, o «Exportar» lo omitiría.
    n.centro = B.centroAdentro(n.centro, paginaBloque(n), ZONA);
    return n;
  }

  function empezarAjuste(c) {
    if (!esDeArchivo(c)) return;
    if (!limitesDe(c) || !kDe(c, esBloque(c) ? null : c.zona.dxf)) {
      if (PB()) PB().abrir(esBloque(c) ? c.bloque.dxf : c.zona.dxf, true).then(() => actualizar());
      mensaje("Abriendo el bloque en el servidor… vuelva a pulsar «Ajustar recuadro» en un momento.", "error");
      return;
    }
    let original = null;
    if (!esBloque(c)) {
      const n = aBorrador(c);
      const i = estado.colocaciones.indexOf(c);
      original = c;
      estado.colocaciones[i] = n;
      c = n;
      mensaje("«" + c.id + "» vuelve a estar por exportar mientras lo ajusta. Si cambia el recuadro, al exportar " +
        "el paquete viejo pasa a _para_borrar.", "ok");
    }
    ajuste = { id: c.id, original, cambiado: false };
    estado.seleccion = c.id;
    actualizar();
  }

  /** Sale de «Ajustar recuadro». Un exportado que no se cambió vuelve a ser el de antes. */
  function terminarAjuste() {
    if (!ajuste) return;
    const a = ajuste;
    ajuste = null;
    if (a.original && !a.cambiado) {
      const i = estado.colocaciones.findIndex((x) => x.id === a.id && esBloque(x));
      if (i >= 0) estado.colocaciones[i] = a.original;
    } else if (a.original) {
      mensaje("«" + a.id + "» quedó por exportar con su recuadro nuevo: expórtelo («Exportar bloques del plano», en " +
        "«Avanzado»).", "ok");
      if (window.EditorPanelDxf && window.EditorPanelDxf.abrirAvanzado) window.EditorPanelDxf.abrirAvanzado();
    }
  }

  /** Pone el rect nuevo, con el centro corrido para que el dibujo no se mueva. */
  function cambiarRecuadro(c, rect, base) {
    const k = kDe(c);
    if (!k) return;
    const z = c.bloque.zona;
    if (z.rect.every((v, i) => v === rect[i])) return;
    c.centro = RC.nuevoCentro(base ? base.centro : c.centro, base ? base.rect : z.rect, rect, k);
    z.rect = rect.slice();
    const cat = PB().catalogo(c.bloque.dxf);
    c.bloque.tamano_m = window.EditorZonas.tamanoM(rect, cat.unidades.mm_por_unidad);
    c.bloque.sugerida = B.escalaSugerida(c.bloque.tamano_m, B.margenHoja(), ZONA);
    c.centro = B.centroAdentro(c.centro, paginaBloque(c), ZONA); // el ruido del redondeo, siempre dentro
    if (ajuste && ajuste.id === c.id) ajuste.cambiado = true;
    marcarCambios();
    actualizar();
  }

  function empezarRecuadro(ev, c, t) {
    if (ev.button !== 0) return;
    ev.stopPropagation();
    // Doble clic (dos toques seguidos en el mismo tirador): ese lado hasta el borde del área.
    const ahora = Date.now();
    const doble = toqueRecuadro && toqueRecuadro.id === c.id && toqueRecuadro.t === t && ahora - toqueRecuadro.tiempo < DOBLE_CLIC_MS;
    toqueRecuadro = doble ? null : { id: c.id, t, tiempo: ahora };
    if (doble) {
      recuadroAlBorde(c, t);
      return;
    }
    const p = puntoPapel(ev);
    const previa = previaDe(c);
    const u = ultimasPrevias.get(c.id);
    const lista = previa && previa.estado === "lista";
    arrastre = { c, recuadro: t, inicio: [p.x, p.y], base: { rect: c.bloque.zona.rect.slice(), centro: c.centro.slice() },
      previa: lista ? previa : u ? u.previa : { estado: "pidiendo" },
      previaRect: lista ? c.bloque.zona.rect.slice() : u ? u.rect : c.bloque.zona.rect.slice() };
    svg.setPointerCapture(ev.pointerId);
  }

  function arrastrarRecuadro(p) {
    const a = arrastre;
    const k = kDe(a.c);
    const l = limitesDe(a.c);
    if (!k || !l) return;
    const rect = RC.ajustar(a.base.rect, a.recuadro, [p.x - a.inicio[0], p.y - a.inicio[1]], k,
      { paso: estado.paso, limite: limiteRecuadro(a.c, k, a.base) });
    // Si se movió, ya no es la primera mitad de un doble clic.
    if (!rect.every((v, i) => v === a.base.rect[i])) toqueRecuadro = null;
    cambiarRecuadro(a.c, rect, a.base);
  }

  /** Doble clic en un tirador: su lado hasta el borde del área de dibujo (el dibujo no se mueve). */
  function recuadroAlBorde(c, t) {
    const k = kDe(c);
    if (!k) return;
    cambiarRecuadro(c, RC.alBorde(c.bloque.zona.rect, t, limiteRecuadro(c, k)));
  }

  /** Vuelve al bloque completo (el dibujo no se mueve). */
  function restablecerRecuadro(c) {
    const l = limitesDe(c);
    if (l) cambiarRecuadro(c, l.caja);
  }

  function actualizar() {
    // La página de cada ventana sale de su pan (la matriz cambia si se vuelve a exportar el paquete).
    for (const c of estado.colocaciones) if (conVentana(c)) c.pos = VV.origenPagina(c.ventana, c.detalle);
    // Mismos elementos que usa componer: la rosa en su posición actual (oculta: no cuenta).
    const elementos = L.elementosVisibles(DATOS.elementos_plantilla, rosaParaLogica());
    const lista = L.advertencias(colocadosParaAdvertencias(), elementos, DATOS.advertencias)
      .concat(advertenciasBloques(), advertenciasVentanas(), advertenciasEstilo(), advertenciasOrtofoto(), advertenciasHoja(),
        T.advertencias(estado.tablas, colocadosParaAdvertencias().map((c) => ({ id: c.id, pagina: c.pagina })), ZONA),
        RS.advertencias(estado.rosas, GEO_ROSA, girosVentanas(), ZONA, estado.colocaciones.map((c) => c.id)));
    // Etiquetas «ESC: 1:N» (4.3f): las mismas que pondría componer, con sus avisos al final. Esquivan
    // las rosas de 8 puntas, como en componer.
    etiquetasActuales = calcularEtiquetas(elementos.concat(GEO_ROSA ? estado.rosas.map((r, i) => (
      { nombre: "rosa_" + (i + 1), rect_mm: RS.caja(r, GEO_ROSA, girosVentanas()) })) : []));
    for (const aviso of etiquetasActuales.avisos) lista.push({ nivel: "aviso", texto: aviso, ids: [] });
    for (const q of etiquetasActuales.cuadros) {
      const a = avisoAnchoTitulo(q);
      if (a) lista.push({ nivel: "aviso", texto: "'" + q.id + "': " + a, ids: [],
        corto: "'" + q.id + "': el título (" + mm(q.rect[2] - q.rect[0]) + " mm) es más ancho que el dibujo (" + mm(q.ancho_dibujo) + " mm)." });
    }
    ultimasAdvertencias = lista;
    if (estado.hojas[estado.activa].avisos !== lista.length) {
      estado.hojas[estado.activa].avisos = lista.length;
      pintarPestanas();
    }
    const niveles = new Map();
    const tapados = new Set();
    for (const a of lista) {
      for (const id of a.ids) {
        const actual = niveles.get(id);
        if (!actual || ORDEN_NIVEL[a.nivel] > ORDEN_NIVEL[actual]) niveles.set(id, a.nivel);
      }
      if (a.elemento) tapados.add(a.elemento);
    }
    for (const [nombre, rect] of nodosElementos) rect.classList.toggle("tapado", tapados.has(nombre));
    dibujarRosa(tapados.has(L.ROSA));
    dibujarOrtofoto();
    dibujarCuadricula();
    dibujarLocalizacion();
    dibujarPila(niveles);
    dibujarRosas(niveles);
    dibujarTitulos();
    pintarRosa();
    pintarPropiedades();
    pintarListaPlano();
    pintarAdvertencias(lista);
    panelRotulo.refrescar(); // ESCALA depende de los detalles colocados
    programarVistaPrevia();
    const panelDxf = P();
    if (panelDxf && panelDxf.alCambiarPlano) panelDxf.alCambiarPlano(); // «Exportar (N)»
    const panelOrtofoto = PO();
    if (panelOrtofoto && panelOrtofoto.alCambiarPlano) panelOrtofoto.alCambiarPlano();
    if (window.EditorPanelPreparar) window.EditorPanelPreparar.alCambiarPlano(); // avisos fijos de las imágenes
  }

  // ---------------------------------------------------------------------------------------
  // Vista previa del rótulo (4.3f): textos, notas, convenciones, firmas y etiquetas «ESC».
  // El rótulo solo se vuelve a dibujar si cambian sus valores o las escalas; al arrastrar un
  // detalle solo cambian las etiquetas. Un dibujo por cuadro (requestAnimationFrame).
  // ---------------------------------------------------------------------------------------

  const FUENTE_ROTULO = DATOS_ROTULO ? DATOS_ROTULO.fuente : null;
  const CON_VISTA_PREVIA = !!(DATOS_ROTULO && FUENTE_ROTULO && FUENTE_ROTULO.anchos_em && V && LR);
  const CON_ETIQUETAS = CON_VISTA_PREVIA && typeof FUENTE_ROTULO.ascenso_em === "number" && !!ZONA;
  const casillaVistaPrevia = document.getElementById("vista-previa");
  const lienzoRotulo = CON_VISTA_PREVIA ? LR.crear({ svg, capas: capasVistaPrevia, escala: ESCALA,
    fuente: FUENTE_ROTULO, simbolos: DATOS_ROTULO.simbolos }) : null;
  let etiquetasActuales = { textos: [], avisos: [], cuadros: [] };
  let claveRotulo = null;
  let cuadroPendiente = false;

  function calcularEtiquetas(elementos) {
    if (!CON_ETIQUETAS) return { textos: [], avisos: [], cuadros: [] };
    return V.etiquetasEscala({
      detalles: estado.colocaciones.map((c) => ({ id: c.id, dibujo_mm: dibujoDe(c),
        denominador: escalaDe(c), con_etiqueta: c.etiqueta_escala !== false, titulo: c.titulo || null })),
      area_mm: ZONA, elementos: elementos.map((e) => [e.nombre, e.rect_mm]), fuente: FUENTE_ROTULO,
    });
  }

  function programarVistaPrevia() {
    if (!lienzoRotulo || cuadroPendiente) return;
    cuadroPendiente = true;
    requestAnimationFrame(dibujarVistaPrevia);
  }

  function dibujarVistaPrevia() {
    cuadroPendiente = false;
    if (!lienzoRotulo) return;
    if (!casillaVistaPrevia.checked) {
      if (claveRotulo !== null) lienzoRotulo.limpiar();
      claveRotulo = null;
      return;
    }
    const rotulo = R.serializar(estado.rotulo);
    const escalas = estado.colocaciones.map(escalaDe);
    const clave = JSON.stringify([rotulo === undefined ? null : rotulo, escalas, estado.automaticos]);
    if (clave !== claveRotulo) {
      claveRotulo = clave;
      lienzoRotulo.dibujarRotulo(V.piezasRotulo({ rotulo, definicion: DEFINICION_ROTULO, fuente: FUENTE_ROTULO,
        simbolos: DATOS_ROTULO.simbolos, catalogo: DATOS_ROTULO.notas, escalas, automaticos: estado.automaticos }));
    }
    // Los textos de los cuadros de título van con su marco (dibujarTitulos), no aquí.
    lienzoRotulo.dibujarEtiquetas(etiquetasActuales.textos.filter((t) => !t.ruta.startsWith("titulo_detalle.")));
  }

  /** Los cuadros de título en la hoja (siempre, aunque la vista previa del rótulo esté apagada). */
  function dibujarTitulos() {
    if (!lienzoRotulo) return;
    const nodos = lienzoRotulo.dibujarTitulos(etiquetasActuales.cuadros, etiquetasActuales.textos, estado.seleccion);
    for (const [id, g] of nodos) g.addEventListener("pointerdown", (ev) => empezarArrastreTitulo(ev, id));
  }

  /** «Más ancho que el detalle»: el cuadro de título mide más que el dibujo. */
  function avisoAnchoTitulo(q) {
    const ancho = q.rect[2] - q.rect[0];
    if (!(ancho > q.ancho_dibujo + 0.05)) return null;
    return "el cuadro de título mide " + mm(ancho) + " mm de ancho, más que el dibujo (" + mm(q.ancho_dibujo) +
      " mm). Acorte el nombre si se ve mal.";
  }

  function empezarArrastreTitulo(ev, id) {
    if (ev.button !== 0) return;
    ev.stopPropagation();
    const q = etiquetasActuales.cuadros.find((x) => x.id === id);
    const c = estado.colocaciones.find((x) => x.id === id);
    if (!q || !c || !c.titulo) return;
    if (estado.seleccion !== id) seleccionar(id);
    const p = puntoPapel(ev);
    arrastre = { titulo: c, debajo: q.debajo.slice(), rect: q.rect.slice(), inicio: [p.x, p.y] };
    svg.setPointerCapture(ev.pointerId);
  }

  function moverTitulo(p) {
    const a = arrastre;
    const mover = [L.ajustarAPaso(p.x - a.inicio[0], estado.paso), L.ajustarAPaso(p.y - a.inicio[1], estado.paso)];
    const d = TT.desplazamientoDentro(a.debajo, a.rect, mover, ZONA);
    const actual = a.titulo.titulo.desplazamiento_mm;
    if (actual && actual[0] === d[0] && actual[1] === d[1]) return;
    a.titulo.titulo = TT.conDesplazamiento(a.titulo.titulo, d);
    marcarCambios();
    actualizar();
  }

  if (casillaVistaPrevia) {
    casillaVistaPrevia.disabled = !lienzoRotulo;
    if (!lienzoRotulo) {
      casillaVistaPrevia.checked = false;
      casillaVistaPrevia.parentElement.title = "Este editor no tiene los datos del rótulo (formato sin rótulo o datos anteriores a la 4.3f).";
    }
    casillaVistaPrevia.addEventListener("change", programarVistaPrevia);
  }

  // ---------------------------------------------------------------------------------------
  // Paneles: catálogo, propiedades, lista del plano, advertencias.
  // ---------------------------------------------------------------------------------------

  /** Tarjeta de la lista (F3): solo el nombre y sus datos, sin miniatura (la miniatura es para la hoja). */
  function tarjeta(detalle, habilitada) {
    const t = nodo("div", { class: "tarjeta sin-miniatura" + (habilitada ? "" : " deshabilitada") });
    const info = nodo("div");
    info.appendChild(nodo("div", { class: "nombre" }, detalle.id));
    info.appendChild(nodo("div", { class: "dato" },
      "1:" + detalle.escala + " · página " + mm(detalle.tamano_pagina_mm[0]) + " × " +
      mm(detalle.tamano_pagina_mm[1]) + " mm"));
    info.appendChild(nodo("div", { class: "dato" }, detalle.cabe ? "Cabe en el área de dibujo" : "NO cabe"));
    if (detalle.estilo && window.EditorDxf) {
      info.appendChild(nodo("div", { class: "dato estilo-detalle" }, "Estilo: " + window.EditorDxf.textoEstilo(detalle.estilo)));
    }
    const boton = nodo("button", { type: "button" }, "Agregar al plano");
    boton.disabled = !habilitada;
    boton.addEventListener("click", () => agregar(detalle));
    info.appendChild(boton);
    t.appendChild(info);
    if (!habilitada) {
      for (const nota of detalle.notas) t.appendChild(nodo("div", { class: "nota-detalle" }, nota));
    }
    return t;
  }

  function pintarCatalogo() {
    const disponibles = document.getElementById("catalogo");
    const noCaben = document.getElementById("no-caben");
    const rechazados = document.getElementById("rechazados");
    const caben = CATALOGO.filter((d) => d.cabe);
    const fuera = CATALOGO.filter((d) => !d.cabe);
    disponibles.replaceChildren(...caben.map((d) => tarjeta(d, true)));
    noCaben.replaceChildren(...fuera.map((d) => tarjeta(d, false)));
    rechazados.replaceChildren(...DATOS.rechazados.map((r) => {
      const caja = nodo("div", { class: "rechazado" });
      caja.appendChild(nodo("div", { class: "nombre" }, r.prefijo));
      const ul = nodo("ul");
      for (const m of r.motivos) ul.appendChild(nodo("li", {}, m));
      caja.appendChild(ul);
      return caja;
    }));
    if (!caben.length) disponibles.appendChild(nodo("div", { class: "vacio" }, "Ninguno."));
    if (!fuera.length) noCaben.appendChild(nodo("div", { class: "vacio" }, "Ninguno."));
    if (!DATOS.rechazados.length) rechazados.appendChild(nodo("div", { class: "vacio" }, "Ninguno."));
  }

  function seleccionada() {
    return estado.colocaciones.find((c) => c.id === estado.seleccion) || null;
  }

  // Fase E2c: la selección que se pintó la última vez (y en qué hoja), para saber cuándo cambia.
  let seleccionPintada = { hoja: null, id: null };

  // Panel «Selección» (v0.0.2, lote B): arriba, siempre a la vista, el nombre, los avisos y los botones de más uso;
  // debajo, los grupos plegables. editor_grupos.js recuerda cuáles están abiertos y no deja perder el cursor.
  const GRUPOS_SELECCION = window.EditorGrupos.crear(document, document.getElementById("propiedades"));

  /** Pone en el panel `arriba` y los grupos de `contenido` ({ escala: [nodos], posicion: … }; vacío: no sale). */
  function pintarGrupos(objeto, id, arriba, contenido) {
    GRUPOS_SELECCION.pintar(objeto, id, [...arriba, ...GRUPOS_SELECCION.armar(contenido)]);
  }

  /** Una fila de botones: [[texto, acción, atributos], …]. */
  function filaBotones(acciones) {
    const fila = nodo("div", { class: "botones" });
    for (const [texto, accion, atributos] of acciones) {
      const b = nodo("button", Object.assign({ type: "button" }, atributos), texto);
      b.addEventListener("click", accion);
      fila.appendChild(b);
    }
    return fila;
  }

  const filaOrden = (x) => filaBotones([["Traer al frente", () => reordenar(x, +Infinity)],
    ["Enviar atrás", () => reordenar(x, -Infinity)]]);

  const esAviso = (n) => n.classList.contains("aviso-escala") || n.classList.contains("no-cabe");

  /** Saca los avisos de cada grupo de `contenido`: con el grupo cerrado no se verían. Los devuelve en orden. */
  function sacarAvisos(contenido) {
    const avisos = [];
    for (const clave of Object.keys(contenido)) {
      avisos.push(...contenido[clave].filter(esAviso));
      contenido[clave] = contenido[clave].filter((n) => !esAviso(n));
    }
    return avisos;
  }

  /** Los avisos del recuadro, la ortofoto y el título de un detalle o bloque. */
  function avisosDe(c) {
    const textos = [esDeArchivo(c) && (c.bloque || c.zona) ? avisoRecuadro(c) : "", avisoTitulo(c)];
    const filas = textos.filter(Boolean).map((t) => nodo("div", { class: "medida aviso-escala" }, t));
    const foto = avisoOrtofoto(c);
    if (foto) filas.push(nodo("div", { class: "aviso-ortofoto-seleccion " + foto.nivel }, foto.largo));
    return filas;
  }

  function pintarPropiedades() {
    const panel = document.getElementById("propiedades");
    // Al seleccionar algo nuevo en la misma hoja (clic en la hoja, en «En el plano», agregar…), el panel derecho
    // pasa a la pestaña «Selección». No al quitar la selección ni al cambiar de hoja (quien llena el rótulo hoja
    // por hoja se queda en «Rótulo»). Un solo lugar: todos los cambios de selección terminan aquí.
    const nueva = !!estado.seleccion && estado.seleccion !== seleccionPintada.id && estado.activa === seleccionPintada.hoja;
    seleccionPintada = { hoja: estado.activa, id: estado.seleccion };
    if (nueva && window.EditorPestanasPanel && window.EditorPestanasPanel.mostrar) {
      const venia = window.EditorPestanasPanel.activa ? window.EditorPestanasPanel.activa() : null;
      window.EditorPestanasPanel.mostrar("seleccion");
      // Si venía de «Rótulo», que se vea el comienzo de las propiedades, justo debajo de las pestañas («Selección»
      // volvería a donde se dejó, que puede ser más abajo); después de pintarlas. Si ya estaba en «Selección», el
      // panel no se mueve (como siempre).
      if (venia !== "seleccion") queueMicrotask(() => panel.scrollIntoView({ block: "start" }));
    }
    const c = seleccionada();
    const rosa8 = c ? null : rosa8Seleccionada();
    if (rosa8) {
      pintarPropiedadesRosa8(rosa8);
      return;
    }
    const tabla = c ? null : tablaSeleccionada();
    if (tabla) {
      pintarPropiedadesTabla(tabla);
      return;
    }
    if (!c) {
      pintarGrupos(null, null, [nodo("div", { class: "vacio" },
        "Haga clic en un detalle del plano para moverlo o editar su posición.")], {});
      return;
    }
    if (esBloque(c)) {
      pintarPropiedadesBloque(c);
      return;
    }
    if (conVentana(c)) {
      pintarPropiedadesVentana(c);
      return;
    }
    const pagina = L.paginaEnPapel(c.detalle, c.pos);
    const visible = paginaDe(c);
    const dibujo = L.dibujoEnPapel(c.detalle, c.pos);
    // Se muestra exactamente lo que se guardará (0,01 mm, redondeado hacia dentro del área).
    const guardada = L.redondearDetalle(c.pos, vistoDe(c), margenDe(c), ZONA);
    const titulo = nodo("div", { class: "fila" }, "");
    titulo.appendChild(nodo("strong", {}, c.id));
    titulo.appendChild(nodo("span", { class: "medida" }, " · " + c.detalle.id + " · 1:" + c.detalle.escala));
    const posicion = [
      campo("X (mm)", guardada[0], 0),
      campo("Y (mm)", guardada[1], 1),
      ...(c.zona ? [nodo("div", { class: "medida" }, esDeArchivo(c) ? "Exportado desde el bloque «" +
        c.zona.dxf.nombre + "», completo." : "Exportado desde la zona «" + c.zona.nombre + "» del Model " +
        "Space. Si cambia el DXF: «Volver a cargar» y «Volver a exportar zonas» (queda en este mismo lugar).")] : []),
      nodo("div", { class: "medida" }, "Esquina inferior izquierda de la PÁGINA (posicion_mm)."),
      nodo("div", { class: "medida" }, "Página: X " + mm(pagina[0]) + " a " + mm(pagina[2]) +
        ", Y " + mm(pagina[1]) + " a " + mm(pagina[3]) + " mm"),
      nodo("div", { class: "medida" }, "Dibujo: X " + mm(dibujo[0]) + " a " + mm(dibujo[2]) +
        ", Y " + mm(dibujo[1]) + " a " + mm(dibujo[3]) + " mm"),
      campoMargen(c),
      nodo("div", { class: "medida" }, "Se ve: X " + mm(visible[0]) + " a " + mm(visible[2]) +
        ", Y " + mm(visible[1]) + " a " + mm(visible[3]) + " mm (" + mm(visible[2] - visible[0]) + " × " +
        mm(visible[3] - visible[1]) + " mm: es lo que debe caber en el área de dibujo)."),
      ...filasEstilo(c),
    ];
    const contenido = {
      escala: c.zona && c.zona.escala_dibujo ? lineasEscalaDibujo(c.zona.escala_dibujo, c.detalle.escala) : [],
      posicion,
      ventana: [seccionVentana(c), ...(esDeArchivo(c) && c.zona ? filasRecuadro(c) : [])],
      ortofoto: [casillaOrtofoto(c)],
      titulo: [casillaEscala(c), casillasTitulo(c)],
      orden: [filaOrden(c)],
    };
    pintarGrupos(c, c.id, [titulo, ...sacarAvisos(contenido), ...avisosDe(c), filaBotones([
      ["Centrar", () => mover(c, L.centrarDetalle(vistoDe(c), margenDe(c), ZONA))],
      ["Quitar", () => quitar(c)]])], contenido);
  }

  // ---------------------------------------------------------------------------------------
  // Ventana de un detalle (proyecto versión 10, R2): recuadro fijo, pan y giro del dibujo.
  // ---------------------------------------------------------------------------------------

  const AYUDA_VENTANA = "Arrastrar: mueve el recuadro con su dibujo. Ctrl + arrastrar: mueve el dibujo dentro " +
    "del recuadro (pan). Manija redonda: gira el dibujo (Shift: de 5 en 5°).";

  // ---------------------------------------------------------------------------------------
  // Pendiente con ventana (proyecto versión 11): girarlo, moverle el dibujo (pan) y su recuadro antes
  // de exportarlo. Mientras es ventana, su zona es el bloque completo (la vista previa la cubre con
  // cualquier giro); al exportar, el servidor exporta la envolvente recta de su recuadro.
  // ---------------------------------------------------------------------------------------

  /** La ventana sin giro que muestra lo mismo que hoy el pendiente: el recuadro es su dibujo (lo que
   *  cabe en el área) y el pan, el centro de su zona. null si su DXF no está abierto. */
  function ventanaDePendiente(c) {
    const k = kDe(c);
    if (!k) return null;
    const r = c.bloque.zona.rect;
    const v0 = { centro: c.centro.slice(), tamano: [(r[2] - r[0]) * k, (r[3] - r[1]) * k],
      centro_cad: [(r[0] + r[2]) / 2, (r[1] + r[3]) / 2], giro: 0 };
    // Si no cabe en el área (el caso de «girarlo para que quepa»), el recuadro se achica a lo que cabe;
    // si se sale, se corre: en los dos casos el dibujo queda donde está.
    const tamano = [Math.min(v0.tamano[0], ZONA[2] - ZONA[0]), Math.min(v0.tamano[1], ZONA[3] - ZONA[1])];
    const v = VV.dentroDe(Object.assign(VV.clonar(v0), { tamano }), ZONA);
    if (!v) return null;
    v.centro_cad = VV.papelACad(v0, detalleVentana(c), v.centro[0], v.centro[1]);
    return v;
  }

  /** Pone la ventana `v` a un pendiente (o se la cambia). Al pasar a ventana se recuerda cómo estaba
   *  (zona y centro), para volver exactamente a eso con «0°» o «Quitar ventana». */
  function fijarVentanaPendiente(c, v) {
    if (c.ventana && VV.igual(c.ventana, v)) {
      actualizar();
      return;
    }
    if (!c.ventana) {
      const l = limitesDe(c);
      if (!l || !kDe(c)) {
        mensaje("Abriendo el bloque en el servidor… vuelva a intentarlo en un momento.", "error");
        return;
      }
      c.antesDeVentana = { rect: c.bloque.zona.rect.slice(), centro: c.centro.slice(), ventana: ventanaDePendiente(c) };
      // El pan es un punto CAD: el dibujo no se mueve al cambiar la zona por la del bloque completo.
      fijarZonaPendiente(c, l.caja);
    } else {
      llevarRosas(c, [v.centro[0] - c.ventana.centro[0], v.centro[1] - c.ventana.centro[1]]);
    }
    c.ventana = v;
    c.centro = v.centro.slice();
    if (ajuste && ajuste.id === c.id) ajuste.cambiado = true;
    marcarCambios();
    actualizar();
  }

  /** La zona (rect CAD) de un pendiente, con su tamaño y su escala sugerida. */
  function fijarZonaPendiente(c, rect) {
    const cat = PB() ? PB().catalogo(c.bloque.dxf) : null;
    c.bloque.zona.rect = rect.slice();
    if (cat && cat.unidades && cat.unidades.mm_por_unidad) {
      c.bloque.tamano_m = window.EditorZonas.tamanoM(rect, cat.unidades.mm_por_unidad);
      c.bloque.sugerida = B.escalaSugerida(c.bloque.tamano_m, B.margenHoja(), ZONA);
    }
  }

  /** «0°» y «Quitar ventana» de un pendiente: vuelve a ser un pendiente normal, sin giro, con su zona
   *  = el recuadro (o, si no se cambió más que el giro, exactamente la zona y el centro de antes). */
  function pendienteSinVentana(c) {
    const v = c.ventana;
    if (!v) return;
    const k = kDe(c);
    const a = c.antesDeVentana;
    const mismo = (x, y) => x[0] === y[0] && x[1] === y[1];
    const deAntes = a && a.ventana && mismo(a.ventana.centro, v.centro) && mismo(a.ventana.tamano, v.tamano) &&
      mismo(a.ventana.centro_cad, v.centro_cad);
    if (!deAntes && !k) {
      mensaje("Abriendo el bloque en el servidor… vuelva a intentarlo en un momento.", "error");
      return;
    }
    const [X, Y] = v.centro_cad;
    const [w, h] = [v.tamano[0] / k / 2, v.tamano[1] / k / 2];
    fijarZonaPendiente(c, deAntes ? a.rect : [X - w, Y - h, X + w, Y + h]);
    c.centro = deAntes ? a.centro.slice() : v.centro.slice();
    delete c.ventana;
    delete c.antesDeVentana;
    if (ajuste && ajuste.id === c.id) ajuste.cambiado = true;
    marcarCambios();
    actualizar();
    if (VV.girada(v)) mensaje("'" + c.id + "' ya no es ventana: el dibujo quedó sin giro.", "aviso");
  }

  /** Cambia la ventana de un detalle (uno normal pasa a ser ventana: con ventana no hay margen). */
  function fijarVentana(c, v) {
    if (esBloque(c)) {
      fijarVentanaPendiente(c, v);
      return;
    }
    if (c.ventana && VV.igual(c.ventana, v)) {
      actualizar();
      return;
    }
    if (!c.ventana) delete c.margen;
    // Sus rosas van con el RECUADRO: lo corren arrastrar, las flechas o «Centro X/Y»; el pan y el giro no.
    if (c.ventana) llevarRosas(c, [v.centro[0] - c.ventana.centro[0], v.centro[1] - c.ventana.centro[1]]);
    c.ventana = v;
    marcarCambios();
    actualizar();
  }

  /** Para un detalle normal: su giro (escribirlo lo vuelve ventana) y cómo pasar a ventana. */
  function seccionVentana(c) {
    const caja = nodo("div", { class: "seccion-ventana" });
    caja.appendChild(nodo("div", { class: "subtitulo" }, "Ventana (pan y giro)"));
    if (!puedeVentana(c)) {
      caja.appendChild(nodo("div", { class: "medida" }, "El catálogo no trae la matriz CAD de este paquete: " +
        "vuelva a generar el editor («Abrir editor.bat»)."));
      return caja;
    }
    caja.appendChild(filaGiro(c));
    caja.appendChild(nodo("div", { class: "medida" }, "Al girarlo o moverlo por dentro pasa a ser una ventana: el " +
      "recuadro queda fijo y el dibujo se mueve y gira dentro (proyecto versión 10). " + AYUDA_VENTANA));
    const botones = nodo("div", { class: "botones" });
    const convertir = nodo("button", { type: "button", id: "usar-ventana" }, "Usar ventana");
    convertir.title = "El recuadro muestra lo mismo que ahora; después puede cambiar su tamaño, el pan y el giro.";
    convertir.addEventListener("click", () => fijarVentana(c, ventanaDe(c)));
    const otra = nodo("button", { type: "button", id: "otra-ventana" }, "Otra ventana de este detalle");
    otra.title = "Agrega otro detalle del MISMO paquete con su propia ventana (en el PDF el paquete va una sola vez).";
    otra.addEventListener("click", () => otraVentana(c));
    const rosa = nodo("button", { type: "button", id: "rosa-del-detalle" }, "Rosa de este detalle");
    rosa.title = "Pone una rosa de 8 puntas junto a este detalle: gira con su ventana (más un ajuste propio).";
    rosa.disabled = !GEO_ROSA;
    rosa.addEventListener("click", () => agregarRosa8(c));
    botones.append(convertir, otra, rosa);
    caja.appendChild(botones);
    return caja;
  }

  /** «Giro (°)» con decimales y el botón para volver a 0°. */
  function filaGiro(c) {
    const fila = nodo("div", { class: "fila fila-giro" });
    fila.appendChild(nodo("label", { for: "giro-detalle" }, "Giro (°)"));
    const input = nodo("input", { type: "text", inputmode: "decimal", id: "giro-detalle" });
    input.value = textoGiro(c.ventana ? c.ventana.giro : 0);
    input.title = "Cuánto gira el dibujo dentro del recuadro, en grados con decimales (positivo: antihorario), de " +
      -VV.GIRO_MAXIMO + " a " + VV.GIRO_MAXIMO + ". El recuadro no gira.";
    input.addEventListener("change", () => {
      const n = VV.leerNumero(input.value);
      if (n === null || Math.abs(n) > VV.GIRO_MAXIMO) {
        mensaje("El giro va de " + -VV.GIRO_MAXIMO + " a " + VV.GIRO_MAXIMO + " grados (con coma o punto decimal).", "error");
        pintarPropiedades();
        return;
      }
      if (!c.ventana && Math.abs(n) <= VV.SIN_GIRO) {
        pintarPropiedades();
        return;
      }
      if (esBloque(c) && Math.abs(n) <= VV.SIN_GIRO) { // un pendiente a 0°: vuelve a ser normal
        pendienteSinVentana(c);
        return;
      }
      const v = ventanaDe(c);
      if (!v) {
        mensaje("Abriendo el bloque en el servidor… vuelva a intentarlo en un momento.", "error");
        pintarPropiedades();
        return;
      }
      fijarVentana(c, Object.assign(v, { giro: n }));
    });
    const cero = nodo("button", { type: "button", id: "giro-cero" }, "0°");
    cero.title = esBloque(c) ? "Vuelve a ser un bloque normal por exportar: sin giro y sin ventana."
      : "Vuelve el dibujo a 0° (sin giro).";
    cero.disabled = esBloque(c) ? !c.ventana : !(c.ventana && VV.girada(c.ventana));
    cero.addEventListener("click", () => (esBloque(c) ? pendienteSinVentana(c)
      : fijarVentana(c, Object.assign(ventanaDe(c), { giro: 0 }))));
    fila.append(input, cero);
    return fila;
  }

  /** Un casillero de la ventana: `aplicar(n)` da la ventana nueva o null (entonces, `error`). */
  function campoVentana(c, etiqueta, id, texto, aplicar, error) {
    const fila = nodo("div", { class: "fila" });
    fila.appendChild(nodo("label", { for: id }, etiqueta));
    const input = nodo("input", { type: "text", inputmode: "decimal", id });
    input.value = texto;
    input.addEventListener("change", () => {
      const n = VV.leerNumero(input.value);
      const v = n === null ? null : aplicar(n);
      if (!v) {
        if (n !== null && error) mensaje(error, "error");
        pintarPropiedades();
        return;
      }
      fijarVentana(c, v);
    });
    fila.appendChild(input);
    return fila;
  }

  /** Propiedades de un detalle con ventana: recuadro (centro y tamaño), pan (centro CAD) y giro. */
  function pintarPropiedadesVentana(c) {
    const v = c.ventana;
    const r = VV.rect(v);
    const g = VV.paraGuardar(v, ZONA); // se muestra lo que se guardará
    const cad = (n) => n.toFixed(3).replace(".", ",");
    const noCabe = "Así el recuadro no cabe en el área de dibujo.";
    const titulo = nodo("div", { class: "fila" }, "");
    titulo.appendChild(nodo("strong", {}, c.id));
    titulo.appendChild(nodo("span", { class: "medida" }, " · " + c.detalle.id + " · 1:" + c.detalle.escala + " · ventana"));
    const posicion = [
      nodo("div", { class: "subtitulo" }, "Recuadro (queda fijo, no gira)"),
      campoVentana(c, "Centro X (mm)", "ventana-x", mm(g.centro_mm[0]), (n) => VV.mover(v, [n - v.tamano[0] / 2, r[1]], ZONA), noCabe),
      campoVentana(c, "Centro Y (mm)", "ventana-y", mm(g.centro_mm[1]), (n) => VV.mover(v, [r[0], n - v.tamano[1] / 2], ZONA), noCabe),
      campoVentana(c, "Ancho (mm)", "ventana-ancho", mm(g.tamano_mm[0]), (n) => VV.conTamano(v, [n, v.tamano[1]], ZONA),
        "El ancho va de más de 0 hasta lo que cabe en el área de dibujo."),
      campoVentana(c, "Alto (mm)", "ventana-alto", mm(g.tamano_mm[1]), (n) => VV.conTamano(v, [v.tamano[0], n], ZONA),
        "El alto va de más de 0 hasta lo que cabe en el área de dibujo."),
      ...(c.zona ? [nodo("div", { class: "medida" }, (esDeArchivo(c) ? "Exportado desde el bloque «" + c.zona.dxf.nombre
        : "Exportado desde la zona «" + c.zona.nombre) + "».")] : []),
      ...filasEstilo(c),
    ];
    const ventana = [
      nodo("div", { class: "subtitulo" }, "Pan: el punto del dibujo en el centro del recuadro (unidades del DXF)"),
      campoVentana(c, "Centro X (CAD)", "pan-x", cad(g.centro_cad[0]),
        (n) => Object.assign(VV.clonar(v), { centro_cad: [n, v.centro_cad[1]] })),
      campoVentana(c, "Centro Y (CAD)", "pan-y", cad(g.centro_cad[1]),
        (n) => Object.assign(VV.clonar(v), { centro_cad: [v.centro_cad[0], n] })),
      nodo("div", { class: "subtitulo" }, "Giro del dibujo"),
      filaGiro(c),
      nodo("div", { class: "medida" }, AYUDA_VENTANA),
    ];
    const a = avisoVentana(c);
    if (a) ventana.push(nodo("div", { class: "medida aviso-escala aviso-ventana" }, a.texto.charAt(0).toUpperCase() + a.texto.slice(1)));
    ventana.push(filaBotones([
      ["Otra ventana de este detalle", () => otraVentana(c)],
      ["Rosa de este detalle", () => agregarRosa8(c), Object.assign({ id: "rosa-del-detalle",
        title: "Pone una rosa de 8 puntas junto a este detalle: gira con su ventana (más un ajuste propio)." },
      GEO_ROSA ? {} : { disabled: "" })],
      ["Quitar ventana", () => quitarVentana(c),
        { title: "Vuelve a colocarlo normal: el dibujo entero, sin giro, en el mismo sitio." }]]));
    if (esDeArchivo(c) && c.zona) ventana.push(...filasRecuadro(c)); // «Ajustar recuadro» también girado
    const contenido = { posicion, ventana, ortofoto: [casillaOrtofoto(c), ...casillaCuadricula(c)],
      titulo: [casillaEscala(c), casillasTitulo(c)], orden: [filaOrden(c)] };
    pintarGrupos(c, c.id, [titulo, ...sacarAvisos(contenido), ...avisosDe(c), filaBotones([
      ["Centrar", () => fijarVentana(c, VV.mover(v, L.posicionCentrada(v.tamano, ZONA), ZONA) || v)],
      ["Quitar", () => quitar(c)]])], contenido);
  }

  /** Otro detalle del MISMO paquete con su propia ventana (10 mm al lado). En el PDF el paquete va una
   *  sola vez. No hereda la zona de origen: esa es del primero (el que se vuelve a exportar). */
  function otraVentana(c) {
    const base = ventanaDe(c);
    const r = VV.rect(base);
    const v = VV.mover(base, [r[0] + 10, r[1] - 10], ZONA) || base;
    const nueva = { id: L.idUnico(c.id, new Set(estado.colocaciones.map((x) => x.id))), detalle: c.detalle, ventana: v,
      pos: VV.origenPagina(v, c.detalle) };
    if (c.etiqueta_escala === false) nueva.etiqueta_escala = false;
    if (c.ortofoto === true) nueva.ortofoto = true;
    if (c.titulo) nueva.titulo = TT.conDesplazamiento(c.titulo, null);
    estado.colocaciones.push(nueva);
    estado.seleccion = nueva.id;
    marcarCambios();
    actualizar();
    mensaje("'" + nueva.id + "': otra ventana del paquete de '" + c.id + "'. Muévala, ajuste su recuadro y su pan " +
      "(Ctrl + arrastrar); en el PDF el paquete va una sola vez.", "ok");
  }

  /** «Quitar ventana»: vuelve a ser un detalle normal, con el dibujo donde estaba (sin giro). */
  function quitarVentana(c) {
    const girada = VV.girada(c.ventana);
    const pos = VV.origenPagina(c.ventana, c.detalle);
    delete c.ventana;
    delete c.ventanaLeida;
    c.pos = L.clampDetalle(pos, vistoDe(c), margenDe(c), ZONA) || L.centrarDetalle(vistoDe(c), margenDe(c), ZONA);
    marcarCambios();
    actualizar();
    if (girada) mensaje("'" + c.id + "' ya no es ventana: el dibujo quedó sin giro.", "aviso");
  }

  // Estilo de impresión con que se exportó cada detalle (de su manifiesto) frente al elegido en
  // el panel del DXF. Los que difieren se quedan como están, con aviso.
  const DX = () => window.EditorDxf || null;
  const estiloElegido = () => (P() && P().estilo ? P().estilo() : null);

  function filasEstilo(c) {
    if (!c.detalle.estilo || !DX()) return [];
    const filas = [nodo("div", { class: "medida estilo-detalle" }, "Estilo: " + DX().textoEstilo(c.detalle.estilo))];
    const elegido = estiloElegido();
    if (DX().mismoEstilo(c.detalle.estilo, elegido) === false) {
      filas.push(nodo("div", { class: "medida aviso-escala" }, "Exportado con otro estilo que el elegido para " +
        "exportar (" + DX().textoEstilo(elegido) + "): se queda así."));
    }
    return filas;
  }

  /** Versión 7: hoja vacía y campos del rótulo copiados de otra hoja todavía sin revisar. */
  function advertenciasHoja() {
    const lista = [];
    if (!estado.colocaciones.length) {
      lista.push({ nivel: "aviso", ids: [], texto: "La hoja no tiene detalles: al componer sale solo el rótulo.",
        corto: "Hoja sin detalles: saldrá solo el rótulo." });
    }
    const partido = DEFINICION_ROTULO && DEFINICION_ROTULO.titulo_partido;
    if (partido) {
      const t = window.EditorAmbito.partirTitulo(R.valor(estado.rotulo, partido));
      if (t.proyecto.trim() && !t.titulo.trim()) {
        lista.push({ nivel: "aviso", ids: [], texto: "Rótulo: falta el título del plano (su renglón sale vacío).",
          corto: "Rótulo: falta el título del plano." });
      }
    }
    for (const campo of (estado.copiado && estado.copiado.revisar) || []) {
      lista.push({ nivel: "aviso", ids: [], texto: "Rótulo · " + campo + ": copiado de la hoja «" +
        estado.copiado.hoja + "», revíselo (el aviso se quita al cambiarlo).",
      corto: "Rótulo · " + campo + ": copiado de «" + estado.copiado.hoja + "», revíselo." });
    }
    return lista;
  }

  function advertenciasEstilo() {
    const elegido = estiloElegido();
    if (!elegido || !DX()) return [];
    return estado.colocaciones.filter((c) => !esBloque(c) && DX().mismoEstilo(c.detalle.estilo, elegido) === false)
      .map((c) => Object.assign({ nivel: "aviso", ids: [] }, DX().avisoOtroEstilo(c.id, c.detalle.estilo, elegido)));
  }

  /** «Usar ortofoto» del detalle (versión 5): solo los marcados la llevan detrás. */
  function casillaOrtofoto(c) {
    const fila = nodo("label", { class: "casilla-ortofoto" });
    const casilla = nodo("input", { type: "checkbox", id: "usar-ortofoto" });
    casilla.checked = c.ortofoto === true;
    casilla.disabled = !estado.ortofoto;
    fila.title = estado.ortofoto ? "La ortofoto del plano va detrás de este detalle, recortada a su página."
      : "Primero cargue una ortofoto («Abrir ▸ Ortofoto»).";
    casilla.addEventListener("change", () => usarOrtofoto(c, casilla.checked));
    fila.append(casilla, " Usar ortofoto");
    return fila;
  }

  /** «Cuadrícula» de un detalle con ventana (versión 10): la cuadrícula de la hoja va en su recuadro aunque
   *  no lleve la ortofoto (solo líneas y coordenadas). [] si no tiene ventana. */
  function casillaCuadricula(c) {
    if (!conVentana(c)) return [];
    const fila = nodo("label", { class: "casilla-ortofoto casilla-cuadricula" });
    const casilla = nodo("input", { type: "checkbox", id: "usar-cuadricula" });
    casilla.checked = c.cuadricula === true;
    fila.title = "La cuadrícula de coordenadas de la hoja va en este recuadro aunque no use la ortofoto. " +
      "El intervalo es el de la hoja (panel Ortofoto, «De esta hoja»).";
    casilla.addEventListener("change", () => usarCuadricula(c, casilla.checked));
    fila.append(casilla, " Cuadrícula (aunque no use la ortofoto)");
    return [fila];
  }

  /** Marca o desmarca «Cuadrícula»; al marcarla, prende la cuadrícula de la hoja si estaba apagada. */
  function usarCuadricula(c, si) {
    if ((c.cuadricula === true) === !!si) return;
    if (si) c.cuadricula = true;
    else delete c.cuadricula;
    if (si && !estado.cuadricula.visible) estado.cuadricula = Object.assign({}, estado.cuadricula, { visible: true });
    marcarCambios();
    actualizar();
  }

  /** «Mostrar escala»: la etiqueta «ESC: 1:N» debajo del detalle (en la hoja y en el PDF). */
  function casillaEscala(c) {
    const fila = nodo("label", { class: "casilla-ortofoto casilla-escala" });
    const casilla = nodo("input", { type: "checkbox", id: "mostrar-escala" });
    casilla.checked = c.etiqueta_escala !== false;
    fila.title = "Escribe «ESC: 1:N» debajo del detalle. Desmárquelo si el dibujo ya trae su escala escrita.";
    casilla.addEventListener("change", () => mostrarEscala(c, casilla.checked));
    fila.append(casilla, " Mostrar escala («ESC: 1:N»)");
    const dibujo = esZona(c) ? c.bloque.zona.escala_dibujo : c.zona ? c.zona.escala_dibujo : null;
    if (!dibujo) return fila;
    const caja = nodo("div");
    caja.append(fila, nodo("div", { class: "medida" }, "El dibujo ya trae «ESC " + B.textoEscala(dibujo) + "» escrito."));
    return caja;
  }

  /** Lo que avisa el cuadro de título: no sale en el PDF o es más ancho que el dibujo ("" si nada). */
  function avisoTitulo(c) {
    const q = c.titulo ? etiquetasActuales.cuadros.find((x) => x.id === c.id) : null;
    if (!q) return "";
    if (!q.dibujado) {
      return "Así como está, el título NO sale en el PDF (vea las advertencias): arrástrelo a un sitio libre o " +
        "mueva el detalle.";
    }
    const ancho = avisoAnchoTitulo(q);
    return ancho ? "Ojo: " + ancho : "";
  }

  /**
   * Cuadro de título: «Mostrar título», el nombre, «Marco» y «Volver a su sitio». El nombre se
   * cambia al salir del cuadro de texto o con Enter (el panel se vuelve a pintar con cada cambio).
   */
  function casillasTitulo(c) {
    const caja = nodo("div", { class: "casillas-titulo" });
    const fila = nodo("label", { class: "casilla-ortofoto casilla-titulo" });
    const casilla = nodo("input", { type: "checkbox", id: "mostrar-titulo" });
    casilla.checked = !!c.titulo;
    fila.title = "Pone el nombre del detalle y su escala en un cuadro debajo del dibujo (en la hoja y en el PDF).";
    casilla.addEventListener("change", () => mostrarTitulo(c, casilla.checked));
    fila.append(casilla, " Mostrar título (nombre y escala en un cuadro)");
    caja.appendChild(fila);
    if (!c.titulo) return caja;
    const nombre = nodo("input", { type: "text", id: "nombre-titulo", maxlength: String(TT.LARGO_MAXIMO),
      title: "El nombre del detalle (sale en MAYÚSCULAS). Enter o salir del cuadro para aplicarlo." });
    nombre.value = c.titulo.texto;
    nombre.addEventListener("change", () => {
      const texto = nombre.value.trim();
      if (!texto) {
        nombre.value = c.titulo.texto; // vacío no vale: vuelve el de antes
        return;
      }
      if (texto === c.titulo.texto) return;
      c.titulo = TT.conTexto(c.titulo, texto);
      marcarCambios();
      actualizar();
    });
    nombre.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") nombre.blur();
      ev.stopPropagation(); // las flechas y Supr escriben aquí, no mueven ni quitan el detalle
    });
    const filaNombre = nodo("label", { class: "fila-titulo" }, "Nombre ");
    filaNombre.appendChild(nombre);
    const filaMarco = nodo("label", { class: "casilla-ortofoto casilla-marco" });
    const marco = nodo("input", { type: "checkbox", id: "marco-titulo" });
    marco.checked = c.titulo.marco !== false;
    marco.addEventListener("change", () => {
      c.titulo = TT.conMarco(c.titulo, marco.checked);
      marcarCambios();
      actualizar();
    });
    filaMarco.append(marco, " Marco (con fondo blanco)");
    const volver = nodo("button", { type: "button", id: "titulo-a-su-sitio" }, "Volver a su sitio");
    volver.disabled = !c.titulo.desplazamiento_mm;
    volver.title = "El cuadro vuelve debajo del dibujo, centrado (o encima, si debajo no cabe).";
    volver.addEventListener("click", () => {
      c.titulo = TT.conDesplazamiento(c.titulo, null);
      marcarCambios();
      actualizar();
    });
    caja.append(filaNombre, filaMarco, volver);
    caja.appendChild(nodo("div", { class: "medida" }, c.titulo.desplazamiento_mm
      ? "Movido a mano: arrástrelo en la hoja para moverlo otra vez."
      : "Debajo del dibujo, centrado (si no cabe, encima). Arrástrelo en la hoja para moverlo."));
    return caja;
  }

  function mostrarTitulo(c, si) {
    if (!!c.titulo === !!si) return;
    if (si) {
      c.titulo = c.tituloApagado || TT.inicial(c.id, CORRECCIONES_TITULOS, true);
    } else {
      c.tituloApagado = c.titulo; // si lo vuelve a marcar, recupera su nombre (no se guarda)
      delete c.titulo;
    }
    marcarCambios();
    actualizar();
  }

  function mostrarEscala(c, si) {
    if ((c.etiqueta_escala !== false) === !!si) return;
    if (si) delete c.etiqueta_escala;
    else c.etiqueta_escala = false;
    marcarCambios();
    actualizar();
  }

  function usarOrtofoto(c, si) {
    if ((c.ortofoto === true) === !!si) return;
    c.ortofoto = !!si;
    marcarCambios();
    actualizar();
  }

  const numero1 = (v) => v.toFixed(3).replace(".", ",");

  /** Propiedades de un bloque sin exportar: escala (selector), centro, página y vista previa. */
  function pintarPropiedadesBloque(c) {
    const b = c.bloque;
    const e = estadoBloque(c);
    const sugerida = sugeridaDe(c);
    const pagina = paginaBloque(c);
    const titulo = nodo("div", { class: "fila" });
    titulo.appendChild(nodo("strong", {}, c.id));
    const etiqueta = etiquetaDe(b); // un anónimo se muestra por capa + handle, no por su *U
    titulo.appendChild(nodo("span", { class: "medida" }, esDeArchivo(c) ? " · bloque completo · sin exportar"
      : esZona(c) ? " · zona borrador del Model Space · sin exportar"
      : " · bloque «" + etiqueta + "» · sin exportar"));
    const zona = esZona(c) ? filasZona(c) : { nombre: [], escala: [], origen: [
      nodo("div", { class: "medida" }, b.dxf.nombre + (etiqueta !== b.nombre ? " · anónimo " + b.nombre : "") +
        (b.ocurrencia > 1 || b.total_ocurrencias > 1 ? " · ocurrencia " + b.ocurrencia : "") + " · handle " + b.handle)] };
    const tamano = nodo("div", { class: "medida" }, (esDeArchivo(c) ? "Tamaño con holgura (al componer se recorta al dibujo): "
        : "Tamaño real: ") + numero1(b.tamano_m[0]) + " × " + numero1(b.tamano_m[1]) + " m");
    const fila = nodo("div", { class: "fila" });
    fila.appendChild(nodo("label", { for: "escala-bloque" }, "Escala"));
    const selector = nodo("select", { id: "escala-bloque" });
    const lista = escalasDe(c).slice();
    if (!lista.includes(c.escala)) lista.push(c.escala);
    for (const n of lista.sort((x, y) => x - y)) {
      const opcion = nodo("option", { value: String(n) }, B.textoEscala(n) + (n === sugerida ? " (sugerida)"
        : B.esNormalizada(n, escalasDe(c)) ? "" : " (no normalizada)"));
      if (n === c.escala) opcion.selected = true;
      selector.appendChild(opcion);
    }
    selector.addEventListener("change", () => cambiarEscala(c, parseFloat(selector.value)));
    fila.appendChild(selector);
    // Escala escrita a mano: «1:3500» o «3500» (entero de 1 a 100000; puede no ser normalizada).
    const filaEscrita = nodo("div", { class: "fila" });
    filaEscrita.appendChild(nodo("label", { for: "escala-escrita" }, "o escriba"));
    const escrita = nodo("input", { type: "text", id: "escala-escrita", inputmode: "numeric",
      placeholder: "1:3500", title: "Escriba 1:N o N (entero de 1 a 100000) y pulse Enter" });
    escrita.value = B.textoEscala(c.escala);
    escrita.addEventListener("change", () => escribirEscala(c, escrita.value));
    filaEscrita.appendChild(escrita);
    const posicion = [campoCentro("Centro X (mm)", c.centro[0], 0), campoCentro("Centro Y (mm)", c.centro[1], 1),
      c.ventana ? nodo("div", { class: "medida" }, "Recuadro de la ventana: " + mm(c.ventana.tamano[0]) + " × " +
        mm(c.ventana.tamano[1]) + " mm (queda fijo al cambiar la escala: el dibujo crece o se achica alrededor de su centro).")
        : nodo("div", { class: "medida" }, "Página a " + B.textoEscala(c.escala) + ": " + (b.caja_exacta ? "" : "≤ ") +
        mm(pagina[0]) + " × " + mm(pagina[1]) + " mm (centro fijo al cambiar la escala)."), tamano, ...zona.origen];
    // «NO CABE» va primero entre los avisos.
    const escala = [
      nodo("div", { class: e.cabe && e.dentro ? "medida" : "medida no-cabe" }, !e.cabe
        ? "NO CABE: sobran " + mm1(e.exceso[0]) + " × " + mm1(e.exceso[1]) + " mm" +
          (sugerida ? "; sugerida " + B.textoEscala(sugerida) : "") + ". Se puede guardar, pero componer lo rechaza."
        : !e.dentro ? "Se sale del área de dibujo: muévalo." : "Cabe en el área de dibujo."),
      ...(B.esNormalizada(c.escala, escalasDe(c)) ? [] : [nodo("div", { class: "medida aviso-escala" },
        "Escala no normalizada (" + B.textoEscala(c.escala) + "): se permite; el paquete y el rótulo la usan tal cual.")]),
      ...zona.escala,
      nodo("div", { class: "medida" }, c.ventana ? "Teclas + y − cambian la escala (el recuadro queda fijo)."
        : "Teclas + y − (o el tirador de la esquina) cambian la escala.")];
    const previa = previaDe(c);
    const textoPrevia = { lista: "Vista previa lista" + (previa.datos && previa.datos.en_cache ? " (de la caché)" : "") + ".",
      pidiendo: "Pidiendo vista previa al trabajador…" }[previa.estado] || previa.mensaje || "";
    // Sin vista previa por un error: es un aviso, con su botón para volver a pedirla.
    const fallo = previa.estado === "error" && P();
    if (textoPrevia && !fallo) posicion.push(nodo("div", { class: "medida" }, textoPrevia));
    escala.unshift(fila, filaEscrita, filaBotones([["Escala sugerida", () => sugerida && cambiarEscala(c, sugerida),
      !sugerida || sugerida === c.escala ? { disabled: "" } : {}]]));
    const contenido = {
      escala,
      posicion,
      ventana: [...(c.ventana || pendienteGirable(c) ? filasVentanaPendiente(c) : []), ...(esDeArchivo(c) ? filasRecuadro(c) : [])],
      ortofoto: [casillaOrtofoto(c)],
      titulo: [casillaEscala(c), casillasTitulo(c)],
      orden: [filaOrden(c)],
    };
    const avisos = sacarAvisos(contenido).concat(avisosDe(c));
    if (fallo) {
      avisos.push(nodo("div", { class: "medida aviso-escala" }, textoPrevia),
        filaBotones([["Reintentar vista previa", () => { P().reintentar(b); actualizar(); }]]));
    }
    // Con ventana lo que debe caber es el recuadro: se ajusta con «Ajustar recuadro».
    const sinAjuste = c.ventana ? { disabled: "", title: "Con ventana, lo que debe caber es el recuadro: ajústelo con " +
      "«Ajustar recuadro»." } : {};
    pintarGrupos(c, c.id, [titulo, ...zona.nombre, ...avisos, filaBotones([
      ["Centrar", () => moverCentro(c, B.centroZona(ZONA))],
      ["Ajustar a la hoja", () => ajustarALaHoja(c), sinAjuste],
      ["Quitar", () => quitar(c)]])], contenido);
  }

  /** La lista de símbolos cambió (uno sacado de la hoja): Convenciones, la vista previa del rótulo y los avisos. */
  function simbolosCambiaron() {
    claveRotulo = null; // el mismo rótulo puede dibujarse distinto (otro dibujo con el mismo id)
    panelConvenciones.reiniciar();
    programarVistaPrevia();
    actualizar();
  }

  /** Un pendiente de «Agregar bloque»: su giro (escribirlo lo vuelve ventana), su rosa y «Quitar ventana». */
  function filasVentanaPendiente(c) {
    const caja = nodo("div", { class: "seccion-ventana" });
    caja.appendChild(nodo("div", { class: "subtitulo" }, "Ventana (pan y giro)"));
    caja.appendChild(filaGiro(c));
    caja.appendChild(nodo("div", { class: "medida" }, (c.ventana
      ? "Es una ventana: el recuadro queda fijo en la hoja y el dibujo se mueve y gira dentro. Al exportar se " +
        "exporta la región recta más chica que cubre el recuadro. "
      : "Al girarlo pasa a ser una ventana (proyecto versión 11): el recuadro queda fijo y el dibujo gira dentro. ") +
      AYUDA_VENTANA));
    const botones = nodo("div", { class: "botones" });
    const rosa = nodo("button", { type: "button", id: "rosa-del-detalle" }, "Rosa de este detalle");
    rosa.title = "Pone una rosa de 8 puntas junto a este bloque: gira con su ventana (más un ajuste propio).";
    rosa.disabled = !GEO_ROSA;
    rosa.addEventListener("click", () => agregarRosa8(c));
    botones.appendChild(rosa);
    if (c.ventana) {
      const quitarV = nodo("button", { type: "button", id: "quitar-ventana" }, "Quitar ventana");
      quitarV.title = "Vuelve a ser un bloque normal por exportar: sin giro y sin ventana.";
      quitarV.addEventListener("click", () => pendienteSinVentana(c));
      botones.appendChild(quitarV);
    }
    caja.appendChild(botones);
    return [caja];
  }

  /** «Ajustar recuadro» en el panel Selección: el botón o, en el modo, el recuadro y sus botones (lo que
   *  corta el recuadro lo dice avisosDe, arriba). */
  function filasRecuadro(c) {
    const filas = [];
    if (ajuste && ajuste.id === c.id && c.ventana) { // una ventana: el recuadro, recto en el papel
      const caja = nodo("div", { class: "ajuste-recuadro" });
      caja.append(nodo("div", { class: "medida" }, "Ajustando el recuadro de la ventana: arrastre los cuadritos de los " +
        "lados y las esquinas (de " + String(estado.paso).replace(".", ",") + " en " + String(estado.paso).replace(".", ",") +
        " mm, el «Paso» de la barra), hasta el borde del área de dibujo. Doble clic en un cuadrito: ese lado hasta el " +
        "borde. El recuadro sigue recto en la hoja; el dibujo no se mueve ni gira."));
      const listo = nodo("button", { type: "button", class: "principal", id: "btn-terminar-recuadro" }, "Terminar");
      listo.addEventListener("click", () => { terminarAjuste(); actualizar(); });
      const botones = nodo("div", { class: "botones" });
      botones.append(listo);
      caja.append(botones);
      return [caja];
    }
    if (ajuste && ajuste.id === c.id) {
      const l = limitesDe(c);
      const completo = l && RC.esCompleto(c.bloque.zona.rect, l.caja);
      const mas = l && RC.afuera(c.bloque.zona.rect, l.caja).length > 0;
      const menos = l && RC.cortes(c.bloque.zona.rect, l.caja).length > 0;
      const caja = nodo("div", { class: "ajuste-recuadro" });
      caja.append(nodo("div", { class: "medida" }, "Ajustando el recuadro: arrastre los cuadritos de los lados y las esquinas " +
        "(de " + String(estado.paso).replace(".", ",") + " en " + String(estado.paso).replace(".", ",") + " mm, el «Paso» de la barra), " +
        "hacia adentro o hacia afuera hasta el borde del área de dibujo. Doble clic en un cuadrito: ese lado hasta el borde. " +
        "La escala no cambia y el dibujo no se mueve."),
      nodo("div", { class: "medida" }, completo ? "Muestra el bloque completo."
        : mas && !menos ? "Muestra el bloque completo y más." : mas ? "Muestra más que el bloque por un lado y menos por otro."
          : "Muestra una parte del bloque."));
      const afueraTexto = avisoAfuera(c);
      if (afueraTexto) caja.append(nodo("div", { class: "medida", id: "aviso-recuadro-afuera" }, afueraTexto));
      const botones = nodo("div", { class: "botones" });
      const listo = nodo("button", { type: "button", class: "principal", id: "btn-terminar-recuadro" }, "Terminar");
      listo.addEventListener("click", () => { terminarAjuste(); actualizar(); });
      const completoB = nodo("button", { type: "button", id: "btn-restablecer-recuadro" }, "Restablecer (bloque completo)");
      completoB.disabled = !!completo;
      completoB.addEventListener("click", () => restablecerRecuadro(c));
      botones.append(listo, completoB);
      caja.append(botones);
      filas.push(caja);
      return filas;
    }
    const afueraTexto = avisoAfuera(c);
    if (afueraTexto) filas.push(nodo("div", { class: "medida", id: "aviso-recuadro-afuera" }, afueraTexto));
    const b = nodo("button", { type: "button", id: "btn-ajustar-recuadro",
      title: "Mover los lados del recuadro para ver más o menos del dibujo, sin cambiar la escala" }, "Ajustar recuadro");
    b.addEventListener("click", () => empezarAjuste(c));
    const fila = nodo("div", { class: "botones" });
    fila.appendChild(b);
    filas.push(fila);
    return filas;
  }

  /** Lo propio de una zona borrador en el panel Selección, por dónde va: su nombre (editable; arriba), la
   *  escala del dibujo y su origen (DXF, zona y capas). */
  function filasZona(c) {
    const b = c.bloque;
    const z = b.zona;
    const fila = nodo("div", { class: "fila" });
    fila.appendChild(nodo("label", { for: "nombre-zona-hoja" }, "Nombre"));
    const input = nodo("input", { type: "text", id: "nombre-zona-hoja", maxlength: "40" });
    input.value = b.nombre;
    input.title = "El nombre del paquete al exportar (<nombre>_1-N). No cambia al exportar.";
    input.addEventListener("change", () => renombrarZona(c, input.value));
    fila.appendChild(input);
    if (esDeArchivo(c)) {
      return { nombre: [fila], origen: [nodo("div", { class: "medida" }, "El dibujo completo de " + b.dxf.nombre + ".")],
        escala: z.escala_dibujo ? lineasEscalaDibujo(z.escala_dibujo, c.escala) : [] };
    }
    const n = (v) => v.toFixed(3).replace(".", ",");
    const capas = z.capas ? "solo " + z.capas.length + " capa(s)" : z.excluir ? "todas menos " + z.excluir.length
      : "todas las capas";
    return { nombre: [fila], origen: [
      nodo("div", { class: "medida" }, b.dxf.nombre + " · zona X " + n(z.rect[0]) + " a " + n(z.rect[2]) +
        ", Y " + n(z.rect[1]) + " a " + n(z.rect[3])),
      nodo("div", { class: "medida" }, "Capas: " + capas + ".")],
    escala: lineasEscalaDibujo(z.escala_dibujo, c.escala) };
  }

  /** La escala a la que está dibujada una zona y, si va a otra, el aviso ámbar. */
  function lineasEscalaDibujo(nDibujo, nZona) {
    const ZE = window.EditorZonas;
    if (!nDibujo) return [nodo("div", { class: "medida" }, "Escala del dibujo: no se sabe (sin «ESC 1:N» leído).")];
    const aviso = ZE ? ZE.avisoEscala(nZona, nDibujo) : null;
    return [nodo("div", { class: "medida" }, "Dibujada a " + B.textoEscala(nDibujo) + "."),
      ...(aviso ? [nodo("div", { class: "medida aviso-escala" }, aviso)] : [])];
  }

  /** Cambia el nombre de una zona borrador (limpio como lo dejará el servidor; único en la hoja). */
  function renombrarZona(c, texto) {
    const ZE = window.EditorZonas;
    const r = ZE ? ZE.limpiarNombre(texto) : { nombre: texto };
    if (r.error) {
      mensaje(r.error, "error");
      pintarPropiedades();
      return;
    }
    const otros = new Set(estado.colocaciones.filter((x) => x !== c).map((x) => x.id.toLowerCase()));
    if (otros.has(r.nombre.toLowerCase())) {
      mensaje("Ya hay un elemento «" + r.nombre + "» en el plano: elija otro nombre.", "error");
      pintarPropiedades();
      return;
    }
    if (r.nombre !== c.bloque.nombre) {
      const antes = c.id;
      c.bloque.nombre = r.nombre;
      c.bloque.etiqueta = r.nombre;
      c.id = r.nombre;
      for (const rosa of estado.rosas) if (rosa.detalle === antes) rosa.detalle = c.id;
      estado.orden = PL.renombrar(estado.orden, new Map([[antes, c.id]])); // en el mismo lugar de la pila
      if (estado.seleccion === antes) estado.seleccion = c.id;
      marcarCambios();
    }
    actualizar();
  }

  /**
   * Agrega una zona a la hoja («Agregar bloque»): la zona como borrador, con su
   * nombre (Zona_01… o el escrito) y su tamaño real a la escala elegida, centrada en el área de
   * dibujo (corrida si ya hay otra ahí). z: {nombre, rect, capas, excluir, modo, desmarcadas,
   * escala, catalogo}. Devuelve su id.
   */
  function agregarZona(z) {
    const catalogo = z.catalogo;
    const mmU = catalogo.unidades && catalogo.unidades.mm_por_unidad;
    const ids = new Set(estado.colocaciones.map((c) => c.id));
    const c = { id: L.idUnico(z.nombre, ids), escala: z.escala, bloque: null };
    c.bloque = datosZona(z, catalogo, mmU, c.id);
    let centro = B.centroZona(ZONA);
    const ocupado = (p) => estado.colocaciones.some((x) => esBloque(x) && x.centro[0] === p[0] && x.centro[1] === p[1]);
    for (let i = 0; i < 20 && ocupado(centro); i++) centro = [centro[0] + 10, centro[1] - 10];
    c.centro = B.centroLimitado(centro, paginaBloque(c), ZONA);
    // «Mostrar escala» empieza desmarcado si el dibujo ya trae su «ESC 1:N» y es la misma escala
    // con que se exporta (si no, la del dibujo diría otra: se deja marcado). Solo al agregar.
    const conEscala = L.etiquetaInicial(z.escala_dibujo, z.escala);
    if (conEscala === false) c.etiqueta_escala = false;
    // El cuadro de título, activado con su marco, salvo que el dibujo ya traiga su nombre y escala
    // (la misma regla de «Mostrar escala»). Solo al agregar.
    const titulo = TT.inicial(c.id, CORRECCIONES_TITULOS, conEscala);
    if (titulo) c.titulo = titulo;
    estado.colocaciones.push(c);
    estado.seleccion = c.id;
    marcarCambios();
    actualizar();
    return c.id;
  }

  function datosZona(z, catalogo, mmU, nombre) {
    const ZE = window.EditorZonas;
    const tam = ZE.tamanoM(z.rect, mmU);
    return { dxf: dxfDe(catalogo), nombre, etiqueta: nombre, handle: null, ocurrencia: 1, total_ocurrencias: 1,
      tamano_m: tam, caja_exacta: true, sugerida: B.escalaSugerida(tam, B.margenHoja(), ZONA),
      escalas: catalogo.escalas || B.ESCALAS,
      zona: { rect: z.rect.slice(), capas: z.capas || null, excluir: z.excluir || null, modo: z.modo || "excluir",
        desmarcadas: (z.desmarcadas || []).slice(), escala_dibujo: z.escala_dibujo || null } };
  }

  function campoCentro(etiqueta, valor, indice) {
    const fila = nodo("div", { class: "fila" });
    fila.appendChild(nodo("label", {}, etiqueta));
    const input = nodo("input", { type: "text", inputmode: "decimal" });
    input.value = mm(Math.round(valor * 100) / 100);
    input.addEventListener("change", () => {
      const numero = parseFloat(input.value.replace(",", "."));
      const c = seleccionada();
      if (!c || !esBloque(c) || !isFinite(numero)) {
        pintarPropiedades();
        return;
      }
      const centro = c.centro.slice();
      centro[indice] = numero;
      moverCentro(c, centro);
    });
    fila.appendChild(input);
    return fila;
  }

  /** Margen alrededor del dibujo de este detalle (Fase 11). Vacío: el de componedor.json. */
  function campoMargen(c) {
    const fila = nodo("div", { class: "fila margen-detalle" });
    fila.appendChild(nodo("label", { for: "margen-detalle" }, "Margen (mm)"));
    const general = L.margenDe(null, DATOS);
    const input = nodo("input", { type: "text", inputmode: "decimal", id: "margen-detalle",
      placeholder: mm(general) + " (general)" });
    input.value = typeof c.margen === "number" ? mm(c.margen) : "";
    input.title = "Borde blanco que se deja alrededor del dibujo en la hoja, de 0 a " + L.MARGEN_MAXIMO_MM +
      " mm. Vacío: el de componedor.json (" + mm(general) + " mm).";
    input.addEventListener("change", () => {
      const texto = input.value.trim().replace(",", ".");
      const numero = texto === "" ? null : Number(texto);
      if (numero !== null && !L.margenValido(numero)) {
        mensaje("El margen va de 0 a " + L.MARGEN_MAXIMO_MM + " mm (vacío: el general, " + mm(general) + " mm).", "error");
        pintarPropiedades();
        return;
      }
      if (numero !== null && !L.cabeDetalle(vistoDe(c), numero, ZONA)) {
        mensaje("Con " + mm(numero) + " mm de margen '" + c.id + "' no cabe en el área de dibujo.", "error");
        pintarPropiedades();
        return;
      }
      if (numero === null) delete c.margen;
      else c.margen = numero;
      const dentro = L.clampDetalle(c.pos, vistoDe(c), margenDe(c), ZONA);
      if (dentro) c.pos = dentro; // si con el margen nuevo se salía, se acomoda
      marcarCambios();
      actualizar();
    });
    fila.appendChild(input);
    return fila;
  }

  function campo(etiqueta, valor, indice) {
    const fila = nodo("div", { class: "fila" });
    fila.appendChild(nodo("label", {}, etiqueta));
    const input = nodo("input", { type: "text", inputmode: "decimal" });
    input.value = mm(valor);
    input.addEventListener("change", () => {
      const numero = parseFloat(input.value.replace(",", "."));
      const c = seleccionada();
      if (!c || !isFinite(numero)) {
        pintarPropiedades();
        return;
      }
      const pos = c.pos.slice();
      pos[indice] = numero;
      mover(c, pos);
    });
    fila.appendChild(input);
    return fila;
  }

  /** Clic en «En el plano»: selecciona y lleva sus propiedades a la vista, justo debajo de las pestañas (como al
   *  pasar de «Rótulo» a «Selección», en pintarPropiedades). Sin esto quedaban arriba, fuera de la vista. */
  function seleccionarDesdeLista(id) {
    seleccionar(id);
    document.getElementById("propiedades").scrollIntoView({ block: "start" });
  }

  /** «En el plano»: la pila de abajo hacia arriba (detalles y tablas) y después las rosas, que van encima. */
  function pintarListaPlano() {
    const lista = document.getElementById("lista-plano");
    lista.replaceChildren(...pilaDeLaHoja().map(({ tipo, objeto }) => {
      if (tipo === PL.TABLA) return filaTabla(objeto);
      const c = objeto;
      const li = nodo("li", { class: c.id === estado.seleccion ? "sel" : "" }, esBloque(c)
        ? c.id + " (centro " + mm1(c.centro[0]) + "; " + mm1(c.centro[1]) + ") · " + B.textoEscala(c.escala) +
          (esZona(c) && !esDeArchivo(c) ? " · zona borrador" : " · sin exportar")
        : c.id + " (" + mm1(c.pos[0]) + "; " + mm1(c.pos[1]) + ")");
      li.addEventListener("click", () => seleccionarDesdeLista(c.id));
      return li;
    }));
    function filaTabla(t) {
      const li = nodo("li", { class: t.id === estado.seleccion ? "sel" : "" }, t.id + " · tabla (centro " +
        mm1(t.centro[0]) + "; " + mm1(t.centro[1]) + "), " + mm1(t.ancho) + " mm de ancho");
      li.addEventListener("click", () => seleccionarDesdeLista(t.id));
      return li;
    }
    estado.rosas.forEach((r, i) => {
      const li = nodo("li", { class: r.uid === estado.seleccion ? "sel" : "" }, RS.nombre(r, i) + " · rosa (centro " +
        mm1(r.centro[0]) + "; " + mm1(r.centro[1]) + ")");
      li.addEventListener("click", () => seleccionarDesdeLista(r.uid));
      lista.appendChild(li);
    });
    if (!estado.colocaciones.length && !estado.tablas.length && !estado.rosas.length) {
      lista.appendChild(nodo("li", { class: "vacio" }, "Vacío: agregue detalles desde el panel izquierdo."));
    }
  }

  /** La lista «Advertencias»: el texto corto y, al dejar el ratón encima, el completo. */
  function pintarAdvertencias(lista) {
    const ul = document.getElementById("advertencias");
    if (!lista.length) {
      ul.replaceChildren(nodo("li", { class: "ninguna" }, "Sin advertencias."));
      return;
    }
    ul.replaceChildren(...lista.map((a) => (a.corto
      ? nodo("li", { class: a.nivel, title: a.texto }, a.corto) : nodo("li", { class: a.nivel }, a.texto))));
  }

  /**
   * Panel «Rótulo» (4.3b): formularios de los campos simples, revisiones y firmas
   * (editor_panel_rotulo.js). Lo que no se toca se guarda tal como vino.
   */
  const panelRotulo = window.EditorPanelRotulo.crear({
    panel: document.getElementById("panel-rotulo"),
    datos: DATOS_ROTULO,
    modelo: () => estado.rotulo,
    escalas: () => estado.colocaciones.map(escalaDe),
    automatico: (campo) => estado.automaticos[campo],
    alCambiar: marcarCambios,
    varias: () => estado.hojas.length > 1,
    otrosProyectos: () => proyectosDeOtras(estado.activa),
  });

  /** El proyecto (renglones 2 y 3 del título) de las otras hojas. */
  function proyectosDeOtras(i) {
    const campo = DEFINICION_ROTULO && DEFINICION_ROTULO.titulo_partido;
    if (!campo) return [];
    return estado.hojas.filter((h, k) => k !== i)
      .map((h) => window.EditorAmbito.partirTitulo(R.valor(h.rotulo, campo)).proyecto).filter((p) => p.trim());
  }

  /** Panel «Notas» (4.3c): catálogo con casillas y notas del plano (editor_panel_notas.js). */
  const panelNotas = window.EditorPanelNotas.crear({
    panel: document.getElementById("panel-notas"),
    datos: DATOS_ROTULO,
    modelo: () => estado.rotulo,
    alCambiar: marcarCambios,
  });

  /** Panel «Convenciones» (4.3d): símbolos con casillas y su lista (editor_panel_convenciones.js). */
  const panelConvenciones = window.EditorPanelConvenciones.crear({
    panel: document.getElementById("panel-convenciones"),
    datos: DATOS_ROTULO,
    modelo: () => estado.rotulo,
    alCambiar: marcarCambios,
  });

  function pintarRotulo() {
    panelRotulo.pintar();
    panelNotas.reiniciar(); // vuelve a leer las notas del rótulo actual
    panelConvenciones.reiniciar(); // y las convenciones
  }

  const seccionRosas = window.EditorSecciones.crear(document.getElementById("bloque-rosas"));

  /** Panel «Rosas de 8 puntas» (2026-12-11: ya sin «Mostrar rosa de los vientos» ni «Restaurar
   *  posición»; la rosa de la plantilla no se toca desde el editor). */
  function pintarRosa() {
    const filas = filasRosas8();
    seccionRosas.ajustar(estado.rosas.length > 0);
    document.getElementById("panel-rosa").replaceChildren(...(filas.length ? filas
      : [nodo("div", { class: "vacio" }, "El formato no trae la geometría de la rosa de 8 puntas (clave «rosa_detalle»).")]));
  }

  /** Lo del panel «Rosas de 8 puntas»: cuántas hay y «Agregar rosa suelta». */
  function filasRosas8() {
    if (!GEO_ROSA) return [];
    const n = estado.rosas.length;
    const sueltas = estado.rosas.filter((r) => !r.detalle).length;
    const agregar = nodo("button", { type: "button", id: "agregar-rosa8" }, "Agregar rosa suelta");
    agregar.title = "Pone una rosa de 8 puntas en el centro del área de dibujo (la de un detalle: en su panel, «Rosa de este detalle»).";
    agregar.addEventListener("click", () => agregarRosa8(null));
    const botones = nodo("div", { class: "botones" });
    botones.appendChild(agregar);
    return [nodo("div", { class: "medida" }, RS.resumen(n, sueltas)), botones];
  }

  // ---------------------------------------------------------------------------------------
  // Acciones.
  // ---------------------------------------------------------------------------------------

  function seleccionar(id) {
    if (ajuste && ajuste.id !== id) terminarAjuste();
    estado.seleccion = id;
    actualizar();
  }

  function agregar(detalle) {
    const ids = new Set(estado.colocaciones.map((c) => c.id));
    const id = L.idUnico(detalle.id, ids);
    const margen = L.margenDe(null, DATOS);
    let pos = L.clampDetalle(L.centrarDetalle(detalle, margen, ZONA), detalle, margen, ZONA);
    if (!pos) {
      mensaje("'" + detalle.id + "' no cabe en el área de dibujo.", "error");
      return;
    }
    // Si ya hay un detalle exactamente ahí (p. ej. otra copia), se corre 10 mm para que se vea.
    const ocupada = (p) => estado.colocaciones.some((c) => c.pos[0] === p[0] && c.pos[1] === p[1]);
    for (let i = 0; i < 20 && ocupada(pos); i++) {
      pos = L.clampDetalle([pos[0] + 10, pos[1] - 10], detalle, margen, ZONA);
    }
    estado.colocaciones.push({ id, detalle, pos, titulo: TT.inicial(detalle.id, CORRECCIONES_TITULOS, true) });
    estado.seleccion = id;
    marcarCambios();
    actualizar();
  }

  /**
   * El nombre que se muestra de un bloque: su etiqueta (capa + handle en un anónimo). El
   * plano.json no la guarda (solo el *U y el handle): al abrir un plano se busca por handle en
   * la carpeta cargada, si es la del mismo DXF; si no, el nombre.
   */
  let ultimoCatalogo = null;
  function etiquetaDe(b) {
    if (b.etiqueta) return b.etiqueta;
    const c = ultimoCatalogo;
    const x = c && c.dxf.sha256 === b.dxf.sha256 ? c.bloques.find((y) => y.handle === b.handle) : null;
    return (x && x.etiqueta) || b.nombre;
  }

  /** El DXF de la carpeta, uno por sha256 (los bloques del mismo DXF comparten su entrada). */
  const dxfsPorSha = new Map();
  function dxfDe(catalogo) {
    const sha = catalogo.dxf.sha256;
    if (!dxfsPorSha.has(sha)) dxfsPorSha.set(sha, B.entradaDxf(catalogo));
    return dxfsPorSha.get(sha);
  }

  /** «Agregar al plano» de un bloque de la carpeta del DXF: caja a la escala sugerida, centrada. */
  function agregarBloque(b, catalogo) {
    const etiqueta = b.etiqueta || b.nombre;
    if (!b.tamano_m || !b.unidades || !b.unidades.verificadas) {
      mensaje("'" + etiqueta + "': sin unidades verificadas no se sabe su tamaño en papel; no se puede colocar.", "error");
      return null;
    }
    const escalas = catalogo.escalas || B.ESCALAS;
    const ids = new Set(estado.colocaciones.map((c) => c.id));
    const c = { id: L.idUnico(b.archivo || b.nombre, ids), escala: b.escala_sugerida || escalas[escalas.length - 1],
      bloque: { dxf: dxfDe(catalogo), nombre: b.nombre, etiqueta, handle: b.handle, ocurrencia: b.ocurrencia,
        total_ocurrencias: b.total_ocurrencias, tamano_m: b.tamano_m.slice(), caja_exacta: b.caja_exacta,
        sugerida: b.escala_sugerida, escalas } };
    let centro = B.centroZona(ZONA);
    const ocupado = (p) => estado.colocaciones.some((x) => esBloque(x) && x.centro[0] === p[0] && x.centro[1] === p[1]);
    for (let i = 0; i < 20 && ocupado(centro); i++) centro = [centro[0] + 10, centro[1] - 10];
    c.centro = B.centroLimitado(centro, paginaBloque(c), ZONA);
    estado.colocaciones.push(c);
    estado.seleccion = c.id;
    if (!b.escala_sugerida) mensaje("'" + etiqueta + "' no cabe ni a 1:" + escalas[escalas.length - 1] + ": queda en rojo.", "aviso");
    marcarCambios();
    actualizar();
    return c.id;
  }

  /** Mueve un bloque por su centro: si cabe, la página queda completa dentro del área. */
  function moverCentro(c, centro) {
    if (c.ventana) { // un pendiente con ventana: se mueve su recuadro, y el dibujo con él (el pan es CAD)
      const [w, h] = c.ventana.tamano;
      const v = VV.mover(c.ventana, [centro[0] - w / 2, centro[1] - h / 2], ZONA);
      if (v) fijarVentana(c, v);
      else actualizar();
      return;
    }
    const limitado = B.centroLimitado(centro, paginaBloque(c), ZONA);
    if (limitado[0] !== c.centro[0] || limitado[1] !== c.centro[1]) {
      llevarRosas(c, [limitado[0] - c.centro[0], limitado[1] - c.centro[1]]);
      c.centro = limitado;
      marcarCambios();
    }
    actualizar();
  }

  /** La escala que el usuario escribió («1:3500» o «3500»). */
  function escribirEscala(c, texto) {
    const r = B.leerEscalaEscrita(texto, escalasDe(c));
    if (r.error) {
      mensaje(r.error, "error");
      pintarPropiedades();
      return;
    }
    if (r.aviso) mensaje(B.textoEscala(r.n) + ": " + r.aviso + " (se permite).", "aviso");
    cambiarEscala(c, r.n);
  }

  /** «Ajustar a la hoja»: la escala exacta más grande con la que cabe (puede no ser normalizada). */
  function ajustarALaHoja(c) {
    const n = B.escalaAjustada(c.bloque.tamano_m, B.margenHoja(), ZONA);
    if (!n) {
      mensaje("'" + c.id + "' no cabe en el área de dibujo ni a 1:" + B.ESCALA_MAXIMA + ".", "error");
      return;
    }
    if (!B.esNormalizada(n, escalasDe(c))) mensaje(B.textoEscala(n) + ": la más grande que cabe (escala no normalizada).", "aviso");
    // Con el centro fijo la caja puede quedar afuera: se acomoda dentro (es una sola acción).
    c.escala = n;
    moverCentro(c, c.centro);
    marcarCambios();
  }

  /** Cambia la escala de un bloque: el CENTRO no se mueve (aunque la caja quede afuera). */
  function cambiarEscala(c, n) {
    if (!esBloque(c) || !(n > 0) || n === c.escala) {
      actualizar();
      return;
    }
    c.escala = n;
    marcarCambios();
    actualizar();
  }

  /** Mueve con la regla de componer: la PÁGINA siempre queda dentro del área de dibujo. */
  function mover(c, pos) {
    if (esBloque(c)) {
      const p = paginaBloque(c);
      moverCentro(c, [pos[0] + p[0] / 2, pos[1] + p[1] / 2]);
      return;
    }
    if (conVentana(c)) { // pos: la esquina del recuadro; el dibujo va con él
      const v = VV.mover(c.ventana, pos, ZONA);
      if (v) fijarVentana(c, v);
      return;
    }
    const limitada = L.clampDetalle(pos, vistoDe(c), margenDe(c), ZONA);
    if (!limitada) return;
    if (limitada[0] !== c.pos[0] || limitada[1] !== c.pos[1]) {
      llevarRosas(c, [limitada[0] - c.pos[0], limitada[1] - c.pos[1]]);
      c.pos = limitada;
      marcarCambios();
    }
    actualizar();
  }

  /** «Traer al frente» y «Enviar atrás» de un detalle, un bloque o una tabla: en la pila de la hoja. */
  function reordenar(x, destino) {
    pilaDeLaHoja();
    estado.orden = PL.mover(estado.orden, esTabla(x) ? PL.TABLA : PL.DETALLE, x.id, destino);
    estado.colocaciones = PL.ordenar(estado.orden, PL.DETALLE, estado.colocaciones);
    estado.tablas = PL.ordenar(estado.orden, PL.TABLA, estado.tablas);
    marcarCambios();
    actualizar();
  }

  function quitar(c) {
    if (ajuste && ajuste.id === c.id) ajuste = null;
    // Sus rosas quedan sueltas (si no hay otro detalle con el mismo id), con el giro que tenían.
    const sueltas = estado.colocaciones.some((x) => x !== c && x.id === c.id) ? 0 : soltarRosasDe(c.id);
    if (sueltas) mensaje(sueltas + " rosa(s) de «" + c.id + "» quedaron sueltas, con el giro que tenían.", "aviso");
    estado.colocaciones = estado.colocaciones.filter((x) => x !== c);
    // La vista previa que esperaba turno ya no hace falta (si ningún otro usa ese bloque).
    if (esBloque(c) && P() && !estado.colocaciones.some((x) => esBloque(x) &&
        x.bloque.handle === c.bloque.handle && x.bloque.dxf.sha256 === c.bloque.dxf.sha256)) {
      P().soltar(c.bloque);
    }
    estado.seleccion = null;
    marcarCambios();
    actualizar();
  }

  // ---------------------------------------------------------------------------------------
  // Mouse: arrastrar detalles, desplazar la hoja, zoom con la rueda.
  // ---------------------------------------------------------------------------------------

  /** Detalles y tablas que contienen el punto (mm de papel), del de ENCIMA al de abajo. */
  function elementosEnPunto(p) {
    return pilaDeLaHoja().map((e) => e.objeto).filter((x) => {
      const r = esTabla(x) ? T.rect(x) : paginaDe(x);
      return p.x >= r[0] && p.x <= r[2] && p.y >= r[1] && p.y <= r[3];
    }).reverse();
  }

  function empezarArrastre(ev, c) {
    if (ev.button !== 0) return;
    ev.stopPropagation();
    const p = puntoPapel(ev);
    if (ev.altKey) {
      // Alt + clic: el de debajo del seleccionado en ese punto (en ciclo). Sin Alt, el clic
      // toma el de encima, como en el PDF.
      ev.preventDefault();
      const pila = elementosEnPunto(p);
      const actual = pila.findIndex((x) => x.id === estado.seleccion);
      c = pila[(actual + 1) % pila.length] || c;
    }
    if (esTabla(c)) return tomarTabla(ev, c);
    if (estado.seleccion !== c.id) seleccionar(c.id);
    if (ev.ctrlKey && (puedeVentana(c) || (esBloque(c) && c.ventana && kDe(c)))) { // Ctrl: pan dentro del recuadro
      ev.preventDefault();
      arrastre = { c, pan: true, inicio: [p.x, p.y], ventana: ventanaDe(c) };
      svg.setPointerCapture(ev.pointerId);
      return;
    }
    // Un bloque se arrastra por su centro (ajustado al paso); un detalle, por su esquina.
    const ref = referenciaDe(c);
    arrastre = { c, dx: p.x - ref[0], dy: p.y - ref[1] };
    svg.setPointerCapture(ev.pointerId);
  }

  /** El punto por el que se mueve: el centro de un bloque, la esquina del recuadro de una ventana o
   *  la de la página de un detalle. */
  const referenciaDe = (c) => esBloque(c) ? c.centro : conVentana(c) ? VV.rect(c.ventana).slice(0, 2) : c.pos;

  /** La manija: gira el dibujo alrededor del centro del recuadro. */
  function empezarGiro(ev, c) {
    if (ev.button !== 0) return;
    ev.stopPropagation();
    const p = puntoPapel(ev);
    arrastre = { c, giro: true, inicio: [p.x, p.y], ventana: ventanaDe(c) };
    svg.setPointerCapture(ev.pointerId);
  }

  function panear(a, p) {
    const d = [p.x - a.inicio[0], p.y - a.inicio[1]];
    if (!a.c.ventana && Math.hypot(d[0], d[1]) < 0.05) return; // un clic con Ctrl no lo vuelve ventana
    fijarVentana(a.c, VV.panArrastrado(a.ventana, detalleVentana(a.c), d));
  }

  function girarConManija(a, p, deCinco) {
    const giro = VV.giroPorManija(a.ventana.giro, a.ventana.centro, a.inicio, [p.x, p.y], deCinco);
    if (!a.c.ventana && Math.abs(giro) <= VV.SIN_GIRO) return;
    fijarVentana(a.c, Object.assign(VV.clonar(a.ventana), { giro }));
  }

  /** El tirador de la esquina: la escala estándar que deja la esquina más cerca del puntero. */
  function empezarTirador(ev, c) {
    if (ev.button !== 0) return;
    ev.stopPropagation();
    arrastre = { c, tirador: true };
    svg.setPointerCapture(ev.pointerId);
  }


  svg.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0 || arrastre) return;
    paneo = { x: ev.clientX, y: ev.clientY, vista: Object.assign({}, estado.vista) };
    svg.classList.add("paneando");
    svg.setPointerCapture(ev.pointerId);
  });

  svg.addEventListener("pointermove", (ev) => {
    const p = puntoPapel(ev);
    document.getElementById("cursor").textContent = "Cursor: X " + mm(p.x) + "  Y " + mm(p.y) + " mm";
    if (arrastre && arrastre.titulo) {
      moverTitulo(p);
    } else if (arrastre && arrastre.pan) {
      panear(arrastre, p);
    } else if (arrastre && arrastre.giro) {
      girarConManija(arrastre, p, ev.shiftKey);
    } else if (arrastre && arrastre.recuadroVentana) {
      arrastrarRecuadroVentana(arrastre, p);
    } else if (arrastre && arrastre.rosa8) {
      cambiarRosa8(arrastre.rosa8, { centro: [L.ajustarAPaso(p.x - arrastre.dx, estado.paso), L.ajustarAPaso(p.y - arrastre.dy, estado.paso)] });
    } else if (arrastre && arrastre.tabla) {
      if (arrastre.tirador) cambiarAnchoTabla(arrastre.tabla, T.anchoPorTirador(arrastre.tabla, [p.x, p.y]));
      else moverTabla(arrastre.tabla, [L.ajustarAPaso(p.x - arrastre.dx, estado.paso), L.ajustarAPaso(p.y - arrastre.dy, estado.paso)]);
    } else if (arrastre) {
      const pos = [L.ajustarAPaso(p.x - arrastre.dx, estado.paso),
        L.ajustarAPaso(p.y - arrastre.dy, estado.paso)];
      if (arrastre.recuadro) {
        arrastrarRecuadro(p);
      } else if (arrastre.tirador) {
        const c = arrastre.c;
        cambiarEscala(c, B.escalaPorTirador(c.centro, [p.x, p.y], c.bloque.tamano_m, B.margenHoja(), escalasDe(c)));
      } else if (esBloque(arrastre.c)) moverCentro(arrastre.c, pos);
      else mover(arrastre.c, pos);
    } else if (paneo) {
      const caja = svg.getBoundingClientRect();
      const factor = paneo.vista.ancho / caja.width;
      estado.vista.x = paneo.vista.x - (ev.clientX - paneo.x) * factor;
      estado.vista.y = paneo.vista.y - (ev.clientY - paneo.y) * factor;
      aplicarVista();
    }
  });

  function terminar(ev) {
    if ((arrastre || paneo) && svg.hasPointerCapture(ev.pointerId)) svg.releasePointerCapture(ev.pointerId);
    if (paneo && Math.abs(ev.clientX - paneo.x) + Math.abs(ev.clientY - paneo.y) < 3 && !arrastre) {
      if (estado.seleccion) { // clic en el fondo: quita la selección
        seleccionar(null);
      }
    }
    const eraRecuadro = !!(arrastre && arrastre.recuadro);
    arrastre = null;
    paneo = null;
    svg.classList.remove("paneando");
    if (eraRecuadro) actualizar(); // ahora sí: la vista previa del recuadro nuevo
  }
  svg.addEventListener("pointerup", terminar);
  svg.addEventListener("pointercancel", terminar);
  svg.addEventListener("pointerleave", () => (document.getElementById("cursor").textContent = "Cursor: —"));

  svg.addEventListener("wheel", (ev) => {
    ev.preventDefault();
    zoom(ev.deltaY < 0 ? 1.15 : 1 / 1.15, puntoSvg(ev));
  }, { passive: false });

  // ---------------------------------------------------------------------------------------
  // Teclado: flechas (paso; Shift = 10 pasos), Supr = quitar, Ctrl+S = guardar; con un bloque
  // sin exportar seleccionado, + y − cambian su escala. Nada de esto actúa si el foco está en
  // un cuadro de texto (ni en una lista desplegable).
  // ---------------------------------------------------------------------------------------

  // Vista limpia: el botón la deja fija; la tecla V la muestra mientras se mantiene.
  let vistaLimpiaFija = false;
  let teclaV = false;
  const botonVistaLimpia = document.getElementById("btn-vista-limpia");
  function aplicarVistaLimpia() {
    svg.classList.toggle("vista-limpia", vistaLimpiaFija || teclaV);
    botonVistaLimpia.setAttribute("aria-pressed", String(vistaLimpiaFija));
  }
  botonVistaLimpia.addEventListener("click", () => {
    vistaLimpiaFija = !vistaLimpiaFija;
    aplicarVistaLimpia();
  });
  document.addEventListener("keyup", (ev) => {
    if (ev.key === "v" || ev.key === "V") {
      teclaV = false;
      aplicarVistaLimpia();
    }
  });
  window.addEventListener("blur", () => {
    teclaV = false; // si se suelta la V fuera de la ventana
    aplicarVistaLimpia();
  });

  document.addEventListener("keydown", (ev) => {
    if (ev.ctrlKey && (ev.key === "s" || ev.key === "S")) {
      ev.preventDefault();
      guardar();
      return;
    }
    const etiqueta = ev.target.tagName;
    // Ctrl+Z / Ctrl+Y: dentro de un campo de texto son los del navegador (deshacen lo escrito).
    const sentido = HD.teclaDeshacer(ev);
    const enTexto = (etiqueta === "INPUT" && !["checkbox", "radio", "button", "submit", "range", "color", "file"]
      .includes(ev.target.type)) || etiqueta === "TEXTAREA" || ev.target.isContentEditable;
    if (sentido && !enTexto) {
      ev.preventDefault();
      deshacerORehacer(sentido);
      return;
    }
    if (etiqueta === "INPUT" || etiqueta === "SELECT" || etiqueta === "TEXTAREA" || ev.target.isContentEditable) return;
    if ((ev.key === "v" || ev.key === "V") && !ev.ctrlKey && !ev.altKey && !ev.metaKey) {
      teclaV = true;
      aplicarVistaLimpia();
      return;
    }
    if (ev.key === "Escape" && ajuste) {
      terminarAjuste();
      actualizar();
      return;
    }
    const paso = estado.paso * (ev.shiftKey ? 10 : 1);
    const movimientos = { ArrowLeft: [-paso, 0], ArrowRight: [paso, 0], ArrowUp: [0, paso], ArrowDown: [0, -paso] };
    const rosa8 = rosa8Seleccionada();
    if (rosa8) {
      if ((ev.key === "+" || ev.key === "-") && !ev.ctrlKey && !ev.altKey && !ev.metaKey) {
        ev.preventDefault();
        const d = RS.diametroDe(rosa8, GEO_ROSA) * (ev.key === "+" ? 1.1 : 1 / 1.1);
        if (d >= RS.DIAMETRO_MINIMO_MM && d <= RS.DIAMETRO_MAXIMO_MM) cambiarRosa8(rosa8, { diametro: Math.round(d * 100) / 100 });
      } else if (movimientos[ev.key]) {
        ev.preventDefault();
        const [dx, dy] = movimientos[ev.key];
        cambiarRosa8(rosa8, { centro: [rosa8.centro[0] + dx, rosa8.centro[1] + dy] });
      } else if (ev.key === "Delete") {
        quitarRosa8(rosa8);
      }
      return;
    }
    const tabla = tablaSeleccionada();
    if (tabla) {
      if ((ev.key === "+" || ev.key === "-") && !ev.ctrlKey && !ev.altKey && !ev.metaKey) {
        ev.preventDefault();
        cambiarAnchoTabla(tabla, tabla.ancho * (ev.key === "+" ? 1.1 : 1 / 1.1));
      } else if (movimientos[ev.key]) {
        ev.preventDefault();
        const [dx, dy] = movimientos[ev.key];
        moverTabla(tabla, [tabla.centro[0] + dx, tabla.centro[1] + dy]);
      } else if (ev.key === "Delete") {
        quitarTabla(tabla);
      }
      return;
    }
    const c = seleccionada();
    if (!c) return;
    if ((ev.key === "+" || ev.key === "-") && esBloque(c) && !ev.ctrlKey && !ev.altKey && !ev.metaKey) {
      ev.preventDefault();
      cambiarEscala(c, B.escalaVecina(c.escala, ev.key === "+" ? +1 : -1, escalasDe(c)));
      return;
    }
    if (movimientos[ev.key]) {
      ev.preventDefault();
      const [dx, dy] = movimientos[ev.key]; // en papel, Y hacia arriba: flecha arriba = +Y
      if (esBloque(c)) moverCentro(c, [c.centro[0] + dx, c.centro[1] + dy]);
      else mover(c, [referenciaDe(c)[0] + dx, referenciaDe(c)[1] + dy]);
    } else if (ev.key === "Delete") {
      quitar(c);
    }
  });

  // ---------------------------------------------------------------------------------------
  // Guardar y abrir plano.json.
  // ---------------------------------------------------------------------------------------

  function descargar(texto, nombre) {
    const blob = new Blob([texto], { type: "application/json" });
    const enlace = nodo("a", { download: nombre });
    enlace.href = URL.createObjectURL(blob);
    document.body.appendChild(enlace);
    enlace.click();
    enlace.remove();
    setTimeout(() => URL.revokeObjectURL(enlace.href), 1000);
  }

  /** Antes de guardar (F5): avisa las referencias locales (Guardar igual / Cancelar) y, si un plano de una versión
   *  anterior pasa a la 12 o a la 13, pide al servidor la copia del original. `enEquipo`: se guarda en
   *  «Este equipo»; dice también en qué carpeta, si importa (SP.avisoCarpeta). {seguir, linea}: `linea`, el aviso
   *  de la copia. */
  async function antesDeGuardar(texto, nombre, enEquipo) {
    const SP = window.EditorSharePoint;
    let objeto;
    try {
      objeto = JSON.parse(texto);
    } catch (err) {
      return { seguir: true, linea: "" };
    }
    if (!SP) return { seguir: true, linea: "" };
    const locales = SP.referenciasLocales(objeto);
    const carpeta = enEquipo ? SP.avisoCarpeta(objeto) : "";
    if ((locales.length || carpeta) && window.EditorDialogo) {
      const seguir = await window.EditorDialogo.preguntar({ id: "dialogo-locales", titulo: "Referencias locales",
        texto: [locales.length ? SP.AVISO_LOCALES : "", carpeta].filter(Boolean).join("\n\n"),
        lista: locales.map(SP.textoLocal),
        botones: [{ texto: "Guardar igual", valor: true, principal: true, id: "btn-guardar-igual" },
          { texto: "Cancelar", valor: false, id: "btn-cancelar-locales" }] });
      if (!seguir) return { seguir: false, linea: "" };
    }
    const abierto = estado.planoAbierto;
    if (!abierto || abierto.copiado || !SP.necesitaCopiaV12(abierto, objeto) || !window.EditorServidor) {
      return { seguir: true, linea: "" };
    }
    const conexion = window.EditorServidor.detectar(window.location);
    if (!conexion) return { seguir: true, linea: "" };
    try {
      const r = await window.EditorServidor.crearCliente(conexion, window.fetch.bind(window))
        .copiaV12(estado.archivo || nombre, abierto.texto, objeto.version);
      abierto.copiado = true;
      return { seguir: true, linea: SP.textoCopiaV12(r.archivo, abierto.version) };
    } catch (err) {
      const seguir = window.EditorDialogo ? await window.EditorDialogo.preguntar({ id: "dialogo-copia-v12",
        titulo: "No se pudo guardar la copia del original",
        texto: "No se pudo guardar la copia del plano original antes de pasarlo a la versión " + objeto.version + ": " + err.message,
        botones: [{ texto: "Guardar igual", valor: true, id: "btn-guardar-sin-copia" },
          { texto: "Cancelar", valor: false, principal: true, id: "btn-cancelar-copia" }] }) : true;
      return { seguir: !!seguir, linea: "" };
    }
  }

  async function guardar() {
    // Una hoja vacía (solo el rótulo) se guarda en la versión 7; componer avisa.
    const texto = textoPlano();
    const previo = await antesDeGuardar(texto, P8.nombreParaGuardar(estado.archivo, estado.viejo), true);
    if (!previo.seguir) return;
    lineaCopia = previo.linea;
    if (window.showSaveFilePicker) {
      try {
        const archivo = await window.showSaveFilePicker({
          suggestedName: P8.nombreParaGuardar(estado.archivo, estado.viejo),
          types: [{ description: "Plano (JSON)", accept: { "application/json": [".json"] } }],
        });
        const escritor = await archivo.createWritable();
        await escritor.write(new Blob([texto], { type: "application/json" }));
        await escritor.close();
        estado.archivo = archivo.name;
        estado.viejo = false; // ya está en la versión 8, con su nombre
        guardado(archivo.name, false);
        if (window.EditorAutoguardado) window.EditorAutoguardado.alGuardar(); // la copia automática ya no hace falta
        return;
      } catch (error) {
        if (error && error.name === "AbortError") return; // el usuario canceló: nada que hacer
        // Otro error (permisos, página abierta desde file://…): se usa la descarga normal.
      }
    }
    const nombre = P8.nombreParaGuardar(estado.archivo, estado.viejo);
    descargar(texto, nombre);
    guardado(nombre, true);
    if (window.EditorAutoguardado) window.EditorAutoguardado.alGuardar();
  }

  /** plano.json con los detalles, la rosa y (si se abrió un plano que lo traía) el rótulo.
   *  Sin los campos retirados del rótulo (disenador, revisor): R.paraGuardar los quita. */
  function textoPlano(comun) {
    // Versión 8: todas las hojas en un archivo; cada una se escribe como siempre (objetoPlano).
    guardarActiva();
    return P8.serializarProyecto(estado.hojas.map((h) => ({ nombre: h.nombre, colocaciones: h.colocaciones,
      cuadricula: h.cuadricula, tablas: (h.tablas || []).map(T.paraGuardar), rosas: (h.rosas || []).map(RS.paraGuardar), orden: h.orden,
      extra: { rosa: h.rosa, rotulo: R.paraGuardar(h.rotulo), original: h.original, copiado: h.copiado,
        ausentes: h.ausentes || [] } })),
    DATOS, Object.assign({ ortofoto: estado.ortofoto, sharepoint: estado.sharepoint }, comun));
  }

  /** Un paso para deshacer: el plano con el orden de TODAS las hojas (el archivo solo lo lleva si hace falta la versión
   *  14): así deshacer no mueve en la pila un bloque sin exportar. Nunca se guarda. */
  const textoPaso = () => textoPlano({ ordenSiempre: true });

  let lineaCopia = ""; // la línea del aviso de la copia del original (antesDeGuardar), para `guardado`

  function guardado(nombre, descargado) {
    estado.cambios = false;
    textoGuardado = textoPlano();
    // Bloques sin exportar: se guarda igual (versión 3), con aviso; componer los pedirá.
    const avisos = advertenciasBloques().map((a) => a.texto);
    if (lineaCopia) avisos.unshift(lineaCopia);
    lineaCopia = "";
    const extra = avisos.length ? "\n- " + avisos.join("\n- ") : "";
    mensaje(window.EditorSharePoint.mensajeGuardado(nombre, descargado, JSON.parse(textoGuardado)) + extra,
      avisos.length ? "aviso" : "ok");
  }

  /** Abre un plano.json: un proyecto versión 8 (una pestaña por hoja) o un plano de las
   *  versiones 1 a 7 (una sola hoja; al guardar se propone otro nombre). */
  function abrir(texto, archivo) {
    const l = P8.leerProyecto(texto, DATOS);
    if (l.errores.length) {
      mensaje("No se pudo abrir el plano:\n- " + l.errores.join("\n- "), "error");
      return false; // el plano de antes sigue abierto, con su nombre
    }
    const listo = abrirHojas(l.hojas, archivo, !P8.VERSIONES.includes(l.version), l.ortofoto || null,
      l.sharepoint || null);
    if (listo) {
      estado.planoAbierto = { texto, version: l.version, copiado: false };
      estado.origenSp = null; // «Abrir ▸ SharePoint» lo pone después (ponerOrigenSp)
      estado.origenPdf = null;
    }
    return listo;
  }

  let prepararAlAbrir = true; // false mientras se reabre el plano con sus referencias de SharePoint al día

  /** Vuelve a abrir el plano (F5, editor_panel_preparar.js) con sus referencias «sp:» al día, conservando su nombre,
   *  el plano original y si había cambios; `cambio`: las referencias cambiaron (hay algo por guardar). */
  function reabrirSp(texto, cambio) {
    const antes = { archivo: estado.archivo, viejo: estado.viejo, abierto: estado.planoAbierto,
      cambios: estado.cambios, guardado: textoGuardado };
    prepararAlAbrir = false;
    const l = P8.leerProyecto(texto, DATOS);
    if (l.errores.length) {
      mensaje("No se pudo abrir el plano:\n- " + l.errores.join("\n- "), "error");
      return false;
    }
    let listo;
    try {
      listo = abrirHojas(l.hojas, antes.archivo, antes.viejo, l.ortofoto || null, l.sharepoint || null);
    } finally {
      prepararAlAbrir = true;
    }
    if (!listo) return false;
    estado.viejo = antes.viejo;
    estado.planoAbierto = antes.abierto;
    estado.cambios = !!(antes.cambios || cambio || estado.cambios);
    textoGuardado = estado.cambios ? null : antes.guardado;
    actualizar();
    return true;
  }

  /** Varias hojas ya leídas ([{nombre, resultado}] de EditorLogica.leerPlano) como el proyecto
   *  abierto. `viejo`: no venían de un archivo versión 8 (al guardar, otro nombre). */
  function abrirHojas(hojas, archivo, viejo, ortofoto, sharepoint) {
    const { hojas: nuevas, avisos } = hojasLeidas(hojas, null);
    estado.hojas = nuevas;
    estado.activa = 0;
    cargarActiva();
    estado.ortofoto = ortofoto !== undefined ? ortofoto : (hojas.find((h) => h.resultado.ortofoto) || { resultado: {} }).resultado.ortofoto || null;
    estado.sharepoint = sharepoint || null;
    estado.archivo = archivo || null;
    estado.viejo = !!viejo;
    if (prepararAlAbrir) estado.planoAbierto = null; // `abrir` lo pone (un índice o una copia: sin original)
    calcularAutomaticos();
    if (PO() && PO().repintar) PO().repintar();
    if (window.EditorPanelLocalizacion) window.EditorPanelLocalizacion.repintar();
    pintarRotulo();
    estado.cambios = avisos.length > 0; // si se ajustó algo, hay cambios por guardar
    actualizar();
    pintarPestanas();
    historial.reiniciar(textoPaso()); // otro plano: lo de antes ya no se deshace
    textoGuardado = estado.cambios ? null : textoPlano();
    const detalles = estado.hojas.reduce((s, h) => s + h.colocaciones.length, 0);
    const resumen = estado.hojas.length > 1 ? "Proyecto abierto: " + estado.hojas.length + " hojas, " + detalles +
      " detalle(s)." : "Plano abierto: " + detalles + " detalle(s).";
    const extra = viejo ? "\nAl guardar se escribe un proyecto (versión 8) con otro nombre: «" +
      P8.nombreParaGuardar(archivo, true) + "» (el archivo original no se toca)." : "";
    if (avisos.length) mensaje(resumen + extra + "\n- " + avisos.join("\n- "), "");
    else mensaje(resumen + extra, "ok");
    // Archivos de SharePoint (F5): bajar lo que falte y luego «DXF cambió» (F2); sin ellos, solo «DXF cambió».
    if (prepararAlAbrir && window.EditorPanelPreparar) window.EditorPanelPreparar.alAbrir();
    else if (prepararAlAbrir && window.EditorPanelRevisarDxf) window.EditorPanelRevisarDxf.alAbrir();
    return true;
  }

  /** Las hojas del editor a partir de las leídas ([{nombre, resultado, cuadricula, tablas, rosas, orden}]).
   *  `fichas`: claveTabla → tabla con su ficha del servidor (al deshacer, no se pide otra vez); null:
   *  se piden todas. Devuelve {hojas, avisos}. */
  function hojasLeidas(hojas, fichas) {
    const avisos = [];
    const nuevas = hojas.map(({ nombre, resultado, cuadricula, tablas, rosas, orden }) => {
      for (const c of resultado.colocaciones) { // un DXF = una entrada (por sha256), como al agregar
        const dueño = esBloque(c) ? c.bloque : c.zona || null; // c.zona: exportado desde una zona
        if (!dueño) continue;
        if (!dxfsPorSha.has(dueño.dxf.sha256)) dxfsPorSha.set(dueño.dxf.sha256, dueño.dxf);
        dueño.dxf = dxfsPorSha.get(dueño.dxf.sha256);
        if (esBloque(c) && c.bloque.zona) c.bloque.dxf = dueño.dxf;
      }
      for (const a of resultado.avisos) avisos.push((hojas.length > 1 ? nombre + ": " : "") + a);
      const rotulo = R.crearModelo(resultado.rotulo, DEFINICION_ROTULO); // se conserva al guardar
      const copiado = resultado.copiado ? Object.assign({}, resultado.copiado, { valores: Object.fromEntries(
        resultado.copiado.revisar.map((c) => [c, R.valor(rotulo, c)])) }) : null;
      return { nombre, avisos: 0, colocaciones: resultado.colocaciones, seleccion: null,
        // Sin "rosa_vientos" en el plano: visible y en su sitio (lo mismo que hace componer); al
        // guardar se sigue escribiendo sin la clave (L.rosaParaGuardar), así que no cambia.
        rosa: ROSA ? resultado.rosa || { visible: true, pos: ROSA_ORIGEN.slice() } : null,
        rotulo, original: resultado.original, copiado,
        cuadricula: cuadricula || O.cuadriculaDe(resultado.ortofoto), tablas: tablas || [], rosas: rosas || [], orden: orden || [],
        ausentes: resultado.ausentes || [] }; // detalles sin su paquete que no se pueden volver a exportar (F5)
    });
    // La ficha de cada tabla (tamaño, vista previa, si su Excel cambió) la da el servidor.
    for (const h of nuevas) {
      for (const t of h.tablas) {
        const antes = fichas && fichas.get(claveTabla(t));
        if (antes) {
          t.info = antes.info;
          if (!t.sha256 && antes.sha256) t.sha256 = antes.sha256;
        } else if (PT()) {
          PT().cargarInfo(t);
        }
      }
    }
    return { hojas: nuevas, avisos };
  }

  // ---------------------------------------------------------------------------------------
  // Hojas del proyecto (pestañas, versión 8)
  // ---------------------------------------------------------------------------------------

  function guardarActiva() {
    const h = estado.hojas[estado.activa];
    for (const k of CAMPOS_HOJA) h[k] = estado[k];
    // Ajustando el recuadro de un exportado sin haberlo cambiado: para guardar, sigue exportado.
    if (ajuste && ajuste.original && !ajuste.cambiado) {
      h.colocaciones = estado.colocaciones.map((x) => (x.id === ajuste.id && esBloque(x) ? ajuste.original : x));
    }
  }

  function cargarActiva() {
    ajuste = null;
    const h = estado.hojas[estado.activa];
    for (const k of CAMPOS_HOJA) estado[k] = h[k];
  }

  /** Hoja, de y número de plano de la hoja activa, por su posición (lo escrito manda). */
  function calcularAutomaticos() {
    if (!estado.hojas) return;
    guardarActiva();
    const rotulos = estado.hojas.map((h) => R.serializar(h.rotulo) || {});
    estado.automaticos = P8.automaticosDeLista(rotulos, estado.activa,
      window.EditorHojas.camposAutomaticos(DEFINICION_ROTULO));
  }

  /** Repinta todo lo de la hoja activa (al cambiar de pestaña o reordenar). */
  function repintarHoja() {
    arrastre = null;
    calcularAutomaticos();
    if (PO() && PO().repintar) PO().repintar(); // la cuadrícula de esta hoja
    if (window.EditorPanelLocalizacion) window.EditorPanelLocalizacion.repintar();
    pintarRotulo();
    actualizar();
    pintarPestanas();
  }

  /** Cambia de hoja al instante: sin guardar ni preguntar (todo queda en memoria). */
  function activar(i) {
    if (i === estado.activa || !estado.hojas[i]) return;
    terminarAjuste();
    guardarActiva();
    estado.activa = i;
    cargarActiva();
    repintarHoja();
  }

  const nombresHojas = (salvo) => estado.hojas.filter((h, i) => i !== salvo).map((h) => h.nombre);

  /** Una hoja nueva o duplicada empieza con la cuadrícula de la activa; desde ahí, la suya. */
  const copiaCuadricula = (h) => ({ visible: h.cuadricula.visible, intervalo_m: h.cuadricula.intervalo_m });

  /** «+»: hoja nueva después de la activa, con el rótulo copiado sin título ni automáticos;
   *  notas, convenciones y revisiones quedan «por revisar» (como «Nueva hoja a partir de esta»). */
  function nuevaHoja() {
    terminarAjuste();
    guardarActiva();
    const fuente = estado.hojas[estado.activa];
    const { plano, revisar } = window.EditorHojas.planoNuevaHoja({ formato: "", rotulo: R.serializar(fuente.rotulo) || {} },
      fuente.nombre, DEFINICION_ROTULO, proyectosDeOtras(estado.activa));
    const rotulo = R.crearModelo(plano.rotulo, DEFINICION_ROTULO);
    const hoja = { nombre: P8.nombreHojaNueva(nombresHojas()), avisos: 0, colocaciones: [], tablas: [], rosas: [], orden: [], seleccion: null,
      rosa: ROSA ? rosaOculta() : null, rotulo, original: null, // la rosa de la hoja: oculta (2026-12-11)
      cuadricula: copiaCuadricula(fuente), copiado: revisar.length ? { hoja: fuente.nombre, revisar: revisar.slice(),
        valores: Object.fromEntries(revisar.map((c) => [c, R.valor(rotulo, c)])) } : null };
    estado.hojas.splice(estado.activa + 1, 0, hoja);
    estado.activa += 1;
    cargarActiva();
    estado.cambios = true;
    repintarHoja();
    mensaje("Hoja nueva «" + hoja.nombre + "»: se copió lo del proyecto; falta el título del plano" +
      (revisar.length ? "; revise " + revisar.join(", ") + " (están en Advertencias)." : "."), "ok");
  }

  /** Los nombres de zona de todo el proyecto (cada zona da un paquete: no se repiten). */
  function zonasDelProyecto() {
    guardarActiva();
    const usados = new Set();
    for (const h of estado.hojas) {
      for (const c of h.colocaciones) {
        if (esZona(c)) usados.add(c.bloque.nombre);
        else if (c.zona) usados.add(c.zona.nombre);
      }
    }
    return usados;
  }

  /** Duplica la hoja activa (detalles, bloques y zonas en el mismo sitio; las zonas con otro
   *  nombre, para que cada una dé su paquete). */
  function duplicarHoja() {
    terminarAjuste();
    const usados = zonasDelProyecto();
    const fuente = estado.hojas[estado.activa];
    const ids = new Map(); // los que cambian de nombre, para la pila
    const colocaciones = fuente.colocaciones.map((c) => {
      const copia = Object.assign({}, c, { original: null, posOriginal: null, centroOriginal: null });
      if (c.pos) copia.pos = c.pos.slice();
      if (c.centro) copia.centro = c.centro.slice();
      if (c.ventana) {
        copia.ventana = VV.clonar(c.ventana);
        copia.ventanaLeida = null;
      }
      if (esZona(c)) {
        const nombre = P8.nombreZonaLibre(c.bloque.nombre, usados);
        usados.add(nombre);
        copia.bloque = Object.assign({}, c.bloque, { nombre, etiqueta: nombre, zona: Object.assign({}, c.bloque.zona) });
        copia.id = nombre;
        ids.set(c.id, nombre);
      } else if (c.zona) {
        const nombre = P8.nombreZonaLibre(c.zona.nombre, usados);
        usados.add(nombre);
        copia.zona = Object.assign({}, c.zona, { nombre });
      }
      return copia;
    });
    let nombre = fuente.nombre + " (copia)";
    const otros = new Set(nombresHojas().map((n) => n.toLowerCase()));
    for (let n = 2; otros.has(nombre.toLowerCase()); n++) nombre = fuente.nombre + " (copia " + n + ")";
    const tablas = (fuente.tablas || []).map((t) => Object.assign({}, t, { centro: t.centro.slice() }));
    const rosas = (fuente.rosas || []).map(RS.clonar);
    const hoja = { nombre, avisos: 0, colocaciones, tablas, rosas, orden: PL.renombrar(fuente.orden, ids), seleccion: null,
      rosa: fuente.rosa ? JSON.parse(JSON.stringify(fuente.rosa)) : null, // tal cual, como el resto
      // Todo el rótulo menos los automáticos: el número de plano no se repite.
      rotulo: R.crearModelo(window.EditorAmbito.rotuloDuplicado(R.serializar(fuente.rotulo), DEFINICION_ROTULO),
        DEFINICION_ROTULO), original: null, copiado: null,
      cuadricula: copiaCuadricula(fuente) };
    estado.hojas.splice(estado.activa + 1, 0, hoja);
    estado.activa += 1;
    cargarActiva();
    estado.cambios = true;
    repintarHoja();
    mensaje("Hoja «" + nombre + "» duplicada." + (colocaciones.some((c) => esZona(c) || c.zona)
      ? " Sus zonas llevan otro nombre (cada zona da un paquete)." : ""), "ok");
  }

  function borrarHoja() {
    if (estado.hojas.length === 1) {
      mensaje("El proyecto tiene una sola hoja: no se puede borrar.", "error");
      return;
    }
    const h = estado.hojas[estado.activa];
    if (!confirm("¿Borrar la hoja «" + h.nombre + "» con sus " + h.colocaciones.length + " detalle(s)? " +
      "(Se pierde al guardar; si no guarda, el archivo sigue como estaba.)")) return;
    estado.hojas.splice(estado.activa, 1);
    estado.activa = Math.min(estado.activa, estado.hojas.length - 1);
    cargarActiva();
    estado.cambios = true;
    repintarHoja();
  }

  /** Mueve la hoja activa a la izquierda (-1) o a la derecha (+1): hoja / de / número se reordenan. */
  function moverHoja(paso) {
    const j = estado.activa + paso;
    if (j < 0 || j >= estado.hojas.length) return;
    guardarActiva();
    const [h] = estado.hojas.splice(estado.activa, 1);
    estado.hojas.splice(j, 0, h);
    estado.activa = j;
    estado.cambios = true;
    repintarHoja();
  }

  /** Renombra una hoja (nombre único, no vacío); las hojas copiadas de ella la siguen nombrando. */
  function renombrarHoja(i, texto) {
    const h = estado.hojas[i];
    const nombre = typeof texto === "string" ? texto.trim() : "";
    if (!h || !nombre || nombre === h.nombre) return false;
    if (nombresHojas(i).some((n) => n.toLowerCase() === nombre.toLowerCase())) {
      mensaje("Ya hay una hoja «" + nombre + "»: elija otro nombre.", "error");
      return false;
    }
    guardarActiva();
    for (const otra of estado.hojas) if (otra.copiado && otra.copiado.hoja === h.nombre) otra.copiado.hoja = nombre;
    h.nombre = nombre;
    estado.cambios = true;
    pintarPestanas();
    actualizar();
    return true;
  }

  function pintarPestanas() {
    const barra = document.getElementById("pestanas-hojas");
    if (!barra || !estado.hojas) return;
    const hijos = estado.hojas.map((h, i) => {
      const b = nodo("button", { type: "button", class: "pestana" + (i === estado.activa ? " activa" : ""),
        "data-indice": String(i), title: "Doble clic para cambiarle el nombre" }, h.nombre);
      if (h.avisos) b.appendChild(nodo("span", { class: "pestana-avisos", title: h.avisos + " advertencia(s)" }, " " + h.avisos));
      b.addEventListener("click", () => activar(i));
      b.addEventListener("dblclick", () => {
        const nuevo = prompt("Nombre de la hoja:", h.nombre);
        if (nuevo !== null) renombrarHoja(i, nuevo);
      });
      return b;
    });
    const mas = nodo("button", { type: "button", class: "pestana-mas", id: "btn-hoja-nueva",
      title: "Hoja nueva con el mismo rótulo (sin título) y el área de dibujo vacía" }, "+");
    mas.addEventListener("click", nuevaHoja);
    const acciones = nodo("span", { class: "pestanas-acciones" });
    for (const [id, texto, titulo, accion, activo] of [
      ["btn-hoja-izq", "◀", "Mover la hoja a la izquierda", () => moverHoja(-1), estado.activa > 0],
      ["btn-hoja-der", "▶", "Mover la hoja a la derecha", () => moverHoja(+1), estado.activa < estado.hojas.length - 1],
      ["btn-hoja-duplicar", "Duplicar", "Duplicar esta hoja", duplicarHoja, true],
      ["btn-hoja-borrar", "Borrar", "Borrar esta hoja", borrarHoja, estado.hojas.length > 1]]) {
      const b = nodo("button", { type: "button", id, title: titulo }, texto);
      b.disabled = !activo;
      b.addEventListener("click", accion);
      acciones.appendChild(b);
    }
    barra.replaceChildren(...hijos, mas, acciones);
  }

  document.getElementById("btn-guardar").addEventListener("click", guardar);
  document.getElementById("btn-abrir").addEventListener("click", () => {
    if (estado.cambios && !confirm("Hay cambios sin guardar. ¿Abrir otro plano de todos modos?")) return;
    document.getElementById("archivo-plano").click();
  });
  document.getElementById("archivo-plano").addEventListener("change", (ev) => {
    const archivo = ev.target.files[0];
    ev.target.value = "";
    if (!archivo) return;
    archivo.text().then((texto) => {
      if (abrir(texto, archivo.name) && estado.viejo && window.EditorPanelHojas) window.EditorPanelHojas.ofrecerIndice();
    }, (e) => mensaje("No se pudo leer el archivo: " + e.message, "error"));
  });

  window.addEventListener("beforeunload", (ev) => {
    if (!estado.cambios) return;
    ev.preventDefault();
    ev.returnValue = "";
  });

  // ---------------------------------------------------------------------------------------
  // Barra superior e inicio.
  // ---------------------------------------------------------------------------------------

  document.getElementById("btn-acercar").addEventListener("click", () => zoom(1.25));
  document.getElementById("btn-alejar").addEventListener("click", () => zoom(1 / 1.25));
  document.getElementById("btn-ajustar").addEventListener("click", ajustarVista);
  document.getElementById("paso").addEventListener("change", (ev) => {
    estado.paso = parseFloat(ev.target.value);
  });
  window.addEventListener("resize", ajustarVista);

  /**
   * Una carpeta de DXF nueva (cargada o vuelta a cargar): los bloques colocados de ese mismo
   * archivo con otro sha256 (el DXF cambió) pasan al DXF nuevo, con su tamaño actualizado.
   */
  function catalogoCambiado(catalogo) {
    if (!catalogo) return;
    const nuevo = dxfDe(catalogo);
    ultimoCatalogo = catalogo;
    let cambiados = 0;
    for (const c of estado.colocaciones) {
      if (!esBloque(c) && c.zona) { // exportada desde una zona: para «Volver a exportar zonas»
        const dz = c.zona.dxf;
        if (dz && dz !== nuevo && dz.archivo === nuevo.archivo && dz.sha256 !== nuevo.sha256) {
          if (nuevo.id === null) nuevo.id = dz.id;
          c.zona.dxf = nuevo;
          cambiados++;
        }
        continue;
      }
      const d = esBloque(c) ? c.bloque.dxf : null;
      if (!d || d === nuevo || d.archivo !== nuevo.archivo || d.sha256 === nuevo.sha256) continue;
      const b = catalogo.bloques.find((x) => x.handle === c.bloque.handle);
      if (nuevo.id === null) nuevo.id = d.id; // el plano sigue nombrándolo igual
      c.bloque.dxf = nuevo;
      c.original = null; // cambió su DXF: al guardar se escribe con los datos nuevos
      if (b && b.tamano_m) Object.assign(c.bloque, { tamano_m: b.tamano_m.slice(), caja_exacta: b.caja_exacta,
        sugerida: b.escala_sugerida });
      cambiados++;
    }
    if (cambiados) {
      marcarCambios();
      mensaje(cambiados + " bloque(s) o zona(s) del plano pasan al DXF que se volvió a cargar (cambió desde que " +
        "se colocaron). Las zonas ya exportadas se actualizan con «Volver a exportar zonas».", "aviso");
    }
    actualizar();
  }

  /**
   * Los detalles de paquetes exportados desde el editor (etapa 3) en el catálogo: uno nuevo se
   * agrega; uno que ya estaba (mismo manifiesto: se volvió a exportar a la misma escala) se
   * reemplaza con sus datos nuevos, y lo que lo usa en el plano queda al día. Devuelve la entrada
   * del catálogo de cada uno.
   */
  function registrarDetalles(detalles) {
    const r = L.registrarEnCatalogo(CATALOGO, detalles);
    if (r.nuevos || r.cambiados) pintarCatalogo();
    if (r.cambiados) actualizar();
    return r.entradas;
  }

  // Lo que se corrige sin avisar al poner un exportado: el redondeo de las posiciones (0,01 mm).
  const MOVIDO_SIN_AVISO_MM = 0.01;

  /**
   * Un bloque exportado pasa a ser un detalle normal: su paquete, con la página donde la pone el
   * centro CAD (centro − desde_centro_mm). Si su dibujo se saliera del área, se corre lo mínimo
   * para que quepa. `hoja`: el índice de la hoja del borrador («Exportar todas las hojas», 8c); sin
   * él, la activa. Devuelve false si no encontró el bloque; si no, {movido: [dx, dy] (mm) o null
   * (no se movió, o solo por redondeo, hasta 0,01 mm), texto: «se movió … para que quepa» o null}.
   */
  function aplicarExportado(idPlano, resultado, hoja) {
    const lista = hoja === undefined || hoja === estado.activa ? estado.colocaciones : estado.hojas[hoja].colocaciones;
    const i = lista.findIndex((c) => c.id === idPlano && (esBloque(c)
      ? (esZona(c) ? resultado.tipo === "zona" : c.bloque.handle === resultado.handle) && c.escala === resultado.escala
      : !!c.zona && resultado.tipo === "zona" && c.detalle.escala === resultado.escala)); // volver a exportar
    if (i < 0) return false; // se quitó o se cambió mientras se exportaba
    const c = lista[i];
    // El centro: el del borrador, o (volver a exportar) el de la página del detalle de hoy. Antes
    // de registrar: con el mismo manifiesto, la entrada del catálogo se reemplaza por la nueva.
    const centroDe = esBloque(c) ? c.centro
      : [c.pos[0] + c.detalle.tamano_pagina_mm[0] / 2, c.pos[1] + c.detalle.tamano_pagina_mm[1] / 2];
    const [detalle] = registrarDetalles([resultado.detalle]);
    const pos = B.posicionExportada(centroDe, resultado.desde_centro_mm);
    const limitada = L.clampDetalle(pos, L.detalleRecortado(detalle, c.ortofoto === true && !!estado.ortofoto),
      margenDe(c), ZONA) || pos;
    const movido = [limitada[0] - pos[0], limitada[1] - pos[1]];
    // Una ventana se queda igual: su pan es un punto CAD, el dibujo nuevo cae en el mismo sitio.
    const seMovio = !c.ventana && Math.max(Math.abs(movido[0]), Math.abs(movido[1])) > MOVIDO_SIN_AVISO_MM;
    const nueva = { id: c.id, detalle, pos: limitada };
    if (c.ventana) {
      nueva.ventana = c.ventana;
      nueva.pos = VV.origenPagina(c.ventana, detalle);
    }
    if (typeof c.margen === "number") nueva.margen = c.margen; // volver a exportar: su margen
    if (c.etiqueta_escala === false) nueva.etiqueta_escala = false;
    if (c.ortofoto === true) nueva.ortofoto = true; // exportado: sigue con su ortofoto
    if (c.titulo) nueva.titulo = c.titulo; // y con su cuadro de título
    if (c.ventana && c.cuadricula === true) nueva.cuadricula = true; // «Cuadrícula» de una ventana ajustada
    // Una zona exportada recuerda su zona (se guarda en el plano y se puede volver a exportar).
    if (esZona(c)) {
      nueva.zona = Object.assign({ nombre: c.bloque.nombre, tamano_m: c.bloque.tamano_m.slice(), dxf: c.bloque.dxf },
        c.bloque.zona);
      // Un pendiente con ventana: la zona exportada es la envolvente que calculó el servidor.
      if (c.ventana && Array.isArray(resultado.zona)) {
        nueva.zona.rect = resultado.zona.slice();
        const cat = PB() ? PB().catalogo(c.bloque.dxf) : null;
        const mmU = cat && cat.unidades && cat.unidades.mm_por_unidad;
        if (mmU) nueva.zona.tamano_m = window.EditorZonas.tamanoM(nueva.zona.rect, mmU);
      }
    } else if (c.zona) {
      nueva.zona = c.zona;
    }
    lista[i] = nueva;
    marcarCambios();
    actualizar();
    // El paquete viejo pasó a _para_borrar y el nuevo tiene su nombre: un paso de antes apuntaría a
    // ese nombre con otro contenido. No se deshace más atrás de aquí.
    if (Array.isArray(resultado.movidos) && resultado.movidos.length) {
      historial.anotar(textoPaso());
      historial.cortar("se volvió a exportar «" + c.id + "» y su paquete anterior pasó a _para_borrar (lo de " +
        "antes apuntaría a un paquete que ya no es el de ese plano).");
    }
    return { movido: seMovio ? movido : null, texto: seMovio ? B.textoMovido(movido) : null };
  }

  /** Las hojas del proyecto para «Exportar todas las hojas» (8c): [{indice, nombre, colocaciones}]. */
  function hojasParaExportar() {
    guardarActiva();
    return estado.hojas.map((h, i) => ({ indice: i, nombre: h.nombre, colocaciones: h.colocaciones }));
  }

  /** La ortofoto del plano cambió (panel de la ortofoto): {archivo, …} o null para quitarla. */
  function fijarOrtofoto(o) {
    estado.ortofoto = o;
    marcarCambios();
    actualizar();
  }

  /** La cuadrícula de la hoja ACTIVA (panel de la ortofoto): {visible?, intervalo_m?}. Objeto nuevo:
   *  el de otra hoja nunca se toca. */
  function fijarCuadricula(cambios) {
    estado.cuadricula = Object.assign({}, estado.cuadricula, cambios);
    marcarCambios();
    actualizar();
  }

  /** «Copiar el rótulo a todas las hojas»: cambiosDe({nombre, rotulo}) → [[campo, valor]] de cada
   *  otra hoja. Devuelve cuántas cambiaron. */
  function copiarRotulo(cambiosDe) {
    guardarActiva();
    let n = 0;
    for (const [i, h] of estado.hojas.entries()) {
      if (i === estado.activa) continue;
      const cambios = cambiosDe({ nombre: h.nombre, rotulo: R.serializar(h.rotulo) || {} });
      for (const [campo, v] of cambios) R.cambiar(h.rotulo, campo, v);
      if (cambios.length) n++;
    }
    if (n) marcarCambios();
    repintarHoja();
    return n;
  }

  window.EditorUI = { agregarBloque, agregarTabla, cambiarRangoTabla, tablas: () => estado.tablas,
    // ¿Alguna tabla del proyecto usa esa ficha? (la de una tabla quitada o con otro rango ya no se convierte).
    fichaEnUso: (f) => estado.tablas.concat(...estado.hojas.map((h) => h.tablas || [])).some((t) => t.info === f), rosas: () => estado.rosas,
    // «Sacar convención de la hoja» (editor_panel_simbolo_hoja.js): la lista de símbolos del editor (la
    // misma de Convenciones), avisar que cambió, la hoja activa, y el lienzo para dibujar el rectángulo.
    simbolos: () => (DATOS_ROTULO ? DATOS_ROTULO.simbolos : null), simbolosCambiaron,
    hojaActiva: () => estado.activa,
    lienzo: () => ({ svg, puntoPapel, rectPapelAPantalla: (r) => L.rectPapelAPantalla(r, ESCALA),
      anchoMm: DATOS.hoja.ancho_mm, altoMm: DATOS.hoja.alto_mm }),
    agregarRosa8,
    repintarRotulo: () => panelRotulo.pintar(), copiarRotulo,
    hojasRotulo: () => {
      guardarActiva();
      return estado.hojas.map((h, i) => ({ nombre: h.nombre, activa: i === estado.activa, rotulo: R.serializar(h.rotulo) || {} }));
    }, catalogoCambiado, refrescar: () => actualizar(),
    // Varias hojas (editor_panel_hojas.js): el plano como texto y objeto, abrir otro con su
    // nombre, si hay cambios, el rótulo y los valores automáticos (hoja, de, número de plano).
    textoPlano: () => textoPlano(), abrirTexto: abrir, reabrirSp, antesDeGuardar,
    // Detalles exportados cuyo paquete no está en este equipo (F5): [{id, nombre (de su zona), estilo}].
    zonasSinPaquete: () => {
      guardarActiva();
      return [].concat(...estado.hojas.map((h) => h.colocaciones.filter((c) => c.faltaPaquete && c.bloque)
        .map((c) => ({ id: c.id, nombre: c.bloque.nombre, estilo: c.bloque.zona.estilo || null }))));
    },
    archivo: () => estado.archivo, hayCambios: () => !!estado.cambios,
    hojasParaExportar,
    // Guardar en SharePoint (editor_panel_abrir.js): de dónde vino el plano (R2a), el nombre propuesto y marcar
    // lo subido.
    origenSp: () => estado.origenSp,
    ponerOrigenSp: (o) => { estado.origenSp = window.EditorSharePoint ? window.EditorSharePoint.origenLimpio(o) : null; },
    origenPdf: () => estado.origenPdf,
    ponerOrigenPdf: (o) => { estado.origenPdf = window.EditorSharePoint ? window.EditorSharePoint.origenLimpio(o) : null; },
    nombreParaGuardar: () => P8.nombreParaGuardar(estado.archivo, estado.viejo),
    guardadoFuera: (nombre, texto) => {
      estado.archivo = nombre;
      estado.viejo = false;
      textoGuardado = texto;
      estado.cambios = textoPlano() !== texto;
      if (!estado.cambios && window.EditorAutoguardado) window.EditorAutoguardado.alGuardar();
    },
    // Copia automática (8d): abrir lo recuperado con el nombre del archivo real (y si era un plano
    // viejo), con cambios por guardar: el archivo real no se toca hasta guardar.
    abrirRecuperado: (texto, archivo, viejo) => {
      if (!abrir(texto, archivo)) return false;
      estado.planoAbierto = null; // es la copia automática, no el archivo original
      estado.viejo = !!viejo;
      estado.cambios = true;
      textoGuardado = null; // el archivo real no es esta copia
      mensaje("Recuperado de la copia automática: " + estado.hojas.length + " hoja(s). Guarde el proyecto para no " +
        "perderlo" + (viejo ? " (se propone «" + P8.nombreParaGuardar(archivo, true) + "»; el original no se pisa)." : "."), "aviso");
      return true;
    },
    mensaje, viejo: () => estado.viejo,
    // Un proyecto con índice (.hojas.json) en pestañas: [{nombre, texto}] de sus hojas.
    abrirIndice: (hojas, indice) => {
      const leidas = [];
      const errores = [];
      for (const h of hojas) {
        const r = L.leerPlano(h.texto, DATOS);
        if (r.errores.length) errores.push(h.nombre + ": " + r.errores.join("; "));
        if (r.copiado) r.copiado.hoja = r.copiado.hoja.replace(/\.json$/i, "");
        leidas.push({ nombre: h.nombre, resultado: r });
      }
      if (errores.length) {
        mensaje("No se pudo abrir el proyecto:\n- " + errores.join("\n- "), "error");
        return false;
      }
      return abrirHojas(leidas, indice, true);
    },
    colocaciones: () => estado.colocaciones, zona: () => ZONA, aplicarExportado, registrarDetalles,
    // Zonas borrador: agregar («Agregar bloque») y los nombres que ya usa el plano.
    // Los nombres de todo el proyecto (las zonas no se repiten entre hojas: cada una, un paquete).
    agregarZona, nombresEnUso: () => [...new Set(estado.colocaciones.map((c) => c.id)
      .concat([...zonasDelProyecto()]))],
    ortofoto: () => estado.ortofoto, fijarOrtofoto, cajasOrtofoto,
    cuadriculaHoja: () => estado.cuadricula, fijarCuadricula, nombreHoja: () => estado.hojas[estado.activa].nombre,
    marcadosOrtofoto: () => marcados().length, extendida, coberturaOrtofoto, cuadriculas: () => ultimasCuadriculas,
    hayCuadriculaSinFoto: () => soloCuadricula().length > 0,
    // Imagen de localización (y su escala): valores del rótulo que no edita el formulario.
    rotuloValor: (campo) => R.valor(estado.rotulo, campo),
    cambiarRotulo: (campo, valor) => {
      R.cambiar(estado.rotulo, campo, valor);
      marcarCambios();
      actualizar();
    } };

  // Para la verificación automática del reporte (no la usa la interfaz).
  window.EditorPrueba = { estado, agregar: (id) => agregar(CATALOGO.find((d) => d.id === id)),
    // Deshacer: el paso pendiente ya, y cuántos pasos hay.
    anotarPaso, deshacer: () => deshacerORehacer(-1), rehacer: () => deshacerORehacer(1),
    historial: () => ({ atras: historial.pasosAtras(), adelante: historial.pasosAdelante(), corte: historial.motivoCorte() }),
    cambiarEscala: (id, n) => cambiarEscala(estado.colocaciones.find((c) => c.id === id), n),
    escribirEscala: (id, texto) => escribirEscala(estado.colocaciones.find((c) => c.id === id), texto),
    ajustarALaHoja: (id) => ajustarALaHoja(estado.colocaciones.find((c) => c.id === id)),
    moverCentro: (id, centro) => moverCentro(estado.colocaciones.find((c) => c.id === id), centro),
    usarOrtofoto: (id, si) => usarOrtofoto(estado.colocaciones.find((c) => c.id === id), si),
    mostrarEscala: (id, si) => mostrarEscala(estado.colocaciones.find((c) => c.id === id), si),
    // Hojas (versión 8): las mismas acciones que las pestañas, sin cuadros de diálogo.
    activar, nuevaHoja, duplicarHoja, moverHoja, renombrarHoja,
    borrarHojaSinPreguntar: () => { const c = window.confirm; window.confirm = () => true; try { borrarHoja(); } finally { window.confirm = c; } },
    seleccionar, caja: (id) => paginaDe(estado.colocaciones.find((c) => c.id === id)),
    previa: (id) => previaDe(estado.colocaciones.find((c) => c.id === id)),
    mover: (id, pos) => mover(estado.colocaciones.find((c) => c.id === id), pos),
    texto: () => textoPlano(), reordenar: (id, destino) => reordenar(estado.tablas.find((x) => x.id === id) ||
      estado.colocaciones.find((c) => c.id === id), destino),
    advertencias: () => ultimasAdvertencias,
    abrir,
    rotulo: () => R.serializar(estado.rotulo), validacionRotulo: () => panelRotulo.validacion(),
    validacionNotas: () => panelNotas.validacion(), validacionConvenciones: () => panelConvenciones.validacion(),
    // 4.3f: dibuja la vista previa ya (sin esperar al cuadro) y devuelve lo que dibujó.
    vistaPrevia: () => {
      dibujarVistaPrevia();
      return { etiquetas: etiquetasActuales, activa: !!(casillaVistaPrevia && casillaVistaPrevia.checked) };
    },
    // Encuadra un rectángulo de papel [x0, y0, x1, y1] (mm), como si se acercara con la rueda.
    verPapel: (rect) => {
      const r = L.rectPapelAPantalla(rect, ESCALA);
      const caja = svg.getBoundingClientRect();
      const proporcion = caja.width / caja.height;
      let ancho = r.ancho;
      let alto = r.alto;
      if (ancho / alto > proporcion) alto = ancho / proporcion;
      else ancho = alto * proporcion;
      estado.vista = { x: r.x + r.ancho / 2 - ancho / 2, y: r.y + r.alto / 2 - alto / 2, ancho, alto };
      aplicarVista();
    },
    ajustar: ajustarVista, escala: ESCALA };

  if (CON_VISTA_PREVIA) {
    const diferencia = LR.diferenciaDeFuente(FUENTE_ROTULO);
    if (diferencia !== null && diferencia > 0.005) {
      mensaje("La vista previa del rótulo usa una «Arial» que mide distinto de la de componer (" +
        (diferencia * 100).toFixed(1).replace(".", ",") + " %): las posiciones son las de componer, pero las letras pueden verse algo distintas.", "aviso");
    }
  }
  pintarCatalogo();
  calcularAutomaticos();
  pintarRotulo();
  pintarPestanas();
  ajustarVista();
  actualizar();
  historial.reiniciar(textoPaso());
  textoGuardado = textoPlano();
  // Lo que cambia el plano sin pasar por marcarCambios (hojas, algunos paneles): se mira al soltar
  // el ratón, con un clic (también del teclado), al cambiar un campo o al soltar una tecla. Si el plano
  // no cambió, no hay paso.
  for (const tipo of ["pointerup", "click", "change", "keyup"]) document.addEventListener(tipo, programarPaso, true);
})();
