# Instalar el Componedor: paso a paso

> **¿Sin Git ni cuenta de GitHub?** Use el ZIP con `Instalar.bat`: [instalar_zip.md](instalar_zip.md). Esta guía es
> para una copia de desarrollo (con Git).

Para instalar el Componedor y el Exportador en un PC con Windows, sin saber programar. Vaya marcando
cada casilla. Tiempo: unos 30 minutos, más lo que tarden en bajar los archivos.

Los comandos se escriben en **PowerShell**: copie la línea, péguela (clic derecho) y oprima Enter.
Para abrir PowerShell en una carpeta: ábrala en el Explorador, clic derecho en un espacio vacío →
**«Abrir en Terminal»**.

Si algo sale distinto de lo que dice aquí, busque el mensaje en la tabla **«Si algo falla»**
(punto 8) de la guía larga, [instalacion_y_uso.md](instalacion_y_uso.md).

## 1. Antes de empezar

- [ ] **Acceso a GitHub.** La visibilidad del repositorio la decide el administrador de GitHub.
  - Si usted es el administrador del GitHub de ERCO: compruebe que puede iniciar sesión en
    <https://github.com> con su cuenta de ERCO.
  - Si no: pídale al administrador del GitHub de ERCO acceso a `IngenieriaERCO/CDE_composer` y
    `IngenieriaERCO/CDE_Extractor`, y acepte la invitación que le llega al correo.
- [ ] **Firmas, notas y símbolos**: nadie se los entrega. Las firmas y las notas las pone usted
  (paso 7). La biblioteca de símbolos viene vacía y se completará más adelante; mientras tanto, si la
  necesita, pídasela a la persona que mantiene el Componedor.
- [ ] **Bloques, tablas, ortofoto y localización**: están en las carpetas de SharePoint del
  proyecto (se copian en el paso 7).

## 2. Instalar Python y Git

- [ ] **Python 3.12**: bájelo de <https://www.python.org/downloads/> (versión 3.12, «Windows
  installer (64-bit)»). Al instalar, en la primera pantalla marque **«Add python.exe to PATH»**.
- [ ] **Git**: bájelo de <https://git-scm.com/download/win> e instálelo con las opciones que trae.
- [ ] Compruebe en PowerShell: `py -3.12 --version` debe decir `Python 3.12.…` y
  `git --version` debe decir `git version …`.

## 3. Bajar los dos programas en `C:\ERCO` (rama `dev`)

- [ ] En PowerShell, una línea a la vez:

  ```powershell
  mkdir C:\ERCO
  cd C:\ERCO
  git clone https://github.com/IngenieriaERCO/CDE_Extractor.git
  git clone https://github.com/IngenieriaERCO/CDE_composer.git
  cd C:\ERCO\CDE_Extractor; git checkout dev; git branch --show-current
  cd C:\ERCO\CDE_composer;  git checkout dev; git branch --show-current
  ```

  La primera vez, `git clone` abre una ventana para **iniciar sesión en GitHub**: entre con su
  cuenta de ERCO. Las dos últimas líneas deben decir **`dev`**.

## 4. Instalar el Exportador

- [ ] En PowerShell:

  ```powershell
  cd C:\ERCO\CDE_Extractor
  py -3.12 -m venv .venv
  .\.venv\Scripts\python.exe -m pip install --upgrade pip
  .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
  copy .env.example .env
  ```

  El archivo `.env` se deja como viene (no hay que cambiar nada).
- [ ] Compruebe: `.\.venv\Scripts\cde-exporter.exe worker --help` debe empezar con
  `usage: cde-exporter worker`.

## 5. Instalar el Componedor

- [ ] En PowerShell:

  ```powershell
  cd C:\ERCO\CDE_composer
  py -3.12 -m venv .venv
  .\.venv\Scripts\python.exe -m pip install --upgrade pip
  .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
  ```

  La última línea también baja de GitHub el Exportador que usa el Componedor (tarda unos minutos).

## 6. Conectar el Componedor con el Exportador

> **Desde F4 (2026-12-16)** el Exportador va dentro del Componedor: lo instala el
> paso 5. No hace falta el paso 4 ni este paso 6: `revisar-instalacion` debe decir
> `Exportador Vectorial 0.2.0 en este Python`. Lo de abajo es solo para usar otro Exportador.

- [ ] En `C:\ERCO\CDE_composer`, corra la revisión:

  ```powershell
  .\.venv\Scripts\python.exe -m componedor.cli revisar-instalacion --config componedor.json
  ```

- [ ] Si la línea **`Exportador`** dice **AVISO**, cree el archivo `componedor.local.json`:
  1. Abra el **Bloc de notas** y pegue la línea que trae el aviso. Con la instalación de este paso a
     paso es esta:

     ```json
     {"exportador": {"comando": "C:/ERCO/CDE_Extractor/.venv/Scripts/cde-exporter.exe"}}
     ```

  2. **Archivo → Guardar como**, en `C:\ERCO\CDE_composer`. En «Tipo» elija **«Todos los archivos»**
     y en «Nombre» escriba `componedor.local.json` (si no, queda como `.json.txt` y no sirve).
  3. No cambie `componedor.json`: es el de todos.
- [ ] Vuelva a correr la revisión: **`Exportador`** y **`Estilo de impresión`** deben decir **OK**.
  La línea del estilo debe nombrar **`CTB_ERCO_V2.ctb`**, la tabla de impresión oficial de ERCO. Viene
  dentro del Exportador: no hay que copiarla. Si dice **FALTA**, el mensaje dice qué archivo falta y
  en qué carpeta debe estar; casi siempre se arregla actualizando el Exportador (en
  `C:\ERCO\CDE_Extractor`, `git pull origin dev`; como se instaló con `-e` en el paso 4, no hay que
  reinstalarlo).

## 7. Poner sus archivos

Cada carpeta ya existe en `C:\ERCO\CDE_composer` y trae un `README.md` que dice qué va ahí.
**Nada de esto va a GitHub.**

- [ ] De SharePoint del proyecto:

  | Carpeta de SharePoint | Copiar en | Qué es |
  |---|---|---|
  | `00_bloques` | `data\input\bloques\` | Los DXF, un DXF por bloque |
  | `01_Ortofotos` | `data\input\ortofotos\` | Las ortofotos `.tif` de fondo |
  | `02_Tablas` | `data\input\tablas\` | Las tablas de Excel `.xlsx`, una por tabla |
  | `04_Loalización` | `data\input\localizacion\` | La imagen de localización (`.png` o `.jpg`) |

- [ ] Lo que pone usted:

  | Crear en | Qué es |
  |---|---|
  | `firmas\<Nombre Apellido>\` | Cree una carpeta con su nombre (es el que sale en el rótulo) y, dentro, `matricula.txt` con su matrícula en una sola línea. `firma.png` es opcional: «Cargar firma…» del editor la puede crear desde una foto |
  | `notas\` | Las notas que usa normalmente: archivos `.txt` (vea el `README.md` de la carpeta; se pueden ordenar en subcarpetas) |

- [ ] **Símbolos** (`simbolos\biblioteca\`): la biblioteca viene vacía y se completará más adelante.
  Mientras tanto, si la necesita, pídasela a la persona que mantiene el Componedor. Sin ella las
  convenciones llevan líneas y rellenos, pero no símbolos.

## 8. Comprobar

- [ ] Corra otra vez la revisión del paso 6. Debe terminar en **«Todo listo.»**. Una línea
  **AVISO** dice qué falta y dónde ponerlo; las de **FALTA** impiden abrir el editor.
  (La revisión todavía no mira las carpetas de bloques ni de ortofotos: revíselas usted.)
- [ ] Doble clic en **`Abrir editor.bat`** (en `C:\ERCO\CDE_composer`). Se abre el editor en Edge;
  **deje abierta la ventana negra** mientras lo usa.
- [ ] Prueba completa: **Agregar bloque** (elija un DXF de `data\input\bloques`) → **Poner en la
  hoja** → **Exportar**. La primera vez el Exportador tarda hasta un minuto en arrancar.
- [ ] Guarde el plano en `planos\`, arrastre el `.json` sobre **`Componer.bat`** y revise el PDF que
  se abre (queda en `resultados\`).

Para traer cambios más adelante: en cada carpeta (`CDE_Extractor` y `CDE_composer`), `git pull`.
Si después «Abrir editor.bat» dice **FALTA** en la línea del Exportador, corra otra vez la última línea del paso 5.
Siempre en `dev`; nunca `git push` a `main`.
