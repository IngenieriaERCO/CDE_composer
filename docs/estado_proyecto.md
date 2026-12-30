# Estado del proyecto (2026-12-30)

Lo que hay hoy, lo último que se hizo y lo que falta. El detalle de cada fase está en
[historial_proyecto.md](historial_proyecto.md).

## Qué hace hoy

- **Componer**: hoja A1 ERCO con el rótulo v3 (textos, revisiones, firmas, notas, convenciones,
  imagen de localización), detalles vectoriales a escala, etiquetas «ESC: 1:N», rosa de los vientos,
  ortofoto de fondo y cuadrícula de coordenadas. Uno o varios planos por proyecto (plano.json
  versión 8) en un solo PDF, verificado a ±0,1 mm.
- **Editor** (`Abrir editor.bat`): pestañas por hoja, vista previa del rótulo, notas y convenciones,
  copia automática, «Agregar bloque» (un DXF por bloque), ortofoto, localización, estilo de impresión
  (CTB) y exportar una hoja o todas. Ventanas con pan y giro, también en un bloque antes de exportarlo.
  Ctrl+Z / Ctrl+Y deshacen y rehacen lo que cambia el plano. La rosa de la hoja es la de cada detalle
  (o una suelta); la rosa de la plantilla ya no se edita y va oculta en los planos nuevos.
- **Rótulo**: nombre y matrícula desde `firmas/<persona>/matricula.txt`, título partido, hoja nueva
  con lo del proyecto y «Copiar el rótulo a todas las hojas…».
- **«Cargar DXF»** queda solo para exportar planos con zonas o bloques de un DXF del flujo viejo
  («Cargar ese DXF…» en «Exportar»); con `"modelspace": true` vuelven el botón y la lista de bloques.

## Fases

| Fase | Qué | Commit |
|---|---|---|
| 1 a 3 | Núcleo PDF, ingesta de paquetes, `componer` y editor | hasta d0efdab |
| 4 y 4b | Rótulo con datos, símbolos, editor del rótulo, servidor, «Exportar», bloques anónimos | hasta 9aaa08f |
| 5 a 5c | Ortofoto de fondo, por detalle, extendida y cuadrícula | 5cb9fec, 78fa643, d11ac7c |
| 6 y 7 | Imagen de localización; estilo de impresión | a30aa02, ac47d5c |
| 8 y 9 | Formulario en el orden del rótulo; convenciones y biblioteca v2 | dfb9783, d10af85, 49f34c3 |
| 10 | Zonas del Model Space (el cuadro se retiró en la limpieza) | 247c0af a f596c86 |
| — | Recorte, «Mostrar escala», varias hojas, proyecto v8 | 76906f6 a 2cd81f8 |
| 12 | «Agregar bloque» | f60df41 |
| 13 | Cuadrícula por hoja y ortofoto recordada | 7bdca4c |
| 14 | Nombre y matrícula, título partido, copiar el rótulo | 492cbe5 |
| Limpieza | Lo de abajo | 2a94ef2 |
| Carpetas | README por carpeta, `componedor.local.json`, `revisar-instalacion` | a015801 |
| Tablas | Tablas de Excel en el plano (T1–T3) | b64058a |
| Mejoras | Rango de la tabla con el ratón; «Ajustar recuadro» de un bloque | f1ab555 |
| Recuadro | «Ajustar recuadro» hacia afuera con la ortofoto; catálogo al volver a exportar; «Usar ortofoto» del borrador; borde del área | 5da4b4c |
| Docs | Guía corta de instalación paso a paso | 88b8a67 |
| Títulos | Cuadro de título por detalle: parte 1 (`componer`) | 9fa1f71 |
| Títulos | Parte 2 (editor): casilleros, nombre, arrastre, «Volver a su sitio», aviso de ancho | 9e34fa6 |
| CTB V2 y Re-exportar | `CTB_ERCO_V2.ctb` por defecto, tomada del Exportador; «Volver a exportar» no omite un detalle por su zona entera (si su dibujo no cabe, lo corre lo mínimo y avisa) | 63145f5 |
| Copia automática | Acepta planos de hasta 5 MB (antes 64 KB: error 413 en silencio) y avisa en pantalla si falla | commit «Copia automática: planos de hasta 5 MB…» |
| R1 (ventanas) | Proyecto v10: «ventana» por detalle (recuadro fijo, pan y giro) en `componer` | a3ae1fc |
| R2 (ventanas) | El editor abre y guarda la v10: giro (casillero y manija), pan (números y Ctrl + arrastrar), varias ventanas del mismo paquete | b9d6fe1 |
| R3 (ventanas) | Rosas de 8 puntas en la hoja: sueltas o de un detalle (giran con su ventana + ajuste), en `componer` y en el editor | commit afdd157 |
| R4 (ventanas) | Ortofoto y cuadrícula en ventanas giradas (`componer` y editor) | ed4e6e2 |
| R5 (ventanas) | Cuadrícula sin ortofoto (`"cuadricula": true`) y ESCALA escrita a mano; plano de la vía | 93d302c |
| Caché del editor | Generar el editor: una sola lectura de trazos por paquete y caché por paquete en `data/cache_editor` (coherencia, fondo, miniatura; se invalida sola si cambia el código); `--sin-cache` | d9e5bb8, 2e3b203 |
| Ventana en un pendiente | Girar un bloque de «Agregar bloque» antes de exportarlo (proyecto v11); se exporta la envolvente recta del recuadro | b476a48 |
| Deshacer | Ctrl+Z / Ctrl+Y (o Ctrl+Shift+Z) en el editor, 100 pasos | c45c55d |
| Símbolo de un DXF (etapa 1) | `recortar-simbolo`: una región de un DXF como símbolo de convenciones (vector, a la casilla) | 9fb7a33 |
| Sacar convención de la hoja | Botón en Convenciones: un rectángulo sobre la hoja armada se guarda como símbolo (literal, vector); reemplaza a «Recortar símbolo…» del editor | sin commit (2026-12-10) |
| Estética A | Editor: paleta ERCO y tipografía, solo `editor.css` (colores en variables; selección sigue azul). Siguen B (barra y logo), C (pestañas abajo) y D (paneles); la suite completa queda pendiente antes del push | commit «Editor: paleta ERCO y tipografía (fase A, solo estilo)» |
| Estética B | Barra superior negra con logo (embebido en el CSS), botones agrupados, interruptor de vista previa y pie negro; `editor.css` y contenedores en `editor.html` (sin JS) | commit «Editor: barra superior negra con logo y botones agrupados (fase B, solo estilo)» |
| Estética C | Pestañas de hoja abajo, sobre el pie (se movió el `<nav>`); con muchas hojas se desplazan y los botones de la derecha quedan fijos | commit «Editor: pestañas de hoja abajo, sobre el pie (fase C, solo estilo)» |
| Estética D1 | Tarjetas, «Estilo de impresión», «Exportar», avisos del DXF, cuadros de diálogo, toasts y sombra de la hoja; solo `editor.css`. Falta D2 (panel derecho) | commit «Editor: tarjetas, exportar, diálogos, avisos y sombra de la hoja (fase D1, solo estilo)» |
| Estética D2 | Panel derecho: Selección, secciones del rótulo, firmas, ortofoto, «En el plano» y avisos; «Quitar» en rojo; sin barra de lado con textos largos; solo `editor.css`. Pendientes con JS: píldora «Cabe» y clase de «Quitar» | commit «Editor: panel derecho, rótulo, ortofoto y avisos (fase D2, solo estilo)» |
| Buscador E1 | «Buscar bloque…» encima de la lista de «Detalles disponibles» (pegajoso): filtra por nombre sin tildes ni mayúsculas, con varias palabras; «N de M», «Ningún detalle coincide», Esc y «×». No se guarda en el plano. `editor_buscar.js` (un `<script>` más) con un MutationObserver sobre `#catalogo` | commit «Editor: buscador de detalles en el panel izquierdo (fase E1)» |
| Barra E2a + E2b | Barra negra compacta bajo 1307 px (letra 12 px, sin separadores); −, +, Ajustar, Vista limpia y «Paso» bajan a la fila de las pestañas, a la derecha y fuera del `<nav>`; aviso bajo la barra con corte en 1163 px. Un renglón hasta 1080 px (antes 1392), 1164 con «Cargar DXF». Límite conocido: a ~1024 px (zoom 150 % con Windows al 125 %) la barra sigue en dos renglones. Solo `editor.css` y `editor.html` | commit «Editor: barra compacta con zoom alto y zoom/Paso en la fila de pestañas (fases E2a y E2b, solo estilo)» |
| Pestañas E2c | Panel derecho en dos pestañas, «Selección» (Selección, Rosas, Ortofoto, En el plano, Advertencias) y «Rótulo» (rótulo con Localización, Notas y Convenciones), fijas arriba; clic y ← →. Pasa sola a «Selección» al seleccionar algo nuevo en la misma hoja (una llamada en `pintarPropiedades`); «En el plano» lleva las propiedades a la vista; desplazamiento por pestaña; contador de advertencias. La oculta sin `display:none` (cajas que crecen). `editor_pestanas_panel.js` (un `<script>` más); 18 scripts de `data/verificacion` abren «Rótulo» (originales en `_antes_E2c/`) | commit «Editor: pestañas Selección y Rótulo en el panel derecho (fase E2c)» |

## v0.0.2, lote D: tablas de Excel con todo lo que se ve (2026-12-30, probado a mano y aprobado)

Decidido (2026-12-30): el Excel instalado convierte a PDF las tablas con imágenes, formas, gráficos o lápiz; las demás
siguen como hoy. Sin Excel, o si falla, esa tabla no deja componer y se dice por qué. Letra: la del Excel. El rango
automático no cambia; se avisa si hay dibujos fuera. El plano sigue en la versión 14.

- **1 (2026-12-30, probado a mano y aprobado)**: la conversión, todavía sin conectar al plano ni al editor.
  `excel_com.py` (proceso aparte que maneja un Excel nuevo e invisible por COM, con `comtypes`) y `tablas_con_excel.py`
  (copia temporal, tiempo límite de 120 s, recorte al rango, PDF guardado en `%LOCALAPPDATA%/Componedor/tablas_excel/`
  por contenido; se borra a los 60 días sin uso). Para verla: `tabla-pdf <libro> --con-excel --rango … --salida …`.
  Unos 12 s la primera vez (casi todo, los ajustes de página de Excel); guardada, al instante.
- **2 (2026-12-30, probado a mano y aprobado)**: se usa al componer, en `tablas_hoja.preparar_tablas`, por
  donde pasan «Componer PDF» y `Componer.bat`. `tablas_dibujos.py` mira, sin abrir Excel, si hay dibujos dentro del
  rango; solo entonces convierte. La tabla ocupa el mismo sitio de antes (la de Excel, centrada y sin deformar, sobre
  fondo blanco). Si no se puede, no se compone y se dice qué tabla y por qué. Las tablas sin dibujos en el rango no
  cambian: las 15 de `data/input/tablas`, idénticas con el código de antes y el nuevo.
- **3 (2026-12-30, probado a mano y aprobado)**: la vista previa del editor. Al poner la tabla o abrir el plano se ve
  como siempre y, de fondo, el editor pide la de Excel (`/api/tablas/excel`, de a una) y la cambia al llegar; si ya
  estaba convertida, sale de una vez. Si no se puede, queda sin los dibujos y una advertencia dice por qué no deja
  componer. En el cuadro «Agregar tabla» no se convierte: solo una nota. Los dibujos fuera del rango se avisan (editor y
  PDF), en lugar de «todavía no se dibujan en el plano». Las 15 tablas de `data/input/tablas`: misma imagen y ficha.
- La prueba con el Excel de verdad se corre con `COMPONEDOR_EXCEL_REAL=1` (`test_tablas_con_excel.py`).

## v0.0.2: «Acceso denegado» momentáneo al bajar de SharePoint (2026-12-30, probado a mano y aprobado)

- **Causa**: Windows no deja reemplazar un archivo abierto. En la caché, un hilo del editor leía `indice.json` mientras
  otro lo reemplazaba (o el antivirus revisaba lo recién bajado) y no se reintentaba. Al revés, una lectura negada valía
  como índice vacío: si pasaba justo al guardar, se perdían las anotaciones de los demás archivos.
- **Arreglo** (`cache_sharepoint.py`): el índice se lee y se reemplaza por turnos dentro del proceso; los renombres usan
  `renombrar.reemplazar` (hasta 5 reintentos, unos 4 s); un índice que no se pudo leer nunca se guarda vacío. Si sigue
  negado, mensaje claro sin rutas. Vale para bloques, tablas, imagen y notas.
- **Medido** (15 s leyendo y guardando a la vez): de 927 rechazos y 977 lecturas vacías a ninguno.
- **Sin tocar**: ortofotos (otra vía, `colocar_sin_pisar`).

## v0.0.2, lote C: dos guías de instalación (2026-12-25, probado a mano y aprobado)

- **Usuario**: `docs/instalar_zip.md` (`LEAME.md` en el ZIP), solo ZIP: instalar, bloqueo de Windows, actualizar sin
  perder nada y mover la carpeta. **Desarrollo**: `docs/desarrollo.md` (no va en el ZIP). Se retiraron
  `instalacion_y_uso.md` e `instalar_paso_a_paso.md`.
- **Mover la carpeta, comprobado con una instalación real del ZIP 0.0.1**: en el mismo equipo todo sigue funcionando y
  `Instalar.bat` pasa sin apartar `.venv`. Apartarlo solo hace falta si falla el Python de base (se quitó Python 3.12):
  el mensaje de `Instalar.bat` ahora lo dice así.
- `DOCS_PERMITIDOS`: seis documentos. En `Instalar.bat` y los documentos, «quien mantiene el Componedor» en vez de un nombre.
- **Versión**: 0.0.2 desde el 2026-12-30 (`pyproject.toml`). Pasar de la 0.0.1 a la 0.0.2 como dice la guía, comprobado
  con dos instalaciones reales y datos inventados. **Sigue**: armar el ZIP.

## v0.0.2, lote B: barra lateral más simple (2026-12-24, probado a mano y aprobado)

- **«Rosas de 8 puntas» y «Ortofoto» plegables**: cerradas si están vacías, con una línea de ayuda. Se abren solas al
  agregar algo o con un error; lo que el usuario abra o cierre se respeta (`editor_secciones.js`).
- **«Advertencias» y «DXF que cambiaron» más cortas**, sin quitar ninguna: el texto completo sale al dejar el ratón
  encima. El PDF sigue avisando con los textos completos.
- **«(no deja componer)»** al final de las que bloquean: bloque que no cabe o se sale, recuadro de ventana vacío, tabla
  o rosa fuera del área, rosa de un detalle que no está en la hoja.
- Ya no dice «con sin CTB».

## «Sin CTB» explícito al exportar y en las vistas previas (2026-12-24, probado a mano y aprobado)

- **Qué pasaba**: con «sin CTB», el pedido no llevaba `plot_style`, y el Exportador, sin esa clave, usa su CTB por defecto
  (la V2). El paquete salía con la V2 y se rechazaba («se pidió sin CTB»); la vista previa se veía con la V2.
- **Ahora** `estilos_impresion.opciones` manda siempre `plot_style`: la ruta de la tabla o `null` (sin CTB). También al medir
  la caja de «Agregar bloque» cuando no hay un estilo que preparar.
- **Pruebas**: el trabajador y el `cli` simulados ponen la V2 si falta la clave, como el Exportador real.
- **Lo ya hecho no cambia**: ni planos ni paquetes; los nombres (`_p…`, `_t`) son los mismos.

## v0.0.2, lote A, commit 3: notas `.txt` de cualquier carpeta o de SharePoint (2026-12-23, probado a mano y aprobado)

- **«Cargar notas de un archivo»** en el panel Notas: «Desde este equipo…» y «Desde SharePoint…» (solo `.txt`, última
  carpeta usada). Se marcan una por una o con «Agregar todas»; una que ya está no se repite.
- **Solo texto** en `rotulo.notas.adicionales`: sin archivo, sin ruta y sin cambiar la versión del plano.
- **Lectura** (`notas_archivo.py`): UTF-8, UTF-16 con BOM y ANSI con aviso; rechaza lo que no es texto; máximo 1 MB (en
  SharePoint, sin bajarlo). Las líneas, como en `notas\`, que sigue igual (solo UTF-8).
- **Pruebas**: `test_notas_archivo.py`, `test_editor_notas_archivo_js.py`; en Edge sin ventana, con Graph falso.
- **Probado a mano**: desde este equipo («Agregar todas», sin duplicar, guardar, reabrir y componer) y desde SharePoint
  (solo `.txt`, recuerda la carpeta).
- **No probado a mano; cubierto por pruebas automáticas**: archivo ANSI y archivo que no es texto.

## v0.0.2, lote B, commit 3: una sola pila de detalles y tablas (2026-12-24, probado a mano y aprobado)

- **Un solo orden por hoja** para detalles, bloques sin exportar y tablas (`editor_pila.js`, `pila_hoja.py`), igual en el
  editor y en el PDF. «Traer al frente» y «Enviar atrás» también en tablas; «En el plano» y Alt + clic siguen la pila.
  Rosas, títulos y textos, encima; ortofoto y cuadrícula, debajo.
- **Plano versión 14** (`orden` en la hoja, tipo e id): solo si una tabla queda debajo de un detalle, con copia del
  original (`.antes_v14.`). El Componedor 0.0.1 y los siguientes no lo abren ni lo componen: «actualícelo».
- **La comprobación del PDF** separa los trazos en el orden de la pila; si no coincide con lo dibujado, no se entrega.
- **Deshacer** guarda en cada paso el orden de todas las hojas (en memoria, no en el archivo).
- **Corregido de paso**: con «Extender», el blanco de un detalle sin ortofoto tapaba en el editor lo que tenía debajo, y
  el de una ventana no se veía; en el PDF va debajo de todos los detalles. Ahora es igual.
- **Límite conocido** (de antes): fuera de la versión 14, un bloque sin exportar vuelve encima de los exportados al
  guardar y reabrir.
- **Pruebas**: `test_pila_hoja.py`, `test_editor_pila_js.py`; en Edge sin ventana, con datos sintéticos.
- **Probado a mano**: una tabla debajo de un detalle (deshacer, rehacer, guardar con la copia y componer) y exportar un
  bloque debajo de la tabla sin que pierda su lugar, también al reabrir.
- **No probado a mano; cubierto por pruebas automáticas**: duplicar la hoja, cambiar el nombre de un bloque, Alt + clic
  y el fondo blanco con «Extender».

## v0.0.2, lote B, commit 2: panel «Selección» en grupos plegables (2026-12-24, probado a mano y aprobado)

- **Siempre a la vista**: nombre, avisos y los botones «Centrar», «Ajustar a la hoja» (bloques sin exportar) y
  «Quitar»; en tablas y rosas, «Que entre en el área». Los avisos que estaban regados por el panel suben con ellos.
- **Seis grupos** (Escala, Posición y medidas, Ventana y recuadro, Ortofoto y cuadrícula, Título y etiqueta, Orden);
  solo los que aplican, abiertos al inicio los dos primeros. Se recuerdan mientras el editor esté abierto. Qué va en
  cada uno: [editor.md](editor.md). Ningún id ni texto de botón cambió.
- **El cursor no se pierde** cuando el panel se rearma (`editor_grupos.js`): Enter, Tab, clic en otro control y
  repintado a media escritura.
- **Corregido de paso**: «Cuadrícula (aunque no use la ortofoto)» estaba documentada, pero no salía en el panel de una
  ventana; y escribir X o Y y hacer clic en otro detalle aplica la medida al primero.
- **Pruebas**: `test_editor_grupos_js.py`; en Edge sin ventana, con datos sintéticos.
- **Probado a mano**: «NO CABE» y «Ajustar a la hoja» en un bloque sin exportar, los grupos recordados al cambiar de
  bloque, y el cursor (Tab, clic en un grupo, flechas) en un detalle exportado.
- **No probado a mano; cubierto por pruebas automáticas**: tablas, rosas, ventanas y el repintado a media escritura.

## v0.0.2, lote B, commit 1: sin la franja negra de abajo (2026-12-23, probado a mano y aprobado)

- **Se quitó el pie negro**: «Guarde el plano.json en la MISMA carpeta…», «Copiar comando» y la nota de ayuda. El
  comando y la nota están en [editor.md](editor.md).
- **El aviso de la carpeta sale solo al guardar en «Este equipo»**, en el cuadro «Referencias locales», y solo si
  desde otra carpeta `Componer.bat` no encontraría algo (`avisoCarpeta` en `editor_sharepoint.js`): detalles exportados,
  tablas, imagen, notas, ortofoto en uso o plantilla con ruta relativa. No cuentan los detalles que se pueden volver a
  exportar desde SharePoint ni los DXF (componer no los lee). Dice `editor\` o `planos\`, sin rutas del equipo.
- **Lo mismo** dicen el mensaje de después de guardar (la carpeta, solo si importa) y la ventana de
  `Abrir editor.bat` (`texto_donde_guardar`; el comando, con la ruta corta).
- **Pruebas**: `test_editor_aviso_carpeta_js.py` (también con `componer` de verdad, desde otra carpeta).
- **Probado a mano**: el aviso y el mensaje al guardar en «Este equipo» con un detalle exportado de un DXF local; sin
  aviso cuando todo es de SharePoint; la franja ya no está.
- **No probado a mano; cubierto por pruebas automáticas**: el texto de la ventana de `Abrir editor.bat`; el aviso por
  tabla, imagen, notas, ortofoto o plantilla con ruta relativa; el mensaje cuando el navegador deja el plano en
  Descargas; «Cancelar» en el cuadro (en Edge sin ventana); y que al guardar en SharePoint no se hable de la carpeta.

## v0.0.2, lote A, commit 2: imagen de localización desde SharePoint (2026-12-23, probado a mano y aprobado)

- **Botón «Desde SharePoint…»** en «Imagen de localización»: el explorador de siempre, solo PNG y JPG; abre en la última
  carpeta usada para imágenes. La imagen va a la caché (por id, con quickXor) y cada hoja puede tener la suya.
- **Plano versión 13** (`imagen_sharepoint.py`): la 12 más `sp:` en `rotulo.localizacion_imagen`. Se escribe solo si
  alguna hoja la tiene; los planos 8 a 12 se leen y se guardan igual. Al pasar a la 13, también desde la 12, queda la
  copia del original (`.antes_v13.`). El Componedor 0.0.1 avisa «actualícelo» al abrir uno de la 13.
- **Al abrir el plano** se baja lo que falte y se ve en cualquier equipo. Sin conexión, la caché; si no está, no se
  compone y pide conectarse una vez. Reemplazada: pregunta. Cambiada: la del plano si está en la caché; si no, la que
  haya, con aviso en el editor y en «Advertencias».
- **Aviso fijo al abrir** (corregido tras la prueba a mano: solo salía en la línea de mensajes, que se esconde a los
  6 segundos): cambiada, reemplazada, borrada o falta quedan en «Advertencias», en su lista
  (`#avisos-imagen-localizacion`), con su hoja, hasta elegir la imagen otra vez o quitarla. Al componer también se
  nombra la reemplazada o borrada de la que se usó la copia.
- **`Componer.bat` no consulta SharePoint**: avisa (en la salida) si la copia de este equipo no es la versión del plano;
  si es la del plano pero en SharePoint ya hay otra, no lo puede saber.
- **Límites** (`limites_imagen.py`): 25 MB y 50 megapíxeles, solo al elegir una nueva (de este equipo o de SharePoint).
- **Aviso de referencias locales**: nombra también la imagen de este equipo y los archivos de `notas.archivos`.
- **Pruebas**: `test_imagen_sharepoint.py`, `test_editor_v13_js.py`, `test_editor_avisos_imagen_js.py`; en Edge sin
  ventana, con Graph falso.
- **Probado a mano**: una imagen por hoja, guardar y reabrir; imagen reemplazada por otra versión con el mismo nombre
  (estado «cambiada»); aviso fijo al abrir, que se va al elegirla de nuevo; abrir con la caché vacía; componer sin conexión.
- **No probado a mano; cubierto por pruebas automáticas**: imagen borrada y vuelta a subir (estado «reemplazada»), imagen
  que falta sin conexión, y plano viejo (aviso de referencias locales y copia `.antes_v13.`).
- **Intermitente conocida, por volver robusta**: `test_destino_pdf.py::test_un_pdf_que_aparece_un_instante_antes_no_se_pisa`
  (`sin_restos`: queda un temporal un instante con el equipo ocupado). Falló una vez en la suite completa en 4 partes a
  la vez; sola pasa 7 de 7. Vale solo si pasa al repetirla sola.
- El «Acceso denegado» momentáneo del índice de la caché de SharePoint: arreglado (sección propia, 2026-12-30).

## v0.0.2, lote A, commit 1: copias de la imagen de localización (2026-12-23, probado a mano y aprobado)

- **El editor ya no deja copias en `editor\`**: «Componer PDF» (también si falla o se cancela) y «capturar símbolo
  de la hoja» componen desde un plano temporal; no dejan copias (`copias_localizacion`).
- **Original movido**: «Componer PDF» usa la copia que dejó `Componer.bat` junto al plano (en `editor\` o `planos\`) y
  lo dice en «Advertencias», igual que el .bat. El editor manda solo el nombre del plano.json.
- **Dos hojas con imágenes distintas de la misma extensión** (`Componer.bat`): cada una tiene su copia,
  `<plano>_localizacion_<8 cifras>.<ext>`. Con una sola imagen, el nombre de siempre. Las copias de antes sirven.
- **Pruebas**: `test_localizacion_copias.py` (20) y una por HTTP en `test_componer_editor.py`.
- **Probado a mano**: sin restos en `editor\`; con el original movido, el botón y `Componer.bat` usan la copia y avisan.
- **No probado a mano; cubierto por pruebas automáticas**: capturar un símbolo, cancelar a mitad, sin original ni copia,
  y dos hojas con imágenes distintas.
- **Pendiente**: «Componer PDF» también deja carpetas con copias `.componiendo-…_hojaN_ortofoto` en `editor\`.
- **Sigue**: commit 3 (arriba).

## F6 — ZIP de instalación con `Instalar.bat` (2026-12-21, commit 549533e)

- **Qué es**: `dist\Componedor_0.0.1.zip` (112 MB), para instalar sin Git, sin cuenta de GitHub, sin internet y sin
  administrador. Lleva el Componedor (lo de git, sin pruebas ni herramientas), `LEAME.md` (`docs/instalar_zip.md`, «solo
  para uso interno de ERCO»), el instalador oficial de Python 3.12.10 (`instalador\`, SHA-256 fijado) y 31 wheels
  (`wheels\`: el Exportador 0.2.0, hecho del commit de la etiqueta, y las librerías con las versiones del `.venv` de
  desarrollo). Las carpetas de datos viajan vacías, con su README.
- **`Instalar.bat`**: Python 3.12 del usuario o, si no, el instalador en silencio solo para el usuario (si una política
  o el antivirus lo bloquean, se detiene y lo dice); revisa la carpeta (`lugar_instalacion.py`: OneDrive y ruta de más
  de 129 caracteres); crea `.venv`; instala con `pip --no-index` desde `wheels\`; borra los `.exe` de pip en
  `.venv\Scripts` (todo va con `python -m`); crea las carpetas que falten; corre `revisar-instalacion`. Se puede correr
  otra vez sin romper nada y no borra nada del usuario.
- **`Abrir editor.bat` y `Componer.bat`**: sin `.venv`, piden correr antes `Instalar.bat` (ya no usan el Python del
  sistema). En el ZIP, `revisar-instalacion` propone `Instalar.bat` si falta el Exportador.
- **Versión**: 0.0.1, solo en `version` de `pyproject.toml`; el programa la lee de ese archivo (no se instala con pip,
  se usa desde `src\`).
- **`tools/armar_zip.py`**: arma el ZIP y lo revisa; FALLA (y no deja ZIP) si encuentra DXF/DWG, contenido en las
  carpetas de datos, `.git`, `.venv`, `tests`, `componedor.local.json`, otro `.exe`, el usuario de Windows, la
  carpeta de OneDrive de la empresa, un nombre de `firmas\`, una ruta `C:\Users\<alguien>` o un secreto.
- **Documentos del ZIP**: solo los de la lista `DOCS_PERMITIDOS` de `armar_zip.py` (los que sirven a quien instala y
  usa el Componedor). Este archivo y `historial_proyecto.md` no van; un documento nuevo no entra hasta agregarlo a la
  lista. En los permitidos y en `README.md`, los nombres de detalles, planos, proyectos y coordenadas reales se
  cambiaron por ejemplos inventados.
- **Pendiente (commit aparte, después de F6)**: limpiar de nombres reales `estado_proyecto.md` e
  `historial_proyecto.md` en git (quedan nombres de planos, detalles y un proyecto de los datos de prueba de este
  equipo). En el mismo commit, `tests/` (no va en el ZIP): quedan nombres reales en `test_simbolo_dxf.py` (también
  coordenadas), `test_editor_titulo_js.py` y `test_titulo_detalle.py`.
- **Revisión de nombres reales en `src/`: 0 coincidencias.** Los comentarios que tenían nombres de planos,
  prefijos de proyecto o coordenadas reales se cambiaron por ejemplos inventados (solo comentarios, ningún código ni
  texto visible). La misma búsqueda sobre todo el ZIP (`src/`, documentos, `LEAME.md`, `README.md`, `formatos/`,
  `plantillas/`, `componedor.json`) da 0.
- **Pendiente (después de la v0.0.1)**: volver robustas estas intermitentes, de antes de F6 (fallan también en una
  copia limpia sin F6 con varios procesos a la vez y pasan solas):
  - `test_componer_editor.py`: `test_con_bloques_pendientes_no_compone_y_dice_cuales_por_hoja`,
    `test_un_plano_con_problemas_falla_con_el_nombre_del_plano_y_no_el_temporal`, `test_cancelar_descarta_al_terminar`
    y `test_componer_entre_discos_deja_en_resultados_solo_el_pdf`. Falla `sin_restos`: la tarea queda en su estado
    final antes de que el `finally` borre lo temporal, y la prueba mira en ese medio. No es un «Acceso denegado» (no
    falló ningún borrado), así que el reintento de `renombrar.py` no aplica.
  - `test_exportar_editor.py::test_cancelado_deja_el_viejo_donde_estaba`: con carga, la exportación de prueba (0,3 s)
    termina antes de que llegue la cancelación («terminada» en vez de «cancelada»).
- **Probado aquí**: ZIP descomprimido en una carpeta con espacio, tilde y «ñ» fuera del repositorio y de OneDrive;
  `Instalar.bat` dos veces (72 s y 8 s), «Todo listo»; el editor del ZIP en Edge compone un PDF; el Exportador del ZIP
  recorta un DXF sintético en vector. **No probado aquí**: la instalación de Python (este equipo ya lo tiene) ni el
  bloqueo de Windows al ZIP descargado.

## Copia reducida de la ortofoto: reintentos al renombrar su carpeta (2026-12-21, sin commit)

- `ortofoto_copia.escribir_copia` renombra la carpeta de la copia reducida (la nueva a su sitio y, si había, la vieja a
  un lado) con `renombrar.reemplazar(..., pisar=False)`, como el PDF final desde 937ac5d: ante un «Acceso denegado»
  momentáneo (WinError 5 o 32, el antivirus revisando los GeoTIFF recién escritos) espera 0,1 – 0,25 – 0,5 – 1 – 2 s y lo
  intenta otra vez. Si sigue fallando, sale el mismo error y `componer` da el mismo aviso de antes; el PDF sale igual.
  Nada más cambia en la composición.
- Con el equipo cargado (6 procesos a la vez, 24 corridas de cada una): antes, 3 fallos entre
  `test_solo_los_detalles_marcados_llevan_ortofoto` y `test_sin_el_original_usa_la_copia_y_avisa` (8 «Acceso
  denegado»); después, ninguno (17 «Acceso denegado», todos resueltos al reintentar).
- Siguen intermitentes, por otra causa: `test_cargar_otro_dxf_cancela_las_previas_en_cola` (una vista previa de 0,5 s
  ya terminó cuando se recarga el DXF; también en ff90df0); queda por volverla robusta.
- Solo interno: no hay nada que probar a mano.
- Suite completa: 2812 pasan, 5 omitidas, 0 fallos.

## «Componer PDF» pregunta dónde dejar el PDF (2026-12-21, probado a mano y aprobado; commit c5365df, push hecho)

- **El cuadro**: nombre del PDF y destino, «Este equipo» (por defecto `resultados\`) o «SharePoint» (por defecto la
  carpeta de entregables deducida del plano). «Cambiar carpeta…» en los dos: el cuadro de Windows que ya usaba «Agregar
  bloque», o el explorador de SharePoint. El editor nunca manda rutas: el servidor recuerda la carpeta con un id.
- **Este equipo**: nunca se pisa un PDF (el nuevo lleva fecha y hora). Se compone en la carpeta temporal local y pasa de
  una vez con el renombre atómico, también a otra carpeta. Aviso si la sincroniza OneDrive; «Guardar en resultados» si la
  carpeta no deja escribir.
- **SharePoint**: se compone en `resultados\` (respaldo) y se sube una copia. Si el PDF ya existe allí, siempre pregunta
  con los tres botones; la copia propone `_v2`. «Reintentar subida» no vuelve a componer.
- **Con R2b**: si esa composición ya se subió, «Subir también el PDF» sale sin marcar y lo dice; «Componer y guardar los
  dos» no pregunta ni sube dos veces.
- **Límite**: la carpeta elegida y el «ya se subió» se olvidan al recargar la página o cerrar el editor.
- **Probado a mano** (6 pruebas), excepto el corte de red a mitad de la subida: lo cubren las pruebas automáticas y Edge.
- **Pendiente aparte (de antes)**: el «Acceso denegado» al renombrar la copia reducida de la ortofoto; arreglado en la
  sección de arriba.
- **Verificado**: suite de 2811 (2805 pasan, 5 omitidas y 1 fallo por lo anterior, que a solas pasa); en Edge, con SharePoint falso y datos sintéticos (`verificar_destino_pdf.mjs`, y otra vez los de
  R2b, F1 y F2).

## F4 — El Exportador 0.2.0, de GitHub o del wheel (2026-12-21, probado a mano y aprobado; commit ff90df0, push hecho)

- **Qué cambia**: el Componedor pide el Exportador **0.2.0** (etiqueta `v0.2.0`, commit f9541c7). En una copia de Git,
  `pip install -e ".[dev]"` lo baja de GitHub en ese commit: ya no hace falta el wheel. El ZIP (F6) lo instala desde
  `vendor\` y después `pip install -e ".[zip]"`.
- **Por qué va en los extras**: con `==0.2.0` en `dependencies`, pip lo busca en PyPI, no está y la instalación falla
  (probado). La versión pedida se lee del `==` del extra `zip`.
- **Lo ya exportado se reutiliza**: con el Exportador real, un paquete hecho con la 0.1.0 sale de la caché con la 0.2.0,
  sin tocarlo. Exportado de cero, el contenido de la página es idéntico (solo cambian la versión y la hora del manifiesto).
- **`revisar-instalacion`**: con la 0.1.0 instalada dice FALTA y da la orden: una en una copia de Git, dos en el ZIP.
- **Al traer este cambio** hay que instalar otra vez: hasta entonces no se puede exportar (el editor abre igual).
- **Pendiente**: `Instalar.bat` y el ZIP (F6).

## F3 — Limpieza del panel izquierdo (2026-12-18, probada a mano y aprobada; commit e28497b, push hecho)

- «Exportar bloques del plano», «Volver a exportar bloques» y «Volver a exportar bloques de todas las hojas» van en
  **«Avanzado»**, un plegable cerrado al abrir el editor (se recuerda abierto o cerrado mientras se trabaja). «Volver
  a exportar» se queda: aplica otro estilo de impresión a lo ya exportado. Fuera, como hoy: «Exportar todas las
  hojas», «Cargar ese DXF…», el estilo, el avance, los avisos y «Cancelar todo».
- El aviso de «Ajustar recuadro» que manda a «Exportar bloques del plano» abre «Avanzado»
  (`EditorPanelDxf.abrirAvanzado`). Ningún otro aviso obliga a esos botones («Componer PDF» exporta lo pendiente).
- La lista de «Detalles disponibles» y «No caben» va sin miniaturas: nombre, escala, página, si cabe, estilo y
  «Agregar al plano». La miniatura sigue siendo la imagen del detalle en la hoja.
- Sin ids ni textos de botones nuevos, sin JS nuevo; `editor.html` no cambia. `editor_panel_dxf.js`,
  `editor_ui.js`, `editor.css`.
- **Pruebas**: `test_editor_panel_avanzado.py`; Edge `data/verificacion/verificar_f3_panel.mjs` (fuera de git).

## F5 — R2b: subir el PDF junto al plano (2026-12-18, probada a mano y aprobada; commit ce19eb0, push hecho)

Plan aprobado. Decisiones: A) un solo cuadro de conflicto para el plano y el PDF, y la copia lleva el mismo nombre nuevo
para los dos; B) al abrir un plano desde SharePoint se lee también la ficha de su PDF hermano; C) «Reintentar subida»
solo mientras el editor esté abierto, sin cola en disco.

- **Casilla «Subir también el PDF»** en «Guardar ▸ SharePoint», marcada si el último «Componer PDF» (todas las hojas)
  es de este mismo texto del plano (`EditorPanelComponer.ultimoPdf`). Si no: «Componer y guardar los dos» / «Guardar
  solo el plano» / «Cancelar». El PDF lleva el nombre del plano (`.pdf`) y va a la misma carpeta.
- **Revisión antes de subir** (`revisar_destino`, `graph_sharepoint.ficha_en_carpeta`): si el plano o el PDF cambiaron
  o ya existen, una sola pregunta. Después, primero el plano (R2a) y luego el PDF.
- **Subida por partes** (`graph_subida.py`): sesión de subida de Graph (If-Match o `conflictBehavior`), partes de
  10 MiB (múltiplo de 320 KiB) sin el token, reintentos ante la red, 5xx o 429 retomando desde `nextExpectedRanges`,
  cancelación si falla del todo. La dirección temporal de la sesión no se muestra, registra ni guarda. En el servidor,
  una tarea en otro hilo (`subir_pdf`, `subidas/<id>`) con el avance; el editor solo manda el id de la composición
  (`ComposicionEditor.pdf_de`).
- Si el PDF falla, el plano queda guardado y un aviso fijo ofrece «Reintentar subida». Si cambió entre la revisión y
  el final (412/409), el mismo cuadro de tres botones. Sin conexión, el plano en la carpeta del editor y el PDF sigue
  en `resultados\`.
- Permisos: los de siempre. Nada cambia en Entra.
- **Pruebas**: `test_subir_pdf_sharepoint.py` (contra el Graph falso, que ahora imita las sesiones de subida) y
  `test_editor_subir_pdf_js.py`.
- Pruebas a mano: 1 (componer y subir los dos), 2 (plano cambiado sin recomponer), 4 (PDF cambiado en SharePoint,
  copia `_v2`) y 6 (sin conexión). No se hicieron a mano la de un PDF grande con avance ni la de la red cortada a
  mitad de la subida: las cubren las pruebas automáticas y la verificación en Edge.

## F5 — R2a: guardar el plano v12 en SharePoint (2026-12-18, probada a mano y aprobada; commit 917ad57, push hecho)

Plan aprobado (R2 en dos commits: R2a el plano, R2b el PDF; R3 queda absorbida en R2b). Decisiones: A) «Guardar como
copia» propone el siguiente nombre libre (`_v2`, `_v3`) en una casilla editable y avisa si ya existe; D)
`01_Project_Data` y `02_Entregables` por defecto, cambiables en `componedor.json`.

- **Encima con If-Match** (`graph_sharepoint.subir_sobre`): el editor recuerda en memoria de dónde vino el plano
  (biblioteca, id, eTag y carpeta; no va al plano.json). Si cambió en SharePoint (412) o ya existe un archivo con ese
  nombre (409): «Guardar como copia» / «Reemplazar de todos modos» / «Cancelar». Después de guardar, el eTag nuevo.
- **Carpeta propuesta** (`destino_plano.py`, `SharePointEditor.propuesta`): la del plano abierto → `02_Entregables`,
  hermana de `01_Project_Data`, deducida de los `sp:` del plano (todos del mismo proyecto; solo se lee, no se crea)
  → la última donde se guardó (`carpetas.json`, clave «guardar»; abrir un plano sigue dejando solo el sitio) → el
  último sitio. Sin nombres de carpeta fijos en el código.
- **Sin conexión** (`graph_cliente.SinConexion`, 503; también los errores de red de msal): el plano queda en la
  carpeta del editor (`copia_local_plano.py`, sin pisar) y se avisa. Sin cola.
- Avisos de referencias locales y copia del original (`.antes_v12.bak`): los mismos que al guardar en el equipo.
- `editor_dialogo.js` admite una casilla editable (el nombre de la copia) y una línea de error.
- Permisos: los de siempre (`Sites.ReadWrite.All`, `User.Read`, delegados). Nada cambia en Entra.
- **Pruebas**: `test_guardar_sharepoint.py` (incluye una de punta a punta contra el Graph falso, que ahora acepta
  PUT con If-Match y `conflictBehavior`) y `test_editor_guardar_sp_js.py`.

## Reintento del renombre del PDF final (2026-12-18, probada a mano y aprobada; commit 937ac5d, push hecho)

Un PDF recién escrito lo revisa el antivirus (o Netskope) y Windows puede negar su renombre un instante
(WinError 5 «Acceso denegado» o 32 «lo usa otro proceso»). Antes fallaba al primer intento (en
`Componer.bat` se perdía la composición; en el editor salía PDF_BLOQUEADO).

- `renombrar.py` (`reemplazar(origen, destino)`): `os.replace` con 5 reintentos solo ante WinError 5/32
  (esperas 0,1 – 0,25 – 0,5 – 1 – 2 s, unos 4 s); si sigue, el mismo error de Windows (los mensajes no
  cambian). Otros errores (otro disco, sin espacio, sin permiso fijo) no se reintentan.
- Se usa en los 4 renombres finales: el PDF de la hoja (`componer.py`, solo esa línea, con visto bueno
  del usuario), el del proyecto (`componer_proyecto.py`) y los dos de `temporal_local.publicar`.
- Un PDF abierto en Acrobat da el mismo PDF_BLOQUEADO, unos 4 s después.
- **Pruebas**: `test_renombrar.py` (12) y una en `test_componer_editor.py` (falla momentánea → PDF en
  resultados sin pedir otro nombre).

## F5 — Origen del detalle exportado: volver a exportar en otro equipo (2026-12-17, probada a mano y aprobada; commit 9d5a348, push hecho)

Un proyecto v12 abierto en otro equipo, sin los paquetes de `data\input` del que lo exportó. Solo lectura contra
SharePoint. Decisión: el campo nuevo va en la versión 12 (opcional).

- **O1 — `estilo` por zona** (`estilo_zona.py`, `editor_bloques.js`): `{"ctb": "<nombre>.ctb" | null, "transparencia"}`,
  sin rutas; solo en la v12 (antes, error «solo existe en la versión 12»). El editor lo guarda en las zonas de un DXF
  `sp:` con el estilo del manifiesto del paquete. Lo demás del origen (DXF, rectángulo, capas, escala) ya estaba en la
  zona (`"origen": {"zona"}`).
- **O2 — Abrir** (`editor_logica.js`): un detalle exportado sin su paquete y con zona de un DXF `sp:` vuelve como
  borrador de su zona (con su ventana, título, «ESC», ortofoto, cuadrícula y margen), con aviso y advertencia. Sin
  tocarlo, se guarda tal como vino (detalle + zona). Sin `origen`: queda tal cual en el plano («ausente»), sin verse.
  Solo en proyectos v12; en los demás, el error de siempre.
- **O3 — Volver a exportar** (`editor_zonas.js`): el borrador usa el `estilo` de su zona; la decisión B también vale
  para estos detalles (`dxfPendientes`). Tras bajar los archivos, los DXF se vuelven a abrir (antes quedaba el error
  «no está en este equipo» en la vista previa).
- **O4 — `componer` / `Componer.bat`** (`paquetes_faltantes.py`): «N detalle(s) no están exportados en este equipo…
  use «Componer PDF»» (sin rutas). Sin un DXF de SharePoint: el error de siempre.
- **O5 — Planos v12 sin `estilo`**: abren igual; se exportan con el estilo del editor y el aviso «se exportó con el
  estilo X (el elegido en el editor): el plano no guardaba el suyo» (también en el registro de la composición).
- **Pruebas**: `test_origen_exportado.py` (19), `test_editor_origen_js.py` (10). Verificación en Edge con dos
  «equipos» (fuera de git): el paquete nuevo sale con el estilo de la zona.

## F5 con SharePoint por Graph — R1b, entrega 2: abrir un plano v12 en cualquier equipo (2026-12-17, commit b66659e, push hecho)

Todo es de solo lectura contra SharePoint (escribir es R2).

- **Abrir** (`preparar_sharepoint.py`, `sharepoint_editor.preparar`, `editor_panel_preparar.js`): al abrir un plano con
  `sp:`, una consulta `$batch` por todos; baja a la caché lo que falte (lotes de 20, reintentos 429/503). Estados por
  archivo: igual, cambiado, reemplazado, no existe, sin verificar, falta. Sin conexión: la caché, y dice qué falta.
  Movido (mismo id): el plano pasa a la ruta nueva. Reemplazado (otro id en la misma ruta, `ficha_por_ruta`):
  pregunta «Usar el nuevo» / «No usarlo» (decisión C). Fichas recordadas 5 min (`FichasRecientes`).
- **DXF cambió** (`revisar_dxf.py`): los `sp:` se comparan con el quickXor de Graph (o tamaño y fecha), nunca con uno
  calculado aquí; también un paquete exportado de una copia de la caché.
- **Decisión B** (`editor_panel_preparar.confirmarVersionActual`, en «Componer PDF» y en los botones de «Exportar»):
  un DXF sin exportar que cambió y del que solo está la versión actual: «Usar la versión actual (el PDF saldrá con
  el DXF nuevo)» / «Cancelar». El aviso va a la composición (`/api/componer` acepta `avisos`).
- **Componer con `sp:`**: lee la caché (también `Componer.bat`); «no está en este equipo» claro para bloques y tablas
  (`cache_sharepoint.no_esta`); `abrir_bloque` abre la versión actual de la caché por `{drive, item}`.
- **Un solo texto** para un archivo `sp:` que falta (bloques, tablas, vista previa, «Componer» y al abrir, ajuste
  tras la prueba a mano): «"X" no está en este equipo: conéctese a SharePoint una vez para bajarlo». Los planos de
  antes de R1b que guardan solo el nombre siguen con «ábralo de nuevo desde SharePoint» (ahí no se baja solo).
- **Guardar**: aviso de referencias locales (aquí y en SharePoint, `editor_dialogo.js`); copia del original al pasar a
  la v12 (`copias_plano.py`, `POST /api/plano/copia_v12`, últimas 5 por plano).
- **Descartado**: `raices.py` y `buscar_archivo.py` (pasos 1 y 2 de F5 de antes del cambio de rumbo), en
  `_para_borrar/f5_pasos_1_2_2026-12-17/`.
- **Pruebas**: `test_preparar_sharepoint.py` (24), `test_copias_plano.py` (13), `test_editor_preparar_js.py` (12) y
  casos nuevos en `test_revisar_dxf.py`, `test_bloque_archivo.py`, `test_plano_sharepoint.py`,
  `test_componer_editor.py`. Verificación en Edge con un Graph falso y dos «equipos» (fuera de git).
- **Límite conocido**: un detalle exportado guarda solo `manifiesto`; resuelto en la entrega «origen del detalle
  exportado» (arriba).

## Limpieza de nombres reales en git (2026-12-17, probada a mano y aprobada; commit 14115f9, push hecho)

- Los nombres de proyectos reales que quedaban en documentos, código y pruebas se cambiaron por nombres inventados
  (`VIA_SINTETICA`, `PRSI`). El comportamiento no cambia: son textos de ejemplo, comentarios y datos de prueba.
- Las dos pruebas con el Exportador real ya no buscan un DXF por su nombre: la ruta va en la variable
  `COMPONEDOR_DXF_REAL` (sin ella, se omiten).

## F5 con SharePoint por Graph — R1b, entrega 1: «Abrir» bloques y tablas a la caché (2026-12-17, probada a mano y aprobada; commit 694a922, push hecho)

R1b se entrega en dos commits: (1) R1b-1 + R1b-2 (este), (2) R1b-3 a R1b-5 (abrir un plano v12 bajando lo que
falte, «DXF cambió» con el quickXor de Graph, «Componer» con `sp:`, aviso al guardar si hay referencias locales).
Ajuste del 2026-12-17 (el equipo): sin «proyecto» en la interfaz.

- **Dónde abre el explorador** (`carpetas_sharepoint.py`): «Abrir ▸ Bloque/Tabla ▸ SharePoint» abre en la carpeta
  del último bloque (o tabla) que se abrió; la primera vez, en el último sitio visitado o en «Sitios». Sin carpetas
  fijas ni sugeridas. Se recuerda en `%LOCALAPPDATA%\Componedor\sharepoint\carpetas.json` (solo ids y nombres;
  escritura atómica; dañado = vacío). Lo anota el servidor al terminar de traer el archivo: las migas del
  explorador si llevan a su carpeta; si no (búsqueda, enlace), su carpeta.
- **Traer** (`sharepoint_editor.py`, `aplicacion_editor.py`, `tablas_editor.py`, `servidor.py`): bloques y tablas
  se bajan a la caché (R1a). Ya no se reutilizan copias sincronizadas. «Este equipo» funciona como siempre.
- **Reintento** (`cache_sharepoint.py`): si la descarga se corta por tiempo de espera o conexión, pide otra
  dirección y reintenta hasta 3 veces (espera 2, 4, 8 s); si no, «Se interrumpió la descarga…» y no queda nada a medias.
- **Plano v12 ajustado** (`plano_sharepoint.py`, `graph_lectura.py`, `editor_proyecto.js`): cada `sp:` lleva su
  `drive`; `archivo` es la ruta desde la raíz de la biblioteca (`parentReference.path`); la sección `sharepoint` es
  opcional y el editor no la rellena (antes, sin ella, guardaba el plano como versión 9 y perdía las referencias).
- **Pruebas**: `test_carpetas_sharepoint.py` (20) y ajustes en `test_plano_sharepoint.py`,
  `test_sharepoint_editor.py`, `test_sharepoint_local.py`, `test_editor_v12_js.py`, `test_editor_sharepoint_js.py`;
  Graph falso con sitio, bibliotecas, `parentReference` y accesos directos. Verificación en Edge con un Graph falso
  (fuera de git).
- **Entrega 2**: hecha (sección de arriba).

## F5 con SharePoint por Graph — R1a: caché, lectura de Graph y plano v12 (2026-12-16, probada a mano y aprobada; commit d281118, push hecho)

Cambio de rumbo de F5: el Componedor no depende de la sincronización de OneDrive; bloques, tablas, ortofoto,
planos y entregables salen de SharePoint por Microsoft Graph. Se entrega en rebanadas: R1 (R1a y R1b: leer y usar
bloques y tablas, sin escribir nada en SharePoint), R2 (guardar el plano v12 con If-Match), R3 (subir el PDF a
entregables) y R4 (ortofoto por la caché y su limpieza). Nombres por defecto de las subcarpetas: `00_bloques`,
`01_Ortofotos`, `02_Tablas` (configurables desde R1b).

- **`quickxor.py`**: el quickXorHash de Graph (en SharePoint no da SHA-256), con numpy; comparado con una
  transcripción literal del algoritmo de Microsoft.
- **`graph_lectura.py`**: Graph SOLO LECTURA: ficha (tamaño, eTag, cTag, fecha, quickXor), fichas de a 20
  (`$batch`), lista de una carpeta con subcarpetas (3 niveles, por páginas), dirección de descarga; 429/503/504 con
  `Retry-After`, hasta 3 reintentos. Solo https.
- **`cache_sharepoint.py`**: `%LOCALAPPDATA%\Componedor\sharepoint\cache\<biblioteca>\<archivo>\<nombre>` + `indice.json`.
  Una carpeta por id: nunca «(2)». Se reutiliza si cTag (o eTag) y tamaño son los de Graph; si no, se baja a un
  `.parcial` verificando tamaño, quickXor y SHA-256 y se cambia de una vez. Un tamaño distinto se descarta; un
  quickXor distinto se guarda anotado (`quickxor_coincide: false`) y se reconoce por tamaño y cTag/eTag: nunca da
  «DXF cambió» por eso. Sin conexión: `en_cache`.
- **Plano versión 12** (`plano_sharepoint.py`, `plano_proyecto.py`; editor: `editor_proyecto.js`,
  `editor_bloques.js`, `editor_tablas.js`, `editor_logica.js`, `editor_ui.js`): `sharepoint` y archivos `sp:…` con
  `item`, `quickxor`, `modificado` (y `bytes` en las tablas). Se leen de la caché. El editor abre y guarda la 12 sin
  perder esas claves y la escribe solo si hay algún `sp:`. `revisar_dxf` no revisa los `sp:` (lo hará R1b con Graph).
- **Versión más nueva** (`versiones_plano.py`; también en el editor): «Este plano es de una versión más nueva del
  Componedor (versión N; este Componedor entiende hasta la 12): actualícelo.» De paso, `leer_plano` reconoce la 11
  y la 12 como proyecto (antes decía «versión 11 no soportada»).
- **`diagnostico-sharepoint`** (`diagnostico_sharepoint.py`): solo lectura en SharePoint; baja los archivos más
  pequeños de una carpeta a la caché y dice si el quickXor coincide (sin mostrar valores); la segunda vez no baja.
  Acepta la dirección de la barra del navegador (también «…/Forms/AllItems.aspx?id=…»), la de un archivo y
  «Copiar vínculo»; nunca muestra ni guarda la dirección ni el parámetro `share`.
- **Pruebas** (Graph falso local en 127.0.0.1, `tests/graph_falso.py`; el http solo se habilita desde las
  pruebas): `test_quickxor.py`, `test_graph_lectura.py`, `test_cache_sharepoint.py`, `test_plano_sharepoint.py`,
  `test_editor_v12_js.py`, `test_diagnostico_sharepoint.py`; ajuste en `test_plano.py`.
- **Fuera de este commit**: los pasos 1 y 2 de F5 de antes del cambio de rumbo (`raices.py`, `buscar_archivo.py`
  y sus cambios en la configuración, `revisar-instalacion` y la documentación) siguen sin commit en el árbol.
- **Prueba a mano**: 8 de 8 archivos coinciden en quickXor; la segunda vez, todo desde la caché, sin copias «(2)».
- **Para R1b**: reintento automático cuando la descarga se corta por tiempo de espera de lectura (pasó una vez y
  funcionó al repetir).

## F4 — El Exportador Vectorial como dependencia fija (2026-12-16, probada a mano y aprobada; commit b11b539, push hecho)

- **Qué cambia**: el Exportador (paquete `cde-exportador-vectorial`, comando `cde-exporter`, repo `CDE_extractor`)
  se instala en el `.venv` del Componedor desde un wheel en `vendor\` (fuera de git; `vendor\README.md` dice cómo
  generarlo e instalarlo). El Componedor lo lanza con su mismo Python, `[sys.executable, "-P", "-m",
  "cde_exporter.cli", "worker", …]` (`-P`: Python 3.11+; la carpeta de trabajo no entra al buscador de módulos),
  sin PATH. `exportador.comando` salió de `componedor.json`: queda como reemplazo opcional en `componedor.local.json`.
- **Versión fijada** en `pyproject.toml`: `cde-exportador-vectorial==0.1.0` (provisional; desde el
  2026-12-21 es la 0.2.0: vea arriba).
  También `ezdxf~=1.4.5`, `Pillow~=12.3.0`, `fonttools~=4.67.0`, `pydantic-settings~=2.15.0` (las de hoy).
- **CTB**: de dentro del paquete instalado (`importlib.util.find_spec`, sin importar el Exportador).
- **`revisar-instalacion`**: línea «Versiones: Componedor X · Exportador Vectorial Y en este Python (fijada en
  pyproject.toml: Z)». Sin el Exportador o con otra versión: FALTA que NO bloquea (`Linea.bloquea`): «Abrir
  editor.bat» sigue y el editor abre; al exportar, al componer con bloques sin exportar o al recortar una
  convención dice «Falta el Exportador Vectorial… Corra: …». El servidor ya no se para por la CTB si no hay
  Exportador. Un `exportador.comando` propio da AVISO («se usa otro»).
- **Comparación (2026-12-16)**: dos DXF pequeños de prueba (copias en el scratchpad), exportados con el Exportador
  del Python del sistema y con el del `.venv` (`extract-modelspace`, 1:50): PDF idénticos byte a byte salvo el `/ID`
  del archivo (aleatorio en cada guardado, también entre dos corridas del mismo Exportador); manifiesto y `.txt`
  iguales salvo la hora. El trabajador real arranca con el `.venv` (protocolo 1.5, ezdxf 1.4.5, PyMuPDF 1.28.2).
- **Encontrado**: el `cde-exporter.exe` que pip crea en el `.venv` da «Acceso denegado» en el equipo de ERCO (la
  seguridad bloquea ese ejecutable nuevo); `python -m` no tiene ese problema.
- **Archivos**: `exportador_instalado.py` (nuevo), `configuracion.py`, `trabajador.py`, `ctb_exportador.py`,
  `instalacion.py`, `cli.py`, `simbolo_dxf.py`, `componedor.json`, `pyproject.toml`, `.gitignore`, `vendor/README.md`.
- **Pruebas**: `test_exportador_instalado.py` (13, nuevas); ajustes en `test_trabajador.py`, `test_configuracion.py`,
  `test_instalacion.py`.
- **Pendiente**: `Instalar.bat` (F6). El Exportador del Python del sistema sigue instalado (editable): ya no se usa, no se desinstaló.

## «Abrir ▸ SharePoint» sin copias en las carpetas sincronizadas (2026-12-16, probado a mano y aprobado; commit 14577fc, push hecho)

- **Problema**: los bloques y tablas bajados de SharePoint quedaban en `<carpeta de bloques>\sharepoint\` (o de
  tablas); si esa carpeta es de OneDrive, la copia se subía a SharePoint y aparecían duplicados.
- **Ahora** (`sharepoint_local.py`, nuevo): si la carpeta de bloques o de tablas ya tiene UN solo archivo del
  mismo nombre y tamaño (sin contar la subcarpeta vieja `sharepoint\`), se usa ese y no se descarga nada. Si no
  hay, hay varios («no adivinar») o cambió el tamaño, se descarga a `%LOCALAPPDATA%\Componedor\sharepoint\bloques\`
  o `...\tablas\` (leída de la variable de entorno). Nunca se escribe en la carpeta de bloques, en la de tablas
  ni en la del proyecto.
- **La subcarpeta vieja `bloques\sharepoint\` NO cuenta como coincidencia** (`sharepoint_local.coincidencias`): lo
  que hay ahí no es otro archivo del mismo nombre, es la copia que bajaron versiones anteriores de ese mismo
  archivo de SharePoint. Si contara, todo bloque con copia vieja daría dos coincidencias y se bajaría siempre,
  aunque el original sincronizado esté ahí. Los homónimos de otras subcarpetas sí cuentan (con dos, se baja).
  Probado a mano: un bloque en la raíz de la carpeta de bloques y su copia vieja, del mismo tamaño → se usó el
  de la raíz, sin descargar. La descarga se probó apuntando `carpeta_bloques` (en `componedor.local.json`) a
  una carpeta vacía.
- **El plano** guarda de un archivo de la carpeta local solo el nombre y el SHA-256 (nada con el usuario de
  Windows). Al reabrir: junto al editor primero (el flujo «Cargar DXF» no cambia); si no, por nombre + SHA-256
  en la carpeta de bloques o de tablas y luego en la local. Si no está: ««P.dxf» no está en este equipo: ábralo
  (ábrala, la tabla) de nuevo desde SharePoint («Abrir ▸ SharePoint»).», en el editor y en «Componer».
- **DXF que cambiaron**: una copia de la carpeta local se trata como la copia vieja: si está igual, se compara
  con los DXF del mismo nombre de la carpeta de bloques. Los avisos nombran la copia «P.dxf (carpeta local de
  este equipo)», sin la ruta. Los planos con rutas a `bloques\sharepoint\` abren y se revisan igual; esa
  carpeta no se tocó.
- **Archivos**: `sharepoint_local.py` (nuevo), `sharepoint_editor.py`, `bloque_archivo.py` (carpetas extra),
  `aplicacion_editor.py`, `revisar_dxf.py`, `tablas_editor.py`, `servidor.py` (`sha256` en `/api/tablas/abrir` y
  `/vista`), `configuracion.py` (`ConfigTablas.carpetas`), `plano_tablas.py`, `tablas_hoja.py` (`ruta_tabla`),
  `simbolo_hoja.py`, `plano_dxf.py`, `editor_html.py` (`dxf_junto_al_editor`); JS: `editor_bloque_archivo.js`,
  `editor_panel_bloques.js`, `editor_ui.js`, `editor_panel_tablas.js`, `editor_servidor.js` (sin archivos JS nuevos).
- **Pruebas**: `test_sharepoint_local.py` (23, nuevas), `test_sharepoint_editor.py` (reutilizar con una sola
  coincidencia; descargar con dos o con otro tamaño), `test_tablas.py` (componer una tabla con solo su nombre).

## F2 — «Componer PDF» exporta lo que falte y avisa los DXF cambiados (etapas 1 y 2, 2026-12-15, probada a mano y aprobada; commit 3070e3c, push hecho)

Decisiones del jefe de proyecto: el usuario no debe tener que exportar (lo hace «Componer PDF»); un DXF que cambió se
AVISA al abrir el plano y no se vuelve a exportar a escondidas (etapa 2).

- **Etapa 1 (hecha)**: con bloques o zonas sin exportar, «Componer PDF» los exporta con la cola de
  «Exportar todas las hojas» y, si todo salió bien, compone. Una sola caja: «Exportando N de M…» y luego
  los pasos de la composición. «Cancelar» detiene la cola (no compone; lo exportado queda en el plano). Si
  un bloque falla, no compone y dice cuál, en qué hoja y por qué. Lo que está en la caché del exportador
  no se vuelve a exportar. Siguen los avisos de F1 (PDF abierto, uno a la vez, no pisar).
- **Archivos**: `editor_panel_dxf.js` (`exportarTodas` devuelve su resumen; `estadoTodas`, `cancelarTodas`),
  `editor_componer.js` (textos y resumen de la exportación), `editor_panel_componer.js` (el flujo). El
  servidor, el motor y el exportador no cambian.
- **Pruebas**: `test_editor_componer_js.py` (20: exporta y compone, sin pendientes no exporta, falla un
  bloque, cancelar, otra cola en marcha, sin panel del DXF, lógica); `test_componer_editor.py` (45: una
  nueva con el trabajador simulado: exporta, la segunda vez sale de la caché, y se compone). Edge con datos
  sintéticos (`verificar_componer_f2.mjs` y `servidor_componer_f2.py`, fuera de git): TODO OK; el de F1,
  TODO OK. Editor, servidor, F1 y DXF: 1254 pasan, 2 omitidas.
- **Límites**: la exportación corre en la página: si se cierra el navegador a mitad, no sigue (lo ya
  exportado queda en la caché y se reutiliza). Los tres avisos de Advertencias de pendientes dicen ahora
  «… sin exportar: «Componer PDF» los (las) exporta antes de componer» (antes: «componer pedirá
  exportarlos primero»).
- **Etapa 1 probada a mano y aprobada por el usuario** (2026-12-15), con un ajuste:
- **Nombre del PDF (hecho, probado a mano)**: si el plano nunca se guardó, «Componer PDF» pide primero
  el nombre del PDF (cuadro corto: campo, «Componer», «Cancelar»; Enter y Esc), ANTES de exportar.
  Cancelar no hace nada. Con nombre, no pregunta. Se revisa en el editor (caracteres que Windows no permite,
  espacio o punto al final, CON/NUL/COM1…, «.pdf» repetido, hasta 120 caracteres) y en el servidor
  (`POST /api/componer/nombre`: la ruta completa, con la fecha y hora que se agregan si ya existe, no pasa
  de 260 caracteres; también al componer y al renombrar). Es solo el nombre del PDF: el plano no se guarda
  ni cambia de nombre.
- **Etapa 2 (hecha, probada a mano)**: al abrir un plano o proyecto (y al arrancar el editor), el
  servidor revisa el DXF de cada detalle (`revisar_dxf.py`, `POST /api/dxf/revisar`): exportados por el
  `source` de su manifiesto (el DXF se busca en la carpeta de bloques; con homónimos, el de la carpeta del
  paquete); pendientes por la lista `dxf` del plano. Compara el tamaño → si es igual y está en el disco, el
  SHA-256 (caché por ruta, tamaño y fecha) → si OneDrive lo tiene solo en la nube, «no verificado» sin
  descargarlo. Una zona exportada que sigue como borrador cuenta una sola vez (por su manifiesto). El editor
  (`editor_revisar_dxf.js`, `editor_panel_revisar_dxf.js`) los muestra en Advertencias («DXF que
  cambiaron», con bloque y hoja) y marca «DXF cambió» en «En el plano»; el aviso de un detalle quitado se
  va. Con un cambiado, «Componer PDF» no compone: lista cuáles y ofrece «Componer de todos modos» y
  «Cancelar» (los no verificados no detienen). Nada se cambia ni se re-exporta solo.
- **Prueba a mano de la etapa 2 (2026-12-15): falló; arreglado y probado a mano otra vez.**
  (1) El detalle se había exportado de la copia que deja «traer de SharePoint» (`<carpeta de bloques>\sharepoint\`), que
  no cambia; el usuario cambió el original, `<carpeta de bloques>\P.dxf`. El revisor comparaba solo la copia. Ahora, si
  la copia está igual, compara también los DXF del mismo nombre fuera de `sharepoint\` (uno distinto =
  «cambiado»; solo en la nube = «no verificado»). Los homónimos de otras subcarpetas siguen como antes.
  (2) Choque de ids: al abrir dos planos seguidos, el objeto de un DXF guardaba el id del plano anterior y otro
  DXF traía el mismo; la lista `dxf` se quedaba con uno y sus zonas apuntaban al DXF equivocado (de ahí el
  aviso falso «el recuadro corta el dibujo» y el riesgo de «Volver a exportar zonas» desde el DXF equivocado).
  Secuencia real reproducida en Edge (`verificar_choque_ids.mjs`). Arreglo en `asignarIdsDxf`: un id que ya
  usa otro DXF se cambia por uno libre. Un plano ya guardado con el choque (como el de la prueba a mano) no se
  corrige solo: sus zonas borrador siguen apuntando a `d1` hasta volver a agregar ese bloque.
- **Pruebas (nombre + etapa 2)**: `test_editor_componer_js.py` (31), `test_editor_revisar_dxf_js.py` (13,
  nueva), `test_revisar_dxf.py` (13, nueva), `test_componer_editor.py` (3 más del nombre). Editor, servidor,
  componer y DXF (68 archivos): 1108 pasan, 2 omitidas. Edge con datos sintéticos (fuera de git):
  `verificar_componer_f2.mjs` (paso 5: el cuadro del nombre) y `verificar_componer_f2b.mjs` (DXF cambiado de
  tamaño y con el mismo tamaño, confirmar, cancelar, quitar el detalle): TODO OK; el de F1 (ajustado: espera
  la etapa después de «Revisando…»), TODO OK.

## F1 — «Componer PDF» desde el editor (2026-12-15, commit 25afeab, push hecho)

Primera fase de la etapa «una sola app» (pedido del jefe de proyecto: componer sin abrir nada aparte). Opción A2: el
plano **en memoria** (guardado o no), como «Sacar convención de la hoja». El motor (`componer_plano`,
`componer_archivo_proyecto`) **no se tocó**.

- **Botón** «Componer PDF» junto a «Guardar» (`btn-componer-pdf`; apagado sin servidor). Caja con la
  barra por pasos (revisar, componer, guardar), el tiempo y «Cancelar» (se descarta al terminar: el
  motor no se corta a la mitad). Al terminar, «Abrir PDF» y «Abrir carpeta»; las advertencias, en el
  panel Advertencias bajo «Al componer el PDF», con su hoja. `editor_componer.js` (lógica) y
  `editor_panel_componer.js`.
- **Servidor**: `componer_editor.py` (`POST /api/componer`, `GET /api/componer/<id>`, `…/cancelar`,
  `…/abrir`, `…/nombre`), tareas `c-N` con el modelo `Tarea` del canal, un hilo, una a la vez. Lee con
  `plano_de_texto` / `leer_proyecto` (copia de un momento en la carpeta del editor) y compone con los
  mismos datos que `componer --config`.
- **PDF**: en `componer.resultados` (`resultados\`), nombre del plano o `sin_nombre_<fecha>`; si ya
  existe, el nuevo lleva fecha y hora (nunca se pisa).
- **Casos**: bloques sin exportar → no compone, dice cuáles por hoja y ofrece «Exportar todas» (la cola
  de siempre, `EditorPanelDxf.exportarTodas`); PDF que Windows no deja escribir (Acrobat) → otro nombre
  sin volver a componer; **Componer.bat u otro editor componiendo** → aviso, con un candado de archivo
  compartido (`candado_componer.py`; `componer --config` también lo toma y avisa si el editor está
  componiendo). El archivo es local, `%LOCALAPPDATA%\Componedor\candados\componiendo-<huella>.lock` (huella de la
  ruta de resultados), no en `resultados/`, que puede estar sincronizada con SharePoint/OneDrive.
- **Temporal local**: cada composición trabaja en `%LOCALAPPDATA%\Componedor\temporal\` y la borra al terminar,
  fallar o cancelar; en `resultados\` solo aparece el PDF terminado (`temporal_local.py`: renombre en el
  mismo disco; entre discos, copia a un parcial, `fsync`, tamaño comprobado y renombre en la misma
  carpeta: el nombre final nunca es un PDF a medias). Restos de un servidor caído: se borran los de más de
  un día al abrir el editor.
- **Pruebas**: `test_componer_editor.py` (44, sintéticas: nombre, candado, temporal local, entrega entre discos, proyecto, hoja sola, plano
  viejo, pendientes, una a la vez, cancelar, PDF bloqueado, HTTP y **paridad con Componer.bat** página
  por página con `_firma`), `test_editor_componer_js.py` (14, Node: lógica, cliente, panel con DOM de
  mentira, HTML). Edge con datos sintéticos (`data/verificacion/verificar_componer_f1.mjs` y
  `servidor_componer_f1.py`, fuera de git): 27 comprobaciones, TODO OK. Suite completa: 2325 pasan, 2 omitidas, 1 falla de conexión
  intermitente en `test_servidor.py::test_copia_automatica_de_un_plano_grande` (sola pasa 3 de 3; su archivo,
  35 de 35). La prueba
  intermitente `test_sharepoint_editor.py::test_colocar_sin_pisar_…` (caché de `filecmp`) se arregló en la
  prueba con `filecmp.clear_cache()`; el código de SharePoint no cambió.
- **Límites conocidos**: dentro del paso «componer» no hay avance por hoja (haría falta tocar el motor:
  un aviso por hoja en `_componer_hojas`); el contador de advertencias de la pestaña «Selección» no cuenta
  las de la composición; «Exportar todas» no vuelve a componer solo (eso es F2).

## Microsoft Graph / SharePoint — subfase 1: inicio de sesión y lectura (2026-12-11, sin commit)

Primera subfase para leer SharePoint desde la app local, con la cuenta corporativa de cada persona
(permisos **delegados**; la app se registró una sola vez en Microsoft Entra, «CDE_Composer»).

- **Configuración**: sección `sharepoint` de `componedor.json` (`cliente_id`, `tenant_id`, `permisos`;
  por defecto `Sites.ReadWrite.All` y `User.Read`). Sin secretos: es un cliente público.
  `graph_configuracion.py`.
- **Inicio de sesión**: `graph_autenticacion.py`, con `msal` (dependencia nueva, autorizada hoy).
  Abre el navegador la primera vez; los tokens quedan en `%LOCALAPPDATA%\Componedor\graph_cache.json`
  (fuera del repositorio) y después se renuevan en silencio.
- **Cliente Graph**: `graph_cliente.py`, solo lectura: entiende la URL copiada del navegador
  (sitio, biblioteca y carpeta), busca la biblioteca y lista la carpeta (con paginación).
- **Comando**: `python -m componedor.cli probar-graph "<URL>" --config componedor.json` inicia sesión
  y lista la carpeta (`graph_prueba.py`). Todavía **no hay interfaz de inicio de sesión en el editor**.
- **Pruebas**: `test_graph.py` (23, sin llamar a Microsoft). Con `test_configuracion.py` y
  `test_cli.py`: 86 pasan. No se corrió la suite completa en esta subfase.
- **Probado contra el inquilino (2026-12-14)**, ya con el consentimiento del administrador: el inicio
  de sesión funciona, encuentra el sitio GEO y su biblioteca y lista
  `03_Verificacion/3.3 Revisión ofertas_desarrollos/La Unión - Solek`.
- **Pendiente de acceso**: en las carpetas de los proyectos CHENCHE y NATAGAIMA
  (`3.2 En Curso_Interventoría`), la cuenta probada recibe 404 en todos los niveles, aunque la
  búsqueda de Graph sí le muestra algunos archivos de la de CHENCHE. Parece un tema de permisos en
  SharePoint (falta confirmarlo abriendo la carpeta en el navegador).
- Esta subfase se hizo sobre `main` por indicación del jefe de proyecto (la regla de `CLAUDE.md` es `dev`).

## Microsoft Graph / SharePoint — subfase 2: «Abrir» y «Guardar» en el editor (2026-12-14, sin commit)

- **Barra**: «Abrir» (plano, bloque, tabla u ortofoto; este equipo o SharePoint) y «Guardar» (plano; este
  equipo o SharePoint) reemplazan a los cinco botones de antes, que siguen ocultos y son los que hacen la
  parte local.
- **Explorador de SharePoint**: iniciar y cerrar sesión; sitios → bibliotecas → carpetas, búsqueda y
  enlace pegado; descarga con avance y «Cancelar»; guardar el plano con confirmación al reemplazar.
- **Archivos nuevos**: `graph_sharepoint.py`, `sharepoint_editor.py`, `editor/editor_sharepoint.js`,
  `editor/editor_panel_abrir.js`. Rutas `/api/sharepoint/...` en `servidor.py`.
- **Las descargas** iban a `sharepoint/` dentro de `carpeta_bloques`, `carpeta_tablas` y de las ortofotos. Desde
  2026-12-16 los bloques y las tablas van a la carpeta local del equipo (ver arriba); las ortofotos, todavía no.
- **Pruebas**: `test_sharepoint_editor.py` y `test_editor_sharepoint_js.py` (Graph simulado). No se corrió
  la suite completa. Recorrido en Edge sin ventana con SharePoint simulado: tabla, bloque, ortofoto,
  guardar y reemplazar, búsqueda.
- **Falta probar contra SharePoint real** desde el editor (en especial subir un plano) y con una ortofoto
  grande. «Pegar enlace» y «Cerrar sesión» no se recorrieron en el navegador.

## Rosa de la plantilla fuera del editor (2026-12-11, sin commit)

Opción A: nos quedamos con las rosas de 8 puntas (la de cada detalle, «Rosa de este detalle», o una suelta).
Solo cambia el editor; `componer`, el formato, la plantilla, `rosa.py` y la versión del plano no cambian (sin
`rosa_vientos`, `componer` sigue sacando la rosa visible y en su sitio).

- **Panel**: ahora se llama «Rosas de 8 puntas» y solo tiene «Agregar rosa suelta»; se quitaron «Mostrar rosa
  de los vientos», X / Y y «Restaurar posición».
- **Plano nuevo y hoja «+»**: la rosa de la plantilla va oculta; al guardar, `"rosa_vientos": {"visible":
  false}`. «Duplicar hoja» la copia tal cual.
- **Planos guardados**: conservan su valor. Visible (en su sitio o movida): se dibuja donde estaba, **fija**
  (no se selecciona, no se arrastra, sin flechas), así que al guardar sale igual que vino; sin la clave se
  sigue guardando sin ella.
- Archivos: `editor_ui.js`, `editor_logica.js` (`rosaParaGuardar`: el caso nuevo), `editor.html`,
  `editor.css` (la rosa no recibe clics), `tests/test_editor_js.py` (3 pruebas nuevas), README y
  `docs/editor.md`.
- Pruebas: **2164 pasan** y 2 se saltan (`python -m pytest -q`). Verificado también en Edge sin ventana (16 comprobaciones, script fuera del
  repositorio): plano nuevo, plano viejo movido (fijo, guardado igual, «+» y «Duplicar hoja») y sin la clave.
- Ojo: `data/verificacion/verificar_rosa.mjs` (no versionado) usaba `moverRosa` / `mostrarRosa` /
  `restaurarRosa`, que ya no existen: queda viejo.

## Convenciones con recortes vectoriales — subfase 1, etapas 1 (9fb7a33) y 2 (2026-12-10)

Opción A del diseño: una región de un DXF se guarda como un símbolo más de la biblioteca v2
(`simbolos/biblioteca/<id>.pdf` + `indice.json`) y se elige en las casillas de Convenciones como hoy. Sin
cambiar el plano, `componer`, el editor ni el Exportador.

- `simbolo_dxf.py` + orden `recortar-simbolo` (`cli.py`). Llama a `cde-exporter cad extract-modelspace` con
  `--window` (el DXF solo se lee) y la CTB y transparencia de componedor.json.
- **Escala exacta a la casilla**: exporta, mide el dibujo y vuelve a exportar a la escala que llena la
  casilla útil (la más chica de Convenciones menos el relleno: 20,24 × 8,36 mm en el A1) sin pasarse.
- **Recorte literal, como una captura** (cambio de regla después de 9fb7a33, que exigía «sin texto»): el
  texto entra al símbolo tal cual, como trazos del Exportador (y su capa de texto invisible). Si hay texto se
  AVISA, sin bloquear, la altura de la letra más pequeña en mm de papel a la escala final, y «texto
  probablemente ilegible» por debajo de 0,8 mm. La altura sale de la capa invisible (Helvetica con tamaño =
  altura de mayúscula / 0,718, convención del Exportador): en VIA_PLANTA coincide con la altura del DXF
  (SE Sintetica 0,0147 m: 0,029 mm a 1:500 y 0,059 mm a 1:250; «C1» de 2 m: 3,86 mm a 1:500, la mayúscula de su
  fuente). Sin esa capa, el aviso dice que no se pudo medir. `--excluir-capas` queda opcional. Sigue
  rechazando imágenes, máscara, entidades sin recortar, escala no garantizada y región vacía.
- Recto, sin giro. Un id que ya existe es error; con `--reemplazar`, el PDF viejo y una copia del índice se
  MUEVEN a `_para_borrar/simbolos_<fecha-hora>/`. Origen `dxf_zona` (DXF, sha256, ventana, escala, capas, CTB).
- VIA_PLANTA: capas de texto `C-ROAD-SECT-TITL` (2 textos, solo texto) y `0-Detalles` (17 textos en el
  bloque «SE Sintetica», capa que también dibuja). Con el recorte literal las dos regiones se guardan: «C1» con
  letra de unos 2,0 mm; SE Sintetica con 0,014 mm (aviso de ilegible).
- Pruebas: **2131 pasan** y 1 se salta (`test_simbolo_dxf.py` con un Exportador simulado,
  `tests/exportador_cli_falso.py`, y una con el `cde-exporter` real sobre VIA_PLANTA —fila de paneles y SE
  Sintetica— que se salta sin ellos; `test_aplicacion_simbolo.py` para la biblioteca en el servidor;
  `test_simbolo_hoja.py`, `test_editor_simbolo_hoja_js.py`). Un plano que no usa el símbolo queda idéntico.
- **«Sacar convención de la hoja» (editor, sin commit; reemplaza a «Recortar símbolo…» del editor)**: botón en el
  panel Convenciones. El cursor pasa a una cruz (como Impr Pant); se arrastra un rectángulo sobre la hoja
  —también sobre el rótulo y el marco— y se ve su tamaño en mm; Esc cancela. El servidor (`simbolo_hoja.py`,
  `POST /api/simbolos/hoja`) arma la hoja como está en ese momento, sin ortofoto, y deja solo lo de dentro,
  literal (vector, con su texto). Vista previa dentro del contorno de la casilla, reducida como la pondrá
  `componer`, con los avisos: trazos cortados por el borde (se quitan: «N trazos cortados quedaron fuera»),
  palabras cortadas, ortofoto omitida y letra pequeña (ya reducida a la casilla). Id (se propone de la
  descripción) y descripción; si el id existe, pregunta antes de reemplazar (el viejo a `_para_borrar`).
  Rechaza: un bloque pendiente en la región («expórtelo primero»), imágenes dentro (logo, firma,
  localización) y un rectángulo sin nada completo. El plano no cambia.
  - La última hoja armada se guarda (`CacheHoja`): la primera captura de la vía tarda unos 12–18 s, las
    siguientes unos 2–3 s. Su clave es la huella del plano entero, la hoja, lo que la hoja lee de disco
    (manifiestos, formato, plantilla, Excel) y, de la biblioteca, solo los símbolos marcados en la hoja:
    guardar un símbolo nuevo no la rearma; reemplazar uno marcado, sí.
  - Retirado del editor: «Recortar símbolo…» de Selección, `/api/simbolos/recortar` y la lista de capas (sus
    archivos JS sin commit, en `_para_borrar/editor_recorte_dxf_2026-12-10/`). La orden `recortar-simbolo` se
    queda.
  - Arreglo aparte (commit pequeño propio): la caja del símbolo en `simbolo_dxf` no contaba las líneas rectas
    horizontales o verticales (`Rect |=` se salta los rectángulos vacíos) y `componer` lo rechazaba por 0,47 mm
    (`tests/test_simbolo_dxf_lineas.py`).
  - Biblioteca de PRUEBA: variable de entorno `COMPONEDOR_SIMBOLOS_PRUEBA` (la primera vez copia la real).
    Edge: `data/verificacion/verificar_simbolo_hoja.mjs` (plano de la vía, con una ortofoto solo en la copia).

## Ventana en un bloque pendiente y Ctrl+Z (2026-12-10)

- **Ventana en un pendiente** (b476a48, push hecho): un bloque de «Agregar bloque» se gira antes de exportarlo
  (Giro, manija, Ctrl + arrastrar para el pan, «Ajustar recuadro» con 8 tiradores rectos, «Rosa de este
  detalle»). El recuadro queda fijo al cambiar la escala. «0°» y «Quitar ventana» lo vuelven pendiente normal
  (si solo cambió el giro, exactamente como estaba). Al exportar, el servidor exporta la envolvente recta del
  recuadro con ese giro (+0,5 mm por lado) y «cabe» se mide con el recuadro. Con un pendiente girado el proyecto
  es versión 11; exportado vuelve a la 10. «Ajustar recuadro» de un exportado girado conserva el giro.
  - Sin giro nada cambia: el paquete de un bloque sin giro es idéntico al de antes (salvo la fecha y el `/ID`
    del PDF, que cambian en cada exportación); los 17 planos reales se guardan byte a byte igual; la vía
    (12 ventanas) da la misma cola de «Volver a exportar» y el mismo PDF compuesto.
  - Edge: `data/verificacion/verificar_ventana_pendiente.mjs` (en cada esquina del recuadro, el PDF tiene el
    mismo dibujo que el paquete).
- **Ctrl+Z general** (c45c55d, push hecho): `editor_deshacer.js`. Cada paso es el plano entero como texto (lo que se
  guarda en el plano.json); se repone con el mismo lector de «Abrir». Entra todo lo que cambia el plano (mover,
  escala, giro, recuadro, rótulo, tablas, hojas, quitar…); no el zoom, la selección ni los paneles. Hasta 100
  pasos (~20 KB por paso en la vía). Varias flechas seguidas o lo escrito en un campo son un paso; un arrastre
  es un paso al soltar. Dentro de un campo de texto, Ctrl+Z es el del navegador. Al deshacer se ve la hoja que
  cambió, se conserva el zoom y la selección (si el elemento sigue), y la ficha de cada tabla no se pide otra
  vez. Abrir otro plano empieza de cero.
  - Lo escrito en disco no se deshace. Deshacer un «Exportar» de un paquete nuevo es seguro (el bloque vuelve a
    pendiente; el paquete queda publicado). Si un exportar mueve un paquete a `_para_borrar` (volver a exportar:
    el nuevo queda con el mismo nombre y otro contenido), **el historial se corta** y Ctrl+Z dice por qué.
  - Redondeo que ya existía (sin cambiar): al abrir (o reponer) un exportado girado, el pan se lee con 4
    decimales y el centro informativo de su zona puede moverse 0,01 mm.
  - Edge: `data/verificacion/verificar_deshacer.mjs` (cada paso deshecho y rehecho deja el plano idéntico).
- Pruebas: **2089 pasan** y 1 se salta (2068 con la ventana en un pendiente; 21 nuevas de
  `test_editor_deshacer_js.py`).
- `verificar_recuadro.mjs` (Edge, fuera de git) fallaba en «no se agranda más allá del bloque completo»: era
  una **prueba vieja**, escrita para f1ab555 (el recuadro no pasaba del bloque). Desde 5da4b4c el recuadro se
  agranda a propósito hasta el borde del área de dibujo; el editor estaba bien. El paso ahora comprueba eso
  (llega a `EditorRecuadro.limiteDeArea` ±0,01 mm, su página al borde del área y el aviso «va más allá del
  dibujo» en Selección) y el doble clic en un tirador; pasa todo.

## Ventanas con pan y giro — R1 (a3ae1fc), R2 (b9d6fe1), R3 (afdd157), R4 (ed4e6e2) y R5 (2026-12-09)

Meta: armar el plano de la vía (PRSI-26-0002_CIV-PL-107-A-VIA) como el original. Plan aprobado: R1
modelo y `componer`; R2 editor; R3 rosa de 8 puntas (geometría que dará el usuario) por detalle y
suelta; R4 ortofoto y cuadrícula giradas; R5 armar la vía y comparar (allí se confirma el sentido del
giro, `SIGNO_GIRO`). Opción C: el paquete cubre cualquier ángulo (un bloque ya trae el DXF entero), así
que girar nunca obliga a volver a exportar.

- R1 hecha: `ventana_detalle.py` (modelo, pan y giro), `ventana_pdf.py` (giro y recorte en el PDF,
  verificación por puntos), proyecto versión 10 (docs/formato_plano.md). `colocar.insertar_pagina` ya no
  copia el paquete en cada detalle: el mismo paquete en varios detalles va una sola vez en el PDF.
- Peso medido con el paquete real `via_sintetica_1-500` (1,31 MB) en la hoja A1 real: un detalle, una
  ventana, 4 franjas o 3 ventanas (una girada 59,4°): **2,43 MB las cuatro**. Las 4 franjas como antes
  de R1 (paquete repetido): 6,29 MB. Tiempo de `componer`: ~8 s con uno, ~16 s con 3 o 4 ventanas (lo
  que más tarda es la verificación final, que lee todos los trazos de la hoja).
- R1: 1891 pruebas pasan y 1 se salta (antes 1868).
- R2 hecha (b9d6fe1): `editor_ventana.js` (lo mismo que `ventana_detalle.py`, más pan y giro
  con el ratón y los avisos de cobertura); el editor abre y guarda la versión 10 (la 8 y la 9 siguen igual; un
  proyecto pasa a 10 solo si algún detalle tiene ventana). En el panel Selección: «Giro (°)» con decimales y
  botón «0°»; manija redonda (Shift: de 5 en 5°); Ctrl + arrastrar = pan; recuadro (centro y tamaño) y pan
  (centro CAD) con números; «Usar ventana», «Otra ventana de este detalle» y «Quitar ventana». Avisos: «no
  muestra nada del dibujo» (componer no lo acepta), «pide dibujo que no está en el paquete» (sale en blanco) y
  girada con ortofoto (hasta R4). Título y «ESC» horizontales, pegados al recuadro (como `componer`).
- Pruebas R2: **1904 pasan** y 1 se salta (antes 1891). En Edge (`data/verificacion/verificar_ventanas.mjs`, con el paquete
  `via_sintetica_1-500_p7a663f_t`): 32 comprobaciones, todo bien; el PDF gira igual que el editor.
- R3 hecha (commit afdd157): rosas de 8 puntas («rosas» de la hoja, versión 10). El DXF del usuario
  (`data/input/ROSA_VIENTOS.dxf`, no va a git) se convirtió una vez con `convertir-rosa` a
  `formatos/rosa_8_puntas.json` (sí va): enderezada a 0° (venía a −0,3623°), centrada, radio 1, letras N/S/E/W
  como contornos de la Bodoni. Suelta (con su giro) o de un detalle (giro de su ventana + un ajuste propio).
  Tamaño por defecto: toda la rosa con letras en ~39 × 39 mm (diámetro 26,4 mm), editable. Vector en el PDF,
  verificada a ±0,1 mm; entera dentro del área. En el editor: «Agregar rosa suelta» (panel de la rosa), «Rosa de
  este detalle» (panel del detalle), arrastre, panel (detalle, centro, diámetro, giro o ajuste), flechas, + y −,
  Supr. La rosa del rótulo se oculta con su casilla, como antes.
- Pruebas R3: **1962 pasan** y 1 se salta (antes 1904): `test_rosas.py` (38) y `test_editor_rosas_js.py` (20).
  En Edge (`data/verificacion/verificar_rosas.mjs`, con la vía): 36 comprobaciones, todo bien; el PDF compuesto
  sale con las dos rosas en vector y con el mismo giro que el editor.
- Arreglo (en el mismo commit afdd157): un detalle girado con la rosa del rótulo oculta fallaba («show_pdf_page dejó 3 contenidos
  nuevos»); `insertar_girado` ahora envuelve la hoja antes (detalle en historial_proyecto.md). Además, una ventana
  que pide dibujo que no está en el paquete se compone con aviso («~N % del recuadro sale en blanco») y un recuadro
  que no muestra nada se detiene con su propio mensaje.
- Ajustes después de R3 (commit 3a3dd2a): la rosa de un detalle se mueve con su recuadro (arrastrar,
  flechas, «Centro X/Y», «Centrar»), no con el pan (Ctrl + arrastrar) ni con el giro; y el título por defecto
  ya no lleva el sufijo del paquete (`_1-500_pb4a909_t` → «PLANTA GENERAL»).
- R4 hecha (commit ed4e6e2): ortofoto y cuadrícula en un detalle con ventana girada.
  - Foto (`ortofoto_girada.py`): los mosaicos se arman en el marco del dibujo sin girar (la caja que cubre el
    recuadro con cualquier esquina), a los mismos ppp; solo los que tocan el recuadro se leen y se ponen. Van en
    una página auxiliar que se pone girada y recortada al recuadro (como el dibujo): los JPEG siguen tal cual.
    La parte del recuadro sin GeoTIFF sale en blanco con aviso («~N % del recuadro sale sin foto»).
  - Cuadrícula (`cuadricula_girada.py`): líneas oblicuas recortadas al recuadro; etiquetas horizontales por
    fuera, donde cada línea cruza el borde (arriba y abajo en la franja de 10 mm; a los lados a 1 mm; se omiten
    si se salen del marco o chocan). El intervalo sigue siendo por hoja.
  - «Extender a todo el layout» con una ventana girada: no se extiende; la foto queda en el recuadro (aviso).
  - Editor: la foto girada y recortada como el dibujo (la vista previa se pide para un cuadrado que cubre el
    recuadro con cualquier giro: girar no pide otra; 3,7 ms por cambio de giro en Edge); la cuadrícula es la de
    Python; el aviso rojo «llega en R4» ya no existe; cobertura y avisos, del recuadro.
  - Sin giro, nada cambia: el plano real de la vía (hoja 01, foto extendida y cuadrícula) compuesto con el código
    anterior y con el nuevo da las mismas 57 imágenes (mismos bytes y lugar), 9126 trazos y 136 textos.
  - Verificación en el PDF: cada mosaico girado es JPEG con sus esquinas en su sitio (±0,1 mm). Las pruebas miden,
    con giro 0, 30° y 59,4°, que la foto y la cuadrícula caen donde el dibujo pone cada punto CAD (±0,1 mm) en
    las esquinas y el centro del recuadro.
  - Plano de prueba: `editor/PRUEBA-R4.json` (la vía con `foto_google_sat.tif`; hoja «Girada 59,4» y hoja «Sin
    giro»). En Edge (`data/verificacion/verificar_r4.mjs`): 22 comprobaciones, todo bien.
- Pruebas R4: **2010 pasan** y 1 se salta (antes 1979): `test_componer_ortofoto_girada.py` (14),
  `test_cuadricula_girada.py` (9) y `test_editor_ortofoto_girada_js.py` (8).
- R5 hecha (commit en dev, 2026-12-09): el plano de la vía armado en `editor/VIA_PRSI_107.json` (4 hojas, fuera de git);
  `SIGNO_GIRO` = +1 confirmado contra el original. Dos agregados pedidos por el usuario:
  - **Cuadrícula sin ortofoto**: `"cuadricula": true` en un detalle con ventana (v10) lleva la cuadrícula de la
    hoja sin foto (sin imágenes en el PDF). En el editor, casilla «Cuadrícula (aunque no use la ortofoto)». El
    plano de la vía ya no usa el truco de la ortofoto con opacidad 0.
  - **ESCALA a mano**: escrita (p. ej. «INDICADA», como el original), sale tal cual; vacía, la calculada.
  - Compuesto: 4 páginas, 6 avisos (traslape planta/tabla de curvas y tabla de volúmenes sobre la planta, como
    en el original; etiquetas de cuadrícula omitidas en la hoja 02; ~7,5 % en blanco en `seccion_k0_208` y
    `seccion_tipica`).
  - Hoja 02 con el perfil longitudinal (`VIA_PERFIL_1-380`, ventana 606,15 × 173,4 mm, sin «ESC»: no cabe) y las
    plantas con el eje y las abscisas dentro del paquete (`VIA_PLANTA_EJE_*`). Los paquetes `VIA_EJE_*` sueltos
    se descartaron: el Exportador no garantizaba su escala (1:500,05 y 1:200,007).
- Pruebas R5: **2028 pasan**, 1 se salta y **1 intermitente** (antes 2010):
  `test_componer_ortofoto_girada.py::test_la_foto_queda_donde_el_dibujo_pone_cada_punto[0]` (de R4) falla a
  veces porque no se puede escribir la copia reducida de la ortofoto en la carpeta temporal de Windows (probable
  bloqueo del archivo por el antivirus o Netskope). Falló en la suite completa y una vez sola; después pasó en 7
  corridas seguidas. Fuera de pytest no se reproduce, ni con una ruta igual de larga.
- Pendientes: sin símbolo para «CENTRO DE TRANSFORMACIÓN» y el de módulos distinto (se dejan así);
  CDE_Extractor: que el Exportador calcule la caja de lo dibujado (la caja que informa del perfil no coincide
  con su matriz); mostrar el error completo de Windows en la advertencia «No se pudo escribir la copia
  reducida de la ortofoto» (hoy pytest lo corta y no se ve la causa).

## Copia automática de planos grandes (2026-12-07)

- Síntoma: la copia automática no se escribía para planos de más de 64 KB (el `123LA` pesa 75 KB). El
  servidor la rechazaba con **413** (todo POST tenía tope de 64 KB) y el editor no decía nada; en el
  registro del servidor hay 319 rechazos desde el 2026-11-27.
- Arreglo: `servidor.py` tiene tope por ruta (`limite_cuerpo`): `/api/autoguardado/guardar` acepta
  hasta **5 MB**; el resto de la API sigue en 64 KB. El 413 dice el tamaño y el límite («Envío
  demasiado grande: 75 KB (el límite es 64 KB).»).
- `editor_autoguardado.js`: si un envío falla, aviso rojo en pantalla («La copia automática NO se
  guardó: … Guarde el proyecto (Guardar) para no perder los cambios.»), una vez por motivo; cuando
  vuelve a funcionar, aviso verde «La copia automática volvió a guardarse.».

## Volver a exportar sin «se sale del área» falso (2026-12-07)

- Síntoma: al «Volver a exportar bloques de todas las hojas» con la V2 (plano `123LA`), 6 detalles
  salieron «se sale del área de dibujo: muévala» sin haberlos movido, y **no se exportaron**.
- Causa medida (no es la CTB: en los 22 paquetes que existen con las dos tablas, `_pb4a909` y
  `_p7a663f`, la página y la caja del dibujo miden lo mismo, diferencia 0,0 mm). La revisión previa
  de `pedidosZonas` usaba la **zona entera** + 1 mm, centrada en la página de hoy, mientras que en la
  hoja (y al colocarlos) cuenta **lo que se ve**: su dibujo + 1 mm (recorte de la Fase 11). Con el
  mismo código del editor sobre el plano guardado:
  - Hoja 7 `Zona_03` (1:20): la zona tiene 11,80 mm vacíos a la izquierda del dibujo y 6,41 arriba;
    su dibujo toca el borde (22,71 y 571,30) y la zona se sale 11,80 y 6,41 mm.
  - Hoja 5 `SECC-LONG-TRAMPA_DE_ACEITE_GEOMETRIA` (1:20): 2,70 mm; Hoja 4 `Zona_02` (1:25): 0,53 mm.
  - Hoja 6 `VISTA_LATERAL_DERECHA` y Hoja 9 `ALZADO-CERRAMIENTO`: 0,0000093 y 0,0000033 mm (ruido de
    las coordenadas CAD grandes, pegados al borde).
  - Hoja 2 `PLANTA_UBICACION_-_SUBESTACION_GD-01`: con el plano guardado queda 0,3 mm adentro; no se
    pudo reproducir (quizá estaba en otra posición al exportar).
- Arreglo: al volver a exportar, un detalle ya exportado no se omite por su zona (solo si no cabe a
  esa escala). Al volver, `aplicarExportado` lo deja donde estaba; si su dibujo no cupiera, lo corre lo
  mínimo y el panel del DXF lo dice («se movió X mm para que quepa (…)»). Los borradores siguen como
  antes. Verificado en Edge con `123LA.json` (`data/verificacion/verificar_reexportar.mjs`): los 6
  vuelven exactamente a su sitio; uno corrido 5 mm afuera vuelve y avisa «se movió 5,8 mm…».

## CTB oficial de ERCO por defecto (2026-12-03)

- La tabla de impresión por defecto es **`CTB_ERCO_V2.ctb`**, la oficial de ERCO (igual que el
  Exportador desde su commit 4a36f0b). El Componedor la toma de **dentro del Exportador instalado**
  (`cde_exporter/cad/ctb/`, módulo `ctb_exportador.py`), así que ya no depende de
  `data\input\ctb\` ni hay que configurar `carpeta_ctb` (queda solo para usar otra carpeta).
- `componedor.json`: `"estilo_impresion": "CTB_ERCO_V2.ctb"`, sin `carpeta_ctb`. Sin la clave, también
  V2; `null`: sin CTB, a propósito.
- Si falta la tabla: `revisar-instalacion` la marca **FALTA** (el `.bat` se detiene) y el servidor no
  arranca, con un mensaje que dice qué archivo falta y en qué carpeta debe estar. Sin Exportador
  instalado no se revisa (ya hay un aviso del Exportador).
- Se quitó la CTB derivada de PRSI de la configuración, el código, las pruebas y las guías.
- **Paso para el usuario: volver a exportar los paquetes hechos con la CTB derivada.** Llevan
  **`_pb4a909`** en el nombre (por ejemplo `001_01_PLANTA_GENERAL_1-500_pb4a909_t`). El editor los
  deja como están y avisa que se exportaron con otro estilo; para pasarlos a la V2: abrir el plano en
  el editor, **«Volver a exportar bloques de todas las hojas»** y guardar el plano. Los paquetes nuevos
  llevan **`_p7a663f`** y el plano pasa a usarlos. Como el nombre es otro, los viejos (`_pb4a909`) no
  se mueven solos: cuando el plano ya componga con los nuevos, se pueden pasar a mano a
  `_para_borrar\` (en `data\input\dxf\<dxf>\`, los `.pdf`, `.txt` y `.manifest.json` con `_pb4a909`).

## Cuadro de título por detalle (en curso, 2026-12-03)

El nombre del detalle y «ESC: 1:N» en una cajita con marco, como en las presentaciones del DWG
(docs/formato_plano.md, «Cuadro de título de cada detalle»). Por partes:

1. **`componer` (hecha, commit 9fa1f71)**: clave `titulo` en detalles, pendientes y zonas (sin subir la
   versión); el cuadro reemplaza la etiqueta ESC suelta; debajo, si no encima, si no aviso; movido a mano
   con `desplazamiento_mm`; marco de 0,254 mm con fondo blanco, verificado en el PDF guardado; nombre por
   defecto con las correcciones de tildes de `componedor.json` (`titulos.correcciones`). Medidas tomadas
   del PDF original de PRSI (hoja 3). Los planos sin `titulo` componen idénticos.
2. **Editor** (hecha y probada por el usuario): casilleros «Mostrar título» y «Marco», nombre editable, arrastre, «Volver a su
   sitio», valor inicial (activado, salvo que el dibujo ya traiga su nombre y escala) y aviso si el cuadro
   es más ancho que el detalle. Módulo nuevo `editor_titulo.js` (copia de `titulo_detalle.py`); la vista
   previa calcula los cuadros igual que `componer` (prueba de paridad con 250 casos al azar).
3. **Documentación y verificación en Edge** (pendiente).

## Recuadro hacia afuera (2026-12-02)

- «Ajustar recuadro» agranda el recuadro de un bloque más allá del bloque completo, hasta el borde del área
  de dibujo (0,01 mm adentro, por el redondeo de la posición); doble clic en un cuadrito lleva ese lado al
  borde. La escala y el dibujo no cambian; «Restablecer» vuelve al bloque completo.
- **Con «Usar ortofoto»**, lo agregado muestra foto y cuadrícula en el editor y en el PDF: un detalle con
  ortofoto se ve hasta su recuadro (`selection.window` del manifiesto, por la matriz) más el margen
  (`recorte_detalle.recorte_ventana`; el catálogo del editor trae `ventana_mm`), sin cortar nunca lo dibujado
  y sin salir del área de dibujo. Sin ortofoto, como antes: el PDF se recorta al dibujo. Sin clave ni versión
  nueva del plano. En los planos viejos con ortofoto la foto llega hasta su recuadro (como ya se veía en el
  editor); nada dibujado cambia.
- El Exportador acepta la ventana más grande que el dibujo sin cambios (probado con 001_01_PLANTA_GENERAL).
- **Arreglo: volver a exportar a la misma escala.** El paquete nuevo tiene el mismo nombre (el nombre lleva la
  escala, no el recuadro), y el editor se quedaba con los datos del viejo en su catálogo: el bloque se veía con la
  página, el dibujo y la miniatura de antes (en PLANO-PILOTO-FINAL-TABLAS2 creció 48 mm a la derecha y se
  traslapó). Ahora la entrada se reemplaza con los datos nuevos (`EditorLogica.registrarEnCatalogo`), y todo
  lo que usa ese paquete en el plano queda al día. El PDF de `componer` ya salía bien: lee el paquete del disco.
- **Arreglo: «Usar ortofoto» de una zona borrador** se pierde al guardar. Ahora `dxf[i].zonas[]` lleva
  `"ortofoto": true` (opcional, solo con la sección «ortofoto»; `plano_zonas.py` y `editor_bloques.js`). Sin
  versión nueva del plano.
- **Arreglo: borde del área.** Un exportado pegado al borde (x = 22,7), al pulsar «Ajustar recuadro», quedaba
  0,000007 mm fuera del área por el ruido de las coordenadas CAD y «Exportar» lo omitía. Ahora el centro se corre lo
  justo hacia adentro, solo si la salida es ruido (≤ 0,001 mm; `EditorBloques.centroAdentro`).
  Pruebas: 1809 (1808 pasan y `test_solo_los_detalles_marcados_llevan_ortofoto` falló una vez en la suite
  completa: intermitente, pasa sola y su archivo 3 de 3 veces; no la toca este cambio, que es solo JS). En Edge, el
  caso pegado a x = 22,7: TODO OK. Antes del commit, la suite completa 3 veces seguidas: 1809 pasan y 1 se salta
  en las tres, sin fallos.
- **Pendiente (solo si aparece un caso real): `recuadro_ajustado`.** Un texto que el Exportador no puede
  cortar (`selection.clip.not_clipped`) y que cruza un recuadro ajustado a mano hoy se ve entero (el recorte
  con ortofoto nunca corta lo dibujado). La idea: marcar el bloque al ajustar su recuadro y, con la marca,
  recortar justo al recuadro. No se programó.

**Pruebas de los dos arreglos**: **1808 pasan** y 1 se salta (antes 1805). En Edge,
`verificar_dos_exportaciones.mjs` (exportar, ajustar el recuadro y volver a exportar sin cerrar el editor): TODO OK.
Planos guardados: idénticos a antes del cambio.

**Pruebas**: **1805 pasan** y 1 se salta (antes 1793): recorte con ventana y planos viejos
(`test_recorte_detalle`), `ventana_mm` del catálogo, lo visible en el editor y el redondeo junto al borde
(`test_editor_js`), límite, doble clic y aviso (`test_editor_recuadro_js`). En Edge: `verificar_afuera.mjs`
con 001 a 1:1000, `foto_google_sat.tif` y cuadrícula de 50 m, estirado a la mitad izquierda: TODO OK; PDF de
5,14 MB, exportar 71–80 s, componer 46–59 s. Planos guardados: planoprueba2 y planopruebatablas idénticos;
PLANO-PILOTO-FINAL cambia solo la foto y la cuadrícula de sus 3 detalles con ortofoto (trazos iguales a
0,0001 mm); PGRD no compone, como antes, por las firmas «Ficticia».

## Dos mejoras: rango de la tabla y recuadro del bloque (2026-12-02)

- **Rango de la tabla** (`tablas_editor.vista_hoja`, `/api/tablas/vista`, `editor_tablas.js`,
  `editor_panel_tablas.js`): el cuadro «Agregar tabla» muestra la hoja de Excel (de A1 a dos columnas y dos
  filas después de la tabla) con letras y números; el rango se elige arrastrando o escribiéndolo (van
  juntos). Una combinada cortada agranda el rango; las ocultas se ven como línea gruesa. Si lo elegido es
  el automático, el plano guarda «automático» (sin `rango`). «Cambiar rango…» en Selección, al mismo % del
  Excel.
- **Ajustar recuadro** (`editor_recuadro.js`, en `editor_ui.js`): 8 tiradores mueven los lados del recuadro
  de un bloque de «Agregar bloque» de a un «Paso», sin cambiar la escala; el dibujo no se mueve en la hoja.
  Nunca más que el bloque completo (el servidor da `caja_completa` y `tinta` al abrirlo); aviso si corta el
  dibujo; «Restablecer». Un exportado vuelve a «por exportar» (si no se cambia, queda como estaba); al
  exportar de nuevo, el paquete viejo va a `_para_borrar`. Sin versión nueva del plano.

**Pruebas**: **1793 pasan** y 1 se salta (antes 1787): `test_editor_recuadro_js` (4), dos en
`test_tablas_editor` y una comprobación en `test_bloque_archivo`. En Edge: `verificar_tablas.mjs` y
`verificar_recuadro.mjs` (exportador real, exportar, componer, `_para_borrar`): TODO OK. Los planos que se
conservan componen idéntico a antes.

## Tablas de Excel — T1, T2 y T3 (2026-12-02)

- **T1, leer** (`tablas_excel.py`, `tablas_formato.py`, con openpyxl): la hoja en mm como Excel la imprime al
  100 % (calibrado con el PDF de Excel: 1 unidad de ancho = 1,985 mm; filas ×1,055), celdas combinadas,
  ocultas, letra, alineación, «ajustar texto», rellenos (con los colores del tema), bordes y formatos de
  número con «,» decimal y «.» de miles (`componedor.json`, sección `tablas`). Rango: área de impresión, o
  celdas con valor o borde (un relleno suelto fuera no entra: aviso). Comando `leer-tabla`.
- **T2, dibujar y componer** (`tablas_pdf.py`, `tablas_hoja.py`, `plano_tablas.py`): PDF vectorial en Arial
  Narrow con fondo blanco; un texto que no cabe se achica y se avisa. Plano versión 9 (`tablas` por hoja);
  `componer` la pone encima de los detalles, avisa si se pisa o si cambió el Excel, y la verifica en el PDF.
  Comando `tabla-pdf`.
- **T3, editor** (`tablas_editor.py`, `editor_tablas.js`, `editor_panel_tablas.js`): «Agregar tabla» con la
  lista (sin `000_`), vista previa, hoja y rango; en la hoja se mueve, se agranda con el tirador o + / −, y
  avisa si se sale, se pisa o la letra queda de menos de 2 mm. `carpeta_tablas` en `componedor.json`.
- **Comparación con Excel** (`data/verificacion/comparar_tablas.py`, fuera de git): las 12 tablas contra el
  PDF que exporta Excel del mismo rango: todas las palabras se encuentran; la diferencia mediana de
  posición es 0,1–0,3 % (máx. ≤ 1,8 %, salvo la 006, que parte renglones en otro lugar porque Arial Narrow es
  algo más angosta, y la 008/009, por el hueco de espacios); las proporciones coinciden (±1 %).

**Pruebas**: **1787 pasan** y 1 se salta (antes 1736): `test_tablas` (34), `test_tablas_editor` (15). En Edge
(`verificar_tablas.mjs`): TODO OK. Los planos que se conservan componen idéntico a antes.

## Carpetas para un equipo nuevo (2026-12-01)

- Cada carpeta de datos va en git **solo con su `README.md`** (qué va ahí y en qué formato); su contenido
  sigue fuera (`.gitignore`: `/carpeta/*` y `!/carpeta/README.md`). `data/pruebas/` y
  `data/verificacion/`, fuera enteras.
- `componedor.local.json` (fuera de git): los ajustes de un equipo, mezclados encima de
  `componedor.json`.
- `revisar-instalacion` (`instalacion.py`, solo lee): OK / AVISO / FALTA en español. `Abrir editor.bat`
  lo corre primero y se detiene si falta algo que impide abrir el editor.
- El editor no cuenta el `README.md` de su carpeta como contenido.
- La plantilla del rótulo `plantillas/rotulo_A1_ERCO_v3.pdf` entra en git (decisión 2026-12-01).
- Sin exportador, `revisar-instalacion` dice cómo conectarlo paso a paso (y la línea para
  `componedor.local.json` si lo encuentra en una carpeta vecina).

**Pruebas**: **1736 pasan** y 1 se salta (`test_instalacion`, 30). Un clon simulado (solo lo que va a git)
abre el editor con la plantilla y, sin exportador, avisa con los pasos para conectarlo.

## Limpieza (2026-12-01)

- **Se quitó** el cuadro «Zonas del modelo» (`editor_panel_zonas.js`) y seis rutas del servidor que ya
  nadie llamaba: textos de zona, nombre de zona, quitar localización, listar planos, guardar plano y
  guardar índice; y funciones sin uso en JS y Python (`SUFIJO`, `hoyIso`, `dentroDeZona`, `TOL_PT`…).
- **Se quedan**, porque «Agregar bloque» y los planos guardados las usan: `textos_zona.py` (lee la
  escala del DXF de un bloque), `editor_zonas.js`, `exportar_zona.py`, `previa_zona.py` y
  `plano_zonas.py`.
- **Prueba intermitente (`ConnectionAbortedError`)**: el servidor respondía un rechazo sin leer el cuerpo
  y Windows a veces cortaba la conexión (45 de 1500). Ahora lo lee y lo descarta, con tope de 1 MB y de
  1 segundo.
- Nombres de ejemplo inventados en pruebas y documentación; 4 imports sin uso; documentación al día.
- Lo movido en el disco está en `_para_borrar/limpieza_2026-12-01/`, con su `LISTA.txt`.

**Pruebas**: **1706 pasan** y 1 se salta (antes 1712: salen las del cuadro y las rutas quitadas; entran 3 del
servidor). Los dos planos que se conservan componen idéntico a antes; el PGRD, sin sus firmas en imagen, también.

## Pendientes

- **Ortofotos de SharePoint sin copia en la carpeta sincronizada.** Bloques y tablas ya no dejan copias
  (2026-12-16, ver arriba); las ortofotos siguen bajando a `<carpeta de ortofotos>\sharepoint\` con su `.tfw`.
  Falta: carpeta local `%LOCALAPPDATA%\Componedor\sharepoint\ortofotos\`, usar la sincronizada si ya está
  (una sola, mismo nombre y tamaño) y cómo guarda el plano su ruta. Se hará en un commit aparte.
- **Botón «Actualizar bloque» (después de la v0.0.1).** Re-exportar un detalle desde el DXF nuevo
  conservando posición, escala, recuadro y ventana (`aBorrador` + la cola de exportación); esfuerzo y riesgo
  medios (el recuadro está en coordenadas del modelo: si el dibujo nuevo se movió, hay que ajustarlo).
- **Fecha de modificación del DXF en el plano (con F5).** Guardar `"modificado"` de cada DXF (como ya lo
  hace la ortofoto) junto con `bytes` y `sha256`, en el formato nuevo del plano de F5 y con su versión nueva
  (hoy una clave desconocida en `dxf` se rechaza, en el editor y en Python). Serviría solo de pista: con
  tamaño y fecha iguales se podría decir «sin cambios» sin leer el archivo; el SHA-256 sigue mandando.
  No se hace antes de F5.
- **Scripts de Edge que fallan desde antes de E2c (no son errores del editor).** `verificar_personas` está
  desactualizado: la sección «Firmas» arranca cerrada desde el 2026-12-09, y usa `personas.json` y `.estado-persona`,
  que ya no existen: reescribirlo o retirarlo. `verificar_deshacer` choca con la carpeta de bloques configurada:
  `componedor.local.json` la pone en la carpeta del proyecto y el script elige de `data/input/bloques` (el editor la
  rechaza, con razón); se arreglaría en `servidor_ventana_pendiente.py`, que comparten otros scripts.
- **Títulos repetidos en el panel derecho.** «Selección» y «Rótulo» salen en la pestaña y otra vez como título dentro
  de su sección: decidir si se quitan.
- **Logo oficial en SVG.** El de la barra está embebido en el CSS; falta el vectorial oficial.
- **Versionar algunos scripts de Edge (sin empezar).** Hoy `data/verificacion/*.mjs` (55 scripts y 29 `.py`
  de apoyo) están fuera de git: uno tiene nombres y una matrícula reales (`verificar_personas.mjs`), varios
  nombran proyectos y archivos de ERCO, 32 leen `data/input/` y 4 planos de `editor/`, la ruta de Edge está
  fija, y la carpeta mezcla código y resultados (1,2 GB). Alcance acordado: solo 4 o 5 scripts de los que se
  siguen usando (ventanas, rosas, recuadro, ventana en un pendiente, deshacer), en `tools/edge/` (no en
  `tests/`: pytest no los corre); un módulo común (CDP, arrancar el servidor y Edge, ruta de Edge por variable
  de entorno); datos sintéticos (DXF y paquetes como los de pytest, nombres ficticios); los resultados siguen
  en `data/verificacion/` (ignorada).
- **Opcional: `revisar-instalacion` más completo.** Que cuente los DXF de la carpeta de bloques
  (`carpeta_bloques`) y revise la de ortofotos. Hoy no las mira.
- **4.4 — en pausa, se va a redefinir.** El alcance anterior (tablas de cantidades de
  movimiento de tierras, escala de colores de cortes y rellenos) queda como referencia hasta la
  nueva definición. La imagen de localización en su recuadro ya está hecha (ver arriba).

## Preguntas abiertas para el jefe de proyecto

1. **¿Qué pasa después de la emisión 0?** La tabla de revisiones del rótulo tiene filas A, B, C
   y 0, y REV. muestra «0» cuando existe (emisión para construcción). Si hay cambios después de
   construcción (¿revisión 1, 2…?, ¿se reemplaza la tabla?), hoy no hay fila ni regla para
   eso.
2. **Firma montada sobre la fila de abajo.** Con `alto_max_mm` = 5,0 la firma de DIBUJÓ (fila de
   4,5 mm, Y 39,0–43,5) baja **1,1 mm** sobre la fila DISEÑÓ (medido en
   `plano_prueba_firma_persona.pdf`, ya borrado con `data/output`; no hay aviso porque esa fila no
   tiene firma). Cuando las dos filas tienen firma sí hay aviso: `planos/plano_firma.json`
   (se regenera con `Componer.bat`) da «firmas de 'dibujo' y 'diseno' montadas, 15,0 × 1,4 mm».
   ¿Es aceptable,
   o se alargan las filas de la tabla de firmas en la plantilla (~7 mm cada una)? Alternativa
   sin tocar la plantilla: bajar `alto_max_mm` a ~3,3 mm (la firma cabe en su fila, más chica).
3. ~~¿Cuándo se monta el remoto de GitHub?~~ Resuelta: `IngenieriaERCO/CDE_composer` (rama `dev`).
4. **Firma: ¿nombre completo o iniciales?** Qué va en la columna FIRMA cuando no hay imagen
   (iniciales, rúbrica escrita) y cómo se escribe el NOMBRE en las firmas (completo, con
   segundo apellido, con cargo en segunda línea como REVISÓ).
5. **Versionado al subir el repositorio**: qué entra y qué no. Hoy están **fuera de git**
   (`.gitignore`): `plantillas/*.pdf` (rótulo de ERCO), la biblioteca de símbolos
   `simbolos/` (índice y PDF: es local de cada equipo y empieza vacía; desde 2026-12-11 tampoco
   `simbolos/indice.json` va a git), las firmas (`firmas/`, datos
   personales), las notas típicas (`notas/`; vuelven a git si se decide), los planos
   (`planos/`), el editor generado (`editor/`), los PDF (`resultados/`) y todo `data/`. ¿Cuáles
   deben entrar, y dónde viven los que no (¿SharePoint?, ¿carpeta compartida?)?

## Pendientes de las Fases 1 y 2

- **Mayúsculas/minúsculas del nombre del PDF en Windows**: `localizar_paquetes` busca
  `pdf.file_name` comparando el nombre exacto. En Windows el sistema de archivos no
  distingue mayúsculas, así que un manifiesto con «Detalle.pdf» y un archivo «detalle.pdf»
  hoy sale como «el manifiesto indica X pero la carpeta tiene Y». Decidir si se acepta
  (con aviso) o se exige igualdad exacta.
- **Fondo blanco del exportador**: cada detalle trae un rectángulo blanco de página
  completa que tapa lo que haya debajo en la hoja (rótulo, rosa, otros detalles si se
  traslapan). Decidir con el exportador si se quita o si el componedor lo omite.
- ~~Rosa de los vientos y recuadro «LAYERS AUTORIZADOS»~~: resuelto. `componer` y el editor
  advierten si un detalle los tapa (3.2); la v2 ya no trae el recuadro y la rosa se mueve u
  oculta (4.1). `colocar` (un solo detalle) sigue sin tenerla en cuenta.
- **Anotaciones SHX perdidas**: las 83 anotaciones con el texto SHX del rótulo no pasan al
  PDF final (`show_pdf_page` no copia anotaciones); el aspecto no cambia, pero ese texto no
  se puede buscar.
- **Versionado de plantillas**: decidir con el jefe de proyecto si `plantillas/*.pdf` entra al repositorio
  (ahora en «Preguntas abiertas para el jefe de proyecto», punto 5, junto con biblioteca, notas y firmas).
- **Detalles que no caben en A1** (plano_completo, via_ma): el inventario sugiere una escala
  aproximada; reexportarlos a esa escala es una decisión de diseño, fuera del componedor.
