# Componedor de planos — instalar desde el ZIP

**Solo para uso interno de ERCO.** No comparta este ZIP fuera de la empresa: lleva el formato del rótulo, el
estilo de impresión (CTB) y la configuración de SharePoint de ERCO.

Este ZIP instala el Componedor sin Git, sin cuenta de GitHub, sin internet y sin permisos de administrador. Todo
queda dentro de la carpeta que usted elija; lo único que se instala fuera es Python 3.12, solo para su usuario y
únicamente si no lo tiene.

La versión está en `pyproject.toml` (línea `version`) y la muestra «Abrir editor.bat» al empezar.

## Lo que hace falta

- Windows 10 u 11 de 64 bits.
- Unos 700 MB libres (el ZIP, la carpeta descomprimida, Python y el entorno `.venv`).
- Nada más: Python 3.12 y todas las librerías vienen en el ZIP.

## Instalar

1. Copie el ZIP a su equipo y descomprímalo (clic derecho ▸ «Extraer todo…») en una carpeta **que no esté en
   OneDrive** ni en una biblioteca de SharePoint sincronizada, con una ruta corta. Por ejemplo:
   `C:\Users\<su usuario>\Componedor`.
   Si Windows no deja abrir los archivos del ZIP o dice que lo bloqueó, **no busque cómo saltarlo: consulte a
   Alan**.
2. En esa carpeta, doble clic en **`Instalar.bat`**. Una ventana negra muestra 7 pasos:
   1. Busca Python 3.12 de su usuario. Si no está, lo instala desde `instalador\` (unos minutos, sin pedir
      administrador). Si una política de ERCO o el antivirus lo bloquean, se detiene y lo dice: consulte a Alan.
   2. Revisa la carpeta: si está en OneDrive o la ruta es muy larga, se detiene y dice qué hacer.
   3. Crea el entorno `.venv\` (una copia de Python solo para el Componedor).
   4. Instala las librerías desde `wheels\`, **sin internet**.
   5. Quita los `.exe` que deja la instalación de librerías: el Componedor no los usa.
   6. Crea las carpetas de datos que falten.
   7. Revisa que todo esté listo (lo mismo que hace «Abrir editor.bat»).
3. Al final dice «Listo». Si algo falla, corrija lo que dice y vuelva a correr `Instalar.bat`: se puede correr
   las veces que haga falta y nunca borra nada suyo.

**No mueva ni cambie de nombre la carpeta después de instalar.** Si tiene que hacerlo, mueva la carpeta `.venv`
a `_para_borrar\` y vuelva a correr `Instalar.bat` en el sitio nuevo.

## Usar

- **`Abrir editor.bat`**: abre el editor de planos en el navegador. La ventana negra debe quedar abierta mientras
  lo usa: al cerrarla se apaga el editor.
- **`Componer.bat`**: arrastre un `plano.json` encima y deja el PDF en `resultados\`.

## Sus carpetas

Vienen vacías (solo con un `README.md` que explica qué va en cada una). Cada usuario las llena:

| Carpeta | Qué va |
|---|---|
| `firmas\` | una carpeta por persona, con `firma.png` y `matricula.txt` |
| `notas\` | las notas típicas, en archivos `.txt` |
| `simbolos\` | la biblioteca de símbolos de las convenciones |
| `planos\` | sus `plano.json` |
| `data\input\bloques\`, `data\input\tablas\` | los DXF de los bloques y las tablas de Excel |
| `resultados\` | los PDF que salen (se llena solo) |

## Desinstalar

Borre la carpeta del Componedor (guarde antes lo suyo: planos, firmas, notas, símbolos, resultados). Python 3.12
se quita, si quiere, en Configuración ▸ Aplicaciones.

## Si algo falla

- **«No se pudo instalar Python… código 1260 / 1625»**: una política de ERCO no deja instalar programas.
  Consulte a Alan o a TI. No intente otra forma.
- **«NO SE PUEDE INSTALAR AQUÍ»**: la carpeta está en OneDrive o su ruta es muy larga. Descomprima el ZIP en
  `C:\Users\<su usuario>\Componedor`.
- **«No se pudo borrar: .venv\Scripts\…»**: el antivirus tiene abierto ese archivo. Espere un momento y vuelva a
  correr `Instalar.bat`; si sigue, consulte a Alan.
- **«El entorno .venv no funciona»**: la carpeta se movió después de instalar. Mueva `.venv` a `_para_borrar\` y
  vuelva a correr `Instalar.bat`.
