# Prueba experimental de escritura

Antes de utilizar esta prueba, verificar en Smart Life y Home Assistant que el
comando previo de API Explorer cambió realmente la consigna y restaurar el
valor original si no hubo otros cambios. Una respuesta positiva de la API
no demuestra por sí sola el estado físico.

Construir la imagen desde la rama feature/tuya-cloud-control. Ejecutar:

    docker compose -f deployment/docker/compose.yml run --rm --entrypoint python probe -m alexa_tuya_skill.cloud_write_probe --region central-europe

Introducir las credenciales del proyecto y exclusivamente el ID del termostato
autorizado. No se guardan secretos. La prueba exige confirmación, categoría wk,
consigna válida según la especificación, cambio de exactamente un grado, y
margen de al menos un grado por debajo de la temperatura ambiente. El rango
provisional de aplicación es 5–30 °C; no es el límite del fabricante.
No se garantiza que la calefacción no se active. Verificar el equipo y restaurar
manualmente si procede. La consulta de estado es acotada; no hay reintento de
escritura. Una respuesta de error o timeout no garantiza que no se haya
aplicado la orden. No se permiten otros comandos ni cambios de protecciones.
