# Biblioteca de símbolos de convenciones

Un PDF por símbolo, **`<id>.pdf`**, con los `id` de `simbolos/indice.json`.

La biblioteca (el índice y estos PDF) es **local de cada equipo**: ninguno de los dos va a git. En un
equipo nuevo empieza vacía, y `simbolos/indice.json` se crea solo al guardar el primer símbolo
(«Sacar convención de la hoja» en el editor, o `recortar-simbolo`). También se puede armar desde la
leyenda de un plano de ERCO con `python -m componedor.cli extraer-simbolos`, o pedir una copia al equipo.

Un plano guarda solo el id de cada símbolo: para componerlo en otro equipo, ese equipo debe tener
el mismo símbolo en su biblioteca.

Sin ellos, las convenciones funcionan con líneas y rellenos, pero no con estos símbolos.

Lo que se pone aquí es de ERCO o personal: **no va a git** (solo este README).
