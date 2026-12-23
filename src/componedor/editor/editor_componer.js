/*
 * Editor de planos — «Componer PDF» (F1): la lógica, sin pantalla. Funciona en el navegador
 * (window.EditorComponer) y en Node (module.exports), para probarla desde pytest.
 *
 * El botón compone lo que hay en pantalla (guardado o no) con el servidor local: manda el mismo
 * texto que escribe «Guardar» (EditorUI.textoPlano), el nombre del plano y la hoja (null: todas).
 * El PDF lo deja el servidor en la carpeta de resultados de componedor.json; nunca pisa otro.
 *
 *   pendientes(hojas)       → [{hoja, nombreHoja, bloques: [id]}] de EditorUI.hojasParaExportar():
 *                             los bloques sin exportar (componer no los acepta).
 *   nombrePdf(archivo)      → el nombre que se pide para el PDF («Obra.json» → «Obra»; sin archivo: "").
 *   cuerpo(texto, nombre, hoja, avisos, carpeta, archivo) → lo que se manda a POST /api/componer.
 *   etapa(foto)             → {numero, total, texto}: «Revisando», «Componiendo», «Guardando».
 *   textoAvance(foto, segundos) → la línea de la barra (con «lleva N s»).
 *   avisosPorHoja(avisos)   → [texto] con su hoja delante, para el panel Advertencias.
 *   textoResultado(r)       → «PDF listo: …» (páginas, tamaño, y si no se pisó uno anterior).
 *   textoPendientes(lista)  → las líneas «Hoja 2 («Cortes»): Zona_01, Zona_02».
 *   textoError(foto)        → el mensaje de una composición fallida (con su consejo).
 *
 * F2, etapa 1: con bloques pendientes, «Componer PDF» primero los exporta con la cola de «Exportar
 * todas» (EditorPanelDxf.exportarTodas) y, si todo salió bien, compone.
 *   contarPendientes(lista) → cuántos bloques y zonas faltan por exportar.
 *   textoExportando(cola, segundos, total) → «Exportando 2 de 5 · Hoja 1 («Planta») · B1 · lleva 4 s»
 *                             (cola: EditorPanelDxf.estadoTodas(); null mientras abre los DXF).
 *   resumenExportacion(cola, cancelado) → {ok, cancelado, exportados, problemas: [{hoja, nombreHoja, id,
 *                             motivo}]}: ok solo si se exportó todo, sin fallas ni omitidos ni cancelar.
 *   textoProblemas(problemas) → las líneas «Hoja 1 («Planta») · B1: el motivo».
 *   textoCanceladoExportar(r) → lo que se dice si se canceló mientras exportaba.
 *
 * Plano sin nombre (nunca guardado): antes de exportar, un cuadro pide el nombre del PDF (solo del PDF).
 *   validarNombrePdf(texto) → {ok: true, nombre} | {ok: false, error}: sin \ / : * ? " < > |, sin
 *                             espacio ni punto al final, sin nombres reservados de Windows (CON, NUL,
 *                             COM1…), sin «.pdf» repetido y como mucho MAX_NOMBRE caracteres (el
 *                             servidor revisa además que la ruta completa no pase de 260).
 */
(function (raiz, fabrica) {
  "use strict";
  const api = fabrica();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    raiz.EditorComponer = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const ETAPAS = [
    ["revisar", "Revisando el plano"],
    ["componer", "Componiendo"],
    ["guardar", "Guardando el PDF"],
  ];

  function pendientes(hojas) {
    const lista = [];
    (hojas || []).forEach((h, i) => {
      const bloques = (h.colocaciones || []).filter((c) => c && c.bloque).map((c) => c.id);
      if (bloques.length) {
        lista.push({ hoja: h.indice === undefined ? i : h.indice, nombreHoja: h.nombre || null, bloques });
      }
    });
    return lista;
  }

  function nombrePdf(archivo) {
    if (!archivo) return "";
    const base = String(archivo).split(/[\\/]/).pop();
    return base.replace(/\.hojas\.json$/i, "").replace(/\.json$/i, "");
  }

  /** `avisos`: textos del editor que van también al registro de la composición (decisión B de R1b).
   *  `carpeta`: el id de otra carpeta de este equipo (sin él, resultados).
   *  `archivo`: el nombre del plano.json abierto (para la copia de su imagen de localización). */
  function cuerpo(texto, nombre, hoja, avisos, carpeta, archivo) {
    const c = { plano: texto, nombre: nombre || "", hoja: hoja === undefined ? null : hoja };
    if (Array.isArray(avisos) && avisos.length) c.avisos = avisos.slice();
    if (carpeta) c.carpeta = carpeta;
    if (archivo) c.archivo = archivo;
    return c;
  }

  function etapa(foto) {
    const clave = foto && foto.avance && foto.avance.stage;
    const i = ETAPAS.findIndex((e) => e[0] === clave);
    const numero = i < 0 ? 0 : i + 1;
    const mensaje = foto && foto.avance && foto.avance.message;
    return { numero, total: ETAPAS.length, texto: mensaje || (i < 0 ? "En espera" : ETAPAS[i][1] + "…") };
  }

  function duracion(segundos) {
    const s = Math.max(0, Math.round(segundos || 0));
    if (s < 60) return s + " s";
    const m = Math.floor(s / 60);
    return m + " min " + String(s % 60).padStart(2, "0") + " s";
  }

  function textoAvance(foto, segundos) {
    const e = etapa(foto);
    const paso = e.numero ? "Paso " + e.numero + " de " + e.total + " · " : "";
    return (foto && foto.cancelando ? "Cancelando · " : "") + paso + e.texto +
      (segundos !== undefined ? " · lleva " + duracion(segundos) : "");
  }

  function prefijoHoja(a) {
    if (a.hoja === null || a.hoja === undefined) return "";
    return "Hoja " + (a.hoja + 1) + (a.nombre_hoja ? " («" + a.nombre_hoja + "»)" : "") + " · ";
  }

  function avisosPorHoja(avisos) {
    return (avisos || []).map((a) => prefijoHoja(a) + a.texto);
  }

  function tamano(mb) {
    const v = mb || 0;
    if (v < 0.1) return Math.max(1, Math.round(v * 1024)) + " KB";
    return (Math.round(v * 10) / 10).toFixed(1).replace(".", ",") + " MB";
  }

  function textoResultado(r) {
    let texto = "PDF listo: " + r.archivo + " · " + r.paginas + " página(s) · " + tamano(r.mb) + ".";
    if (r.renombrado) texto += " Ya había un «" + r.pedido + "»: no se pisó; el nuevo lleva la fecha y la hora.";
    const n = (r.avisos || []).length;
    texto += n ? " " + n + " advertencia(s): están en el panel Advertencias." : " Sin advertencias.";
    return texto;
  }

  function textoPendientes(lista) {
    return (lista || []).map((p) => {
      const nombre = p.nombreHoja !== undefined ? p.nombreHoja : p.nombre_hoja;
      const hoja = p.hoja === null || p.hoja === undefined ? "" : "Hoja " + (p.hoja + 1) + (nombre ? " («" + nombre + "»)" : "") + ": ";
      return hoja + p.bloques.join(", ");
    });
  }

  function contarPendientes(lista) {
    return (lista || []).reduce((n, p) => n + ((p && p.bloques) || []).length, 0);
  }

  function textoExportando(cola, segundos, total) {
    const lleva = segundos !== undefined ? " · lleva " + duracion(segundos) : "";
    if (!cola || !cola.enMarcha) {
      return "Preparando la exportación" + (total ? " de " + total + " bloque(s)" : "") + " (abriendo los DXF)…" + lleva;
    }
    const n = Math.min(cola.hecho + 1, Math.max(cola.total, 1));
    const a = cola.actual;
    const donde = a ? " · Hoja " + (a.hoja + 1) + (a.nombreHoja ? " («" + a.nombreHoja + "»)" : "") + " · " + a.id : "";
    return (cola.cancelando ? "Cancelando · " : "") + "Exportando " + n + " de " + cola.total + donde + "…" + lleva;
  }

  function resumenExportacion(cola, cancelado) {
    const c = cola || {};
    const problemas = (c.fallas || []).concat(c.omitidos || []).map((f) => ({
      hoja: f.hoja, nombreHoja: f.nombreHoja || null, id: f.id, motivo: f.motivo || "no se pudo exportar" }));
    const fueCancelado = !!(c.cancelado || cancelado);
    return { ok: !!cola && !fueCancelado && !problemas.length, cancelado: fueCancelado, exportados: c.exportados || 0,
      pendientes: c.pendientes || 0, problemas };
  }

  function textoProblemas(problemas) {
    return (problemas || []).map((p) => {
      const hoja = p.hoja === null || p.hoja === undefined ? ""
        : "Hoja " + (p.hoja + 1) + (p.nombreHoja ? " («" + p.nombreHoja + "»)" : "") + " · ";
      return hoja + p.id + ": " + p.motivo;
    });
  }

  function textoCanceladoExportar(r) {
    return "Cancelado: no se compuso el PDF. " + (r && r.exportados
      ? r.exportados + " bloque(s) ya exportado(s) quedan en el plano (guárdelo para no perderlos)."
      : "No se alcanzó a exportar ningún bloque.");
  }

  const MAX_NOMBRE = 120; // el mismo de componer_editor.py
  const RESERVADOS = ["CON", "PRN", "AUX", "NUL"].concat([1, 2, 3, 4, 5, 6, 7, 8, 9].map((i) => "COM" + i),
    [1, 2, 3, 4, 5, 6, 7, 8, 9].map((i) => "LPT" + i));

  function validarNombrePdf(texto) {
    let nombre = String(texto === undefined || texto === null ? "" : texto).replace(/^\s+/, "");
    if (/\.pdf$/i.test(nombre)) nombre = nombre.slice(0, -4); // «Obra.pdf» → «Obra»: la extensión la pone el programa
    const mal = (error) => ({ ok: false, error });
    if (!nombre.trim()) return mal("Escriba un nombre para el PDF.");
    const prohibidos = [...new Set(nombre.match(/[\\/:*?"<>|]/g) || [])];
    if (prohibidos.length) return mal("El nombre no puede llevar " + prohibidos.join(" ") + " (Windows no lo permite).");
    if (/[\x00-\x1f]/.test(nombre)) return mal("El nombre lleva caracteres de control: escríbalo de nuevo.");
    if (/\.pdf$/i.test(nombre)) return mal("Sobra un «.pdf»: escriba el nombre sin la extensión.");
    if (/[ .]$/.test(nombre)) return mal("El nombre no puede terminar en espacio ni en punto.");
    if (RESERVADOS.includes(nombre.split(".")[0].toUpperCase())) {
      return mal("«" + nombre + "» es un nombre reservado de Windows: use otro.");
    }
    if (nombre.length > MAX_NOMBRE) return mal("El nombre es muy largo (" + nombre.length + " caracteres): use como mucho " + MAX_NOMBRE + ".");
    return { ok: true, nombre };
  }

  function textoError(foto) {
    const e = (foto && foto.error) || {};
    return (e.mensaje || "No se pudo componer el PDF.") + (e.consejo ? "\n" + e.consejo : "");
  }

  return { ETAPAS, pendientes, nombrePdf, cuerpo, etapa, duracion, tamano, textoAvance, avisosPorHoja, textoResultado,
    textoPendientes, textoError, contarPendientes, textoExportando, resumenExportacion, textoProblemas,
    textoCanceladoExportar, validarNombrePdf, MAX_NOMBRE };
});
