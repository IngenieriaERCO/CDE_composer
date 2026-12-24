# Componedor PDF (ERCO)

Arma planos A1 exactos en PDF a partir de los detalles vectoriales del
Exportador Vectorial, sin abrir AutoCAD.

## Instalación

**Sin Git, sin internet y sin administrador (F6)**: el ZIP `Componedor_<versión>.zip`, con `Instalar.bat`. La guía va
dentro del ZIP como `LEAME.md` ([docs/instalar_zip.md](docs/instalar_zip.md)). El ZIP lo arma
`tools\armar_zip.py` (en un equipo con internet; deja el ZIP en `dist\`, que no va a git) y trae el instalador
oficial de Python 3.12.10, el Exportador y todas las librerías. La versión del Componedor está en un solo lugar:
`version` de `pyproject.toml` (hoy **0.0.1**), que `revisar-instalacion` muestra al abrir el editor.

**Copia de desarrollo (Windows, PowerShell)**: para instalar todo en otro PC (este repositorio, el Exportador `CDE_Extractor`, los archivos de
ERCO que no están en git y cómo conectarlos), siga
[docs/instalacion_y_uso.md](docs/instalacion_y_uso.md) (versión corta para quien no programa, como lista para
ir marcando: [docs/instalar_paso_a_paso.md](docs/instalar_paso_a_paso.md)). En resumen, para el Componedor:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

**El Exportador Vectorial viaja con el Componedor** (F4): esa última orden lo baja de GitHub (hace
falta Git) y lo instala en el mismo `.venv`, en la versión exacta de `pyproject.toml` (hoy **0.2.0**). En la
ZIP, sin Git, lo instala `Instalar.bat` desde `wheels\` (vea arriba). Después de un `git pull` que cambie esa versión hay que correr otra vez
`python -m pip install -e ".[dev]"`: `revisar-instalacion` lo avisa. El Componedor lo lanza con su mismo
Python, `python -P -m cde_exporter.cli worker …` (`-P` pide Python 3.11 o más), sin buscarlo en el PATH, y
toma la CTB de ERCO de dentro de ese paquete. Nombres: paquete `cde-exportador-vectorial`, comando
`cde-exporter`, repositorio `CDE_extractor`. `revisar-instalacion` muestra las dos versiones; si falta el
Exportador o es otra versión lo marca **FALTA**, pero el editor abre igual y lo dice al exportar.

## Uso diario: dos accesos directos (doble clic)

1. **`Abrir editor.bat`**: genera el editor con las rutas de `componedor.json` y lo abre en el
   navegador con un **servidor local** (solo en esta computadora, `127.0.0.1`) que habilita
   **«Cargar DXF»**, la **ortofoto** («Abrir ▸ Ortofoto»: un GeoTIFF de fondo, detrás de los detalles; ver
   [docs/editor.md](docs/editor.md#2g-ortofoto-de-fondo-con-servidor-local)), **SharePoint** (ver abajo) y **«Cargar imagen
   de localización»** (un PNG o JPG de QGIS para el recuadro LOCALIZACIÓN del rótulo; ver
   [docs/editor.md](docs/editor.md#2h-imagen-de-localización-con-servidor-local)). Deje abierta esa ventana negra mientras usa el editor: al cerrarla se apaga
   el servidor. Si el servidor no puede arrancar, el `.bat` abre el editor sin servidor, como
   antes. Arme el plano y guarde el `plano.json` en `editor\` (al lado de `editor.html`) o en
   `planos\`: las dos carpetas están al mismo nivel, así que el plano funciona en cualquiera.
2. **`Componer.bat`**: arrastre un `plano.json` sobre él (o haga doble clic y arrastre la ruta a
   la ventana). Compone con el formato de `componedor.json`, deja el PDF en
   `resultados\<nombre del plano>.pdf` y lo abre. Si hay errores o advertencias, los muestra y
   espera una tecla (con error no hay PDF).

Los dos usan `.venv\Scripts\python.exe`; si no está, dicen que se corra antes `Instalar.bat` (ya no usan el
`python` del sistema). Regenerar el
editor nunca borra los `plano.json` que usted guardó.

### «Componer PDF» desde el editor

Con el editor abierto por `Abrir editor.bat`, el botón **«Componer PDF»** (junto a «Guardar») compone
**lo que hay en pantalla**, guardado o no, y da el mismo PDF que `Componer.bat` con ese plano. Todas las
hojas van en un solo PDF. Antes de hacer nada, un cuadro corto pregunta el **nombre del PDF** (propone el del
plano) y **dónde dejarlo** («Componer» y «Cancelar»; Enter y Esc):

- **Este equipo** (lo normal): la carpeta `resultados\` (`componer.resultados` de `componedor.json`). Con **«Cambiar
  carpeta…»** se elige otra en el cuadro de Windows; el PDF va directo allí, sin copia en `resultados\`. Si esa carpeta
  la sincroniza OneDrive, el cuadro lo avisa (OneDrive puede tardar o bloquear el PDF mientras lo sube). Si Windows no
  deja escribir en ella, el aviso ofrece **«Guardar en resultados»**, sin volver a componer.
- **SharePoint**: propone la carpeta de entregables del proyecto (`02_Entregables`, deducida de los bloques y tablas de
  SharePoint del plano). Si no se puede deducir, hay que elegirla con **«Cambiar carpeta…»** («Usar esta carpeta»). El
  PDF se compone en `resultados\`, donde queda de respaldo, y después se sube una copia. Si ya hay un PDF con ese
  nombre, **siempre pregunta**: «Guardar como copia» (propone `_v2`), «Reemplazar de todos modos» o «Cancelar» (el PDF
  queda solo en este equipo). Si la subida falla, **«Reintentar subida»** la repite sin volver a componer.

La última elección se recuerda mientras la página esté abierta (la carpeta de SharePoint, solo para el mismo proyecto).
El nombre es solo el del PDF: el plano no se guarda ni cambia de nombre. No acepta los caracteres que Windows no permite (`\ / : * ? " < > |`),
espacio o punto al final, nombres reservados (CON, NUL, COM1…), «.pdf» repetido ni un nombre que haga pasar la
ruta completa del PDF de 260 caracteres.

- **En este equipo nunca reemplaza** un PDF anterior: si ya existe, el nuevo lleva la fecha y la hora en el nombre.
- El PDF se compone en una carpeta temporal local y aparece ya terminado en la carpeta elegida, de una sola vez.
- Una caja muestra el paso (revisar, componer, guardar) y el tiempo, con **«Cancelar»**: la composición
  no se puede cortar a la mitad, así que se descarta al terminar y no queda PDF.
- Al terminar: **«Abrir PDF»** y **«Abrir carpeta»**. Las advertencias van al panel Advertencias, bajo
  «Al componer el PDF», cada una con su hoja.
- Si hay **bloques o zonas sin exportar**, primero **los exporta** (la misma cola de «Exportar todas las
  hojas»: lo ya exportado o en la caché del exportador no se repite) y luego compone, en la misma caja:
  «Exportando N de M…» y después los pasos de la composición. «Cancelar» detiene la exportación y no se
  compone (lo ya exportado queda en el plano: guárdelo). Si alguno no se puede exportar, no compone y
  dice cuál, en qué hoja y por qué. La exportación corre en la página: si se cierra el navegador a mitad,
  no sigue (lo ya exportado se reutiliza la próxima vez).
- **DXF que cambiaron**: al abrir un plano (y al arrancar el editor), revisa si el DXF de algún detalle
  cambió desde que se exportó. Los cambiados salen en Advertencias («DXF que cambiaron», con el bloque y la
  hoja) y marcados «DXF cambió» en «En el plano». Compara primero el tamaño; si es igual y el archivo está
  en el disco, el SHA-256; si OneDrive lo tiene **solo en la nube**, no lo descarga y dice «no se pudo
  revisar». Si el detalle se exportó de una **copia bajada de SharePoint** (la de la carpeta local del equipo o,
  en planos de antes, `<carpeta de bloques>\sharepoint\`), que no cambia aunque cambie el original, también
  compara el DXF del mismo nombre de la carpeta de bloques: si es distinto, lo da por cambiado. Nada se cambia ni se re-exporta solo: quite el detalle viejo y cárguelo otra
  vez desde el DXF nuevo. Con un DXF cambiado, «Componer PDF» no compone: lo lista y ofrece **«Componer de todos modos»**
  (sale el dibujo viejo) y **«Cancelar»**.
- Si Windows no deja guardar el PDF (abierto en Acrobat, carpeta de solo lectura), pide **otro nombre**
  y lo guarda sin volver a componer.
- **Una composición a la vez** en la carpeta de resultados: si `Componer.bat` u otro editor ya está
  componiendo, avisa y no empieza (y al revés: `Componer.bat` avisa si el editor está componiendo). El
  aviso usa un archivo de este equipo en `%LOCALAPPDATA%\Componedor\candados\`, no en `resultados\`.
- Mientras compone, lo temporal va en `%LOCALAPPDATA%\Componedor\temporal\` (se borra solo): en
  `resultados\` aparece únicamente el PDF terminado, nunca uno a medias.

### «Abrir» y «Guardar»: este equipo o SharePoint

La barra tiene dos botones. **«Abrir»** pregunta qué (plano, bloque, tabla u ortofoto) y de dónde:
**Este equipo** (como siempre) o **SharePoint**. **«Guardar»** guarda el plano en este equipo o en una
carpeta de SharePoint (Ctrl+S guarda en este equipo). En la guía, «Agregar bloque», «Agregar tabla» y
«Cargar ortofoto» son hoy «Abrir ▸ Bloque», «Abrir ▸ Tabla» y «Abrir ▸ Ortofoto».

- La primera vez hay que pulsar **«Iniciar sesión»** y entrar con la cuenta de ERCO en la ventana que se
  abre. Se ve **solo lo que esa cuenta puede ver**.
- Tres formas de llegar a un archivo: **Explorar** (sitios, bibliotecas y carpetas), **Buscar** (por
  nombre) y **Pegar enlace** (de la carpeta o del archivo). Si su permiso está solo en subcarpetas, las
  carpetas de arriba se ven vacías: use el enlace o la búsqueda.
- **Dónde abre**: «Abrir ▸ Bloque ▸ SharePoint» abre el explorador en la carpeta del **último bloque** que se
  abrió (y «Abrir ▸ Tabla», en la de la última tabla). La primera vez, en el último sitio visitado o en la lista de
  sitios. No hay carpetas fijas. Se recuerda **en este equipo** en
  `%LOCALAPPDATA%\Componedor\sharepoint\carpetas.json` (solo ids y nombres; nunca un enlace pegado).
- Bloques, tablas e imagen de localización de SharePoint se **descargan a la caché** de este equipo
  (`%LOCALAPPDATA%\Componedor\sharepoint\cache\`, una carpeta por archivo, sin copias «(2)»; lo que ya está y no
  cambió no se baja otra vez). Si la descarga se corta por tiempo de espera, reintenta sola hasta 3 veces.
  Ya no se usan las copias sincronizadas con OneDrive, y nunca se escribe nada en las carpetas de SharePoint.
- El plano guarda de esos archivos una referencia `sp:` (ruta desde la raíz de la biblioteca + ids de
  Microsoft Graph), igual para todos los usuarios ([formato, versión 12](docs/formato_plano.md#archivos-de-sharepoint-versión-12));
  nunca una ruta del equipo. Con una imagen de localización de SharePoint («Desde SharePoint…» en su panel) el plano es
  [versión 13](docs/formato_plano.md#imagen-de-localización-de-sharepoint-versión-13).
- «Abrir ▸ … ▸ Este equipo» funciona como siempre. Al **guardar** (aquí o en SharePoint), si el plano tiene bloques,
  tablas, imagen de localización o archivos de notas con ruta de este equipo, avisa «Este plano tiene referencias locales: no podrá abrirse desde SharePoint
  ni por otros usuarios», con la lista, y pregunta «Guardar igual» / «Cancelar». En este equipo dice además que se
  guarde en `editor\` o en `planos\`, solo si desde otra carpeta `Componer.bat` no encontraría algo, y qué.
- Cuando un plano de una versión anterior se guarda por primera vez en la versión 12 (o en la 13 o la 14), el servidor deja antes una
  copia del original en `%LOCALAPPDATA%\Componedor\copias\` (`<plano>.antes_v12.<fecha>.bak`; solo las últimas 5
  por plano) y el editor lo dice en una línea.
- Ortofotos: por ahora siguen bajando a `ortofotos\sharepoint\` (pendiente). El plano no se guarda en
  disco: se abre directo.
- Las copias que bajaron versiones anteriores (`bloques\sharepoint\`, `%LOCALAPPDATA%\Componedor\sharepoint\bloques\`)
  no se tocan: los planos que las nombran abren igual.
- Al **abrir** un plano con archivos `sp:` (en cualquier equipo), el editor pregunta a SharePoint por todos en una
  sola consulta y baja a la caché lo que falte. Sin conexión usa la caché y dice qué archivo falta («conéctese a
  SharePoint una vez para bajarlo»).
  - **Cambió en SharePoint**: lo sabe por el quickXor que da Graph hoy frente al guardado en el plano (si Graph no
    lo da, por tamaño y fecha); «Revisar DXF» usa lo mismo. Si la caché aún tiene la versión del plano, se usa esa.
  - Un DXF con bloques **sin exportar** que cambió y del que este equipo solo tiene la versión actual **no se
    exporta en silencio**: «Exportar» y «Componer PDF» preguntan «Usar la versión actual (el PDF saldrá con el DXF
    nuevo)» / «Cancelar»; si se usa, el aviso queda también en el registro de la composición.
  - **Reemplazado** (se borró y se subió otro con el mismo nombre): pregunta «Usar el nuevo» / «No usarlo»; nunca lo
    usa solo. **Movido** o renombrado (mismo archivo): el plano pasa a nombrarlo por su ruta nueva.
  - «Componer PDF» y `Componer.bat` leen los `sp:` de la caché (también sin conexión).
- **Otro equipo sin los paquetes**: un detalle exportado de un DXF de SharePoint guarda de dónde salió (su zona: DXF,
  rectángulo, capas, escala y el estilo de impresión). Si su paquete (`data\input`) no está en este equipo, el plano
  abre igual: el detalle vuelve como «sin exportar» y «Componer PDF» (o «Exportar») lo vuelve a exportar desde la
  caché, con su mismo estilo, ventana, título y «ESC». Si no se toca, el plano se guarda tal como vino.
  `Componer.bat` no exporta: dice que se abra en el editor. Un detalle sin ese origen (flujo viejo) queda en el
  plano tal cual, pero ahí no se ve ni se compone.
- **«Guardar ▸ SharePoint»**:
  - **Dónde abre**: en la carpeta del plano, si se abrió desde SharePoint. Si no, en la carpeta `02_Entregables`
    del proyecto: la hermana de `01_Project_Data`, deducida de las carpetas de los bloques y tablas del plano (si no
    existe, no se crea). Si tampoco, en la última carpeta donde se guardó un plano (se recuerda en `carpetas.json`).
    Los dos nombres son los de por defecto y se cambian en `componedor.json` (`carpeta_datos`, `carpeta_entregables`).
    El usuario puede ir a otra carpeta y poner el nombre que quiera.
  - **Encima del mismo plano**: va con la versión con que se abrió (eTag, «If-Match»). Si otra persona u otro
    equipo lo guardó entretanto, o si ya hay un archivo con ese nombre, pregunta **«Guardar como copia»** (propone
    `_v2`, `_v3`… en una casilla que se puede cambiar; si el nombre ya existe, lo dice) / **«Reemplazar de todos
    modos»** (SharePoint conserva la versión anterior en su historial) / **«Cancelar»**.
  - **Sin conexión**: el plano queda en la carpeta del editor (sin pisar otro archivo) y el editor lo avisa. No hay
    cola: use «Guardar ▸ SharePoint» cuando vuelva la conexión.
  - **«Subir también el PDF»**: casilla junto al nombre, marcada si el último «Componer PDF» (todas las hojas) es de
    este mismo plano. El PDF va con el nombre del plano (`.pdf`) en la misma carpeta, después del plano. Si el plano
    cambió desde la última composición: **«Componer y guardar los dos»** / **«Guardar solo el plano»** /
    **«Cancelar»**. Antes de subir se revisan los dos archivos: si alguno cambió o ya existe, un solo cuadro para los
    dos («Guardar como copia» les pone el mismo nombre nuevo). La subida del PDF va por partes, con su avance. Si
    falla, el plano ya quedó guardado y el aviso ofrece **«Reintentar subida»** (mientras el editor siga abierto).
    Sin conexión, el PDF sigue en `resultados\`. Si ese PDF ya se subió con «Componer PDF ▸ SharePoint», la casilla
    sale sin marcar y dice dónde quedó.
  - Los avisos de referencias locales y la copia del original (arriba) valen también aquí.

## Carpetas de trabajo

Cada carpeta viene en git **con su `README.md`** (qué poner ahí y en qué formato), pero **sin su
contenido**: eso es de ERCO o personal, y se pone en cada equipo.

| Carpeta | Qué guarda | Si falta |
|---|---|---|
| `formatos/` | `A1_ERCO.json` (en git) | el editor no abre |
| `plantillas/` | `rotulo_A1_ERCO_v3.pdf`, el rótulo de ERCO (en git) | el editor no abre |
| `simbolos/` | la biblioteca de símbolos, local de cada equipo (no va a git): `indice.json` y `biblioteca/<id>.pdf`, un PDF por símbolo. Empieza vacía; el índice se crea al guardar el primer símbolo | sin esos símbolos (líneas y rellenos sí) |
| `firmas/<persona>/` | `matricula.txt` y, si hay, `firma.png` | — |
| `notas/<grupo>/*.txt` | el catálogo de notas típicas | — |
| `data/input/` | paquetes del exportador; `dxf/` (los de «Exportar»), `bloques/` (un DXF por bloque), `tablas/` (Excel), `ortofotos/`, `localizacion/` | — |
| `data/cache_exportador/` | la carpeta del trabajador y sus registros | se crea sola |
| `data/cache_editor/` | caché del editor: coherencia y miniatura de cada paquete que no cambió (`--sin-cache` o `COMPONEDOR_SIN_CACHE=1` para no usarla) | se crea sola |
| `editor/` | `editor.html` (se regenera) y los planos que guarde ahí | se crea sola |
| `planos/` | sus `plano.json` | — |
| `resultados/` | los PDF de `Componer.bat` y de «Componer PDF» del editor | se crea sola |
| `_para_borrar/` | lo reemplazado, hasta que usted lo borre | se crea sola |

`data/pruebas/` y `data/verificacion/` son del desarrollo y no van a git.

**`revisar-instalacion`** dice qué falta en este equipo (solo lee; `Abrir editor.bat` lo corre
primero y, si falta algo que impide abrir el editor, lo dice y se detiene):

```powershell
python -m componedor.cli revisar-instalacion --config componedor.json
```

La plantilla del rótulo (`plantillas/rotulo_A1_ERCO_v3.pdf`) sí va en git.

**Ajustes de este equipo**: `componedor.local.json`, al lado de `componedor.json` y fuera de git.
Lleva solo lo que cambia aquí y se mezcla encima, clave por clave. Por ejemplo, para usar OTRO
Exportador (una copia en desarrollo) en vez del instalado con el Componedor:

```json
{"exportador": {"comando": "C:/ERCO/CDE_Extractor/.venv/Scripts/cde-exporter.exe"}}
```

## Configuración (`componedor.json`)

Un solo archivo en la raíz con todas las rutas, para generar siempre el mismo editor y
componer siempre con el mismo formato. Las rutas son relativas a la carpeta del archivo:

```json
{
  "version": 1,
  "formato": "formatos/A1_ERCO.json",
  "carpeta_simbolos": "simbolos",
  "margen_detalle_mm": 1,
  "editor": {"paquetes": "data/input", "salida": "editor", "notas": "notas",
             "firmas": "firmas", "proyecto": null},
  "componer": {"resultados": "resultados"},
  "exportador": {"trabajo": "data/cache_exportador", "margen_mm": 5},
  "ortofoto": {"ppp": 300, "calidad_jpeg": 85}
}
```

`formato`, `editor.paquetes`, `editor.salida` y `componer.resultados` son obligatorios;
`notas`, `firmas` y `proyecto` son opcionales (`null` = no se usa). `carpeta_simbolos`
(opcional) es la carpeta de la biblioteca de símbolos de convenciones (`indice.json` y
`biblioteca/<id>.pdf`), para el editor y para `componer`; sin ella, la del formato. Una clave mal
escrita o una ruta que no existe es error, y se listan todos los problemas juntos.

`margen_detalle_mm` (opcional, **1 mm**, de 0 a 50) es el **borde blanco que queda en la hoja
alrededor del dibujo de cada detalle**. El Exportador entrega cada página con 5 mm de margen
(`exportador.margen_mm`); al componer, la página se **recorta** a su dibujo más este margen
(sigue siendo vector, no hay que volver a exportar) y la ortofoto se corta igual. Lo que debe
caber en el área de dibujo, y lo que el editor marca en rojo si no cabe, es eso: el dibujo y el
margen. Cada detalle puede llevar el suyo («Margen (mm)» en el panel Selección; en el plano.json,
`margen_mm`). Con 0 mm el corte cae justo en el borde del dibujo (media línea del borde puede
quedar fuera).

La sección `exportador` es opcional: sin ella el editor funciona igual, pero sin «Cargar DXF».
`comando` es el comando del Exportador Vectorial (o una lista `[programa, argumentos…]`);
`trabajo`, la carpeta del trabajador (se crea); `margen_mm`, el margen de página con que se
exportará (por defecto 5 mm; en la hoja se recorta a `margen_detalle_mm`); `cache_previas_mb` (opcional), el tope de la caché de vistas previas
del trabajador (por defecto, el suyo: 500 MB); `paquetes` (opcional, `data/input/dxf`), dónde
publica «Exportar»; `para_borrar` (opcional, `_para_borrar`), adónde se mueven los paquetes viejos;
`anonimos_min_entidades` (opcional, 100), cuántas entidades visibles debe dibujar un bloque
anónimo `*U` para ofrecerlo en «Anónimos (opcionales)»; `estilo_impresion` (opcional,
`CTB_ERCO_V2.ctb`, la CTB oficial de ERCO; `null`: sin CTB), la tabla elegida al abrir el editor;
viene con el Exportador (`cde_exporter/cad/ctb/`) y el Componedor la toma de ahí sin configurar
nada; si falta, revisar-instalacion dice qué archivo falta y dónde ponerlo, y el editor no se abre;
`carpeta_ctb` (opcional), solo para usar tablas de otra carpeta; e `imprimir_transparencia`
(opcional, `true`; hoy `false`: no se dibujan los rellenos con transparencia del 80 % o más).
Ver [docs/servidor_editor.md](docs/servidor_editor.md) y
[docs/editor.md](docs/editor.md#estilo-de-impresión-ctb-y-transparencia).

La sección `ortofoto` es opcional (sin ella, los mismos valores): `ppp` (de 72 a 1200) es la
resolución con que va la ortofoto en el PDF, en píxeles por pulgada de papel, y `calidad_jpeg`
(de 1 a 100), su calidad. `componer --config` (y `Componer.bat`) las usa; sin `--config`, 300 y
85; `cuadricula_intervalo_m` (50) es el intervalo por defecto de la cuadrícula de
coordenadas. Al componer con la ortofoto original, `componer` deja una **copia reducida** en
`<nombre del plano>_ortofoto/`, al lado del plano.json, para poder volver a componerlo sin el
original (ver [docs/formato_plano.md](docs/formato_plano.md#ortofoto-de-fondo-versión-4)).

La sección `sharepoint` guarda la app registrada en Microsoft Entra: `cliente_id` y `tenant_id`
(los GUID de la app y del inquilino), `permisos` (opcional; por defecto `Sites.ReadWrite.All` y
`User.Read`, delegados de Microsoft Graph) y, opcionales, `carpeta_datos` (`01_Project_Data`) y
`carpeta_entregables` (`02_Entregables`), los nombres con que «Guardar ▸ SharePoint» propone la carpeta. No lleva secretos: cada persona inicia sesión con su
cuenta y los tokens quedan en `%LOCALAPPDATA%\Componedor\graph_cache.json`, fuera del repositorio.
Se prueba con `probar-graph` (ver «Comandos»).

## Comandos

Todos se ejecutan como `python -m componedor.cli <comando> ...`. Las medidas van en mm de
papel (origen en la esquina inferior izquierda de la hoja, Y hacia arriba).

| Comando | Qué hace |
|---|---|
| `hoja-vacia` | Hoja A1 vacía, horizontal o vertical. |
| `hoja-formato` | Hoja del formato: rótulo (plantilla) o marco propio, y guías de zonas. |
| `colocar` | Coloca un detalle PDF sin escalar: por posición, centrado o anclando un punto CAD. |
| `referencia` | Compone un detalle de medidas conocidas, mide el PDF y escribe un informe PASA/FALLA. |
| `leer-manifiesto` | Lee un manifiesto del exportador, valida su estructura y muestra un resumen. |
| `paquetes` | Localiza los paquetes del exportador en una carpeta y dice si están completos; con `--verificar`, agrega integridad (bytes, SHA-256, que abra, una página) y coherencia (geometría del manifiesto contra el PDF, escala física garantizada). |
| `verificar-paquete` | Muestra todas las comprobaciones de integridad y coherencia de un paquete y «RESULTADO: PASA / FALLA». |
| `inventario` | Lista los detalles de una carpeta: aceptados o rechazados (con motivos), tamaños, si caben en la zona y escala sugerida. |
| `componer` | Compone un plano con varios detalles a partir de un `plano.json` (o, con el índice `<proyecto>.hojas.json`, todas las hojas en un PDF): detalles, textos del rótulo, etiquetas «ESC: 1:N» y rosa de los vientos (ver [docs/formato_plano.md](docs/formato_plano.md)). Con `--config componedor.json`, usa ese formato y deja el PDF en `resultados/`; con `--codigo-avisos`, termina con código 3 si hubo advertencias. |
| `leer-tabla` | Lee una tabla de Excel como la pondría en el plano: rango, tamaño, celdas y avisos. `--hoja`, `--rango`. |
| `tabla-pdf` | Dibuja una tabla de Excel en un PDF (`--ancho-mm`), igual que saldrá en el plano. |
| `probar-graph` | Inicia sesión en Microsoft con su cuenta y lista una carpeta de SharePoint (solo lectura). Recibe la URL copiada del navegador; `--config componedor.json` (la sección `sharepoint`). |
| `diagnostico-sharepoint` | Solo lectura en SharePoint: baja los archivos más pequeños de una carpeta (`--max`, 3) a la caché de este equipo y dice si el quickXor que calcula el Componedor coincide con el de Graph (sin mostrar los valores). Si no coincide, ese archivo se reconoce por tamaño y cTag. |
| `convertir-rosa` | Convierte el DXF de la rosa de 8 puntas en la geometría que usa el plano (`--salida formatos/rosa_8_puntas.json`): enderezada, centrada, con las letras como contornos de la Bodoni (`--fuente`). Se hace una vez; el DXF no va a git. |
| `revisar-instalacion` | Dice qué le falta a este equipo para abrir el editor y componer (solo lee). Lo usa `Abrir editor.bat`. |
| `editor` | Genera `editor.html`, un editor visual de planos de un solo archivo (arrastrar detalles y la rosa, y guardar el plano.json). Con `--config componedor.json` toma todas las rutas del archivo. Ver [docs/editor.md](docs/editor.md). |
| `servidor` | Abre ese `editor.html` desde un servidor local (solo `127.0.0.1`, con token) que habilita «Cargar DXF» con el trabajador del exportador (`cde-exporter worker`). Solo `--config componedor.json`; `--no-abrir`, `--puerto`, `--inactividad-min`. Lo usa `Abrir editor.bat`. Ver [docs/servidor_editor.md](docs/servidor_editor.md). |
| `preparar-editor` | Deja por separado los datos e imágenes que el editor lleva incrustados (`editor_datos.json`, `plantilla.png`, `plantilla.svg`, `rosa.png`, miniaturas y símbolos), para revisarlos (ver [docs/formato_editor_datos.md](docs/formato_editor_datos.md)). |
| `crear-plantilla-v3` | Crea `plantillas/rotulo_A1_ERCO_v3.pdf` desde la v2 (que no se toca): sin la fila DISEÑADOR \| REVISOR y con el logo centrado. Ver «Rótulo (plantilla)». |
| `detectar-elementos` | Mide los elementos fijos de la plantilla dentro del área de dibujo (la rosa de los vientos) y genera un PDF de verificación. |
| `extraer-simbolos` | Arma la biblioteca de símbolos de CONVENCIONES (vector, versión 2) desde la leyenda de un plano real: un PDF por símbolo en `simbolos/biblioteca/<id>.pdf` (no se versionan) e `indice.json`. |
| `recortar-simbolo` | Recorta una región de un DXF (`--ventana XMIN YMIN XMAX YMAX`, en coordenadas CAD) con el Exportador Vectorial y la guarda como símbolo de convenciones: literal, como una captura (vector, recto, con su texto como trazos), a la escala exacta que llena la casilla. Si trae texto, avisa la altura de la letra más pequeña en mm de papel («probablemente ilegible» por debajo de 0,8 mm), sin bloquear; `--excluir-capas` (opcional) quita capas. Rechaza imágenes, máscara, entidades sin recortar, escala no garantizada y región vacía. Un `--id` que ya existe da error; con `--reemplazar`, el viejo se MUEVE a `_para_borrar/simbolos_<fecha>/`. Usa `--config componedor.json` (biblioteca, Exportador, CTB); `--indice` para probar en otra carpeta. |
| `migrar-simbolos` | Pasa la biblioteca versión 1 (`convenciones_erco.pdf`, una página por símbolo) a la versión 2 sin cambiar ningún dibujo, y MUEVE el PDF viejo a `_para_borrar/simbolos_v1_<fecha>/`. `--config componedor.json` o `--indice`. |

Ejemplos rápidos (uno por comando):

```powershell
python -m componedor.cli hoja-vacia --orientacion horizontal --salida resultados/a1_horizontal.pdf
python -m componedor.cli hoja-formato --formato formatos/A1_ERCO.json --salida resultados/a1_erco.pdf --guias
python -m componedor.cli colocar --formato formatos/A1_ERCO.json --detalle data/input/detalle.pdf --salida resultados/a1_detalle.pdf --centrar
python -m componedor.cli referencia --formato formatos/A1_ERCO.json --salida resultados/referencia_A1.pdf
python -m componedor.cli leer-manifiesto data/input/detalle.manifest.json
python -m componedor.cli paquetes data/input --recursivo --verificar
python -m componedor.cli verificar-paquete data/input/detalle.manifest.json
python -m componedor.cli inventario data/input --formato formatos/A1_ERCO.json
python -m componedor.cli componer planos/mi_plano.json --config componedor.json --sobrescribir
python -m componedor.cli componer planos/mi_plano.json --salida resultados/mi_plano.pdf
python -m componedor.cli editor --config componedor.json --sobrescribir
python -m componedor.cli editor data/input --formato formatos/A1_ERCO.json --salida editor
python -m componedor.cli preparar-editor data/input --formato formatos/A1_ERCO.json --salida resultados/datos_editor
python -m componedor.cli detectar-elementos --formato formatos/A1_ERCO.json --salida resultados/elementos_plantilla.pdf
python -m componedor.cli extraer-simbolos "C:\...\plano_con_leyenda.pdf" --formato formatos/A1_ERCO.json
python -m componedor.cli migrar-simbolos --config componedor.json
python -m componedor.cli recortar-simbolo data/input/bloques/VIA_SINTETICA.dxf --ventana 1000.0 2000.0 1035.5 2007.8 --id paneles_fila --descripcion "PANELES SOLARES" --config componedor.json --indice data/pruebas/simbolos_recorte/indice.json
python -m componedor.cli convertir-rosa data/input/ROSA_VIENTOS.dxf --salida formatos/rosa_8_puntas.json --sobrescribir
```

El contrato del paquete del exportador (PDF + TXT + manifiesto) está en
[docs/contrato_paquete.md](docs/contrato_paquete.md).

## Uso detallado

Crear una hoja A1 vacía (horizontal 841 x 594 mm o vertical 594 x 841 mm):

```powershell
python -m componedor.cli hoja-vacia --orientacion horizontal --salida resultados/a1_horizontal.pdf
```

Crear una hoja con el marco del formato A1 ERCO (y, con `--guias`, las zonas como
líneas discontinuas con su nombre). Al final imprime una tabla con cada zona y su tamaño en mm:

```powershell
python -m componedor.cli hoja-formato --formato formatos/A1_ERCO.json --salida resultados/a1_erco.pdf --guias
```

Colocar un detalle PDF del exportador (ya viene a escala física, se coloca **sin escalar**:
1 mm del detalle = 1 mm en la hoja) en una zona, en una posición dada (esquina inferior
izquierda del detalle, en mm de papel) o centrado:

```powershell
python -m componedor.cli colocar --formato formatos/A1_ERCO.json --detalle data/input/detalle.pdf --salida resultados/a1_detalle.pdf --posicion 100 200
python -m componedor.cli colocar --formato formatos/A1_ERCO.json --detalle data/input/detalle.pdf --salida resultados/a1_detalle.pdf --centrar --zona area_dibujo --guias
```

El detalle entra como vector (Form XObject). Se usa su tamaño visible (CropBox y /Rotate).
Si no cabe en la zona, el programa explica cuánto se pasa y no crea el archivo.

Con el manifiesto del exportador se puede anclar un punto CAD a un punto del papel (por
ejemplo, que una esquina o un eje del dibujo caiga en una coordenada exacta de la hoja):

```powershell
python -m componedor.cli colocar --formato formatos/A1_ERCO.json --detalle data/input/perfil_sintetico.pdf --manifiesto data/input/perfil_sintetico.manifest.json --salida resultados/a1_ancla.pdf --ancla-cad 1000000.00 2000000.00 --ancla-papel 40 300
```

`--ancla-cad X Y` (unidades del dibujo) y `--ancla-papel X Y` (mm de papel) van juntos,
requieren `--manifiesto` y no se combinan con `--posicion` ni `--centrar`. Con
`--manifiesto` (en cualquier modo) el paquete debe estar completo, íntegro y coherente
(incluida la escala física garantizada) y `--detalle` debe ser el PDF que indica el
manifiesto; si no, no se coloca y se listan los problemas. Se imprime además el rectángulo
que ocupa el dibujo en el papel.

En todos los subcomandos, si el archivo de salida ya existe el programa se niega a
reemplazarlo; para reemplazarlo, agregue `--sobrescribir`.

### Rótulo (plantilla)

Si el formato tiene la clave `"plantilla"`, `hoja-formato` y `colocar` ponen ese PDF del
rótulo (impreso desde AutoCAD a 1:1) como fondo de la hoja, en (0, 0), sin escalar; los
detalles van encima. Se acepta una diferencia de tamaño de hasta ±0,5 mm (AutoCAD redondea
a puntos enteros) y se comprueba que el marco del rótulo coincide con el marco del formato
(±0,5 mm). Con plantilla no se dibuja el marco propio (el rótulo trae el oficial).
Para generar la hoja sin rótulo agregue `--sin-plantilla`.

El PDF del rótulo (`plantillas/*.pdf`) es material de ERCO y no se versiona.

**Plantilla v3** (la que usa hoy `formatos/A1_ERCO.json`): es la v2 sin la fila
«DISEÑADOR | REVISOR» (encima del logo; queda vacía) y con el logo de ERCO centrado en la
columna del rótulo. Como `plantillas/` no va a git, se genera en cada equipo desde la v2, que
**no se modifica**:

```powershell
python -m componedor.cli crear-plantilla-v3
# = --origen plantillas/rotulo_A1_ERCO_v2.pdf --salida plantillas/rotulo_A1_ERCO_v3.pdf
```

Borra (no tapa con blanco) los trazos que caen completos dentro de esa fila (las letras y la
línea vertical) y sus dos anotaciones invisibles, y reinserta la misma imagen del logo (sin
recomprimirla) corrida en X. Se verifica sola: la v2 conserva su MD5, fuera de la fila y del
logo la hoja se ve igual píxel a píxel y el logo queda centrado ±0,1 mm; si algo falla, no
escribe nada. Para reemplazar una v3 existente, `--sobrescribir`.

### Validación con geometría de referencia

`referencia` genera en memoria un detalle sintético a 1:50 (cuadrado de 5 x 5 m, rectángulo
de 5 x 2 m, diagonal, texto «REFERENCIA 1:50» y una marca de orientación), lo ancla en la
hoja (esquina inferior izquierda del cuadrado en (100, 100) mm), guarda el PDF y lo mide:
hoja, marco, plantilla, tamaños y posiciones (±0,1 mm), escala medida (1:50, diferencia
relativa < 0,0005), orientación, que no haya imágenes nuevas y que el texto siga siendo
texto. Escribe un TXT con el mismo nombre del PDF y termina con código 0 si todo pasa y 1
si algo falla.

```powershell
python -m componedor.cli referencia --formato formatos/A1_ERCO.json --salida resultados/referencia_A1.pdf
python -m componedor.cli referencia --formato formatos/A1_ERCO.json --salida resultados/referencia_A1.pdf --sin-plantilla --sobrescribir
python -m componedor.cli referencia --formato formatos/A1_ERCO.json --salida resultados/referencia_A1.pdf --detalle data/input/detalle.pdf --manifiesto data/input/detalle.manifest.json --sobrescribir
```

Si el PDF de la plantilla no existe, avisa y sigue sin ella. Con `--detalle` y
`--manifiesto` agrega la sección «detalle real»: coloca ese detalle centrado en una hoja
limpia y compara los límites del dibujo con `page_bounds_mm` (±0,2 mm) y el tamaño de
página con `page_size_mm` (±0,1 mm).

### Paquetes del exportador

Cada detalle llega como paquete: `<prefijo>.pdf`, `<prefijo>.txt` y
`<prefijo>.manifest.json`. Flujo: localizar → integridad → coherencia → importar →
inventario (ver [docs/contrato_paquete.md](docs/contrato_paquete.md)).

```powershell
# Leer un manifiesto y validar su estructura (resumen o lista de problemas):
python -m componedor.cli leer-manifiesto data/input/detalle.manifest.json

# Localizar los paquetes de una carpeta; con --verificar, integridad y coherencia:
python -m componedor.cli paquetes data/input --verificar

# Todas las comprobaciones de un paquete, con esperado / medido / tolerancia:
python -m componedor.cli verificar-paquete data/input/detalle.manifest.json

# Inventario: aceptados / rechazados, si caben en el área de dibujo y escala sugerida:
python -m componedor.cli inventario data/input --recursivo --formato formatos/A1_ERCO.json
```

Un paquete solo se acepta si está completo, íntegro (bytes y SHA-256 del PDF), coherente
(geometría del manifiesto contra el PDF) y con la escala física garantizada. Si no, los
motivos salen con su categoría: `[manifiesto]`, `[archivos]`, `[integridad]`,
`[coherencia]` o `[escala]`. `inventario` termina con código 1 solo si hay rechazados; que
un detalle no quepa en la zona es una nota, no un rechazo.

### Varios detalles en un plano (`componer`)

Un `plano.json` lista los detalles (por su manifiesto) y dónde va cada uno: `posicion_mm`
(esquina inferior izquierda de la página del detalle, mm de papel) o `centrar: true`. Las
rutas son relativas a la carpeta del plano.json. Formato completo y reglas en
[docs/formato_plano.md](docs/formato_plano.md).

```powershell
python -m componedor.cli componer planos/mi_plano.json --config componedor.json --sobrescribir
python -m componedor.cli componer planos/mi_plano.json --salida resultados/mi_plano.pdf --sobrescribir
```

Con `--config` se usa el formato de `componedor.json` aunque el plano indique otro (lo avisa) y el
PDF va a `<resultados>/<nombre del plano>.pdf`; no se combina con `--salida`. Las demás rutas del
plano (paquetes, notas) siguen siendo relativas al plano.json, esté donde esté. Es lo que hace
`Componer.bat`.

Cada detalle pasa por el importador; si alguno se rechaza, no se genera el PDF. Cada
página debe quedar dentro del área de dibujo (el rótulo es inamovible). Los traslapes entre
detalles son advertencias. El PDF se verifica antes de entregarlo (posición de cada dibujo
±0,1 mm, rótulo intacto, sin imágenes nuevas, rosa y textos en su sitio ±0,1 mm).

**Rótulo y rosa (plano.json versión 2)**: la sección `rotulo` del plano trae los textos
(título, revisiones, firmas, No. PLANO, HOJA/DE, coordenadas…), las **notas** (archivos .txt
con una nota por línea y viñetas con «- », más notas adicionales; numeradas solas, con
sangría francesa) y las
**convenciones** (símbolos copiados como vector de la biblioteca `simbolos/`, que se arma una
vez con `extraer-simbolos`, más su descripción; o muestras de **línea** —color, grosor, continua
o discontinua— y de **relleno** —color y opacidad— que se dibujan como vector) y, en la celda FIRMA, texto o una **imagen**
(`{"imagen": "<persona>"}` → `firmas/<persona>/firma.png`, una carpeta por persona, fuera de
git, con transparencia); ESCALA (`1:1.000` o
`INDICADAS`) y REV. (la última letra de las revisiones) se calculan solos. Los textos se
escriben en Arial embebida, centrados en su celda; si uno no cabe, error claro con el campo,
el texto y las medidas (nunca se recorta). Cada detalle lleva su etiqueta «ESC: 1:N». La
rosa de los vientos se puede mover u ocultar con `rosa_vientos`. La versión 1 sigue valiendo.

### Editor visual de planos (`editor`)

La forma recomendada de armar un plano: doble clic en `Abrir editor.bat`, arrastre los
detalles dentro del área de dibujo (el rótulo está bloqueado), guarde el `plano.json` en
`editor\` o `planos\` y arrástrelo sobre `Componer.bat`. Lo mismo desde la consola:

```powershell
python -m componedor.cli editor --config componedor.json --sobrescribir
# ... abrir editor/editor.html, armar el plano y guardar editor/plano.json ...
python -m componedor.cli componer editor/plano.json --config componedor.json --sobrescribir
```

Sin `componedor.json`, las rutas se dan a mano (no se mezclan con `--config`):
`editor data/input --formato formatos/A1_ERCO.json --salida editor --notas notas
--proyecto proyecto.json`.

`editor.html` es un solo archivo (sin servidor, sin internet, sin librerías externas). Muestra
en vivo las mismas advertencias que `componer`. Con los paquetes nuevos del exportador (sin
fondo blanco) las miniaturas son transparentes y se ve lo mismo que saldrá en el PDF; la
**Vista limpia** (botón o tecla V) oculta las ayudas de edición. La rosa de la hoja es la de
cada detalle («Rosa de este detalle») o una suelta (panel «Rosas de 8 puntas»); la rosa de la
plantilla ya no se edita: un plano u hoja nuevos la llevan oculta (`"rosa_vientos": {"visible":
false}`) y un plano guardado conserva la suya, fija. El panel **Rótulo** tiene formularios para los campos del rótulo (título, No. PLANO,
HOJA/DE, coordenadas…), las **revisiones** y las **firmas** (texto o una
persona de la lista de `firmas/` o nueva; «Cargar firma…» recorta y limpia una imagen de la
firma solo en el navegador y la guarda como `firmas/<persona>/firma.png`, sin incrustarla
nunca), con calendario para las fechas (`dd/mm/aa`), ESCALA y REV.
calculadas y validación en vivo con los mismos textos que `componer`. Cada texto del rótulo
(título, revisiones, firmas, notas y descripciones de convenciones) se **mide** como en
`componer`: si se reducirá, aviso ámbar «se escribió a X mm» junto al campo; si no cabe ni a la
altura mínima, error rojo con el mismo texto de `componer` (el editor ayuda; `componer` vuelve a
validar todo). `--proyecto` prellena un
plano nuevo con los datos que se repiten ([docs/formato_proyecto.md](docs/formato_proyecto.md)).
El panel **Notas** muestra el catálogo de notas típicas por tema con casillas, la lista de
notas del plano (numerada en vivo, con subir/bajar/quitar y texto editable) y notas a mano con
viñetas, y «Cargar notas de un archivo» (un `.txt` de cualquier carpeta o de SharePoint); se
guardan copiadas en `rotulo.notas.adicionales`.
Abrir y guardar un plano sin tocar nada deja el plano.json idéntico; al editar, solo cambia lo
editado. El panel **Convenciones** muestra los símbolos del índice como miniaturas con
casillas, y la lista del plano con la casilla de la leyenda de cada uno (columna y fila, en
vivo), subir/bajar/quitar y descripción editable (tope de 24), y los botones **+ Línea** y
**+ Relleno** para muestras con su color, grosor, trazo u opacidad. **Sacar convención de la hoja**
(arriba del panel) guarda como símbolo nuevo lo que se ve en un rectángulo de la hoja: cursor en cruz,
se arrastra el rectángulo (con su medida en mm; Esc cancela) y sale una vista previa con avisos (trazos
y palabras cortados por el borde, ortofoto omitida, letra pequeña), el id y la descripción. Se guarda
literal y en vector; un bloque sin exportar o una imagen dentro del rectángulo no se aceptan. Para
probar sin tocar `simbolos/`, abrir el editor con la variable `COMPONEDOR_SIMBOLOS_PRUEBA` apuntando a
otra carpeta (la primera vez copia la biblioteca real). Nada de `firmas/` se
incrusta: los nombres y la matrícula (`firmas/<persona>/matricula.txt`) los da el servidor local.
Con la casilla **Vista previa del rótulo**, el lienzo dibuja en su sitio los textos del rótulo,
las notas numeradas, los símbolos de convenciones, las etiquetas «ESC: 1:N» y la caja de cada
firma en imagen, con las mismas posiciones y alturas que `componer`. Un campo que no cabe no se
dibuja y su celda queda en rojo; una etiqueta «ESC» que no cabe se avisa en vivo. La plantilla
de fondo va en vector (nítida al acercar).
Guía completa en [docs/editor.md](docs/editor.md).
Si Node está instalado, `pytest` prueba también la lógica del editor (JavaScript).

**«Cargar DXF»** (etapa 1, con `Abrir editor.bat`): el servidor abre el cuadro de Windows para
elegir un DXF, el trabajador del Exportador Vectorial lo lee una sola vez y el editor muestra
una **carpeta** con sus bloques: tamaño real en m, unidades, **escala sugerida** (la primera de
la lista estándar con la que la página cabe en el área de dibujo) y notas (caja aproximada,
sólidos 3D, capas ocultas, unidades sin verificar). Requiere un `cde-exporter` con la orden
`worker`; si el instalado no la tiene, el editor lo dice. Detalles y seguridad en
[docs/servidor_editor.md](docs/servidor_editor.md).

**Bloques en la hoja** (etapa 2): «Agregar al plano» pone un bloque como **caja exacta** (la
página que tendrá al exportarlo a 1:N) con la **vista previa PNG** del trabajador encima, en su
lugar exacto. La escala se cambia con el selector, las teclas **+ / −** o el tirador de la
esquina, y el centro no se mueve; si no cabe, queda en rojo. Un plano con bloques sin exportar se
guarda como **versión 3** ([docs/formato_plano.md](docs/formato_plano.md)); `componer` dice qué
falta por exportar.

**Exportar** (etapa 3): «Exportar bloques del plano» publica un paquete por bloque en
`data/input/dxf/<DXF>/`, uno a la vez, con barra de avance, Cancelar y «Detener a la fuerza».
Cada paquete se verifica (`importar_paquete` y que sea el pedido) y el bloque pasa a ser un
detalle normal, puesto por el centro CAD. Lo ya publicado se reutiliza; los paquetes viejos que
se reemplazan se mueven a `_para_borrar/`. Desde F3, «Exportar bloques del plano» y los «Volver a exportar…» van
dentro de **«Avanzado»** (plegado al abrir el editor): lo normal es «Componer PDF», que exporta lo pendiente.
«Volver a exportar» sirve para aplicar otro estilo de impresión a lo ya exportado. «Exportar todas las hojas» sigue
a la vista. La lista de «Detalles disponibles» va sin miniaturas (nombre y datos).

**Varias hojas en un proyecto** (plano versión 8, como layouts de un DWG): una pestaña por hoja
bajo la barra del editor; se cambia de hoja al instante, sin guardar ni preguntar. «+» crea la
hoja siguiente con el mismo rótulo (sin título); doble clic renombra; ◀ ▶ mueven; Duplicar y
Borrar. Hoja, De y No. PLANO salen solos de la posición (…-PL-001 → …-PL-002). **Guardar plano**
escribe un solo archivo con todas las hojas, y arrastrarlo a `Componer.bat` da
`resultados/<archivo>.pdf` con todas las planchas. Un plano viejo se abre como una hoja y al
guardar se propone `<nombre>_proyecto.json`. **«Exportar todas las hojas»** exporta los
borradores de todas las hojas de una vez (una barra con Cancelar; si uno falla, sigue y da la lista
al final). Con el servidor, una **copia automática** cada minuto (`editor/<proyecto>.autoguardado.json`)
que se ofrece recuperar si el editor se cerró sin guardar y se borra al guardar. Ver
[docs/editor.md](docs/editor.md).
**Componer el proyecto**: arrastre el índice `<proyecto>.hojas.json` a `Componer.bat` y sale UN PDF
con todas las hojas, una por página, en orden: `resultados/<proyecto>_proyecto.pdf`. Si una hoja
falla no sale nada, y el mensaje dice todas las que fallaron. Ver
[docs/formato_plano.md](docs/formato_plano.md#componer-el-proyecto-entero).

**Mostrar escala**: en el panel Selección, cada detalle tiene el casillero «Mostrar escala»; desmarcado, no se escribe su «ESC: 1:N» (ni en el editor ni en el PDF), para los dibujos que ya traen su escala escrita. Una zona con su «ESC 1:N» leído, exportada a esa escala, empieza desmarcada.

**Ventana de un detalle (pan y giro)**: en el panel Selección, «Giro (°)» con decimales y la manija
redonda (Shift: de 5 en 5°) giran el dibujo dentro de un recuadro fijo; Ctrl + arrastrar mueve el dibujo
dentro (pan); «Otra ventana de este detalle» usa el mismo paquete otra vez (en el PDF va una sola vez). El
título y el «ESC» siguen horizontales. Con «Usar ortofoto», la foto y la cuadrícula giran con el dibujo y se
recortan al recuadro (las etiquetas de coordenadas, horizontales, por fuera). Un proyecto con ventanas se guarda como versión 10. Ver
[docs/editor.md](docs/editor.md).

Un bloque de «Agregar bloque» también se puede girar **antes de exportar** (Giro, manija, Ctrl + arrastrar,
«Ajustar recuadro» con 8 tiradores, «Rosa de este detalle»); «0°» o «Quitar ventana» lo vuelven pendiente
normal. Al exportar se exporta la región recta del dibujo que cubre el recuadro con ese giro. Mientras hay un
pendiente girado el proyecto se guarda como versión 11 (al exportarlo vuelve a la 10). Las teclas + y − cambian
la escala con el recuadro fijo.

**Deshacer y rehacer**: Ctrl+Z deshace lo último que cambió el plano (mover, escala, giro, recuadro, rótulo,
tablas, hojas, quitar…); Ctrl+Y o Ctrl+Shift+Z lo rehace. Guarda hasta 100 pasos; lo que no es del plano
(zoom, selección, paneles) no cuenta. Dentro de un campo de texto, Ctrl+Z deshace lo escrito en el campo. Lo
que ya está en disco no se deshace: deshacer un «Exportar» devuelve el bloque a pendiente y su paquete queda
publicado; si al volver a exportar un paquete viejo pasa a `_para_borrar`, no se puede deshacer más atrás de
ese momento (el editor lo dice). Abrir otro plano empieza el historial de cero.

**Agregar tabla** (con `Abrir editor.bat`): una tabla de Excel de `carpeta_tablas` (`data/input/tablas`,
sin los `000_`), con vista previa, otra hoja u otro rango (arrastrando sobre la hoja con sus letras y
números, o escribiéndolo; «Cambiar rango…» después); en la hoja se mueve y se agranda o achica
(el alto sigue la proporción del Excel). En el PDF es vector, con Arial Narrow. Un plano con tablas se
guarda como versión 9. Ver [docs/editor.md](docs/editor.md). Comandos de revisión: `leer-tabla` y
`tabla-pdf`.

**Agregar bloque** (con `Abrir editor.bat`): un DXF por bloque, de `carpeta_bloques`
(componedor.json), completo en la hoja y con la escala leída del dibujo; «Ajustar recuadro» deja ver
más o menos del dibujo sin cambiar la escala, también hacia afuera hasta el borde del área de dibujo (con
ortofoto, ahí se ve la foto) (ver [docs/editor.md](docs/editor.md)). Con `"modelspace": false` no se muestran «Cargar DXF» ni la
lista de bloques.

**Planos con zonas del Model Space** (flujo viejo): se abren y se exportan con «Cargar ese DXF…»; el cuadro
para dibujar zonas nuevas se retiró. Ver [docs/servidor_editor.md](docs/servidor_editor.md).

### Elementos fijos de la plantilla y datos del editor

El rótulo v2 trae un elemento dentro del área de dibujo: la rosa de los vientos. Se declara
en `elementos_plantilla` del formato (rectángulo en mm de papel, medido con
`detectar-elementos`, nunca inventado) y `componer` advierte si un detalle la tapa con su
página (ADVERTENCIA FUERTE) o si su dibujo se monta encima (ADVERTENCIA MUY FUERTE), con la
rosa en su posición final. No es error.

`preparar-editor` deja en una carpeta los datos y las imágenes que el editor HTML lleva
incrustados (el comando `editor` ya no los deja junto a `editor.html`): zonas (solo el área de dibujo es editable), elementos fijos, detalles aceptados
con miniatura y rechazados con sus motivos. Estructura en
[docs/formato_editor_datos.md](docs/formato_editor_datos.md).

## Formatos

`formatos/A1_ERCO.json` define la hoja, el marco y las zonas (área de dibujo, rótulo,
localización, notas, convenciones, cajetín) como `[xmin, ymin, xmax, ymax]` en mm, con
origen en la esquina inferior izquierda de la hoja horizontal, además de los grosores de
línea (marco 0,5 mm, guías 0,13 mm) y, opcionalmente:

- `"plantilla"`: ruta del PDF del rótulo, relativa a la carpeta del JSON
  (`"../plantillas/rotulo_A1_ERCO_v3.pdf"`, generada con `crear-plantilla-v3`);
- `"elementos_plantilla"`: elementos fijos medidos dentro del área de dibujo (la rosa);
- `"rosa_detalle"`: la geometría de las rosas de 8 puntas que se ponen en la hoja (proyecto versión 10,
  `"rosas"`), relativa a la carpeta del JSON (`"rosa_8_puntas.json"`, generada con `convertir-rosa`);
- `"rotulo"`: los campos de texto del rótulo (celda en mm, alineación, altura de texto,
  líneas, valor por defecto o calculado), las notas, la rejilla de convenciones con la ruta de
  la biblioteca de símbolos (`../simbolos/indice.json`), los `campos_retirados` (campos que
  el rótulo ya no tiene, hoy `disenador` y `revisor`: un plano viejo que los traiga se compone
  igual, se ignoran con un solo aviso), el recuadro de la imagen de localización (tipo
  `"imagen"`: `rect_mm`, `ppp` 300 y `campo_escala`) y la fuente
  (`C:/Windows/Fonts/arial.ttf`). Esquema versionado y validado: campos desconocidos, celdas
  fuera del rótulo o traslapadas son error.

La biblioteca de símbolos es **local de cada equipo**: ni `simbolos/indice.json` ni los PDF van a git.
En un equipo nuevo empieza vacía, y el índice se crea al guardar el primer símbolo. Un plano guarda
solo el id del símbolo: para componerlo en otro equipo, ese equipo debe tener el símbolo en su
biblioteca. `simbolos/indice.json` (versión 2) lista los símbolos de convenciones: id,
descripción por defecto, tipo (`vector`), tamaño, margen, trazos, opacidad, origen (de qué plano
y casilla salió) y fecha. `simbolos/biblioteca/<id>.pdf` (salen de planos de ERCO) trae cada
símbolo como vector, un PDF por símbolo. Se generan con `extraer-simbolos` o, uno
por uno desde una región de un DXF, con `recortar-simbolo` (origen `"clase": "dxf_zona"`: DXF, sha256,
ventana, escala, capas excluidas y CTB; es una foto del momento), o desde la hoja con «Sacar convención de
la hoja» del editor (origen `"clase": "hoja_region"`: plano, hoja y rectángulo en mm); una
biblioteca versión 1 (`convenciones_erco.pdf`) se sigue leyendo y se pasa a la 2 con
`migrar-simbolos`. Formato del índice: [docs/formato_plano.md](docs/formato_plano.md#biblioteca-de-símbolos-versión-2-subfase-9b).

Al cargarlo se valida la geometría y que la plantilla exista; la fuente se comprueba al
componer.

## Pruebas

```powershell
python -m pytest -q
```

Estado del proyecto: ver [docs/estado_proyecto.md](docs/estado_proyecto.md).
