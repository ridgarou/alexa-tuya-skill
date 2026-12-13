# Ejecución local experimental de órdenes

En feature/alexa-command-execution, ejecutar las pruebas de Dockerfile.admin
(--target test), recrear admin y abrir Alexa Device Control · Ejecutar prueba real.
Esta sección modifica el termostato. Para la primera prueba, comprobar el estado
y utilizar una consigna un grado distinta que siga por debajo de la temperatura
ambiente; escribir CONFIRM. Restaurar manualmente si procede tras verificar
Smart Life y HA. La simulación anterior sigue sin enviar comandos.

El servicio revalida el catálogo, la política y los metadatos Cloud, y limita
el proveedor al ID seleccionado. Serializa operaciones locales y cambios de
política/credenciales con el bloqueo existente. Guarda una reserva duradera
antes de cualquier POST y nunca reejecuta un request_id, aunque haya un timeout,
reinicio o resultado incierto. Reutilizar un ID con otra orden se rechaza.
El registro /data/command-journal.json (0600) contiene identificadores opacos,
operación y consignas, sin credenciales. Límite experimental: 1000 entradas;
no se purga automáticamente. No borrar el registro para reintentar una orden.
Las copias de seguridad antiguas no preservan necesariamente la deduplicación.

Se verifica la consigna Cloud hasta tres veces tras un único POST. confirmed
significa coincidencia del valor reportado por Tuya, no una prueba física.
unconfirmed puede significar que la orden sí se aplicó; comprobar antes de
crear una nueva solicitud. already_at_target no envía POST. Para un nuevo
comando recargar la página; reenvíos del mismo formulario son duplicados.

La idempotencia es local y por identificador, no una garantía de ejecución
exactamente una vez en Tuya. No coordina clientes externos (Smart Life, HA),
ni múltiples servidores, ni protege frente a cambios de estado externos entre
lectura y escritura. El bloqueo global puede retrasar otras operaciones.
Todavía no hay handler Alexa público, OAuth, gestión distribuida, límite de
tiempo Alexa ni auditoría completa. Mantener acceso exclusivo mediante SSH.
