# Vista previa de Alexa Discovery

En feature/alexa-discovery, reconstruir la imagen de administración, ejecutar
las pruebas con Dockerfile.admin --target test y recrear admin como en la
documentación web. Abrir la vista previa JSON desde Dispositivos.

La respuesta local contiene únicamente dispositivos seleccionados, excluye
los bloqueados y mantiene un endpointId estable por proyecto e ID de dispositivo.
Cambiar el nombre o la disponibilidad no modifica el endpointId. No se envían
IDs originales ni credenciales. Los nombres son datos privados de la vivienda.
No compartir la salida completa públicamente.

La temperatura ambiente seleccionada genera Alexa.TemperatureSensor. La
consigna requiere además autorización local de escritura y el perfil
experimental de calefacción beca_zigbee. Por ahora ese perfil anuncia solo
targetSetpoint y HEAT; no anuncia PowerController, programación o cambios
de modo. Otros termostatos requieren su propio perfil validado; no inferir
calefacción/refrigeración solo por la categoría wk.

La vista previa no es una respuesta enviada a Alexa, no hay endpoint público
ni OAuth, no se consultan estados actuales y no se ejecutan órdenes.
Las capacidades descritas son el contrato previsto, no funciones ya operativas.
Antes de conectar Alexa se deben implementar ReportState, manejo de directivas
y errores, verificar los modos y las restricciones del contrato Amazon, y
validar la política y metadatos actuales en cada comando.

Referencias:
- https://developer.amazon.com/docs/alexaplus/device-apis/alexa-discovery.html
- https://developer.amazon.com/docs/alexaplus/device-apis/alexa-thermostatcontroller-v3
- https://developer.amazon.com/docs/alexaplus/device-apis/alexa-temperaturesensor
