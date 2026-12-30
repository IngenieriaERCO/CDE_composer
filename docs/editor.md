# Editor de planos (editor.html)

Un editor visual para armar un plano sin escribir coordenadas a mano: la hoja A1 completa
de fondo, el rótulo bloqueado y los detalles se arrastran dentro del área de dibujo, como en
el Layout de AutoCAD. Guarda un `plano.json`; el PDF final lo genera `componer`.

> El editor es solo una ayuda. `componer` vuelve a validar todo; si hay una diferencia con
> lo que muestra el editor, manda `componer`.

Colores y letra (estética, fase A, 2026-12-11): paleta ERCO en variables al inicio de `editor.css`; los colores
con significado se conservan (azul = selección, morado = pendiente, ámbar/naranja = avisos, rojo = errores y
peligro, verde = OK/exportado). Letra Inter si está instalada, si no Segoe UI.
Barra superior (fase B): negra, con el logo ERCO y los botones en grupos (plano · agregar · zoom y vista · vista
previa, paso y cursor); «Vista previa del rótulo» se ve como interruptor; en una ventana angosta la barra pasa a
dos renglones. El pie negro («Guarde el plano.json…», «Copiar comando») se quitó en la v0.0.2, lote B.
Pestañas de hoja (fase C): abajo del todo; la activa con subrayado lima. Con muchas hojas se desplazan de lado
(Shift + rueda o la barra delgada) y ◀ ▶ Duplicar Borrar quedan siempre a la vista a la derecha.
Panel izquierdo, hoja y cuadros (fase D1): tarjetas con «Agregar al plano» en verde; en «Exportar», cada trabajo
queda verde al terminar, rojo si falla y gris si se cancela, y «Detener a la fuerza» va aparte a la derecha; la hoja
lleva una sombra suave; cuadros de diálogo y avisos con esquinas redondeadas.
Panel derecho (fase D2): secciones del rótulo plegables con borde y flecha; «Quitar» (y «Quitar ortofoto» /
«Quitar imagen de localización») en rojo; avisos con franja de color (ámbar, naranja, rojo; verde sin problemas);
los textos largos parten la línea en vez de sacar una barra de desplazamiento de lado.
Buscador de detalles (fase E1): «Buscar bloque…», justo encima de la lista de «Detalles disponibles» (debajo de la
caja de estilo / Exportar) y pegado arriba del panel al desplazarse. Filtra las tarjetas por nombre sin distinguir
mayúsculas ni tildes; con varias palabras, todas deben estar en el nombre, en cualquier orden. Muestra «N de M» y,
si nada coincide, «Ningún detalle coincide»; Esc o la «×» lo borran. No se guarda en el plano.
Barra y fila de abajo (fases E2a y E2b): −, +, Ajustar, Vista limpia y «Paso» están en la fila de las pestañas de
hoja, a la derecha. Bajo 1307 px de ancho la barra negra se compacta (letra de 12 px, sin separadores) y cabe en un
renglón hasta 1080 px (1164 con «Cargar DXF»); más angosta pasa a dos renglones y el aviso baja (corte 1163 px).
Pestañas del panel derecho (fase E2c): arriba, «Selección» y «Rótulo» (fijas al desplazar; clic o ← → con el
foco en ellas; al abrir, «Selección»). «Selección» tiene Selección, Rosas de 8 puntas, Ortofoto, En el plano y
Advertencias; «Rótulo», el rótulo con Imagen de localización, Notas y Convenciones. Al seleccionar algo nuevo en la
misma hoja (clic en la hoja, «Agregar al plano», «En el plano») pasa sola a «Selección» y, si venía de «Rótulo»,
muestra el comienzo de las propiedades; no salta al quitar la selección, al escribir en el rótulo ni al cambiar de
hoja. Un clic en «En el plano» (`seleccionarDesdeLista`) lleva siempre las propiedades a la vista. Cada pestaña
recuerda hasta dónde estaba desplazada, y «Selección» muestra cuántas advertencias hay. La pestaña oculta NO usa
`display:none` (queda invisible y sin alto, con su ancho): las cajas de texto que crecen solas (Notas) se miden aunque
se dibujen con la pestaña cerrada; con `display:none` quedarían aplastadas. Código: `editor_pestanas_panel.js`.

«Rosas de 8 puntas» y «Ortofoto» (v0.0.2, lote B) son secciones plegables: cerradas si están vacías (la hoja no tiene
rosas; no hay ortofoto ni cuadrícula puesta en la hoja), con una sola línea de ayuda. Se abren solas al agregar una
rosa o una ortofoto y cuando la ortofoto da un error; si el usuario las abre o las cierra, se respeta mientras el
editor esté abierto (`editor_secciones.js`).

Panel «Selección» en grupos (v0.0.2, lote B). Siempre a la vista: el **nombre**, los **avisos** («NO CABE», el
recuadro que corta el dibujo, la ortofoto que no cubre, otro estilo de impresión, el título que no sale…) y los
botones **Centrar**, **Ajustar a la hoja** (solo en bloques sin exportar) y **Quitar**; en tablas y rosas, **Que entre
en el área**. Debajo, los grupos plegables; solo salen los que aplican:

| Grupo | Al abrir el editor | Qué trae |
|---|---|---|
| Escala | abierto | Bloque sin exportar: lista de escalas, «o escriba» y «Escala sugerida». Tabla: ancho y «Al 100 %». Detalle exportado: solo si se sabe a qué escala está dibujado. |
| Posición y medidas | abierto | X / Y o Centro X / Y, tamaños, «Margen», de dónde sale y su estilo de impresión. Ventana: su recuadro. Tabla: también «Cambiar rango…» y «Volver a leer el Excel». Rosa: todo lo suyo. |
| Ventana y recuadro | cerrado | Giro, pan, «Usar ventana» / «Quitar ventana», «Otra ventana…», «Rosa de este detalle» y «Ajustar recuadro». |
| Ortofoto y cuadrícula | cerrado | «Usar ortofoto» y, en una ventana, «Cuadrícula (aunque no use la ortofoto)». |
| Título y etiqueta | cerrado | «Mostrar escala» y «Mostrar título» con su nombre y su marco. |
| Orden | cerrado | «Traer al frente» y «Enviar atrás», también en tablas. |

- **Se recuerda** qué grupos están abiertos al cambiar de detalle o de hoja, mientras el editor esté abierto; al
  volver a abrirlo empiezan como en la tabla. No se guarda en el plano.
- **El cursor no se pierde**: Enter lo deja en el campo, Tab pasa al siguiente, y un clic en un botón o en un grupo
  justo después de escribir una medida aplica la medida y hace el clic. Si el panel se rearma solo (llega una vista
  previa) a media escritura, lo escrito sigue ahí. Con un clic en la hoja, las flechas vuelven a mover el detalle.
- Código: `editor_grupos.js` (grupos y cursor) y `pintarGrupos` en `editor_ui.js` (qué va en cada uno).

## 1. Generar el editor

> - `data/input`: los paquetes del Exportador Vectorial (PDF + manifiesto) que el editor ofrece
>   para armar el plano. Hoy son de prueba; en un proyecto real se cambia la ruta en
>   `componedor.json` (`editor.paquetes`).
> - `resultados/`: ahí deja `Componer.bat` el PDF de cada plano (`resultados\<nombre del plano>.pdf`).
> - `data/output` ya no se usa para los planos: lo reemplaza `resultados/`.

**Lo normal: doble clic en `Abrir editor.bat`** (raíz de Componedor). Genera el editor con las
rutas de `componedor.json` y lo abre en el navegador **con el servidor local** que habilita
«Cargar DXF» (ver [2f](#2f-cargar-dxf-con-servidor-local) y
[servidor_editor.md](servidor_editor.md)). Equivale a:

```powershell
python -m componedor.cli editor --config componedor.json --sobrescribir
python -m componedor.cli servidor --config componedor.json
```

Deje abierta la ventana negra mientras usa el editor. Con doble clic en `editor\editor.html` el
editor se abre sin servidor: funciona todo igual, salvo «Cargar DXF».

Las rutas que usa, en `componedor.json` (relativas a la raíz; ver el README):

| Clave | Valor | Qué es |
|---|---|---|
| `formato` | `formatos/A1_ERCO.json` | la hoja (también la usa `Componer.bat`) |
| `editor.paquetes` | `data/input` | los paquetes del exportador que el editor ofrece |
| `editor.salida` | `editor` | dónde queda `editor.html` |
| `editor.notas` | `notas` | catálogo de notas típicas (opcional) |
| `editor.firmas` | `firmas` | carpeta de firmas, una subcarpeta por persona (opcional) |
| `editor.proyecto` | `null` | proyecto.json para prellenar (opcional) |

Sin `componedor.json`, las mismas opciones van a mano (con `--config` no se pueden repetir):

```powershell
python -m componedor.cli editor data/input --formato formatos/A1_ERCO.json --salida editor
```

- `data/input`: carpeta con los paquetes del exportador (PDF + manifiesto).
- `--notas <carpeta>` (opcional, subfase 4.3a): las **notas típicas** del catálogo del rótulo.
  Se leen todos los `.txt` de la carpeta y sus subcarpetas, con las mismas reglas que
  `componer` (una nota por línea, viñetas con `- `, comentarios con `#`). **Cada subcarpeta es
  un grupo** del catálogo y su nombre es el título del grupo (`vias`, `mov_tierras`,
  `hidraulica`…); los `.txt` de la carpeta raíz van en el grupo **«General»**. Los problemas de
  lectura (archivo que no está en UTF-8, viñeta antes de una nota…) se muestran al generar el
  editor y quedan en los datos.

  ```powershell
  python -m componedor.cli editor data/input --formato formatos/A1_ERCO.json --salida editor --notas notas
  ```
- `editor`: carpeta del editor. Queda ahí **solo `editor.html`**: datos, plantilla, rosa,
  miniaturas y símbolos van incrustados dentro. Si quiere ver esos archivos por separado, use
  `preparar-editor`. `componer` no lee ninguno.
- Si la carpeta ya tiene contenido, agregue `--sobrescribir`: se reemplaza solo lo que genera
  el editor (un `plano.json` guardado por usted no se toca).

`editor.html` es **un solo archivo**: trae dentro el HTML, el estilo, el programa, los datos y
las imágenes. Se abre con **doble clic** en Edge o Chrome; no necesita servidor ni internet y
no contiene ninguna dirección externa. Las imágenes son solo para mostrar: el PDF final sale
vectorial.

Vuelva a generar el editor cuando cambien los paquetes de la carpeta de entrada.

## 2. Usarlo, paso a paso

1. Abra `editor.html` (doble clic).
2. En el panel izquierdo, **Detalles disponibles** (cada uno con su nombre y sus datos, sin miniatura desde F3):
   pulse **Agregar al plano**. El detalle
   aparece centrado en el área de dibujo (con muchos detalles, escriba parte del nombre en
   **Buscar bloque…** para filtrar la lista). Puede agregar el mismo detalle varias veces: cada
   copia lleva un id único (`perfil_sintetico`, `perfil_sintetico_2`, …) y se corre 10 mm para que se
   vea.
3. **Arrastre** el detalle con el mouse. Su PÁGINA completa siempre queda dentro del área de
   dibujo: si lo lleva al rótulo, se detiene en el borde (la misma regla estricta que usa
   `componer`, así que el editor nunca produce un plano que `componer` rechace por salirse).
4. Para una posición exacta, seleccione el detalle y escriba **X** e **Y** en el panel
   **Selección**: son mm de papel de la esquina inferior izquierda de la PÁGINA del detalle (el
   `posicion_mm` del plano.json), con origen abajo a la izquierda de la hoja e Y hacia arriba,
   como en AutoCAD.
5. Revise la lista **Advertencias** (ver abajo).
6. Pulse **Guardar plano** (o Ctrl+S) y guárdelo en `editor\` o en `planos\` (ver «Dónde guardarlo»).
7. Genere el PDF con **Componer PDF**, o arrastre el plano sobre `Componer.bat`. Desde la consola, en la carpeta
   del Componedor (este comando ya no sale en pantalla):

   ```powershell
   python -m componedor.cli componer "editor\plano.json" --salida "editor\plano.pdf"
   ```

## 2b. Rosa de los vientos de la plantilla (ya no se edita)

Desde el 2026-12-11 la rosa de la hoja es la de cada detalle (sección 2e-sexies, «Rosa de este
detalle»). La rosa que trae dibujada la plantilla del rótulo (abajo a la derecha del área de
dibujo) **ya no se muestra, mueve ni oculta** desde el editor: el panel «Rosa de los vientos», su
casilla **Mostrar rosa de los vientos** y **Restaurar posición** se quitaron.

- **Plano nuevo** y **hoja nueva** («+»): la rosa de la plantilla va **oculta**. Al guardar, la hoja
  lleva `"rosa_vientos": {"visible": false}` y no sale en el PDF.
- **Plano guardado**: conserva lo que tenía. Si la rosa estaba visible (en su sitio o movida), el
  editor la dibuja donde estaba, **fija**: no se selecciona, no se arrastra ni se mueve con las
  flechas (el clic pasa a lo que está debajo), con el nombre «rosa_vientos (fija, del plano
  guardado)». Al guardar, `rosa_vientos` queda **igual que vino**; un plano sin la clave se sigue
  guardando sin ella (visible y en su sitio, como lo compone `componer`).
- **«Duplicar hoja»** copia la rosa de la hoja tal cual.
- `componer` y el formato no cambian: sin `rosa_vientos` la rosa sale visible y en su lugar, y un
  plano a mano puede seguir moviéndola u ocultándola con `"rosa_vientos": {"visible": ...,
  "posicion_mm": [x, y]}` (ver [formato_plano.md](formato_plano.md)).

## 2c. Rótulo: formularios (subfase 4.3b; notas y convenciones llegan en la 4.3c y 4.3d)

Generar el editor con todo lo del rótulo:

```
python -m componedor.cli editor data/input --formato formatos/A1_ERCO.json --salida editor ^
    --notas notas --proyecto proyecto.json
```

- `--notas`: catálogo de notas típicas (subcarpetas = grupos).
- Las personas de `firmas/` no van en editor.html: con `Abrir editor.bat` las da el servidor. Se
  omiten, con aviso, las carpetas con un nombre que `componer` no aceptaría; una sin PNG no se
  ofrece como firma.
- `--proyecto <proyecto.json>`: datos que se repiten en todos los planos del proyecto
  (nombres y matrículas de las firmas, prefijo del No. PLANO). Esquema en
  [formato_proyecto.md](formato_proyecto.md). **Solo prellena un plano NUEVO**; al guardar,
  los valores quedan copiados en el plano.json (`componer` no lee proyecto.json). Un plano que
  se abre no se toca. Si el proyecto tiene errores, el editor no se genera y se listan todos.

Panel **Rótulo** (a la derecha). **Todo el formulario va en el orden del rótulo, de arriba
hacia abajo**, como se lee la columna del rótulo en la hoja:

1. **Imagen de localización** (sección; ver 2h) y **ESC. de localización**.
2. Coordenadas **ESTE** y **NORTE**.
3. **Notas** (sección; ver 2d).
4. **Convenciones** (sección; ver 2e).
5. **Revisiones** (sección).
6. **Título**.
7. **Firmas** (sección: DIBUJÓ, DISEÑÓ, REVISÓ, APROBÓ).
8. **HOJA** y **DE**.
9. **ESCALA** (calculada; se puede escribir a mano).
10. **No. PLANO** y **REV.** (calculada).

El orden sale de las celdas del formato (`formatos/A1_ERCO.json`): cada campo, tabla o panel por
el borde superior de su recuadro; los que están en la misma fila (bordes a 1 mm o menos, como
FIRMAS y HOJA, o No. PLANO y REV.) van de izquierda a derecha. Si una celda cambia de lugar en el
formato, cambia el orden. Los campos sueltos que quedan seguidos van juntos; Imagen, Notas,
Convenciones, Revisiones y Firmas son secciones que se pliegan. Solo cambió el lugar: cada campo y
cada panel funcionan igual que antes.

- Las celdas de varias líneas (Título 3, REVISÓ 2) usan una caja de varios renglones: **una línea
  por renglón**.
- **ESCALA** y **REV.** son calculadas, con la misma regla que `componer` (REV.: «0» si existe la
  emisión 0; si no, la letra más alta entre C, B y A; vacía sin revisiones). REV. es de solo lectura.
  **ESCALA** se puede escribir (p. ej. «INDICADA»): escrita, sale tal cual; vacía, vuelve a la calculada,
  que se ve en gris dentro de la caja.
- **Diseñador y Revisor ya no existen**: la franja del logo de ERCO solo lleva el logo
  (plantilla v3). Un plano.json o proyecto.json viejo que los traiga se abre sin error: se
  ignoran y el panel avisa **una vez** («Aviso: rotulo.disenador, rotulo.revisor: campo(s) que
  el rótulo ya no tiene…», el mismo texto que `componer`). Al **guardar**, el editor los
  **quita** del plano.json: el plano nuevo ya no los trae y `componer` (y `Componer.bat`) ya no
  avisa. Un plano viejo que no se vuelve a guardar sigue componiendo, con ese aviso.
- **Revisiones**: una tarjeta por revisión con **VER.** (lista con las letras libres: 0, A, B o
  C, sin repetir), Fecha, Descripción, Dibujó, Diseñó, Revisó y Aprobó; botones **Quitar** y
  **Agregar revisión** (toma la primera letra libre; cámbiela en la lista).
- **Firmas**: DIBUJÓ, DISEÑÓ, REVISÓ y APROBÓ con Nombre, Matrícula, Firma y Fecha. La firma es
  **Texto** (p. ej. iniciales) o **Persona**: un nombre de la lista de `firmas/` o **«Persona
  nueva…»** (se escribe el nombre de su carpeta: letras con tilde y ñ, números, espacio, «_» y
  «-»); en el plano queda `{"imagen": "<persona>"}` y `componer` busca su PNG (y lo valida).
- **Cargar firma…** (subfase 4.3b2), en cada fila de firmas: prepara el `firma.png` de una
  persona a partir de una foto o un escaneo. Ver «2c-bis».

### 2c-bis. Cargar, recortar y limpiar una firma

En el diálogo **Cargar firma…**:

1. **Imagen**: «Elegir imagen…» o **Ctrl+V** para pegar una imagen copiada (p. ej. un recorte de
   pantalla). Luego **arrastre un rectángulo** sobre la firma para recortarla («Quitar recorte»
   vuelve a la imagen entera).
2. **Limpieza**: el fondo claro pasa a **transparente** con un umbral suave por luminosidad.
   - **Compensar sombras e iluminación despareja** (activada): antes del umbral, el editor
     estima el color del papel en cada zona (máximo por bloques de ~1/40 del lado mayor, cierre
     entre bloques vecinos y suavizado) y divide la imagen por él; así una foto con sombra o con
     luz de un lado queda con el papel blanco y se vuelve transparente.
   - **Umbral automático** (método de Otsu, sobre la imagen ya compensada y recortada): es el
     umbral inicial al cargar la imagen; el botón lo vuelve a calcular.
   - **Control del umbral** de 40 a 250: **bajar el valor = más fondo transparente; si baja
     demasiado, se pierde el trazo fino.**
   - Si **más del 25 %** de los píxeles de la firma quedan opacos, aviso: «Parece que queda
     fondo… Revise el umbral o repita la foto con más luz.»
   - Tinta **en su color** o **en negro**. El resultado se ve sobre un **fondo cuadriculado** (lo cuadriculado
   es lo transparente). Se recorta solo al trazo con 2 px de margen y se achica a un máximo de
   **600 × 200 px** (proporcional); si el PNG pasara de **100 KB**, se achica un 15 % más hasta
   que quepa. Debajo se ve tamaño, peso y transparencia, y la revisión con **los mismos textos
   que `componer`** (firmas.py).
3. **Guardar**: escriba el **nombre de la persona** (las mismas reglas que `componer`: sin
   puntos ni rutas). **Guardar en la carpeta de firmas…** (Edge y Chrome) le pide elegir y
   autorizar la carpeta `firmas/` y escribe `firmas/<persona>/firma.png` (pregunta antes de
   reemplazar una que ya exista). Si el navegador no lo permite, **Descargar firma.png** la deja
   en Descargas y el diálogo dice que debe moverla a `firmas/<persona>/firma.png`. En los dos
   casos la fila queda con `{"imagen": "<persona>"}`. **Solo usar el nombre** pone la persona sin
   guardar imagen (si ya tiene su firma.png).

**Privacidad**: la imagen se procesa **solo en este navegador**, sin internet; **nunca** se
guarda en el editor.html ni en el plano.json, y al **cerrar** el diálogo se descarta (no queda
nada de ella en la página).
- **Fechas**: se escriben a mano o con el **calendario** (ícono a la derecha), que las escribe en
  el `formato_fecha` del formato (A1 ERCO: `dd/mm/aa`, p. ej. 09/11/26).
- **Problemas del rótulo**: validación en vivo con **los mismos textos que `componer`**: tipo
  de valor, salto de línea en una celda de una línea, letras de revisión inválidas o repetidas,
  columnas desconocidas, caracteres que Arial no tiene (p. ej. «中») y una lista de líneas con
  más líneas de las que admite la celda. La casilla con problema se pone en rojo.
- **¿Cabe?** (subfase 4.3e): el editor **mide** cada texto con la tabla de anchos de Arial,
  igual que `componer` (mismo corte en líneas y misma reducción de 0,1 en 0,1 mm hasta la
  altura mínima). Si se escribe más pequeño, la casilla queda en **ámbar** con el aviso
  «Advertencia: en el rótulo, el campo 'titulo' se escribió a 2.2 mm de altura (pedida 2.5 mm)
  para que quepa en su celda.» debajo; si no cabe ni a la mínima, en **rojo** con el error de
  `componer` (campo, texto, medida y tamaño). En revisiones y firmas el mensaje va al pie de la
  tarjeta. Todo aparece además en «Problemas del rótulo». Un carácter que la tabla del editor no
  trae (p. ej. «Ω») no se puede medir: aviso, y `componer` decide.

Reglas al escribir:

- **Vaciar un campo lo quita del plano**: vuelve su valor por defecto (p. ej. «DEFINIR» en ESC.
  de localización, que se ve como texto gris de ejemplo).
- Se respeta la forma que traía el plano: un nombre dado como lista de líneas sigue siendo
  lista; un número (`"hoja": 1`) sigue siendo número si escribe un número.
- Lo que el formulario no sabe mostrar (un campo que el formato no tiene, notas tomadas de
  archivos `.txt`, un valor raro) aparece en **Se conserva sin editar** y se guarda tal cual.
- Las convenciones del plano se conservan; su edición llega en la 4.3d.

Presentación compacta (4.3c): cada revisión con **VER. y Fecha en la misma línea**, la
descripción debajo y **Dibujó / Diseñó / Revisó / Aprobó en una cuadrícula de 2 × 2**; las
revisiones se muestran **en el orden del rótulo** (de arriba abajo: 0, C, B, A), no en el
orden en que se llenaron (el plano.json conserva su orden). En Firmas, **Nombre | Matrícula** en
una fila y **Firma | Fecha** en otra. El **Título crece solo** con el texto, sin barra, hasta
unos 6 renglones.

**Abrir y guardar sin tocar nada deja el plano.json idéntico**; al editar, solo cambia lo
editado. El editor recuerda el plano abierto y solo cambia lo que usted toca: un detalle que
no se movió sale tal como venía (incluso con `"centrar": true`), el formato, la plantilla y el
rótulo se conservan, y la rosa solo se escribe si el plano ya la traía o si usted la movió u
ocultó.

## 2d. Notas (subfase 4.3c)

Sección **Notas** del Rótulo (entre las coordenadas y las convenciones, como en el rótulo):

- **Notas del plano**: la lista de lo que irá en la celda NOTAS, con su **número en vivo**
  (1…N; las viñetas no se numeran). Cada nota tiene **↑ subir**, **↓ bajar** y **✕ quitar**, y
  su **texto y sus viñetas se pueden editar**, porque la nota queda **copiada** en el plano (no
  enlazada al .txt). El texto va en una sola línea (Enter no hace salto); `componer` la parte en
  la celda. Viñetas: una por línea.
- Si el plano trae `"archivos"` (notas desde .txt), se muestran como **«Vienen de archivos
  (editar a mano)»** y se conservan intactos: en el PDF van primero, por eso la numeración de
  la lista se ve como «+1.», «+2.»… (sigue después de ellas).
- **Agregar nota a mano**: texto y, si quiere, viñetas (una por línea).
- **Cargar notas de un archivo** (con servidor local): **Desde este equipo…** (cuadro de Windows, cualquier carpeta) o
  **Desde SharePoint…** (el explorador de «Abrir», solo `.txt`; abre en la última carpeta usada). Se ven sus notas, cada
  una con su **casilla**: marcarla la agrega al final de «Notas del plano»; desmarcarla la saca. **Agregar todas**
  agrega las que falten; una que ya está no se repite, así que cargar dos veces el mismo .txt no duplica.
  - Se **copian como texto**: el plano no guarda el archivo ni su ruta y no cambia de versión. Si el .txt cambia
    después, el plano no se entera.
  - Una nota por línea; «- » es viñeta, «#» es comentario y el número propio se quita (como en `notas\`).
  - UTF-8 (con o sin BOM) y UTF-16 con BOM; si no, se lee como ANSI (Windows-1252) **con aviso**: revise las tildes.
    Se rechaza lo que no es texto. Máximo 1 MB.
- **Notas típicas**: el catálogo de `--notas`, por grupo (subcarpeta). Cada nota tiene una
  **casilla**: al marcarla pasa al final de «Notas del plano»; al desmarcarla, sale. Una nota ya
  elegida no se repite. Si la línea del .txt traía su propio número («3. …»), se ve el aviso de
  que se quitó.
- Lo elegido se guarda en `rotulo.notas.adicionales`, en el orden de la lista: texto, u objeto
  `{"texto", "vinetas"}` si lleva viñetas. Lo que no se toca sale tal como venía.
- **Problemas de las notas**, en vivo y con los mismos textos que `componer`: forma de la nota,
  saltos de línea, viñetas mal formadas, caracteres que Arial no tiene (la nota queda en rojo) y
  el aviso de número propio. Una nota vacía es un aviso del editor (`componer` la omite sin
  decir nada).
- **¿Caben?** (4.3e): las notas se miden en su celda como en `componer` (las de archivos
  primero, sangría francesa, viñetas, medio renglón entre notas, bajando todas juntas hasta
  1,5 mm). Una nota que no cabe queda en rojo con el error en su tarjeta; «las notas se
  escribieron a X mm» (ámbar) va arriba de «Notas del plano». Si un .txt de `"archivos"` no está
  en el catálogo, el editor no conoce sus notas y **no mide**: aviso ámbar informativo («el
  editor no puede medir las notas: '…' no está en el catálogo; componer lo comprobará»), que no
  es un error del plano.
- Al abrir un plano, una nota igual a una del catálogo queda con su casilla marcada.
- **Notas que ya vienen de archivos**: si una ruta de `"archivos"` es el **mismo .txt** que uno
  del catálogo (la ruta se compara como la resuelve `componer`: desde la carpeta del
  plano.json, que es la del editor, con `\` o `/`, `.` y `..`, sin distinguir mayúsculas en
  Windows), sus notas típicas aparecen con la **casilla desactivada** y la etiqueta **«ya
  incluida desde archivos»**, para no duplicarlas; la cabecera del .txt dice cómo lo trae el
  plano. Un .txt con el mismo contenido en **otra** carpeta es otro archivo y no cuenta.
- Si una nota de la lista (copiada o a mano) tiene el **mismo texto** que una de esos .txt
  (espacios y número propio normalizados como en `componer`; las viñetas no cuentan), se avisa
  en vivo: **«esta nota ya viene en <archivo> (línea n); saldría dos veces en el plano»**, y la
  nota queda en amarillo. Es un aviso del editor: `componer` la escribiría dos veces.
- El editor solo conoce las notas de los .txt del catálogo (`--notas`); de un .txt de
  `"archivos"` que no está en el catálogo dice «no está en el catálogo: el editor no ve sus
  notas».

## 2e. Convenciones (subfase 4.3d)

Sección **Convenciones** del Rótulo (entre Notas y Revisiones, como en el rótulo):

- **Convenciones del plano** (n de 24): cada una con su **miniatura**, su número de casilla y,
  en vivo, **en qué lugar de la leyenda queda**: «columna izquierda, fila 3»… El llenado es
  por columna, como en `componer`: 1–12 en la columna izquierda y 13–24 en la derecha. Botones
  **↑ subir**, **↓ bajar** y **✕ quitar**; la **descripción se puede editar** (hasta 2 líneas,
  una por renglón). Vacía = la descripción por defecto del índice (se ve en gris).
- **Símbolos disponibles**: los de `simbolos/indice.json`, con su miniatura (PNG incrustado,
  dibujado con su opacidad: `limite_predio_proyectado` al 50 %) y su descripción por defecto.
  Cada uno tiene una **casilla**: marcar = al final de la lista; desmarcar = sale. Un símbolo
  no se repite. Con 24 en la lista, marcar uno más no lo agrega y avisa: «La tabla de
  convenciones está llena: admite 24 (dos columnas de 12). Quite una para agregar otra.»
- Se guarda en `rotulo.convenciones` en el orden de la lista: `{"simbolo": "<id>"}` y
  `"descripcion"` **solo si** usted la cambió respecto de la de por defecto. Lo que no se toca
  sale tal como vino.
- Un símbolo que el plano trae y **el índice no tiene** se conserva (se puede mover o quitar) y
  se marca en rojo como **«símbolo desconocido»**.
- **Problemas de las convenciones**, en vivo y con los mismos textos que `componer`: símbolo
  que no está en la biblioteca (con la lista de válidos), repetido, más de 24, campo
  desconocido, descripción con un tipo o un número de líneas que la celda no admite y
  caracteres que Arial no tiene. Desde la 4.3e cada descripción se **mide** en su casilla
  (2 líneas, 1,8 -> 1,5 mm): «no cabe» en rojo y «se escribió a X mm» en ámbar, debajo de la
  descripción y en Problemas, con los textos de `componer`.

### Líneas y rellenos (subfase 9a)

Debajo de la lista, **+ Línea** y **+ Relleno** agregan un renglón que no es un símbolo de la
biblioteca: una **muestra** que `componer` dibuja como **vector** en la casilla del símbolo.

- **Línea**: **Color** (por defecto negro), **Grosor (mm)** de 0,05 a 2 (por defecto 0,25) y
  **Trazo** continua o discontinua (guiones de 2 mm con huecos de 1 mm). Se dibuja horizontal,
  de 13 mm de largo, centrada en la casilla.
- **Relleno**: **Color** (por defecto gris) y **Opacidad** (mayor que 0 y hasta 1; 1 = opaco).
  Un rectángulo de 13 × 6 mm, sin borde, centrado en la casilla.
- La **descripción es obligatoria** (una muestra no tiene descripción por defecto): mientras
  esté vacía, Problemas dice «falta la descripción».
- La miniatura y la vista previa del rótulo muestran la muestra con su color, grosor, trazo y
  opacidad. Se sube, se baja y se quita como cualquier convención; cuenta para el tope de 24.
- Se guarda en `rotulo.convenciones` con todos sus valores, por ejemplo
  `{"tipo": "linea", "descripcion": "RED DE MEDIA TENSIÓN", "color": "#FF0000", "grosor_mm":
  0.35, "trazo": "discontinua"}` (ver [formato_plano.md](formato_plano.md#convenciones-rotuloconvenciones-subfase-42b)).
- Los renglones de símbolo funcionan y se guardan como antes. El color tomado de la capa del DXF
  (según la CTB) llega cuando se puedan escoger símbolos del DXF; por ahora el color se elige aquí.

## 2e-bis. Agregar bloque (un DXF por bloque)

Solo con `Abrir editor.bat`. Cada DXF de `carpeta_bloques` (componedor.json; `data/input/bloques`)
es un dibujo completo, suelto en el Model Space. Se usa el de la carpeta o de sus subcarpetas; si
se elige otro lugar, avisa.

1. **Agregar bloque** → elegir el DXF. El cuadro lo muestra completo (sin zonas ni recortes).
2. La escala sale de los textos «ESCALA 1:N» del dibujo:
   - dice 1:N: se sugiere esa, para no cambiar sus dimensiones;
   - dice 1:1: tamaño real; 1:1 si cabe y, si no, la primera escala que quepa;
   - no dice nada: pregunta, y no se puede poner hasta elegirla;
   - dice varias: se muestran, con la más repetida marcada;
   - dice una no entera (1:12,5): pregunta (el Componedor usa N entero).
3. **Poner en la hoja**. Se mueve, se cambia de escala y se exporta como siempre («Exportar bloques
   del plano»). Se pueden tener bloques de muchos DXF: el servidor carga cada uno en su turno.

**Ajustar recuadro** (panel Selección, con el bloque seleccionado): para ver más o menos del dibujo
sin cambiar la escala ni deformarlo. Aparecen 8 cuadritos amarillos (los 4 lados y las 4 esquinas):

- al arrastrar uno se mueve ese lado (o esa esquina), de a un «Paso» de la barra (1 mm, 5 mm…); el
  dibujo no se mueve en la hoja: solo se ve más o menos de él;
- se achica (ver menos del dibujo) o se agranda **hacia afuera**, más allá del bloque completo, hasta el
  borde del área de dibujo; nunca queda de menos de 5 mm;
- **doble clic** en un cuadrito lleva ese lado (o los dos de una esquina) hasta el borde del área: así un
  dibujo con ortofoto ocupa, por ejemplo, toda la mitad izquierda de la hoja;
- lo agregado hacia afuera, **con «Usar ortofoto»**, muestra la foto y la cuadrícula, en el editor y en el
  PDF (el PDF se recorta al recuadro más el margen de 1 mm, no al dibujo). **Sin ortofoto** queda en
  blanco: cuenta para «cabe» y traslapes, pero en el PDF el bloque se recorta a su dibujo;
- si el recuadro corta el dibujo, se avisa (en Selección y en Advertencias): lo de afuera no sale;
- **Restablecer (bloque completo)** vuelve a mostrarlo entero; **Terminar** (o Esc) sale del modo.

Un bloque **ya exportado** también se ajusta: al pulsar «Ajustar recuadro» vuelve a estar «por
exportar» (con aviso). Si no se cambia nada, «Terminar» lo deja exportado como estaba; si se cambia,
hay que exportarlo otra vez, y el paquete viejo pasa a `_para_borrar`. En el plano.json el recuadro es
el `rect` de su zona: no hay versión nueva. El paquete nuevo tiene el mismo nombre que el viejo (el
nombre lleva la escala, no el recuadro): el editor reemplaza en su lista los datos del viejo (página,
dibujo, recuadro, miniatura) y todo lo que use ese paquete en el plano se ve con los nuevos.

Un borrador que todavía no se exportó guarda en el plano.json si tiene marcado «Usar ortofoto»
(`"ortofoto": true` en su zona) y al abrir el plano vuelve marcado.

Si el DXF cambia en el disco, hay que quitar el bloque y agregarlo otra vez (el tamaño puede haber
cambiado). En el plano.json es una zona del tamaño del dibujo: no hay versión nueva.

Con `"modelspace": false` (componedor.json) no se muestran «Cargar DXF» ni la lista de bloques
del DXF; con `true` vuelven. Es como se trabaja hoy. Un plano viejo con zonas se abre igual, y para
exportarlas ofrece «Cargar ese DXF…» en «Exportar».

## 2e-quater. Agregar tabla (tablas de Excel)

Con `Abrir editor.bat` y `carpeta_tablas` en `componedor.json` (`data/input/tablas`).

1. **Agregar tabla** abre la lista de los Excel de la carpeta (y subcarpetas), con un filtro por nombre.
   No aparecen los que empiezan por `000_` (como `000_INDICE.xlsx`).
2. Al elegir uno se ve **la hoja de Excel** con sus encabezados (A, B, C… arriba y 1, 2, 3… a la
   izquierda) y, marcado en verde, el rango que se va a poner. Por defecto: la primera hoja visible y el
   rango con datos o bordes (o el área de impresión, si la tiene). Para elegir otro:
   - **arrastrar** con el ratón sobre las celdas, como en Excel, o
   - **escribirlo** en «Rango» (`A1:H13`, `b3:f20`; con Enter). Los dos van juntos: lo que se arrastra se
     escribe solo y lo que se escribe se marca. Un rango mal escrito se pone en rojo.
   - Si el rango corta una **celda combinada**, se agranda para incluirla entera (se avisa).
   - Las filas y columnas **ocultas** se ven como una línea gruesa (no salen en el plano).
   - **Automático** vuelve al rango con datos. Se puede elegir **otra hoja** del libro.
   Debajo, la vista previa de lo elegido (igual que saldrá en el PDF; si tiene imágenes o dibujos, sin ellos, y lo
   dice), su tamaño en Excel al 100 % y los
   avisos. Si lo elegido es el rango automático, el plano guarda «automático»: si el Excel crece, la
   tabla crece con él; si no, guarda ese rango fijo.
3. **Poner en la hoja**: queda centrada en el área de dibujo, a su tamaño de Excel o, si no entra,
   achicada para que entre.

En la hoja, la tabla:

- se **mueve** con el ratón o las flechas (Mayús: 10 veces el paso);
- se **agranda o achica** con el tirador de la esquina, las teclas **+ / −** (10 %) o escribiendo su
  ancho en el panel Selección. El alto sigue la proporción del Excel: crece todo junto, letra incluida;
- el panel Selección dice su alto, a qué % del Excel está y la **letra más chica** (altura de las
  mayúsculas), y tiene Centrar, Al 100 %, Que entre en el área, **Cambiar rango…** (abre el mismo cuadro
  con su rango; al cambiarlo la tabla queda al mismo % del Excel), Volver a leer el Excel y Quitar.

Advertencias: si se sale del área de dibujo (componer no la acepta), si se pisa con un detalle u otra
tabla, si la letra queda de menos de 2 mm, y lo que avise la lectura del Excel (relleno fuera de la tabla,
varios espacios seguidos, fórmulas sin valor guardado…). Si el Excel cambió desde que se puso, se
muestra (y se compone) la versión de ahora, con aviso.

**Con imágenes, formas, gráficos o lápiz** dentro del rango, la tabla la convierte el Excel instalado, con su propia
letra. En la hoja se ve primero sin los dibujos, con «Convirtiendo con Excel…» debajo, y a los pocos segundos como saldrá
en el PDF; mientras tanto se puede seguir trabajando. Solo tarda la primera vez: queda guardada mientras no cambien el
Excel ni el rango. Si no se puede (p. ej. no hay Excel), se queda sin los dibujos y una advertencia dice por qué; así no
deja componer. **Volver a leer el Excel** lo intenta otra vez. Los dibujos **fuera** del rango no salen: se avisa cuántos
son, para ampliar el rango si hacen falta.

En el PDF, una tabla sin dibujos es **vector**: rellenos, bordes y texto real en Arial Narrow, con fondo blanco. Los
bordes tienen grosor fijo (fino 0,13 mm, medio 0,25 mm, grueso 0,5 mm). Un plano con tablas se guarda
como **versión 9** (`tablas` en cada hoja); uno sin tablas sigue en la 8.

Para poner la tabla debajo de un detalle, vea [«Una sola pila»](#una-sola-pila-de-detalles-y-tablas).

## 2e-quinquies. Ventana de un detalle: pan y giro (proyecto versión 10)

Como una ventana gráfica del Layout de AutoCAD: el **recuadro queda fijo** en la hoja y el dibujo se
mueve (**pan**) y **gira** dentro de él; lo que cae fuera del recuadro no se ve. Sirve, por ejemplo, para
una vía larga partida en franjas o un tramo girado. Solo para detalles **exportados** (un bloque se exporta
primero).

- **Giro (°)**: en el panel Selección, con decimales (coma o punto), de −360 a 360; positivo = antihorario.
  El botón **0°** lo devuelve a cero.
- **Manija redonda**: el círculo que sale arriba del detalle seleccionado. Arrastrarla gira el dibujo
  alrededor del centro del recuadro, de 0,1 en 0,1°; con **Shift**, de 5 en 5°.
- **Pan**: **Ctrl + arrastrar** el detalle mueve el dibujo dentro del recuadro (el recuadro no se mueve). O
  con números: «Centro X / Y (CAD)», el punto del dibujo (unidades del DXF) que queda en el centro del recuadro.
- **Recuadro**: arrastrar el detalle (sin Ctrl) o las flechas lo mueven **con su dibujo**. «Centro X / Y (mm)»,
  «Ancho» y «Alto» lo ponen exacto; siempre queda dentro del área de dibujo.
- Un detalle normal pasa a ser ventana al escribir un giro, mover la manija, hacer Ctrl + arrastrar o con
  **Usar ventana** (muestra lo mismo que antes). **Quitar ventana** lo vuelve normal (sin giro).
- **Otra ventana de este detalle**: otro detalle del **mismo paquete**, con su propio recuadro, pan y giro (p.
  ej. las 4 franjas de la vía). En el PDF el paquete va una sola vez.
- El cuadro de título y la etiqueta «ESC: 1:N» siguen **horizontales**, pegados al recuadro.
- Con el detalle seleccionado se ve, punteado, el contorno de la página del paquete (girada): lo que trae.
- **Avisos**: «no muestra nada del dibujo» (rojo: `componer` no lo acepta); «pide dibujo que no está en el
  paquete» (naranja: esa parte sale en blanco; ajuste pan, giro o recuadro, o exporte con más área).
- **Ortofoto y cuadrícula con giro** (subfase R4): la foto gira con el dibujo y se recorta al recuadro; las
  líneas de la cuadrícula quedan oblicuas y sus etiquetas, horizontales, por fuera del recuadro donde cada
  línea cruza su borde (a los lados, a 1 mm; si se salen del marco o chocan, se omiten). La vista previa de la
  foto se pide una vez para un cuadrado que cubre el recuadro con cualquier giro: girar no pide otra (no se
  siente lento). Si la foto no cubre todo el recuadro, el aviso ámbar dice qué parte. «Extender a todo el
  layout» no vale con una ventana girada: la foto queda en su recuadro y se avisa.
- **Cuadrícula (aunque no use la ortofoto)**: casilla del panel Selección de un detalle con ventana. Marcada,
  el detalle lleva la cuadrícula de la hoja sin la foto (también si el proyecto no tiene ortofoto); en el PDF
  no entra ninguna imagen. El intervalo y «visible» se cambian en el panel Ortofoto («Cuadrícula de esta
  hoja»), que aparece aunque no haya ortofoto. Se guarda como `"cuadricula": true` en el detalle.
- Un proyecto con alguna ventana se guarda como **versión 10**; sin ventanas, sigue en la 8 o la 9.

## 2e-sexies. Rosas de 8 puntas (proyecto versión 10)

Son las rosas de la hoja (la de la plantilla del rótulo ya no se edita, sección 2b). Se pueden poner en
el área de dibujo todas las que haga falta:

- **Suelta**: panel «Rosas de 8 puntas» → «Agregar rosa suelta». Queda en el centro del área.
- **De un detalle**: seleccione el detalle → «Rosa de este detalle». Queda junto a su recuadro (arriba a la
  derecha) y **gira con su ventana**: si cambia el giro de la ventana, la rosa gira sola. También **se mueve
  con su recuadro** (arrastrar el detalle, flechas, «Centro X/Y», «Centrar»), sin salirse del área; mover solo
  el dibujo (Ctrl + arrastrar, el pan) no la mueve.

Con una rosa seleccionada, el panel Selección tiene:

- **Detalle**: «(suelta)» o el detalle con el que gira. Al cambiarlo, el giro que se ve no cambia (se
  recalcula el ajuste o el giro).
- **Centro X / Y (mm)**, **Diámetro (mm)** (de punta a punta de la estrella; por defecto 26,4 mm = toda la
  rosa con letras en unos 39 × 39 mm).
- **Giro (°)** (suelta) o **Ajuste (°)** (de un detalle: lo que gira además de la ventana; abajo dice el giro
  total, p. ej. «60,7° = ventana 59,4° + ajuste 1,3°»). Positivo = antihorario.
- Botones «Que entre en el área», «Tamaño por defecto», «Giro 0°» / «Ajuste 0°» y «Quitar».

Ratón: arrastrar mueve la rosa. Teclado: flechas (Shift ×10), **+** y **−** cambian el tamaño, **Supr** la
quita. La lista «En el plano» muestra las rosas.

Avisos (rojos: `componer` no compone el plano): «se sale del área de dibujo» (todo cuenta, con las letras) y
«no es un detalle de esta hoja». Al quitar un detalle, sus rosas quedan sueltas con el giro que tenían; al
renombrar una zona, sus rosas la siguen. «Duplicar hoja» copia las rosas; una hoja nueva empieza sin ninguna.

El proyecto se guarda como versión 10 si alguna hoja tiene rosas (docs/formato_plano.md, «Rosas de 8
puntas»). El editor las dibuja con la misma geometría que el PDF.

## 2e-ter. Nombre y matrícula, título y copiar el rótulo entre hojas

- **Nombre y matrícula** (con `Abrir editor.bat`): al hacer clic en «Nombre» se abre la lista de
  las carpetas de `firmas/`; al escribir se filtra. Al elegir, la matrícula se lee de
  `firmas/<persona>/matricula.txt` (una línea, UTF-8). Sin ese archivo, la de otra persona se
  quita, salvo que la haya escrito a mano en esa sesión o la fila no tuviera nombre. La firma no
  se toca. Nada de esto va en editor.html.
- **Título**: «Título del plano» (renglón 1, de la hoja) y «Proyecto» (los demás).
- **Nueva hoja** nace con lo del proyecto (firmas, revisiones, notas, localización, coordenadas y
  proyecto). **Copiar el rótulo a todas las hojas…** muestra antes qué cambia y qué se perdería; no
  toca el título del plano, las convenciones ni los números. Las firmas en imagen piden su propia
  confirmación.

## 2f. Cargar DXF (con servidor local)

> Hoy se trabaja con «Agregar bloque» (2e-bis). Esto solo se ve con `"modelspace": true`; con `false`,
> «Cargar ese DXF…» sale en «Exportar» cuando el plano tiene zonas o bloques de un DXF del flujo viejo.

Solo con `Abrir editor.bat` (o `componedor servidor`). **Cargar DXF**, en la barra de arriba,
abre el cuadro de Windows para elegir el dibujo. El trabajador del Exportador Vectorial lo lee
una vez, con barra de avance y **Cancelar**, y arriba de «Detalles disponibles» aparece una
**carpeta** con cada bloque del Model Space:

- su nombre (y «ocurrencia 2 de 3» si se repite) y su capa;
- el tamaño real en m y las unidades (verificadas o no);
- la **escala sugerida** (la primera de 1:50, 1:100, … 1:10000 con la que la página cabe en el
  área de dibujo) y el tamaño de esa página;
- notas: caja aproximada («página ≤ …»), sólidos 3D que la vista previa no mostrará, capas
  apagadas o congeladas, unidades sin verificar o que no cabe ni a 1:10000.

Cada tarjeta tiene **Ver vista previa**: la vista previa del bloque (solo capas visibles), en
pequeño dentro de la tarjeta, para reconocerlo antes de agregarlo. Es la misma que después usa
la caja en la hoja (no se pide dos veces). **Ocultar vista previa** la quita.

Debajo de los bloques con nombre, **«Anónimos (opcionales) (N)»**, cerrada por defecto: los
bloques anónimos `*U` del Model Space que dibujan muchas entidades (por defecto 100 o más,
`exportador.anonimos_min_entidades` en `componedor.json`), como las mesas de paneles de PVcase o
las tablas de Civil 3D.

- Se nombran por **capa + handle** (`B1.M1.X1_10000`), porque AutoCAD renumera los `*U` al
  guardar y el handle no cambia; la tarjeta dice el `*U` y cuántas entidades visibles dibuja.
- **Filtro**: muestra los que tienen todas las palabras escritas en su capa, handle o `*U`, sin
  distinguir mayúsculas ni tildes («x1 m2»). Se muestran 200 a la vez; el filtro encuentra el
  resto.
- Se agregan, escalan y exportan como cualquier bloque; el paquete se llama como la etiqueta
  (`B1.M1.X1_10000_1-50`).
- Los anónimos más pequeños (cotas, etiquetas, piezas de Civil 3D, a veces miles) no se ofrecen
  ni se listan: solo se dice cuántos son.

Al final, «No exportables» (XREF, sin definición…). Recargar la página no pierde la carpeta.

Sin servidor, el botón aparece desactivado y explica cómo abrirlo. Si el `cde-exporter`
instalado no tiene la orden `worker`, el editor lo dice.

### Bloques en la hoja: caja exacta y vista previa (etapa 2)

Cada tarjeta de la carpeta tiene **Agregar al plano** (desactivado si las unidades del bloque no
están verificadas: sin ellas no se sabe su tamaño en papel). El bloque aparece en el centro del
área de dibujo como una **caja exacta**: la página que tendrá el paquete al exportarlo a la
escala sugerida (`tamaño_m × 1000 ÷ N + 2 × margen`), con borde morado punteado y la marca
«vista previa (sin exportar)». Enseguida el editor pide su **vista previa** al trabajador
(«Pidiendo vista previa…»; de 1 a 10 s según el bloque) y la pone encima, en su lugar exacto:
el PNG va por coordenadas CAD, así que cae donde caerá el dibujo en el PDF (aunque no muestre
los sólidos 3D). Es una imagen solo para ubicar; el PDF final es vector.

- **Mover**: se arrastra como un detalle (por su centro, con el paso de la barra), con las
  flechas o escribiendo «Centro X / Centro Y» en Propiedades. Si cabe, la página queda siempre
  completa dentro del área de dibujo.
- **Cambiar la escala** (el **centro no se mueve**; solo cambia el tamaño de la caja y de la
  imagen, sin pedir otra vista previa):
  - el selector **Escala** de Propiedades, con las escalas normalizadas (1:5, 1:10, 1:20, 1:25,
    1:50, 1:75, 1:100, 1:200, 1:250, 1:500, 1:750, 1:1000, 1:1500, 1:2000, 1:2500, 1:3000,
    1:4000, 1:5000, 1:7500 y 1:10000; la sugerida marcada) y el botón **Escala sugerida**. La
    sugerida es la más grande de la lista con la que la página cabe;
  - **escribirla a mano** en «o escriba»: `1:3500` o `3500`, entero de 1 a 100000. Si no es
    normalizada se permite, con el aviso «escala no normalizada»; se guarda tal cual en el
    plano.json y la usan el nombre del paquete (`…_1-3500`), la caché y el rótulo;
  - **Ajustar a la hoja**: la escala exacta más grande con la que la página cabe, aunque no
    sea normalizada (BLOQUE1 de VIA_SINTETICA: 1:2507). Si la caja quedaría afuera, se acomoda dentro;
  - las teclas **+** (dibujo más grande: de 1:100 a 1:75) y **−** (más chico), también las del
    teclado numérico; desde una escala escrita pasan a la anterior o siguiente de la lista. No
    actúan si el foco está en un cuadro de texto o en una lista;
  - el **tirador** (cuadrito blanco en la esquina superior derecha del bloque seleccionado):
    al arrastrarlo, la escala salta a la estándar cuya esquina queda más cerca del puntero.
- **Si no cabe** (o se sale del área): borde rojo y «no cabe: sobran X × Y mm; sugerida 1:N» en
  la caja, en Propiedades y en Advertencias. Se puede guardar igual (con aviso), pero `componer`
  lo rechaza.
- **Guardar**: con bloques sin exportar el plano.json es **versión 3** (ver
  [formato_plano.md](formato_plano.md#bloques-de-un-dxf-sin-exportar-versión-3)). Abrirlo y
  guardarlo sin tocar nada da el mismo archivo. Sin servidor el plano se abre igual: las cajas
  se ven sin vista previa.
- **Si el DXF cambió en el disco** (AutoCAD lo guardó) o el trabajador se reinició, la carpeta
  muestra el aviso y **Volver a cargar**: el servidor lo lee de nuevo con la ruta que ya
  conoce; los bloques puestos pasan al DXF nuevo (con su tamaño nuevo) y se avisa.
- Mientras no se exporten, `componer` dice qué bloques faltan.

### Exportar (etapa 3)

Debajo de la carpeta del DXF, **Exportar bloques del plano (N)** (desde F3, dentro de **Avanzado**, plegado por
defecto, junto con los **Volver a exportar…**; **Exportar todas las hojas** queda a la vista) exporta cada bloque sin exportar
a un paquete en `data/input/dxf/<DXF>/` (PDF vectorial + TXT + manifiesto), a la escala que tiene
en la hoja.

- Uno a la vez, cada uno con su **barra de avance** y **Cancelar**; además **Cancelar todo** y
  **Detener a la fuerza** (pide confirmación: corta sin esperar y después hay que volver a
  cargar el DXF).
- No se exportan, con su motivo: los que no caben o se salen del área, los de otro DXF y los de
  una versión anterior del DXF.
- Al terminar, cada bloque **pasa a ser un detalle normal** en la hoja: su paquete, puesto de
  modo que el punto del dibujo que estaba en el centro de la caja quede en el mismo lugar. El
  paquete aparece en «Detalles disponibles» y el plano.json lo guarda con su manifiesto, como
  cualquier detalle.
- Si el paquete ya estaba publicado (mismo bloque, escala, margen y versión del DXF), se usa tal
  cual: «ya estaba publicado».
- Si en su lugar había uno viejo (otra versión del DXF), se **mueve** a `_para_borrar/` (nunca se
  borra) y se dice, pero **solo cuando el nuevo ya se publicó y pasó la verificación**. Si se
  cancela o falla, el viejo queda donde estaba.
- Si el exportador falla, el editor dice qué pasó con un mensaje claro (por ejemplo «No se pudo
  leer el DXF: el exportador encontró un objeto que no entiende») y **Ver detalle** despliega
  el texto técnico y la ruta del registro (`data\cache_exportador\trabajador.log`).
- Si el DXF cambió en el disco, no se exporta: **Volver a cargar** primero.

### Estilo de impresión (CTB y transparencia)

Entre la carpeta del DXF y «Exportar», el recuadro **Estilo de impresión**:

- **Tabla (CTB)**: «Sin CTB» o una de las tablas `.ctb` de la carpeta de `componedor.json`
  (la del Exportador instalado, `cde_exporter/cad/ctb/`, o `exportador.carpeta_ctb` si se
  indica otra). Debajo, su descripción (p. ej. «CTB a utilizar para diseños ERCO») y su SHA-256. Con la tabla, el dibujo sale con sus colores, grises y grosores,
  como al imprimir en AutoCAD.
- **Imprimir transparencia**: sin marcar, no se dibujan los rellenos con transparencia del 80 % o
  más (las veladuras casi invisibles de los paneles de PVcase, que el PDF de AutoCAD tampoco lleva).
- Al abrir el editor salen los valores de `componedor.json` (hoy `CTB_ERCO_V2.ctb`, la oficial de ERCO, y sin
  transparencia). Lo que se elija **no se guarda en el plano.json**.
- Vale para las **vistas previas** (cada estilo tiene la suya) y para **Exportar**; la sección
  «Exportar» dice con qué estilo va a exportar.
- El editor solo manda el **nombre** de la tabla; la ruta la pone el servidor (si alguien manda
  una ruta, la rechaza).

El nombre del paquete lleva la marca del estilo: `_p` y 6 cifras del SHA-256 de la tabla, y `_t`
si no imprime transparencia. Por ejemplo `B1.M1.X1_10000_1-75_p7a663f_t`. Así **no choca** con el
paquete viejo sin CTB del mismo bloque y escala (`B1.M1.X1_10000_1-75`, que se queda donde está), y
si la tabla cambia en el disco sale otro paquete. Un paquete ya publicado se reutiliza solo si su
manifiesto trae el mismo estilo; si el exportador publicara uno con otro estilo, no se usa.

Cada detalle dice con qué estilo se exportó (en «Detalles disponibles» y en el panel Selección:
«Estilo: CTB_ERCO_V2.ctb (7a663f…), sin transparencia» o «sin CTB»). Si es distinto del
elegido, **se queda como está**, con un aviso en Selección y en las advertencias; para cambiarlo,
hay que volver a exportarlo.

## 2g. Ortofoto de fondo (con servidor local)

Solo con `Abrir editor.bat`. **Cargar ortofoto**, en la barra de arriba, abre el cuadro de
Windows para elegir un GeoTIFF (`.tif` o `.tiff`). Una ortofoto por plano, que va **detrás de los
detalles que la usan**, recortada a la página de cada uno; fuera de ellos la hoja queda en blanco.

**Por detalle**: seleccione el detalle y marque **«Usar ortofoto»** en el panel Selección (sirve
para detalles exportados y para bloques del DXF sin exportar). Sin marcar, no la lleva: un perfil,
por ejemplo. La casilla está desactivada mientras no haya ortofoto cargada. Si ninguno está
marcado, el panel Ortofoto lo dice. Un plano versión 4 (de antes, con la ortofoto en todos) se
abre con todos los detalles marcados, con un aviso, y se guarda en versión 5.

En el panel **Ortofoto** (columna derecha) aparece su **ficha**, leída de la cabecera sin abrir
la imagen entera (sirve igual para archivos de varios GB):

- nombre, tamaño en disco y si es BigTIFF; píxeles, color (RGB, RGBA, gris, paleta) y tipo;
- **sistema de coordenadas** (el del archivo, o «el archivo no lo dice»);
- tamaño del píxel en m, cuánto terreno cubre y si está girada;
- pirámides, mosaicos o franjas y compresión (de eso depende la velocidad);
- si tiene fondo transparente (banda alfa, «nodata» o máscara).

**Sistemas de coordenadas: nunca se supone ninguno.**

- **Sistema del dibujo (DXF)**: si el DXF cargado trae su sistema (el GEODATA, que el
  Exportador manda en `dxf.crs`) y el código salió de un **Alias** del GEODATA
  (`epsg_from: "alias"`), el selector sale **prellenado** con ese código y un aviso azul lo dice;
  siempre se puede cambiar. Si el código salió del texto de la **autoridad**
  (`epsg_from: "authority"`), o si el DXF no trae sistema, el selector queda **vacío** y un aviso
  amarillo pide elegirlo (no se dibuja la ortofoto hasta entonces).
- **El código del DXF puede estar mal**: el Componedor compara la zona que dice el nombre del
  GEODATA con la del código. En PRSI el nombre dice «Colombia CTM12» (EPSG:9377) pero el código
  es 3115 (Colombia West zone, sacado de la autoridad): el selector queda vacío, sale un **aviso
  amarillo** y el botón **Usar EPSG:9377 para el dibujo**. Con 3115 la ortofoto caería a cientos
  de km: «no cubre» ningún detalle.
- **Sistema de la ortofoto**: solo se pide si el archivo no trae el suyo (aviso amarillo).
- El selector trae los de Colombia (EPSG:9377 Origen-Nacional, 3116 Bogotá, 3115 Oeste, 3117,
  3118, 3114) y «Otro (código EPSG)…» para escribir cualquiera (`epsg:6247`, `6247` o
  `EPSG:6247`). Solo se aceptan sistemas proyectados, en metros.
- Si los dos sistemas son distintos, la ortofoto se **reproyecta** (aviso azul).

Con los sistemas elegidos, el editor pide la ortofoto de **cada detalle marcado**: la de la caja CAD que
cubre su página en la hoja. La caja sale de la matriz del manifiesto si el detalle ya está
exportado, y del centro y la escala si es un bloque del DXF sin exportar. Al mover un detalle, la
ortofoto se mueve con él. Al cambiar la escala, se pide la de la caja nueva.

- Debajo, el estado de cada detalle: «la ortofoto cubre todo el detalle», «cubre el 40 %», «no
  cubre este detalle» o por qué no se puede (p. ej. un bloque cuyo DXF no está cargado).
- **Opacidad**: de 0 a 100 % (100 % por defecto). Se guarda en el plano.
- **Quitar ortofoto**: la saca del plano (el archivo no se toca).

Se guarda en el plano.json (versión 4) con la ruta del archivo, su tamaño y su fecha, los
sistemas y la opacidad ([formato_plano.md](formato_plano.md#ortofoto-de-fondo-versión-4)). Al
abrir un plano con ortofoto:

- si el servidor ya la tiene cargada, aparece de nuevo;
- si no, el panel dice cuál usa el plano: **Cargar ortofoto** abre el cuadro **en la carpeta
  donde estaba** (el editor solo le pasa esa ruta al cuadro: no se lee nada con ella);
- si la elegida **no coincide** con la del plano en nombre, tamaño o fecha, el plano **no
  cambia**: el panel dice qué difiere y ofrece **Usar la cargada en el plano** (toma la nueva y
  conserva sistemas y opacidad).

Sin servidor (doble clic en `editor.html`) el panel dice qué ortofoto usa el plano y la conserva
al guardar, pero no la dibuja.

**Extender a todo el layout**: aparece en el panel Ortofoto solo cuando hay UN detalle con
ortofoto. La foto cubre toda el área de dibujo, sin mover ni escalar nada (mismo mapeo del
detalle); los demás detalles quedan con fondo blanco. Si después se marca otro, la casilla
desaparece y el panel explica que cada foto va recortada a su página.

**Cuadrícula de coordenadas**: casilla e intervalo en m (por defecto el de `componedor.json`, 50).
Líneas negras finas sobre la foto y, en la franja entre el marco y el área (o alrededor de la
página del detalle), sus coordenadas: Este arriba y abajo, Norte girado a los lados, como el
plano de AutoCAD de PRSI. El panel dice cuántas líneas y etiquetas salen (y cuántas se omiten
por chocar). Se guarda en el plano.

En el PDF la pone `componer` (o `Componer.bat`), detrás de los detalles y recortada igual que
en el editor, a 300 ppp en JPEG (`componedor.json` → `ortofoto`). Ver
[formato_plano.md](formato_plano.md#ortofoto-de-fondo-versión-4).

### La cuadrícula, por hoja; la foto, una vez

- **Del proyecto** (todas las hojas): la foto, los sistemas de coordenadas, la opacidad y
  «Extender». En cualquier hoja se usa con «Usar ortofoto» en el detalle.
- **De esta hoja**: «Cuadrícula de coordenadas» y cada cuántos metros (cualquier número mayor que
  0). Cambiarlo en una hoja no toca las otras; hoja nueva y Duplicar copian el de la activa.
- La foto se elige una vez por equipo: al reabrir el plano se abre sola. Si el archivo se movió o
  cambió, lo dice y hay que elegirla otra vez.

## 2h. Imagen de localización (con servidor local)

Solo con `Abrir editor.bat`. Al principio del Rótulo (arriba, como en el rótulo), la sección
**Imagen de localización** tiene el botón **Cargar imagen de localización**: abre el cuadro de Windows para
elegir un PNG o JPG (por ejemplo, el mapa de localización exportado de QGIS).

- La imagen aparece en el recuadro LOCALIZACIÓN del rótulo, **entera, centrada y sin
  deformar**. No tapa el título, «ESC:» ni las coordenadas; si sobra espacio, queda en blanco.
- La **ficha** dice el nombre, el formato y los píxeles, cuánto mide en el recuadro y con
  cuántos ppp sale en el PDF: un PNG con más de 300 ppp «se reduce a 300 ppp (sin pérdida)»; con
  menos, «no se agranda»; un JPG «va tal cual, sin recomprimir».
- **Escala**: «ESC:» se escribe a mano en el Rótulo («ESC. de localización»). Mientras esté
  vacía, un **aviso amarillo** dice que en el PDF saldrá «ESC: DEFINIR»; al escribirla, el aviso
  se va. Este y Norte también se escriben a mano, como siempre.
- **Desde SharePoint…**: el mismo explorador de «Abrir», solo con PNG y JPG; abre en la última carpeta usada. La imagen
  queda en la hoja y se ve también en otro equipo al abrir el plano (cada hoja, la suya). Si en SharePoint cambió, se
  conserva la del plano si está en este equipo; si no, se usa la que hay, con aviso en el panel y en «Advertencias».
  Para usar la nueva, elíjala otra vez. Si alguien la reemplazó por otro archivo, el editor pregunta.
  Al abrir el plano, las que cambiaron, se reemplazaron, se borraron o **faltan** quedan fijas en «Advertencias», bajo
  «Imagen de localización en SharePoint», con su hoja; el aviso se va al elegir la imagen otra vez o al quitarla.
- Una imagen **nueva** puede pesar hasta 25 MB y tener hasta 50 megapíxeles.
- **Quitar imagen de localización**: la saca del plano (el archivo no se toca).

Se guarda en el plano.json con la ruta, el tamaño y la fecha del archivo; la imagen **no** va
dentro del plano ([formato_plano.md](formato_plano.md#imagen-de-localización-rotulolocalizacion_imagen)).
Al abrir un plano con imagen de localización:

- si el servidor ya la tiene cargada (la misma), se dibuja de nuevo;
- si no, se ve un recuadro punteado con su nombre: **Cargar imagen de localización** abre el
  cuadro **en la carpeta del plano** (el editor solo le pasa esa ruta al cuadro);
- si la elegida **no coincide** con la del plano en nombre, tamaño o fecha, el plano **no
  cambia**: el panel dice qué difiere y ofrece **Usar la cargada en el plano**.

Sin servidor el panel dice qué imagen usa el plano y la conserva al guardar, pero no la dibuja.
En el PDF la pone `componer`; si el original se movió, usa la copia
`<plano>_localizacion.<ext>` que deja al lado del plano (con advertencia). «Componer PDF» también
la usa y lo dice en «Advertencias» (la busca junto al plano, en `editor\` o en `planos\`), pero no deja
copias: las deja `Componer.bat`. Sin original ni copia, pide volver a cargar la imagen.

## 3. Qué se ve en la hoja

**Recorte (Fase 11)**: cada detalle se ve con su dibujo y un borde de **1 mm** (`margen_detalle_mm`
de `componedor.json`), no con la página entera que trae el paquete (5 mm de margen). El recuadro
del detalle, la regla de «no cabe» (rojo) y los traslapes miden eso. En **Selección**, «Margen
(mm)» cambia el borde de ese detalle (de 0 a 50; vacío = el general) y «Se ve: …» dice el
rectángulo que debe caber. X e Y siguen siendo la esquina de la PÁGINA del paquete: el dibujo no
se mueve al cambiar el margen.

| Elemento | Aspecto |
|---|---|
| Hoja A1 completa | La plantilla de fondo (rótulo incluido, sin detalles), en **vector** desde la 4.3f (`plantilla.svg`): sus líneas y letras se ven nítidas a cualquier zoom. |
| Vista previa del rótulo (4.3f) | Textos del rótulo, notas, convenciones, cajas de firma y etiquetas «ESC: 1:N» donde los pondrá `componer` (ver sección 3b). |
| Área de dibujo | Borde azul discontinuo: es la ÚNICA zona activa. |
| Rótulo, localización, notas, convenciones, cajetín | Capa gris rayada: bloqueadas, no se puede colocar nada encima. Salen solo de los datos `zonas` (el editor no deduce nada del dibujo). |
| Rosa de los vientos de la plantilla | Solo en un plano guardado que la tenía visible: dibujada donde estaba, con borde naranja discontinuo y el nombre «rosa_vientos (fija, del plano guardado)». No se arrastra (ver sección 2b). El borde se pone rojo si un detalle la tapa. En un plano nuevo va oculta. |
| Otros elementos fijos (si el formato los declara) | Borde naranja discontinuo con su nombre «(fijo)». Se pueden tapar, pero se advierte; el borde se pone rojo si algo los tapa. |
| Detalle | Su miniatura; borde gris = página; borde celeste discontinuo = dibujo real (`page_bounds_mm`). Seleccionado: borde azul grueso. Con advertencias: borde amarillo, naranja o rojo. |

### Con o sin fondo: el editor muestra lo que saldrá en el PDF

- **Paquetes nuevos del exportador (sin fondo)**: la miniatura es **transparente**. Dos
  detalles traslapados se ven uno a través del otro, igual que en el PDF: nada tapa nada.
- **Paquetes antiguos (con fondo blanco de página)**: la miniatura es **opaca**, porque en el
  PDF ese fondo sí tapa lo que queda debajo.

El editor lo sabe por el dato `tiene_fondo` de cada detalle (lo detecta `preparar-editor`
con la misma regla que `componer`). Las miniaturas tienen hasta 1400 px de lado para que se
vean nítidas al acercar.

### Vista limpia

El botón **Vista limpia** (o mantener pulsada la tecla **V**) oculta todo lo que es ayuda de
edición: el rayado de las zonas bloqueadas, el borde del área de dibujo, los contornos de
página y de dibujo, las etiquetas de los detalles, las marcas de los elementos fijos (también
el borde de la rosa, no la rosa) y la selección. Queda solo la plantilla con los detalles y
la rosa, como saldrá impreso. Con la casilla **Vista previa del rótulo** encendida, también
se ven los textos del rótulo, las notas, las convenciones y las etiquetas «ESC: 1:N» (las
marcas rojas o ámbar de la vista previa sí se ocultan: son ayudas).

- El **botón** es un interruptor: queda presionado hasta que lo vuelva a pulsar.
- La **tecla V** es momentánea: vista limpia mientras la mantiene; al soltarla vuelve todo.
- El **arrastre sigue funcionando** en vista limpia (y las flechas, y el panel de selección).

### 3b. Vista previa del rótulo (subfase 4.3f)

La casilla **Vista previa del rótulo** (barra de arriba, encendida al abrir) dibuja sobre la
hoja, en su sitio, lo que `componer` escribirá:

- los **textos del rótulo**: título, No. PLANO, ESCALA y REV. (calculadas), HOJA / DE,
  coordenadas, cada celda de las **revisiones** y de las **firmas**
  (nombre, matrícula, firma en texto, fecha); un campo sin valor muestra su valor por defecto
  («DEFINIR»), como `componer`;
- las **notas** numeradas, con su sangría francesa y sus viñetas (las de los .txt de
  `archivos`, si están en el catálogo, y luego las adicionales);
- los **símbolos de convenciones** en su casilla de la leyenda (centrados y, si no caben,
  reducidos, como `componer`), con su descripción;
- las **etiquetas «ESC: 1:N»** de cada detalle: debajo de su dibujo o, si no caben, encima;
- la **caja de cada firma en imagen**, punteada en azul con «firma: <persona>». La imagen de
  la firma **no** se muestra: el editor nunca la tiene (datos personales).

Qué tan fiel es:

- Las **posiciones y alturas** son las de `componer`: el editor usa la misma maquetación que ya
  usa para medir (copia en JavaScript de la de Python, probada con `pytest` a ±1e-6 mm). Si un
  texto se reduce para caber, se dibuja reducido.
- Las letras son Arial, sin kerning, con el ancho de cada línea fijado al que calcula
  `componer`. En Edge se comprobó contra el PDF compuesto: la base de cada línea coincide con
  la de los caracteres del PDF (diferencia 0,000 mm; tolerancia ±0,1 mm). Si el navegador no
  tiene la misma Arial, el editor lo avisa al abrir.
- Un campo con **problema** (no cabe, salto de línea en una celda de una línea, tipo no
  válido, carácter que Arial no tiene) **no se dibuja**: su celda se marca en **rojo**, y al
  pasar el ratón se lee el mismo error de `componer`. Los demás campos se siguen dibujando.
  Lo que el editor no puede medir (un .txt de notas fuera del catálogo) se marca en **ámbar**.
- Una etiqueta «ESC» que no cabe ni debajo ni encima no se dibuja, y su aviso sale **en vivo**
  en la lista de Advertencias con el texto de `componer` (sección 5).

Al arrastrar un detalle solo se recalculan las etiquetas «ESC»: el rótulo se vuelve a dibujar
únicamente cuando cambian sus datos o las escalas de los detalles. Medido en Edge: el arrastre
cuesta lo mismo con y sin vista previa (~4 ms de trabajo por movimiento; un cuadro, ~17 ms).

El editor sigue siendo una ayuda: `componer` vuelve a maquetar y a validar todo.

### Una sola pila de detalles y tablas

Los detalles, los bloques sin exportar y las tablas comparten un solo orden en cada hoja, el mismo en el editor y en
el PDF. «Orden» (panel Selección) los mueve: **«Traer al frente»**, encima de todos; **«Enviar atrás»**, debajo de todos.

- Lo nuevo entra como siempre: una tabla, encima de todo; un detalle, encima de los demás detalles y debajo de las
  tablas que ya los tapaban.
- Exportar un bloque, cambiarle el nombre, duplicar la hoja, deshacer y rehacer conservan el orden.
- Las rosas, los títulos y los textos van siempre encima; la ortofoto y la cuadrícula, siempre debajo.
- Un detalle con fondo blanco (paquetes viejos) tapa la tabla que tiene debajo; uno sin fondo deja verla entre sus
  líneas.
- Si una tabla queda debajo de un detalle, aunque no se toquen, el plano se guarda como **versión 14**, y la primera
  vez el editor deja una copia del original. Un Componedor anterior no lo abre: pide actualizarse.
- Límite: un bloque **sin exportar** que está debajo de un detalle exportado solo conserva ese lugar al guardar y
  reabrir si el plano es versión 14. En las demás versiones vuelve encima, como hasta ahora.
- Código: `editor_pila.js` (la regla) y `pila_hoja.py` (lo mismo en `componer`).

### Detalles traslapados: elegir el de abajo

- Un **clic** en la zona traslapada selecciona el de **encima** (el que va después en el plano).
- **Alt + clic** en ese punto selecciona el de **debajo**; repetido, recorre todos (también las tablas)
  en ese punto y vuelve al de encima.
- En la lista **En el plano** del panel derecho, un clic selecciona cualquier detalle o tabla, aunque
  esté tapado. Luego se mueve con las flechas o con X / Y.

Panel izquierdo: detalles disponibles (miniatura, escala 1:N, tamaño de página, si cabe), los
que **no caben** (deshabilitados, con su nota y la escala sugerida aproximada) y los
**rechazados** con sus motivos (no se pueden agregar).

Panel derecho: la selección (nombre, avisos, botones y grupos plegables; ver «Panel «Selección» en grupos»
al comienzo), la lista **En el plano** (la pila de la hoja: el último
queda encima; después, las rosas; un clic selecciona) y las **Advertencias**.

La barra superior muestra la posición del **cursor** sobre la hoja, en mm de papel.

## 4. Atajos

| Acción | Cómo |
|---|---|
| Mover un detalle | Arrastrarlo con el botón izquierdo. |
| Pan (dibujo dentro de su ventana) | **Ctrl + arrastrar** el detalle. |
| Girar el dibujo | Arrastrar la **manija redonda**; con **Shift**, de 5 en 5°. |
| Seleccionar el detalle de debajo | **Alt + clic** (repetido: recorre la pila), o clic en la lista **En el plano**. |
| Vista limpia | Botón **Vista limpia** (fija) o mantener la tecla **V** (momentánea). |
| Mover la hoja | Arrastrar el fondo. |
| Acercar / alejar | Rueda del mouse (hacia el cursor) o botones **+** / **−**. |
| Ver la hoja completa | **Ajustar**. |
| Paso de ajuste | Selector **Paso**: 0,1 / 1 / 5 / 10 mm (al arrastrar y con las flechas). |
| Mover el seleccionado (detalle o rosa) | Flechas: un paso (↑ = +Y, hacia arriba del papel). Con **Shift**: 10 pasos. |
| Rosa de la hoja | La de cada detalle: **Rosa de este detalle** en su panel; una suelta: panel **Rosas de 8 puntas** → **Agregar rosa suelta**. La rosa de la plantilla ya no se edita (sección 2b). |
| Quitar el seleccionado | **Supr**. |
| Quitar la selección | Clic en el fondo. |
| Guardar | **Ctrl+S** o **Guardar plano**. |

## 5. Advertencias

La lista muestra un texto **corto**; **al dejar el ratón encima sale el completo**. Los traslapes son los mismos de
`componer`, y sus dos textos salen de un único lugar, `advertencias.py` («corto» y «texto»; el PDF usa el completo).
Ninguna impide guardar. Las que terminan en **«(no deja componer)»** hay que arreglarlas antes de «Componer PDF»:
un bloque sin exportar que no cabe o se sale del área, una ventana con el recuadro vacío, una tabla o una rosa
fuera del área y una rosa de un detalle que no está en la hoja.

Dependen de si el detalle de **encima** (o el que toca un elemento fijo) tiene fondo blanco:

| Nivel | Cuándo | Con fondo (paquete antiguo) | Sin fondo (paquete nuevo) |
|---|---|---|---|
| Advertencia (amarillo) | Se traslapan las PÁGINAS de dos detalles, no sus dibujos. | El margen blanco del de encima tapa una franja del de abajo. | **No se avisa**: no tapa nada. |
| ADVERTENCIA FUERTE (naranja) | Se traslapan los DIBUJOS de dos detalles. | El de encima tapa parte del dibujo del de abajo. | Sus líneas quedarán superpuestas en el plano. |
| ADVERTENCIA FUERTE (naranja) | La PÁGINA de un detalle toca un elemento fijo (p. ej. la rosa). | Su fondo blanco lo tapa, aunque el dibujo no lo toca. | **No se avisa**. |
| ADVERTENCIA MUY FUERTE (rojo) | El DIBUJO de un detalle se monta sobre un elemento fijo. | El dibujo y su fondo blanco tapan el elemento. | Sus líneas quedarán encima del elemento. |

La rosa cuenta **en su posición actual**; oculta, no cuenta. `componer` usa la misma regla
con la posición guardada en el plano.json.

**«Mostrar escala».** En el panel Selección, grupo «Título y etiqueta», cada detalle, bloque o zona
borrador tiene el casillero **«Mostrar escala («ESC: 1:N»)»**. Desmarcado, su etiqueta no se
dibuja en la hoja ni sale en el PDF, y su aviso de etiqueta desaparece (se guarda
`"etiqueta_escala": false`). Una zona agregada con su «ESC 1:N» leído del dibujo, a esa misma
escala, empieza desmarcada (el dibujo ya la trae; Selección dice «El dibujo ya trae «ESC 1:10»
escrito.»); a otra escala, o sin escala leída, empieza marcada. Después manda lo que elija el
usuario.

**«Mostrar título» (cuadro de título del detalle).** Debajo de «Mostrar escala», el casillero
**«Mostrar título (nombre y escala en un cuadro)»** pone el nombre del detalle y «ESC: 1:N» en dos
líneas centradas, de 2,0 mm, dentro de un marco de 0,254 mm con fondo blanco, como en las presentaciones
del DWG. Con el cuadro prendido, la etiqueta «ESC» suelta no se dibuja (va dentro del cuadro).

- **Valor inicial**: un bloque o detalle nuevo empieza con el cuadro prendido y el nombre del archivo
  sin «NNN_NN_», sin lo que agrega el paquete (la escala y la marca del estilo: «_1-500_pb4a909_t»,
  «_1-500_p7a663f_t»), con espacios y con las tildes de `componedor.json` (`titulos.correcciones`), por ejemplo
  «001_02_PLANTA_DE_DISTRIBUCION_01» → «PLANTA DE DISTRIBUCIÓN 01». Si el dibujo ya trae su nombre y escala
  (la misma regla de «Mostrar escala»), empieza apagado. Los detalles de planos viejos abren sin cuadro.
- **Nombre**: se escribe en el campo «Nombre» y se aplica con Enter o al salir del campo; sale en
  mayúsculas, en una sola línea (hasta 120 caracteres). Vacío no vale: vuelve el de antes.
- **Marco (con fondo blanco)**: desmarcado, el texto queda sin marco y sin fondo.
- **Mover**: el cuadro se arrastra con el ratón en la hoja (siempre queda dentro del área de dibujo);
  **«Volver a su sitio»** lo devuelve a su posición automática (debajo del dibujo, a 3 mm; si no cabe,
  encima). Si no cabe en ninguna, se ve en rojo punteado y sale el aviso de `componer`; se puede
  arrastrar a un sitio libre.
- **Aviso de ancho**: si el cuadro mide más de ancho que el dibujo, Selección y la lista de
  advertencias lo dicen («…más que el dibujo (… mm). Acorte el nombre si se ve mal.»). No impide
  componer.
- Apagar y volver a prender recupera el nombre que tenía. Se guarda en el plano.json como
  `"titulo": {"texto": ..., "marco": true, "desplazamiento_mm": [dx, dy]}` (docs/formato_plano.md).

**Etiquetas «ESC: 1:N» (4.3f).** Al final de la lista sale, también en amarillo, el aviso de
`componer` cuando la etiqueta de un detalle no cabe ni debajo ni encima de su dibujo (se
saldría del área de dibujo o se montaría sobre otro dibujo, la rosa u otra etiqueta), por
ejemplo: «Advertencia: no se dibujó la etiqueta «ESC: 1:50» del detalle 'p1': no cabe a 3 mm
de su dibujo (debajo: se monta sobre el dibujo de 'p2'; encima: se monta sobre el dibujo de
'p3'). Mueva el detalle o ponga "etiqueta_escala": false.» Se calcula aunque la vista previa
esté apagada.

Si dos detalles se cruzan y solo uno tiene fondo, cuenta el de **encima**: un detalle con
fondo que está debajo no tapa al de encima.

## 6. Guardar y abrir

- **Guardar plano** escribe un `plano.json` (ver [formato_plano.md](formato_plano.md)): el
  formato, `plantilla: null`, los detalles en el orden de apilado con `id`, `manifiesto` y
  `posicion_mm` redondeada a 0,01 mm (siempre hacia dentro del área de dibujo, para no salirse
  por un redondeo) y, si la rosa no está visible y en su lugar, `rosa_vientos` (visible y
  posición, con el mismo redondeo; un plano u hoja nuevos: solo `{"visible": false}`, sección 2b). Con la rosa (o con un `rotulo` o un
  `"etiqueta_escala": false`) el plano es **versión 2**; si no, versión 1. Texto con saltos
  de línea LF.
- Si el plano se **abrió**, lo que no se tocó sale **tal como venía** (ver «2c. Rótulo»):
  abrir y guardar sin cambios da el mismo JSON. Única excepción: los campos retirados del
  rótulo (`disenador`, `revisor`) se quitan al guardar.
- El rótulo se edita en los paneles **Rótulo** y **Notas** (secciones 2c y 2d); lo que no se
  edita ahí (convenciones, notas de archivos .txt, lo que el formulario no sabe mostrar) se
  **conserva tal cual** al guardar. Lo
  mismo con `"etiqueta_escala": false`.
- En Edge y Chrome aparece el diálogo de **Guardar como** (nombre sugerido `plano.json`). Si el
  navegador no lo ofrece o falla (permisos, archivo abierto desde el disco), el plano se
  **descarga** a la carpeta de descargas: **muévalo** a `editor\` o a `planos\` antes de
  componer. Si usted cancela el diálogo, no pasa nada.
- **Dónde guardarlo**: en `editor\` (donde está `editor.html`) o en `planos\`. Las rutas del plano
  (`manifiesto`, tablas, imagen, notas, ortofoto) son relativas a la carpeta del editor, y `planos\` está al mismo
  nivel, así que el plano sirve igual en las dos. En otra carpeta el editor lo abre igual, pero `Componer.bat` no
  encuentra esos archivos. Al guardar en **Este equipo**, el cuadro «Referencias locales» lo dice solo si pasaría, y
  nombra qué faltaría (`EditorSharePoint.avisoCarpeta`). No cuentan: los archivos de SharePoint, los detalles que se
  pueden volver a exportar desde SharePoint, un DXF de este equipo (componer no lo lee) ni lo guardado con su ruta
  completa (otro disco).
- **Componer**: arrastre el `plano.json` sobre **`Componer.bat`** (o doble clic y arrastre la
  ruta a la ventana). Usa el formato de `componedor.json`, deja el PDF en
  `resultados\<nombre del plano>.pdf` y lo abre; si hay errores o advertencias, los muestra y
  espera una tecla. Desde la consola:
  `python -m componedor.cli componer planos\plano.json --config componedor.json --sobrescribir`.
- **Componer PDF** (con servidor local): el botón de la barra compone lo que hay en pantalla, sin
  guardarlo, y deja el PDF en la carpeta que se elija, de este equipo o de SharePoint (detalles en el
  [README](../README.md#componer-pdf-desde-el-editor)). Manda el mismo texto que escribe «Guardar»; el
  servidor lo lee como `Componer.bat` (las rutas, relativas a la carpeta del editor) y compone con el
  formato de `componedor.json`. Las advertencias quedan en el panel Advertencias, en su propia lista «Al
  componer el PDF» (la del editor no la borra), hasta la próxima composición. Con bloques o zonas sin
  exportar, primero los exporta con la cola de «Exportar todas las hojas» (`EditorPanelDxf.exportarTodas`,
  que devuelve su resumen; `estadoTodas` y `cancelarTodas` dan la barra y «Cancelar») y, si todo salió
  bien, compone; si falla alguno, no compone y lo lista. Si se cierra el navegador a mitad, la
  exportación no sigue. Antes de exportar, un cuadro pide el nombre del PDF
  (`EditorComponer.validarNombrePdf` y `POST /api/componer/nombre` para el largo de la ruta) y dónde dejarlo; no
  guarda ni renombra el plano. El cuadro y la subida a SharePoint están en `editor_panel_destino_pdf.js`
  (`window.EditorPanelDestinoPdf`: `preguntar`, `subir`, `subidoDe`) y su lógica, en `editor_destino_pdf.js`. La carpeta
  de SharePoint se elige con el explorador de «Guardar» (`EditorPanelAbrir.elegirCarpeta`). «Componer y guardar los
  dos» no pregunta: llama `componer({ sinDestino: true })`.
  **DXF que cambiaron** (F2, etapa 2): `editor_revisar_dxf.js` (lógica) y `editor_panel_revisar_dxf.js`
  preguntan al servidor (`POST /api/dxf/revisar`) al arrancar y en cada `abrirHojas` (al abrir un plano o
  proyecto), y otra vez un momento después si se agregan o quitan detalles. Los cambiados y los no
  verificados van en su lista bajo Advertencias (`#avisos-dxf-cambiados`), en corto y con qué hacer una sola vez encima; los cambiados de la hoja activa
  llevan la clase `dxf-cambiado` en «En el plano» (un MutationObserver la repone cuando el editor repinta).
  El aviso de un detalle que se quitó desaparece. Una copia bajada de SharePoint (la carpeta local del equipo
  o, en planos de antes, `bloques\sharepoint\`) que no cambió no tapa el cambio del original del mismo nombre:
  también se avisa.

  **Lo bajado de SharePoint** (`sharepoint_local.py`): bloques y tablas van a
  `%LOCALAPPDATA%\Componedor\sharepoint\bloques\` y `...\tablas\`, salvo que la carpeta de bloques o de tablas ya
  tenga UN solo archivo del mismo nombre y tamaño (entonces se usa ese, sin descargar). En el plano, un
  archivo de la carpeta local va con su nombre solo (`"archivo": "P.dxf"`, más `sha256`). Al reabrir: si está
  junto al editor, ese (el flujo «Cargar DXF», sin cambios: `DATOS.dxf_junto_al_editor`); si no, por nombre y
  SHA-256 en la carpeta de bloques o de tablas y luego en la local. `EditorBloqueArchivo.esBloqueDeArchivo`
  decide si un DXF es de «Agregar bloque»; si el servidor no lo halla (404), el aviso es «no está en este
  equipo: ábralo de nuevo desde SharePoint».
  Ids de los DXF al guardar (`EditorBloques.asignarIdsDxf`): el editor guarda un objeto por DXF toda la sesión
  (con el id del plano anterior); si en el plano nuevo otro DXF trae el mismo id, el segundo recibe uno libre. «Componer PDF» revisa otra vez antes de exportar: con
  cambiados, cuadro con «Componer de todos modos» y «Cancelar»; los no verificados no detienen.
  Mientras compone, lo temporal va en `%LOCALAPPDATA%\Componedor\temporal\` y el aviso de «ya se está
  componiendo» (contra `Componer.bat` u otro editor) usa un candado en `%LOCALAPPDATA%\Componedor\candados\`:
  en `resultados\`, que puede estar sincronizada con SharePoint/OneDrive, solo aparece el PDF terminado.
- **Firmas**: «Cargar firma…» pide una carpeta; elija **`Componedor\firmas`**. `componer` solo
  busca ahí (si elige otra, la firma queda donde `componer` no la encuentra).
- **Abrir plano.json** carga un plano guardado. Debe ser versión 1 o 2 y cada manifiesto debe
  estar en el catálogo del editor; si no, un mensaje explica qué falla y no se carga nada. Un
  detalle con `centrar: true` se coloca centrado (igual que `componer`); uno que se sale del
  área de dibujo se acomoda dentro y se avisa (lo mismo la rosa). Sin `rosa_vientos`, la rosa
  queda visible y en su lugar original (fija, y se guarda otra vez sin la clave).
- Si cierra o recarga la página con cambios sin guardar, el navegador pide confirmación.

### Varias hojas en un proyecto: pestañas (plano versión 8)

Como los layouts de un DWG: todas las hojas del proyecto en un solo archivo. Bajo la barra de
arriba, una **pestaña por hoja** (con cuántas advertencias tiene) y «+»:

- **Clic** en una pestaña: cambia de hoja **al instante**, sin guardar ni preguntar (todas viven
  en la memoria del editor). Cada hoja tiene sus detalles, sus bloques y zonas borrador, su rosa
  y su rótulo; el DXF cargado, la ortofoto y las vistas previas son del proyecto.
- **«+»**: hoja nueva («Hoja 2», «Hoja 3»…) después de la activa, con el área de dibujo vacía y
  el rótulo copiado sin título; notas, convenciones y revisiones quedan en Advertencias
  «copiado de la hoja N, revíselo» hasta que se cambien.
- **Doble clic** en una pestaña: cambiarle el nombre (único).
- **◀ ▶**: mover la hoja activa; **Duplicar**: la copia, con sus detalles y borradores en el mismo
  sitio (sus zonas con otro nombre: cada zona da un paquete); **Borrar** (con confirmación).
- **Hoja, De y No. PLANO** salen solos de la posición de la pestaña (mover una hoja los reordena);
  se pueden escribir a mano.
- **Guardar plano** escribe **un solo archivo** (versión 8) con todas las hojas. Un plano viejo
  (versiones 1 a 7) abre como un proyecto de una hoja y, al guardar, se propone
  `<nombre>_proyecto.json`: el original no se pisa.
- Al abrir una hoja de un proyecto con índice (`.hojas.json`, con el servidor), el editor ofrece
  abrir el proyecto completo, una pestaña por hoja; los archivos viejos no se tocan y al guardar
  se propone `<proyecto>_proyecto.json`.
- **Exportar**: «Exportar bloques y zonas» exporta los de la **hoja activa**; con dos o más hojas,
  **«Exportar todas las hojas (N)»** exporta los borradores de TODAS, uno a la vez, hoja por hoja
  (bloques y luego zonas). Una sola barra («Hoja 2 de 3 («Perfil») · Zona_03 · 5 de 9 · lleva
  12 s») con **Cancelar** (termina lo que está exportando y no empieza lo siguiente; lo ya
  exportado queda). Cada detalle queda donde estaba su borrador, en su hoja, aunque no sea la que
  se ve (se puede cambiar de pestaña mientras tanto). Si uno falla, sigue con el resto; al final,
  el resumen («6 exportado(s), 2 con problemas») y la lista con la hoja y el motivo de cada uno
  (también lo que no se pudo pedir: otro DXF sin cargar, no cabe, se sale del área). Lo que falló
  queda como borrador. No guarda solo: avisa que hay cambios.
- **«Volver a exportar zonas de todas las hojas (N)»**: lo mismo que «Volver a exportar zonas»,
  para las zonas de todas las hojas (cuando cambió el DXF).
- **Al volver a exportar**, cada detalle vuelve **donde estaba**. Lo que cuenta es lo que se ve en
  la hoja: su dibujo más el margen, como al moverlo. Si con el paquete nuevo su dibujo no cupiera
  ahí, el editor lo **corre lo mínimo** para que quede dentro del área y lo dice en una línea del
  panel del DXF («'Zona_03': se movió 5,8 mm para que quepa (4,99 mm a la derecha y 3,00 mm hacia
  abajo).»). Un detalle ya exportado no se omite porque su zona entera (con la franja vacía
  alrededor del dibujo) toque o pase el borde del área; solo se omite si no cabe en el área a esa
  escala («no cabe a 1:N: cambie la escala»).
- **Copia automática** (con el servidor local): cada minuto, si hay cambios sin guardar, el editor
  escribe `editor/<proyecto>.autoguardado.json` (sin nombre todavía: `sin_nombre.autoguardado.json`).
  Nunca pisa el archivo real y **se borra sola al guardar**. Si el editor se cierra o se cae, al
  abrirlo de nuevo ofrece recuperarla (solo si es más nueva que el archivo guardado): se abre con
  el nombre del archivo real y con cambios por guardar (un plano viejo sigue proponiendo
  `<nombre>_proyecto.json`). Si no se recupera, ofrece borrarla. Acepta planos de hasta 5 MB. Si
  una copia no se puede guardar (servidor cerrado, plano demasiado grande…), sale un aviso rojo con
  el motivo (una vez por motivo) y, cuando vuelve a guardarse, uno verde.

## 7. Limitaciones

- Un plano con bloques sin exportar no se compone: hay que exportarlos (etapa 3) antes.
- La vista previa muestra solo las capas visibles y no dibuja los sólidos 3D (la exportación
  sí, como huella en planta).

- No hay deshacer (Ctrl+Z): use **Quitar** y vuelva a agregar, o abra el plano guardado.
- Solo posición: no gira ni escala detalles (vienen a escala 1:N del exportador), ni usa
  anclas CAD.
- El catálogo es el de la carpeta con la que se generó el editor; un plano con paquetes de
  otra carpeta no se puede abrir aquí.
- Las miniaturas son imágenes de baja resolución, solo para ubicar; la exactitud la da
  `componer` (verifica cada dibujo a ±0,1 mm).
- Un detalle que no cabe en el área de dibujo no se puede colocar (reexpórtelo a otra escala).
- La vista previa no muestra la **imagen de las firmas** (solo su caja). La tabla de cantidades y la
  escala de colores no existen todavía (subfase 4.4, en pausa).
- Las posiciones de los detalles que usa la vista previa son las del editor, antes de
  redondearlas a 0,01 mm al guardar: una etiqueta «ESC» puede quedar hasta 0,005 mm corrida
  respecto del PDF.
