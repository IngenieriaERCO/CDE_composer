/*
 * Editor de planos — conexión con el servidor local (etapa 1 de «Cargar DXF»). Sin pantalla:
 * funciona en el navegador (window.EditorServidor) y en Node (module.exports), para probarla
 * desde pytest con un fetch falso.
 *
 * El editor abierto con doble clic (file://) no tiene servidor: `detectar` devuelve null y
 * todo sigue igual que antes. Con «Abrir editor.bat» la página llega desde 127.0.0.1 con el
 * token en la dirección (?t=…); cada pedido a la API lo manda en la cabecera
 * X-Componedor-Token. El editor nunca manda rutas de archivos: el DXF lo elige el cuadro
 * nativo que abre el servidor; para la vista previa (etapa 2) solo manda el `ref` de un bloque
 * de la carpeta ya cargada, y el PNG lo baja con el token en la cabecera (por eso no puede ir
 * en un <image href> directo: se convierte en un blob).
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    raiz.EditorServidor = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const CABECERA = "X-Componedor-Token";
  const FINALES = ["terminada", "fallida", "cancelada"];
  const SIN_CONEXION = "No se pudo hablar con el servidor local: ¿se cerró la ventana de " +
    "«Abrir editor.bat»? El resto del editor sigue funcionando.";

  class ErrorServidor extends Error {
    constructor(mensaje, estadoHttp) {
      super(mensaje);
      this.estadoHttp = estadoHttp;
    }
  }

  /** {token} si la página llegó del servidor local con su token; null si no (file://). */
  function detectar(ubicacion) {
    if (!ubicacion || ubicacion.protocol !== "http:" || ubicacion.hostname !== "127.0.0.1") return null;
    const token = new URLSearchParams(ubicacion.search || "").get("t");
    return token ? { token } : null;
  }

  /** Cliente de la API. `fetchFn` es window.fetch (o uno falso en las pruebas). */
  function crearCliente(conexion, fetchFn) {
    async function pedir(metodo, ruta, cuerpo, comoBlob) {
      const opciones = { method: metodo, cache: "no-store", headers: { [CABECERA]: conexion.token } };
      if (metodo === "POST") {
        opciones.headers["Content-Type"] = "application/json";
        opciones.body = JSON.stringify(cuerpo || {});
      }
      let r;
      try {
        r = await fetchFn(ruta, opciones);
      } catch (e) {
        throw new ErrorServidor(SIN_CONEXION, 0);
      }
      if (comoBlob && r.ok) return r.blob();
      let datos = null;
      try {
        datos = await r.json();
      } catch (e) {
        datos = null;
      }
      if (!r.ok) throw new ErrorServidor((datos && datos.error) || ("Error " + r.status + " del servidor."), r.status);
      return datos;
    }
    const tarea = (id) => "/api/tareas/" + encodeURIComponent(id);
    const composicion = (id) => "/api/componer/" + encodeURIComponent(id);
    return {
      estado: () => pedir("GET", "/api/estado"),
      // estilo: el elegido en el editor ({ctb, transparencia}): el exportador 1.2 prepara la
      // vista previa del Model Space con él desde la carga. Sin él, el de componedor.json.
      elegirDxf: (estilo) => pedir("POST", "/api/dxf/elegir", estilo ? { estilo } : {}),
      recargarDxf: (estilo) => pedir("POST", "/api/dxf/recargar", estilo ? { estilo } : {}),
      // estilo: {ctb: <nombre de la lista de /api/estilos> | null, transparencia}; sin él, el
      // de componedor.json. Nunca rutas: la de la tabla la pone el servidor.
      previa: (ref, estilo) => pedir("POST", "/api/previa", estilo ? { ref, estilo } : { ref }),
      estilos: () => pedir("GET", "/api/estilos"),
      // El PNG de una vista previa terminada (url: la que dio la tarea, /api/previas/<id>).
      png: (url) => pedir("GET", url, null, true),
      // Etapa 3: un pedido «export» por bloque; «Detener a la fuerza»; lo ya exportado.
      exportar: (bloques, estilo) => pedir("POST", "/api/exportar", estilo ? { bloques, estilo } : { bloques }),
      detener: () => pedir("POST", "/api/trabajador/detener"),
      // Personas de firmas/ (Fase 14): nombres y matrícula; nunca van en editor.html.
      personas: () => pedir("GET", "/api/personas"),
      matriculaDe: (nombre) => pedir("POST", "/api/personas/matricula", { nombre }),
      // «Agregar tabla»: los Excel de carpeta_tablas y, de uno, su ficha y su vista previa.
      tablas: () => pedir("GET", "/api/tablas"),
      vistaTabla: (archivo, hoja) => pedir("POST", "/api/tablas/vista", { archivo, hoja: hoja || null }),
      // sha256 (opcional): para hallar por nombre + huella una tabla que el plano guardó solo con su nombre.
      abrirTabla: (archivo, hoja, rango, sha256) => pedir("POST", "/api/tablas/abrir", { archivo, hoja: hoja || null, rango: rango || null, sha256: sha256 || null }),
      // Con imágenes o dibujos: la misma ficha, como la da Excel (tarda; el editor la espera de fondo).
      convertirTabla: (archivo, hoja, rango, sha256) => pedir("POST", "/api/tablas/excel", { archivo, hoja: hoja || null, rango: rango || null, sha256: sha256 || null }),
      // «Agregar bloque»: lo elige el cuadro nativo; al abrir un plano, por su SHA-256.
      elegirBloque: (estilo) => pedir("POST", "/api/bloque/elegir", estilo ? { estilo } : {}),
      // `actual` ({drive, item}): la versión actual de un DXF de SharePoint, de la caché (decisión B, F5).
      abrirBloque: (sha256, estilo, actual) => pedir("POST", "/api/bloque/abrir", Object.assign(
        sha256 ? { sha256 } : {}, estilo ? { estilo } : {}, actual ? { actual } : {})),
      // Zonas del Model Space (Fase 10d): solo números y nombres de capa; nunca rutas.
      previaZona: (cuerpo) => pedir("POST", "/api/previa/zona", cuerpo),
      exportarZona: (cuerpo) => pedir("POST", "/api/exportar/zona", cuerpo),
      exportados: () => pedir("GET", "/api/exportados"),
      tarea: (id) => pedir("GET", tarea(id)),
      cancelar: (id) => pedir("POST", tarea(id) + "/cancelar"),
      reiniciar: () => pedir("POST", "/api/trabajador/reiniciar"),
      latido: () => pedir("POST", "/api/latido"),
      // Ortofoto: el cuadro nativo la elige; el editor manda solo números y códigos EPSG.
      ortofoto: () => pedir("GET", "/api/ortofoto"),
      // archivoPlano: la ruta que guardó el plano, solo para abrir el cuadro en su carpeta.
      elegirOrtofoto: (archivoPlano) => pedir("POST", "/api/ortofoto/elegir",
        archivoPlano ? { archivo_plano: archivoPlano } : {}),
      // La del plano abierto, si ya se eligió antes en este equipo: {archivo_plano, bytes, modificado}.
      abrirOrtofoto: (cuerpo) => pedir("POST", "/api/ortofoto/abrir", cuerpo),
      quitarOrtofoto: () => pedir("POST", "/api/ortofoto/quitar"),
      previaOrtofoto: (cuerpo) => pedir("POST", "/api/ortofoto/previa", cuerpo),
      // Imagen de localización (rótulo): la elige el cuadro nativo; la ruta del plano, solo
      // para abrirlo en su carpeta. La imagen se baja con el token (blob).
      localizacion: () => pedir("GET", "/api/localizacion"),
      elegirLocalizacion: (archivoPlano) => pedir("POST", "/api/localizacion/elegir",
        archivoPlano ? { archivo_plano: archivoPlano } : {}),
      imagenLocalizacion: () => pedir("GET", "/api/localizacion/imagen", null, true),
      // La de SharePoint de una hoja (plano versión 13), de la caché: solo sus ids de Graph.
      localizacionSp: (ref) => pedir("POST", "/api/localizacion/sharepoint", { drive: ref.drive, item: ref.item }),
      imagenLocalizacionSp: (ref) => pedir("POST", "/api/localizacion/sharepoint/imagen",
        { drive: ref.drive, item: ref.item }, true),
      // Notas de un .txt de este equipo: lo elige el cuadro nativo; no se manda ninguna ruta.
      elegirNotas: () => pedir("POST", "/api/notas/elegir"),
      // Varias hojas (versión 7): planos de la carpeta del editor e índice <proyecto>.hojas.json.
      leerPlano: (archivo) => pedir("POST", "/api/planos/leer", { archivo }),
      hojas: (cuerpo) => pedir("POST", "/api/hojas", cuerpo),
      // Copia automática (8d): {base, archivo, viejo, texto}; la lista, leer y borrar por base.
      guardarAutoguardado: (cuerpo) => pedir("POST", "/api/autoguardado/guardar", cuerpo),
      autoguardados: () => pedir("GET", "/api/autoguardados"),
      leerAutoguardado: (base) => pedir("POST", "/api/autoguardado/leer", { base }),
      borrarAutoguardado: (base) => pedir("POST", "/api/autoguardado/borrar", { base }),
      // SharePoint: «estado» es GET; lo demás, POST (ids de Graph, texto, enlace; nunca rutas).
      sharepoint: (accion, cuerpo) => (accion === "estado" ? pedir("GET", "/api/sharepoint/estado")
        : pedir("POST", "/api/sharepoint/" + accion, cuerpo)),
      descargaSharePoint: (id) => pedir("GET", "/api/sharepoint/descargas/" + encodeURIComponent(id)),
      subidaSharePoint: (id) => pedir("GET", "/api/sharepoint/subidas/" + encodeURIComponent(id)), // R2b: el PDF
      cancelarDescarga: (id) => pedir("POST", "/api/sharepoint/descargas/" + encodeURIComponent(id) + "/cancelar"),
      // Símbolo de Convenciones sacado de la hoja: la biblioteca, capturar (sin guardar) y guardar.
      simbolos: () => pedir("GET", "/api/simbolos"),
      capturarSimbolo: (cuerpo) => pedir("POST", "/api/simbolos/hoja", cuerpo),
      guardarSimbolo: (cuerpo) => pedir("POST", "/api/simbolos/guardar", cuerpo),
      // «Componer PDF» (F1): el texto del plano, su nombre y la hoja; la carpeta la pone el servidor.
      componer: (cuerpo) => pedir("POST", "/api/componer", cuerpo),
      composicion: (id) => pedir("GET", composicion(id)),
      cancelarComposicion: (id) => pedir("POST", composicion(id) + "/cancelar"),
      abrirComposicion: (id, que) => pedir("POST", composicion(id) + "/abrir", { que }),
      // enResultados: en la carpeta de resultados, si la que se eligió no dejó guardar.
      renombrarComposicion: (id, nombre, enResultados) => pedir("POST", composicion(id) + "/nombre",
        enResultados ? { nombre, en_resultados: true } : { nombre }),
      // Dónde queda el PDF en este equipo: {id, texto, aviso}. El cuadro de Windows lo abre el servidor; aquí, su id.
      carpetaResultados: () => pedir("GET", "/api/componer/resultados"),
      cambiarCarpetaPdf: (actual) => pedir("POST", "/api/componer/carpeta", { actual: actual || null }),
      // Plano sin guardar: ¿sirve este nombre para el PDF? {nombre, maximo} o error 400 (antes de exportar).
      revisarNombrePdf: (nombre, carpeta) => pedir("POST", "/api/componer/nombre", carpeta ? { nombre, carpeta } : { nombre }),
      // F2 etapa 2: ¿cambió el DXF de algún detalle desde que se exportó? (solo lee)
      revisarDxf: (plano) => pedir("POST", "/api/dxf/revisar", { plano }),
      // La copia del plano original antes de pasarlo a la versión 12 (F5), a la 13 o a la 14: {archivo} (solo el nombre).
      copiaV12: (nombre, texto, version) => pedir("POST", "/api/plano/copia_v12", { nombre, texto, version: version || 12 }),
      // «Guardar ▸ SharePoint» sin conexión (F5, R2a): el plano queda en la carpeta del editor.
      copiaLocal: (nombre, texto) => pedir("POST", "/api/plano/copia_local", { nombre, texto }),
    };
  }

  /**
   * Pregunta por la tarea cada `cadaMs` hasta que termine; `alAvance(foto)` recibe cada foto
   * (también la última). Devuelve la foto final.
   */
  async function seguirTarea(cliente, id, alAvance, cadaMs, esperar) {
    const pausa = esperar || ((ms) => new Promise((ok) => setTimeout(ok, ms)));
    for (;;) {
      const foto = await cliente.tarea(id);
      alAvance(foto);
      if (FINALES.includes(foto.estado)) return foto;
      await pausa(cadaMs === undefined ? 500 : cadaMs);
    }
  }

  return { CABECERA, FINALES, SIN_CONEXION, ErrorServidor, detectar, crearCliente, seguirTarea };
});
