# Adaptador local del protocolo Alexa v3

La rama feature/alexa-protocol unifica Discovery, ReportState y las dos
directivas de consigna mediante callbacks inyectados. Solo se usa en pruebas
sintéticas: no se añade una ruta HTTP ni Lambda para recibir órdenes de Alexa.
El adaptador no autentica tokens ni verifica cuentas. Antes de conectarlo a
Amazon, la capa de aplicación deberá autenticar y autorizar al usuario,
aplicar el bloqueo, construir el proveedor con la allowlist y respetar los
plazos de respuesta. No copiar tokens de las peticiones a logs ni al registro.

Los errores de rango de la política llevan validRange; precisión incompatible
se devuelve como INVALID_VALUE. Endpoint ausente y offline se distinguen.
Una ejecución sin readback confirmado no genera éxito. La correlación se
conserva, cada respuesta tiene su propio messageId y el identificador de
orden se deriva del messageId original y del proyecto. El registro existente
mantiene la deduplicación. Los errores internos no exponen excepciones Cloud.
Una cabecera malformada sin correlación se rechaza localmente.

Pendiente de validar con Amazon: estado completo en las respuestas, marcas
temporales e incertidumbre real, semántica de modos HVAC, autenticación,
latencia y correspondencia más fina entre errores Cloud y Alexa.
El SKU informado ZHT-006-GC-WH-MS se documenta como referencia del
termostato de calefacción, sin inferir nuevos permisos ni habilitar switch
o programación. El perfil actual sigue limitado a beca_zigbee y consigna.
No se modifica ningún dispositivo mediante las pruebas.

Referencias:
- https://developer.amazon.com/docs/alexaplus/device-apis/alexa-thermostatcontroller-v3
- https://developer.amazon.com/docs/alexaplus/device-apis/alexa-errorresponse
- https://developer.amazon.com/docs/alexaplus/device-apis/alexa-thermostatcontroller-errorresponse
- https://developer.amazon.com/docs/alexaplus/device-apis/alexa-response
