# Optimización local del proveedor Cloud

En feature/tuya-cloud-runtime, ejecutar las pruebas de Dockerfile.admin
(--target test), recrear admin y utilizar Métricas de llamadas a Tuya Cloud.
Consultar dos veces el estado real del termostato; esperar token_hits y
specification_hits en las métricas. Cada consulta sigue obteniendo el estado
y el inventario actuales. La primera consulta normalmente hace cuatro
peticiones y la segunda dos si las entradas siguen vigentes.

La caché de tokens tiene cuatro entradas por proceso, vinculadas a la
región y credenciales, con un margen de 60 segundos antes del vencimiento.
La caché de especificaciones tiene 32 entradas y TTL de 60 segundos,
exclusivamente para vistas previas de lectura del estado. Simular control,
ejecutar control y sincronizar inventario no usan esta caché. Los proveedores
con permisos de escritura nunca usan especificaciones cacheadas. No se
cachea el estado ni la disponibilidad. Una sincronización manual introduciendo
credenciales no reutiliza tokens; guardar o eliminar credenciales limpia las
cachés. La sincronización con credenciales guardadas limpia especificaciones.
Una petición GET con error explícito de token 1010/1011/1012 puede reintentarse
una vez con un token nuevo; nunca se reintenta automáticamente un POST.

Contadores y tiempos agregados, sin IDs ni credenciales, se reinician con el
proceso. requests incluye token_requests, get_requests (GET de datos) y
post_requests; token_hits/misses cuentan consultas a la caché, no operaciones
de usuario. mean_request_ms mide tiempo por petición Cloud, no latencia
Alexa completa. Los límites de tamaño y TTL son provisionales. No hay
polling ni servicios adicionales. No se ha reducido todavía el timeout
de transporte de 15 segundos ni implementado un plazo total de directiva.
La memoria y CPU deben medirse en el NUC. AWS solo reutilizará caché dentro
de un proceso caliente si se integra este adaptador; no es distribuida.

Referencia: https://developer.tuya.com/en/docs/iot/error-code?id=K989ruxx88swc
