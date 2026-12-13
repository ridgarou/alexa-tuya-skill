# Vista previa de Alexa StateReport

En feature/alexa-state-reporting, ejecutar las pruebas de Dockerfile.admin
(--target test), recrear admin y abrir Alexa State Reporting en la interfaz.
Se requieren credenciales Cloud guardadas y al menos un endpoint seleccionable.
El botón consulta el estado de un dispositivo seleccionado. Comprueba el
inventario actual, lee la especificación y el estado; no envía comandos.
Normaliza temperaturas según los metadatos de Tuya. Se incluyen solamente
propiedades anunciadas en la vista previa Discovery. La consigna no se
incluye sin política de escritura y perfil de controlador. Los dispositivos
offline, no seleccionados y datos incompletos se rechazan, sin inventar valores.

Se obtiene un token y se realizan tres consultas (más páginas si procede) por
prueba. No hay polling. El JSON es una simulación local, no una respuesta
autenticada enviada a Amazon. El tiempo es el de lectura Cloud, no necesariamente
el de medida física; incertidumbre 0 es un marcador provisional. Antes del
handler real hay que resolver la antigüedad de los datos, el tratamiento de
errores Alexa, tiempos de respuesta, autenticación y correlación reales.

Referencia: https://developer.amazon.com/docs/alexaplus/device-apis/alexa-statereport
