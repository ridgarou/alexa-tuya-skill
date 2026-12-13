# Administración web local (prototipo)

Esta primera interfaz permite ver el catálogo existente y seleccionar las
capacidades de temperatura de un termostato. No publica dispositivos en Alexa,
no concede permisos de escritura ni llama a Tuya. No hay sincronización desde
la interfaz todavía; usar catalog_cli sync para actualizar el catálogo.

Desde la raíz del repositorio y en la rama feature/admin-web:

    docker build --target test -f deployment/docker/Dockerfile.admin .

Las pruebas son locales con un catálogo sintético. Para iniciar la interfaz:

    test -e /root/.alexa-tuya-admin.env || (umask 077; printf 'ALEXA_TUYA_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 24)" > /root/.alexa-tuya-admin.env)
    docker compose --env-file /root/.alexa-tuya-admin.env -f deployment/docker/compose.yml -f deployment/docker/compose.admin.yml up -d --build admin

El usuario es admin. Consultar la contraseña únicamente en terminal privado:

    cat /root/.alexa-tuya-admin.env

No compartir la contraseña, la salida de docker inspect ni la configuración
resuelta de Compose. La contraseña está en un fichero privado del host y en
el entorno del contenedor, accesible a administradores de Docker. No se guarda
en Git. No reutilizar contraseñas de Tuya.

En el ordenador cliente, abrir un túnel SSH (sustituir por usuario y host o IP reales):

    ssh -N -L 127.0.0.1:18765:127.0.0.1:18765 usuario@IP_DEL_NUC

Abrir http://127.0.0.1:18765/ en el navegador de ese ordenador. La autenticación
HTTP Basic viaja dentro del túnel cifrado. No exponer mediante Traefik, NAT ni
red local sin HTTPS. Docker debe estar actualizado. El servicio comparte el
volumen ya existente con la CLI, y utiliza su escritura atómica y bloqueo.
Las selecciones se comprueban contra la revisión del catálogo para evitar
sobrescribir cambios concurrentes. Los nombres se escapan al renderizar.
La API exige autenticación y token CSRF en las operaciones de escritura.

Detener sin borrar el volumen:

    docker compose --env-file /root/.alexa-tuya-admin.env -f deployment/docker/compose.yml -f deployment/docker/compose.admin.yml stop admin

Esta no es una configuración de producción: falta OAuth/OIDC, HTTPS público,
gestión de credenciales, auditoría y despliegue AWS. Se conserva JSON por ahora
para no migrar el catálogo validado. No habilitar el servicio permanentemente
hasta revisar su configuración y seguridad.
