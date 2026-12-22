# Instalar y usar el Componedor y el Exportador en otro PC

> **¿Sin Git ni cuenta de GitHub?** Use el ZIP con `Instalar.bat`: [instalar_zip.md](instalar_zip.md). Esta guía es
> para una copia de desarrollo (con Git).

Guía para dejar funcionando, en un PC con Windows, los dos programas:

- **Exportador Vectorial** (repositorio `CDE_Extractor`): lee el DXF y exporta cada bloque como
  paquete (PDF vectorial + TXT + manifiesto). Su orden `cde-exporter worker` es la que usa el
  editor.
- **Componedor** (repositorio `CDE_composer`): el editor de planos (en el navegador) y `componer`,
  que arma el plano A1 en PDF con el rótulo de ERCO.

Se trabaja siempre en la rama **`dev`** de cada repositorio (`main` está protegido). Tiempo
aproximado: 20 minutos.

Para quien no programa hay una versión corta, como lista para ir marcando:
[instalar_paso_a_paso.md](instalar_paso_a_paso.md). Esta guía larga trae los detalles y la tabla
«Si algo falla» (punto 8).

## 1. Lo que hace falta en el PC

| Programa | Para qué | Cómo comprobarlo (PowerShell) |
|---|---|---|
| **Python 3.12** (64 bits) | Los dos programas | `py -3.12 --version` → `Python 3.12.x` |
| **Git** | Bajar los repositorios | `git --version` |
| **Microsoft Edge** (o Chrome) | El editor | Viene con Windows |
| Node.js LTS (opcional) | Solo para las pruebas del editor (`pytest` salta esas pruebas si no está) | `node --version` |

Al instalar Python desde python.org, marque **«Add python.exe to PATH»**. El lanzador `py` queda
instalado con él.

## 2. Bajar los dos repositorios en la misma carpeta

En PowerShell (la carpeta `C:\ERCO` es un ejemplo; puede ser otra, pero que no esté dentro de
OneDrive para que los DXF grandes no se sincronicen):

```powershell
mkdir C:\ERCO
cd C:\ERCO
git clone https://github.com/IngenieriaERCO/CDE_Extractor.git
git clone https://github.com/IngenieriaERCO/CDE_composer.git
cd C:\ERCO\CDE_Extractor; git checkout dev; git branch --show-current   # debe decir: dev
cd C:\ERCO\CDE_composer;  git checkout dev; git branch --show-current   # debe decir: dev
```

Queda así:

```
C:\ERCO\
  CDE_Extractor\     ← el Exportador Vectorial
  CDE_composer\      ← el Componedor
```

Para traer cambios más adelante: `git pull` en cada carpeta, siempre en `dev`. No hacer
`git push` a `main`.

## 3. Instalar el Exportador (`CDE_Extractor`)

```powershell
cd C:\ERCO\CDE_Extractor
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

`pip install -e` lo instala «en modo editable»: el programa se ejecuta desde esta carpeta, así
que un `git pull` lo actualiza sin reinstalar (solo hay que reinstalar si cambian las
dependencias de `pyproject.toml`).

**El archivo `.env`** (configuración local del exportador; no va a git):

```powershell
copy .env.example .env
notepad .env
```

Lo que importa para el Componedor son las fuentes: `CDE_FONT_FALLBACK` (archivo de respaldo,
por defecto `arial.ttf`), `CDE_FONT_SUBSTITUTIONS` (JSON familia → archivo) y `CDE_FONT_FOLDER`
(carpeta de fuentes del proyecto). Los demás valores se pueden dejar como vienen. No escriba
contraseñas ni tokens en ese archivo.

**Comprobar** que tiene la orden del trabajador:

```powershell
.\.venv\Scripts\cde-exporter.exe worker --help
```

Debe mostrar `usage: cde-exporter worker [-h] [--work-dir WORK_DIR] [--preview-cache-mb …]`.
Si dice `invalid choice: 'worker'`, la copia no está en `dev` o está vieja: `git checkout dev`,
`git pull` y repetir el `pip install -e ".[dev]"`.

## 4. Instalar el Componedor (`CDE_composer`)

```powershell
cd C:\ERCO\CDE_composer
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Sus dependencias son PyMuPDF, rasterio y openpyxl (y pytest para las pruebas); `pip` las instala
todas con ese comando, y también el Exportador Vectorial, que baja de GitHub con Git en la versión fijada
(sin Git, desde el ZIP: [vendor/README.md](../vendor/README.md)). openpyxl lee las tablas de Excel (.xlsx). rasterio lee las ortofotos
GeoTIFF; trae GDAL y numpy ya compilados (unos 44 MB de descarga y 150 MB instalado), así que no
hay que instalar GDAL aparte.

**Archivos de ERCO que NO están en git** (son confidenciales o datos personales). Las carpetas sí
vienen, cada una con un `README.md` que dice qué va ahí. La plantilla del rótulo
(`plantillas\rotulo_A1_ERCO_v3.pdf`) sí viene en git. Copie los demás con estos nombres exactos:

| Copiar a | Qué es | Sin él |
|---|---|---|
| `simbolos\biblioteca\*.pdf` | La biblioteca de símbolos de convenciones, un PDF por símbolo, con su índice `simbolos\indice.json`. Es local de cada equipo (nada de ella va a git): en un equipo nuevo empieza vacía y el índice se crea al guardar el primer símbolo («Sacar convención de la hoja», o `recortar-simbolo`). Si le pasan la versión vieja, `simbolos\convenciones_erco.pdf`, cópiela ahí y corra `python -m componedor.cli migrar-simbolos --config componedor.json` | No se pueden poner símbolos en las convenciones (líneas y rellenos sí) |
| `firmas\<persona>\firma.png` | Una carpeta por persona con su firma. El nombre de la carpeta es el que sale en el rótulo | Las firmas no salen en imagen |
| `firmas\<persona>\matricula.txt` | La matrícula de esa persona, en una sola línea (UTF-8) | La matrícula se escribe a mano |
| `notas\…\*.txt` | El catálogo de notas típicas | El editor no ofrece notas típicas |
| `data\input\tablas\*.xlsx` | Las tablas de Excel para «Agregar tabla» (un .xlsx por tabla) | No hay tablas que poner |
| `data\input\bloques\*.dxf` | Los DXF para «Agregar bloque» (un DXF por bloque; se pueden ordenar en subcarpetas) | El cuadro de «Agregar bloque» abre vacío (se puede buscar el DXF en otra carpeta) |
| `data\input\ortofotos\*.tif` | Las ortofotos GeoTIFF de fondo (lugar sugerido: «Cargar ortofoto» las toma de cualquier carpeta) | No hay ortofoto de fondo ni cuadrícula con foto |
| `data\input\localizacion\*.png` o `*.jpg` | La imagen de localización del rótulo (lugar sugerido) | La casilla de localización queda vacía |

Las tablas se escriben con **Arial Narrow** (viene con Office: `C:\Windows\Fonts\ARIALN*.TTF`). Si el PC
no la tiene, `revisar-instalacion` lo avisa; se puede indicar otra en `componedor.json` (`tablas.fuentes`).

**Revisar qué falta** (solo lee; `Abrir editor.bat` lo hace solo antes de abrir):

```powershell
.\.venv\Scripts\python.exe -m componedor.cli revisar-instalacion --config componedor.json
```

**Comprobar** que todo está bien instalado (tarda unos minutos):

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Debe terminar con `… passed` (unas pocas pruebas pueden aparecer como «skipped»: son las que
usan Node, el exportador real o los archivos de ERCO que falten).

## 5. Conectar el Componedor con el Exportador

**Desde F4 (2026-12-16) no hace falta conectar nada**: el Exportador se instala dentro del `.venv` del
Componedor con el mismo comando del punto 4 y el Componedor lo lanza con su mismo Python (`python -P -m cde_exporter.cli`). `revisar-instalacion` muestra las dos versiones; si
falta el Exportador o no es la versión fijada en `pyproject.toml`, lo marca FALTA (el editor abre igual) y
da la orden que hay que correr. Pasa después de un `git pull` que cambie la versión: `git pull` no instala nada.
Lo de abajo sirve solo para usar OTRO Exportador (por ejemplo una copia en desarrollo, punto 3) con
`exportador.comando` en `componedor.local.json`.

El Componedor lanza ese otro exportador con `exportador.comando`. La tabla de impresión (CTB) oficial de
ERCO, **`CTB_ERCO_V2.ctb`**, viene **dentro del Exportador** (`cde_exporter\cad\ctb\`) y el Componedor
la toma de ahí: no hay que copiarla ni configurarla. En `componedor.json` (el de todos) viene
`cde-exporter` (en el PATH). El `cde-exporter.exe` del punto 3 queda en `.venv\Scripts` del
exportador, que normalmente no está en el PATH; por eso casi siempre hay que decir su ruta en
**`componedor.local.json`**: un archivo de ESTE PC, al lado de `componedor.json`, que **no va a git**
y se mezcla encima.

1. **Revise** (o abra el editor: `Abrir editor.bat` lo revisa primero):

   ```powershell
   .\.venv\Scripts\python.exe -m componedor.cli revisar-instalacion --config componedor.json
   ```

   Si la línea `Exportador` dice OK, ya está. Si dice AVISO, trae estos mismos pasos y, si encontró
   el exportador en una carpeta vecina, la línea exacta para copiar.
2. **Busque `cde-exporter.exe`**: está en la carpeta del exportador, en `.venv\Scripts\` (por
   ejemplo `C:\ERCO\CDE_Extractor\.venv\Scripts\cde-exporter.exe`). Si no está, instálelo (punto 3).
3. **Cree `componedor.local.json`** en la carpeta del Componedor (al lado de `componedor.json`), con
   la ruta del exportador. Escriba la ruta con `/` (en JSON, `\` se escribe `\\`):

   ```json
   {"exportador": {"comando": "C:/ERCO/CDE_Extractor/.venv/Scripts/cde-exporter.exe"}}
   ```

   No cambie `componedor.json`: es el de todos.
4. **Vuelva a revisar** (punto 1): `Exportador` y `Estilo de impresión` deben decir OK. Si
   `Estilo de impresión` dice FALTA, el mensaje dice qué archivo falta (`CTB_ERCO_V2.ctb`) y en qué
   carpeta debe estar: casi siempre basta con actualizar el Exportador (`git pull` en su carpeta, rama
   `dev`).

Otra forma, sin `componedor.local.json`: agregar `<carpeta del exportador>\.venv\Scripts` al PATH de
Windows (Configuración → Sistema → Acerca de → Configuración avanzada del sistema → Variables de
entorno → `Path` → Nuevo) y cerrar y abrir las ventanas. Las CTB igual van en `componedor.local.json`
si el exportador no está en `..\CDE_Extractor`.

Sin exportador el editor abre igual: solo faltan «Agregar bloque» y «Exportar».

## 6. Usar el editor

1. **Doble clic en `Abrir editor.bat`** (en `C:\ERCO\CDE_composer`). Genera el editor y abre Edge
   en `http://127.0.0.1:<puerto>/?t=…`. **Deje abierta la ventana negra**: es el servidor local;
   al cerrarla se apagan el servidor y el trabajador. Solo atiende a este PC (127.0.0.1).
2. **Agregar bloque**: abre el cuadro de Windows para elegir un DXF de `data\input\bloques` (un DXF por
   bloque). La primera vez el trabajador tarda en arrancar (hasta un minuto después de instalar o
   actualizar el exportador; luego unos 10 s). Muestra el dibujo completo y la escala que trae escrita.
3. **Poner en la hoja** lo deja como caja exacta con su vista previa. La escala se cambia
   con el selector, escribiéndola («1:3500»), con las teclas + y −, con el tirador de la esquina
   o con «Ajustar a la hoja».
4. **Exportar bloques del plano** crea los paquetes (uno por bloque, con barra de avance,
   Cancelar y «Detener a la fuerza»). Cada bloque exportado pasa a ser un detalle normal.
5. Llene el **rótulo**, las **notas** y las **convenciones** en el panel derecho y **Guardar
   plano** (guárdelo en `planos\` o en `editor\`).
6. **Componer**: arrastre el `plano.json` sobre **`Componer.bat`**. El PDF queda en
   `resultados\<nombre del plano>.pdf` y se abre solo.

Sin el exportador (o abriendo `editor\editor.html` con doble clic) el editor funciona igual
para colocar paquetes que ya existen; solo faltan «Agregar bloque», la ortofoto y las
listas de personas de `firmas\`.

Guías detalladas: `docs\editor.md`, `docs\servidor_editor.md`, `docs\formato_plano.md`.

## 7. Carpetas

Todas vienen en git con su `README.md` (qué va ahí), pero sin contenido: lo que se pone en ellas es
de ERCO o personal y nunca va a git. Las que llena el programa: `editor\` (`editor.html` y los planos
que guarde ahí), `resultados\` (los PDF), `data\cache_exportador\` (el trabajador y sus registros),
`data\input\dxf\<DXF>\` (lo que publica «Exportar») y `_para_borrar\` (lo que se reemplaza: se
**mueve** ahí, nunca se borra). Los DXF pueden estar en cualquier carpeta; no se copian.

## 8. Si algo falla

| Lo que se ve | Qué hacer |
|---|---|
| «El cde-exporter instalado no tiene la orden «worker»» | El exportador está viejo o no está en `dev`: en `CDE_Extractor`, `git checkout dev`, `git pull` y `pip install -e ".[dev]"` (punto 3). |
| «No se encontró el comando «cde-exporter»…» | El Componedor no encuentra el exportador: punto 5 (`componedor.local.json`). |
| «El trabajador del exportador no respondió en 60 s» | La primera vez después de instalar o actualizar puede tardar. Repita; si sigue, mire `data\cache_exportador\trabajador.log`. |
| «Agregar bloque» aparece desactivado | El editor se abrió sin servidor (doble clic en `editor.html`, o se cerró la ventana negra). Ábralo con `Abrir editor.bat`. |
| Un error con «Ver detalle» | El mensaje dice qué pasó; «Ver detalle» trae el texto técnico y la ruta del registro (`data\cache_exportador\trabajador.log`): cópielos para quien mantiene el Exportador. |
| `Abrir editor.bat` dice «Falta algo para abrir el editor» | La lista de arriba dice qué (líneas FALTA) y dónde ponerlo: casi siempre un archivo de ERCO del punto 4, como la plantilla del rótulo. |
| `Abrir editor.bat` dice «No se pudo generar el editor» | Lea el mensaje; si no es claro, corra `revisar-instalacion` (punto 4). |
| `pip install` falla con «Microsoft Visual C++ … required» | Instale Python 3.12 de 64 bits desde python.org (las dependencias traen versiones ya compiladas para esa versión). |
| Windows pregunta por el firewall al abrir el editor | Puede cancelar: el servidor solo escucha en 127.0.0.1 (este PC) y no necesita la red. |
