# Validación de la versión 0.2

Ejecutar en la raíz después de instalar el paquete.

    python -m unittest discover -s tests -v
    python -m compileall -q src

Las pruebas de regresión cubren los calendarios tradicional y cripto, el desfase
de ejecución, la última etiqueta admisible de Ridge, el control de volatilidad,
los límites de exposición, el devengo de caja y el coste de transacciones.
Comprueban que los tramos son comunes, no se solapan y se comparan con una
referencia al mismo nivel de costes.

Para el filtro semanal se prueban los cierres sin cambio, atrasados y anteriores
al estado guardado, las ausencias de cobertura, el modo de seguimiento y la
persistencia del filtro en cinco sesiones. Las pruebas editoriales revisan
la estructura de las diez secciones, el calendario de dos semanas, el escape de
texto, los enlaces, las tablas adaptables y los índices de resaltado.

La validación local adicional con dependencias de informes incluye dos figuras,
un anexo y un PDF de varias páginas con fuentes locales. Verificar los documentos
reales de cada edición, especialmente las cifras, los enlaces, las filas y las
imágenes insertadas en el correo.

Las pruebas usan datos sintéticos. No acreditan rendimiento, calidad de una
fuente financiera, disponibilidad de correo ni resultados futuros.
