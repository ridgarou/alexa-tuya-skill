# Simulación de directivas de temperatura

En feature/alexa-device-control, ejecutar las pruebas de Dockerfile.admin
(--target test), recrear admin y abrir Alexa Device Control. Se requiere
un termostato seleccionado, control local autorizado y credenciales guardadas.

SetTargetTemperature fija una consigna; AdjustTargetTemperature aplica un
incremento (positivo o negativo) a la consigna leída de Tuya, no a la
temperatura ambiente. Solo Celsius, una consigna y efecto inmediato.
Se valida el perfil, disponibilidad Cloud, política, escala y paso reales.
La vista previa utiliza exclusivamente GET: muestra el JSON de comandos que
se enviaría, pero command_sent siempre es false. Una simulación no demuestra
permiso efectivo de Tuya ni éxito de un comando.

No se admiten modos HVAC, programación, Fahrenheit ni órdenes de encendido.
No se expone una ruta de ejecución ni se responde Alexa.Response. Para la
ejecución futura se requiere autenticación de Alexa, comprobación actual de
política y metadatos, control de concurrencia, idempotencia para cambios
relativos, confirmación de estado y tratamiento de errores. La vista previa
no reserva el estado ni autoriza una futura ejecución. Revisar también el
contrato de modos del termostato antes de publicación.

Referencias:
- https://developer.amazon.com/docs/alexaplus/device-apis/alexa-thermostatcontroller-v3
- https://developer.amazon.com/docs/alexaplus/device-apis/alexa-errorresponse
