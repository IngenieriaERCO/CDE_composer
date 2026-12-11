# Caché del editor

La usa la generación del editor (`Abrir editor.bat`, o `editor --config componedor.json`): por cada
paquete de `data/input` guarda lo que cuesta calcular (la coherencia del PDF con su manifiesto, si
trae fondo de página y la miniatura). Un paquete que no cambió no se vuelve a medir, y el editor se
genera mucho más rápido.

Cada entrada es `<clave>.json`. La clave sale del contenido (SHA-256 del PDF y del manifiesto) y de la
versión de la caché, no de la fecha del archivo: si un paquete cambia, se recalcula solo ese. Una
entrada rota se recalcula sola.

Se crea sola; se puede vaciar cuando quiera (la próxima generación tarda lo de antes). Para generar
sin caché: `editor --config componedor.json --sin-cache`, o la variable `COMPONEDOR_SIN_CACHE=1`.

Lo que se pone aquí sale de planos de ERCO: **no va a git** (solo este README).
