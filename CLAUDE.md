# CLAUDE.md — Componedor PDF (ERCO)

## Qué es este proyecto

Aplicación en Python que arma planos físicos exactos (por ahora A1) a partir de los
detalles vectoriales que entrega el **Exportador Vectorial** (repositorio `CDE_Extractor`, antes CDE_manager).
Hace lo que hoy se hace a mano en AutoCAD (Layout + ventanas gráficas + rótulo + plot a PDF),
pero sin abrir CAD.

Es un servicio **distinto** del exportador. No importa código del exportador; solo
lee sus paquetes de salida (PDF + manifiesto JSON).

## Quién trabaja aquí

- Usuario: practicante de ingeniería civil. Conoce AutoCAD/Civil 3D muy bien,
  Python a nivel básico. Explica en español, con términos de planos (hoja, marco,
  ventana gráfica, escala 1:N, rótulo), paso a paso.
- Todo el texto para el usuario (mensajes, errores, informes, README) en **español**.
  Código, nombres de funciones y variables pueden ir en español o inglés, pero
  consistentes dentro de cada módulo.

## Reglas de trabajo

1. **Una subfase a la vez.** No adelantar trabajo de subfases siguientes.
2. **Antes de escribir código**: explicar en pocas líneas qué archivos vas a crear o
   tocar y por qué. Si algo no está claro, preguntar.
3. **Módulos pequeños** con una sola responsabilidad. Preferir archivos nuevos a
   reescribir archivos existentes.
4. **Cada función nueva lleva prueba** en `tests/`. Correr `python -m pytest -q`
   al terminar y reportar el número de pruebas.
5. **Nunca rasterizar** los detalles: todo lo que venga como vector debe seguir
   siendo vector en el PDF final.
6. **Commits**: solo cuando el usuario lo pida. Uno por fase cerrada, mensaje
   `Fase N: ...`. No hacer push sin que el usuario lo pida.
7. No subir archivos de `data/` ni planos de ERCO al repositorio (confidenciales).
8. Mantener el `README.md` y `pyproject.toml` al día con lo que realmente existe.
9. Mantener `docs/estado_proyecto.md` actualizado al cerrar cada subfase (estado de hoy, pruebas,
   pendientes); el detalle de lo hecho va en `docs/historial_proyecto.md`.

## Git (desde el 2026-11-18)

Repositorios: el Componedor es `CDE_composer` (GitHub `IngenieriaERCO/CDE_composer`); el
exportador sigue en el suyo, renombrado `CDE_Extractor`. En los dos `main` está protegido.

- **Trabajar en la rama `dev`.** Nunca en `main`.
- **Nunca hacer push a `main`.**
- **No hacer push sin la orden del usuario** (tampoco commits: regla 6).
- **Antes de cualquier push**, revisar `git remote -v` y la rama actual (`git branch
  --show-current`) y decírselos al usuario.

## Stack (mínimo a propósito)

- Python 3.12, entorno `.venv`.
- **PyMuPDF** (`import pymupdf`) para crear páginas, dibujar y colocar PDFs como
  vector (`Page.show_pdf_page`).
- **rasterio** (trae GDAL y numpy) para leer las ortofotos GeoTIFF por ventanas y reproyectarlas.
- **openpyxl** para leer las tablas de Excel (.xlsx) que se ponen en el plano (autorizado 2026-12-02).
- **msal** para el inicio de sesión de Microsoft Entra y leer SharePoint con Microsoft Graph (autorizado 2026-12-11).
- **truststore** para que `msal` confíe en los certificados de Windows (el filtro Netskope de ERCO re-firma el HTTPS; autorizado 2026-12-11).
- **comtypes** para que el Excel instalado convierta a PDF las tablas con imágenes, formas, gráficos o lápiz (COM, sin
  PowerShell; en un proceso aparte: `excel_com.py`; autorizado 2026-12-30).
- **cde-exportador-vectorial** (el Exportador, versión exacta: extra `dev`, de GitHub por hash; extra `zip`, wheel de
  `vendor/` fuera de git) con sus ezdxf, Pillow, fonttools y pydantic-settings fijados: se LANZA como proceso
  con el mismo Python (`python -P -m cde_exporter.cli`), no se importa (F4, autorizado 2026-12-16).
- **pytest** para pruebas.
- No agregar otras dependencias sin justificarlo y preguntar.

## Convenciones de unidades y coordenadas

- **Todo en milímetros** en configuración, modelo e interfaz.
- Conversión a puntos PDF solo en la capa de dibujo: `1 mm = 72 / 25.4 pt`.
- Sistema de papel: origen en la **esquina inferior izquierda** de la hoja, X hacia
  la derecha, Y hacia arriba (igual que el Layout de AutoCAD). PyMuPDF usa Y hacia
  abajo: la conversión se hace en un solo módulo de transformaciones.
- Tolerancia de validación de medidas: **±0,1 mm**.
- Matriz `pdf.drawing.cad_to_page` del manifiesto: `[a, b, c, d, e, f]` con
  `x_pag = a*X + c*Y + e`, `y_pag = b*X + d*Y + f` (punto CAD → mm de la página del detalle).
- Unidades: CAD en unidades del dibujo (p. ej. m); página en mm, origen arriba-izquierda,
  Y abajo (`units "mm"`, `origin "top-left"`, `y_axis "down"`). 1:50 en m → a = 20, d = −20.
- La matriz ya incluye margen y centrado del dibujo: **nunca suponer un margen fijo**; usar
  la matriz y `page_bounds_mm`.
- Contrato del paquete (`<prefijo>.pdf/.txt/.manifest.json`): `docs/contrato_paquete.md`.
  Se lee con `manifiesto.leer_manifiesto` (versión mayor 1; campos desconocidos se ignoran).
- La hoja se crea en su orientación real (A1 horizontal = 841 × 594 mm, rotación 0).
  No usar el truco de AutoCAD de hoja vertical con `/Rotate`.

## Formato A1 ERCO (medido del rótulo oficial, Layout "01")

Referencia: `_01_Rotulo_para_diseños_externos_Pliego_V2.dwg`, plot con
DWG To PDF.pc3, `ISO_full_bleed_A1_(594.00_x_841.00_MM)`, escala 1:1, mm,
CTB_ERCO_V2.ctb. Coordenadas en mm, origen inferior izquierdo de la hoja horizontal.

| Elemento | X min | Y min | X max | Y max | Tamaño |
|---|---|---|---|---|---|
| Hoja | 0 | 0 | 841 | 594 | 841 × 594 |
| Marco (margen 12,7 en los 4 lados) | 12,7 | 12,7 | 828,3 | 581,3 | 815,6 × 568,6 |
| Área de dibujo (ventana gráfica principal) | 22,7 | 22,7 | 662,4 | 571,3 | 639,7 × 548,6 |
| Columna del rótulo | 672,4 | 12,7 | 828,3 | 581,3 | 155,9 × 568,6 |
| Localización (dentro del rótulo) | 672,4 | 424,4 | 828,3 | 571,2 | 155,9 × 146,8 |
| Notas | 672,4 | 270,5 | 828,3 | 424,4 | |
| Convenciones | 672,4 | 137,7 | 828,3 | 270,5 | |
| Cajetín (revisiones, logo, título, firmas, escala, n.º plano) | 672,4 | 12,7 | 828,3 | 137,7 | |

Separaciones: el área de dibujo queda a 10 mm del marco y a 10 mm de la columna del rótulo.

## Fases

Hechas: 1 (núcleo PDF), 2 (ingesta), 3 (`componer` y editor), 4 (rótulo, servidor y «Exportar»), 5
(ortofoto y cuadrícula), 6 (localización), 7 (estilo de impresión CTB), 8 (formulario y proyecto v8),
9 (convenciones), 10 (zonas; su cuadro se retiró), 12 («Agregar bloque»), 13 (cuadrícula por hoja) y 14
(nombre y matrícula, copiar el rótulo); tablas de Excel (T1–T3; las imágenes en las celdas, T4, después). El estado y los pendientes están en `docs/estado_proyecto.md`.

El flujo de hoy es **«Agregar bloque»**: un DXF por bloque. `"modelspace": false` apaga «Cargar DXF»
en la barra; se conserva para exportar planos del flujo viejo.

Fuera de alcance por ahora: otros tamaños de hoja, localización automática (QGIS), tablas de
cantidades y escala de colores de cortes y rellenos.

Microsoft Graph/SharePoint entró en alcance el 2026-12-11 (cuentas de usuario, permisos delegados; app
«CDE_Composer» en Microsoft Entra, datos en la sección `sharepoint` de `componedor.json`). Subfase 1: inicio
de sesión y lectura (`probar-graph`). Subfase 2 (2026-12-14): botones «Abrir» y «Guardar» del editor, en
este equipo o en SharePoint.

## Estructura del repositorio

```
Componedor/   (carpeta raíz, en Documents)
  componedor.json        # configuración única (rutas genéricas)                                    [git]
  componedor.local.json  # ajustes de ESTE equipo, encima de componedor.json (aquí: ninguno)       [no]
  Instalar.bat           # del ZIP (F6): Python 3.12 por usuario, .venv, wheels sin internet (CRLF)  [git]
  Abrir editor.bat       # doble clic: revisar-instalacion, genera editor/ y lo abre con el servidor [git]
  Componer.bat           # arrastrar un plano.json: PDF en resultados\<plano>.pdf (CRLF)             [git]
  src/componedor/        # paquete (src/componedor/editor/: HTML, CSS y JS del editor)                [git]
  tests/                 # pruebas pytest                                                             [git]
  tools/armar_zip.py     # arma el ZIP de instalación en dist/ (no va en el ZIP)                      [git]
  dist/                  # el ZIP, sus wheels y el instalador de Python                               [no]
  formatos/              # definiciones de hoja (A1_ERCO.json)                                        [git]
  simbolos/              # biblioteca local del equipo: indice.json v2 + biblioteca/<id>.pdf           [README]
  plantillas/            # rotulo_A1_ERCO_v3.pdf (el que usa el formato) [git]; las viejas            [no]
  docs/                  # guías, contrato, estado_proyecto.md e historial_proyecto.md                [git]
  firmas/<persona>/      # firma.png y matricula.txt por persona (datos personales)                   [README]
  notas/<grupo>/*.txt    # catálogo de notas típicas                                                  [README]
  planos/                # plano.json del usuario                                                     [README]
  editor/                # editor.html (se regenera) + planos guardados                               [README]
  resultados/            # PDF que deja Componer.bat / componer --config                              [README]
  data/input/            # paquetes del exportador; dxf/, bloques/, tablas/, ortofotos/, localizacion/ [README]
  data/cache_exportador/ # trabajador del exportador y sus registros                                  [README]
  data/cache_editor/     # caché del editor por paquete (coherencia y miniatura); NO es la del exportador [README]
  data/pruebas/          # paquetes y planos de prueba (una prueba lee planos/ejemplo_rotulo_v2.json) [no]
  data/verificacion/     # scripts .mjs y capturas de las verificaciones en Edge                      [no]
  _para_borrar/          # lo que se va a eliminar espera aquí la confirmación del usuario            [README]
  CLAUDE.md  README.md  pyproject.toml  .gitignore  .gitattributes                                    [git]
```

- `[README]` = en git va SOLO su `README.md`; el contenido está en `.gitignore` (`/carpeta/*` y
  `!/carpeta/README.md`). Una carpeta nueva de datos: las dos líneas y su README.
- `[no]` = en `.gitignore`, entera. Las carpetas de la raíz van con «/» al inicio (`/editor/`, no
  `editor/`), para no ignorar `src/componedor/editor/`.
- `data/output/` ya no existe: los PDF van a `resultados/`.
- Los `.bat` van con CRLF (`*.bat text eol=crlf` en `.gitattributes`); el resto, LF.
- `editor/` y `planos/` están al mismo nivel: un plano.json sirve igual en cualquiera de las dos
  (sus rutas son relativas al plano).

Reglas de esta estructura:

- **Commits**: ninguno hasta que el usuario lo diga. Antes de cada commit, revisar con
  `git status` (también los ignorados) que de `data/`, `firmas/`, `notas/`, `planos/`, `editor/`,
  `resultados/`, `plantillas/`, `simbolos/biblioteca/` y `_para_borrar/` solo entre su `README.md`, y
  que no entre `componedor.local.json`.
- **Firmas**: las imágenes de `firmas/` **nunca** se incrustan en `editor.html` ni se copian
  al plano.json. En `editor.html` no va ningún dato de personas: los nombres y la matrícula
  (`matricula.txt`) los da el servidor local al usarlos. El plano.json solo guarda
  `{"imagen": "<persona>"}`. La imagen la lee `componer` desde `firmas/` y solo va al PDF.
  `formatos/A1_ERCO.json` busca firmas únicamente en `../firmas`.
- **Borrar**: lo que se elimine pasa primero por `_para_borrar/`, y solo se borra de verdad
  cuando el usuario lo confirma. «Exportar» del editor también MUEVE ahí los paquetes viejos
  que reemplaza (`_para_borrar/paquetes_<fecha>/`).

Ejecución: `python -m componedor.cli <subcomando> ...`; el uso diario es con los dos `.bat`
(con `--config componedor.json`).
