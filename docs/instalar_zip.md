# Componedor de planos: instalar y actualizar

**Solo para uso interno de ERCO.** No comparta el ZIP fuera de la empresa.

El ZIP trae todo, también Python: no hace falta internet ni permiso de administrador. Sirve en Windows 10 u 11 de
64 bits, con unos 700 MB libres. Solo para poner en el plano tablas de Excel **con imágenes o dibujos** hace falta tener
Excel instalado.

El ZIP de cada versión se descarga de la carpeta de SharePoint que le indique quien mantiene el Componedor.

## Instalar

1. **Descargue el ZIP** de esa carpeta de SharePoint.
2. **Extráigalo fuera de OneDrive**: clic derecho en el ZIP ▸ «Extraer todo…» y, como destino, escriba
   `C:\Users\<su usuario>`. Queda una carpeta con la versión en el nombre, por ejemplo `Componedor_0.0.2`.
3. Entre en esa carpeta y haga doble clic en **`Instalar.bat`**. Se abre una ventana negra con 7 pasos; tarda unos
   minutos. Si falta Python 3.12, lo instala solo para su usuario.
4. Cuando diga **«Listo»**, oprima una tecla.
5. Doble clic en **`Abrir editor.bat`**. El editor se abre en el navegador. **Deje abierta la ventana negra**
   mientras lo usa: al cerrarla se apaga el editor.

Si algo falla, corrija lo que diga la ventana y corra otra vez `Instalar.bat`. No borra nada suyo.

## Si Windows bloquea los archivos

Windows marca lo que se descarga y puede avisar al abrir un `.bat`. Siga solo si el ZIP salió de la carpeta de
SharePoint indicada.

- **Pregunta si quiere abrirlo o ejecutarlo**: acepte.
- **No deja abrirlo**: borre la carpeta recién extraída. En el ZIP, clic derecho ▸ «Propiedades»; si abajo aparece la
  casilla **«Desbloquear»**, márquela, acepte y vuelva a extraerlo.
- **La casilla no aparece, o lo bloquea el antivirus o una política de ERCO**: no busque otra forma. Consulte a quien
  mantiene el Componedor o a TI.

## Actualizar desde una versión anterior

**Los planos de las versiones 13 y 14 necesitan el Componedor 0.0.2 o posterior.** El 0.0.1 no los abre y pide
actualizar. Un plano pasa a la 13 al guardarlo con una imagen de localización de SharePoint, y a la 14 si una tabla
queda debajo de un detalle. Para trabajar con otros en el mismo plano, actualicen todos.

1. Guarde sus planos y cierre el editor y su ventana negra.
2. Instale la versión nueva como arriba, **en una carpeta nueva al lado de la vieja**. No extraiga encima de la vieja.
3. Antes de abrir el editor nuevo, copie de la carpeta vieja a la nueva:

   | Copiar | Qué guarda |
   |---|---|
   | `firmas` | firmas y matrículas |
   | `notas` | notas típicas |
   | `simbolos` | la biblioteca de símbolos, completa |
   | `planos` | sus planos |
   | `editor` | los planos guardados desde el editor y las copias automáticas |
   | `resultados` | los PDF |
   | `data\input` | detalles exportados, bloques, tablas, ortofotos e imágenes de localización |
   | `componedor.local.json` | ajustes de su equipo; casi nadie lo tiene |

   Copie `input` dentro de `data`. Si Windows pregunta, combine las carpetas y reemplace los archivos.
   **No copie nada más**: lo demás es del programa o se vuelve a crear.
4. Doble clic en `Abrir editor.bat` de la carpeta **nueva**. Abra uno de sus planos y pulse «Componer PDF».
5. Conserve la carpeta vieja hasta comprobar que todo está. Después puede borrarla. Si tenía accesos directos a los
   `.bat`, hágalos de nuevo.

La sesión de SharePoint y lo descargado de allí se conservan. Si un plano tiene ortofoto de este equipo, puede que
deba elegirla otra vez una vez, con «Abrir ▸ Ortofoto».

## Usar

- **`Abrir editor.bat`**: «Abrir» trae un plano, un bloque, una tabla o una ortofoto, de este equipo o de SharePoint.
  «Guardar» guarda el plano y «Componer PDF» hace el PDF.
- **`Componer.bat`**: arrastre encima un plano guardado; el PDF queda en `resultados`.
- Cada carpeta trae un `README.md` que dice qué va en ella. La guía completa del editor es `docs\editor.md`.

## Mover la carpeta

En el mismo equipo puede moverla o cambiarle el nombre: cierre el editor, muévala a un sitio fuera de OneDrive y corra
otra vez `Instalar.bat`, que tarda unos segundos. No tiene que borrar nada. Para otro equipo, no copie la carpeta:
instale allí el ZIP.

## Si algo falla

| Lo que se ve | Qué hacer |
|---|---|
| «NO SE PUEDE INSTALAR AQUÍ» | La carpeta está en OneDrive o su ruta es muy larga. Muévala a `C:\Users\<su usuario>`. |
| «No se pudo instalar Python» | Consulte a quien mantiene el Componedor o a TI y deles el código que aparece. |
| «No se pudo borrar: .venv\Scripts\…» | El antivirus tiene abierto ese archivo. Espere y corra otra vez `Instalar.bat`. |
| «El entorno .venv no funciona» | Mueva la carpeta `.venv` a `_para_borrar` y corra otra vez `Instalar.bat`. |
| «Falta algo para abrir el editor» | Lea las líneas FALTA: dicen qué falta y dónde va. |

## Desinstalar

Guarde lo suyo (la tabla de «Actualizar») y borre la carpeta. Python 3.12 se quita, si quiere, en Configuración ▸
Aplicaciones.
