# Prueba de Tuya Cloud (solo lectura)

Usar el proyecto Cloud independiente, con IoT Core y un paquete de recursos activo.
En Overview, localizar Access ID/Client ID y Access Secret/Client Secret. No
copiarlos a Git, al historial de la shell, ni a chats.

Desde la raíz del repositorio, reconstruir la imagen y ejecutar:

```sh
docker compose -f deployment/docker/compose.yml build
docker compose -f deployment/docker/compose.yml run --rm --entrypoint python probe \
  -m alexa_tuya_skill.cloud_probe --region central-europe
```

Elegir western-europe si ese es el centro de datos autorizado. Introducir los
tres identificadores cuando el programa los solicite en el terminal privado.
No se guardan las credenciales ni el token; se hacen tres consultas GET y se
reutiliza el token dentro del proceso. No se envían comandos ni se modifica HA.
El resultado muestra códigos de capacidades y un subconjunto del estado, sin
identificadores ni programación semanal. Las llamadas reales consumen cuota API.

Para el futuro adaptador de termostato: derivar escala, límites y paso de las
especificaciones, no de la categoría por sí sola. Hand/Program representan
modos de programación, no modos HVAC. No cambiar protecciones, calibración
ni programación durante el MVP. El control queda pendiente de pruebas.
