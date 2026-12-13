# Administración web local (prototipo)

Esta primera interfaz permite ver el catálogo existente y seleccionar las
capacidades de temperatura de un termostato. No publica dispositivos en Alexa,
no concede permisos de escritura ni llama a Tuya. La versión inicial requiere catalog_cli sync; la versión v2 permite sincronizar desde la interfaz.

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

## Administración v2

La rama feature/admin-web-v2 añade búsqueda, filtros, alias para Alexa y una
sincronización manual desde la interfaz, usando las credenciales del mismo
proyecto existente. Las credenciales se introducen cada vez, no se guardan ni
se devuelven en errores de validación. No hay polling. La revisión del catálogo
se comprueba antes y después de consultar Tuya; si la actualización eliminaría
alguna selección existente, se rechaza sin modificar el fichero. El alias se
conserva por ID y se puede borrar dejando el campo vacío. No hay migración de
esquema ni cambios de permisos Tuya. Las selecciones siguen siendo intenciones,
no autorización de control. Mantener el acceso exclusivo por túnel SSH.

## Administración v3: credenciales cifradas

En feature/admin-web-v3, habilitar el almacén opcional añadiendo una clave
aleatoria al fichero privado del host existente, sin mostrarla en pantalla:

    chmod 600 /root/.alexa-tuya-admin.env
    grep -q '^ALEXA_TUYA_CREDENTIAL_KEY=' /root/.alexa-tuya-admin.env || (umask 077; printf '\nALEXA_TUYA_CREDENTIAL_KEY=%s\n' "$(openssl rand -hex 32)" >> /root/.alexa-tuya-admin.env)

Reconstruir y recrear admin como en las instrucciones anteriores. En la web,
introducir las credenciales del mismo proyecto y marcar Guardar credenciales
cifradas tras sincronizar. Tras una sincronización satisfactoria, podrá usarse
el botón de sincronización con credenciales guardadas. Se puede eliminar la
configuración local; esto no revoca la autorización de Tuya ni borra el catálogo.

El almacén usa AES-256-GCM, nonce aleatorio de 96 bits y datos autenticados
ligados a la huella del proyecto. El archivo /data/cloud-credentials.json es
privado (0600) y se cifra con la clave externa, que no está en el volumen ni en
Git. El administrador del host/Docker y el proceso de aplicación pueden
acceder a la clave: no protege frente a un host comprometido. No compartir
docker inspect ni compose config. Conservar la clave separada de las copias del
volumen; si se pierde o cambia, reintroducir las credenciales. La eliminación
no purga copias antiguas ni revoca claves Cloud. Los archivos de catálogo y
credenciales se reemplazan atómicamente de forma individual, no como una
transacción conjunta. Si falla el guardado tras sincronizar, el catálogo puede
haberse actualizado. No se almacenan tokens ni se hace polling.

Mantener el acceso exclusivo por SSH. AWS requerirá su propio adaptador de
secretos y permisos IAM; todavía no está implementado. No se habilita el control
de dispositivos ni Alexa con este cambio.

## Administración v4: política por dispositivo

La rama feature/admin-web-v4 añade una política local independiente de la
selección. Por defecto todos los dispositivos carecen de permiso de escritura.
Seleccionar temperatura objetivo no autoriza cambios: hay que habilitar
explícitamente el control futuro y configurar límites enteros dentro de 5–30 °C
(rango conservador de aplicación; se comprobará también la especificación real).
El bloqueo explícito borra las selecciones y permisos; permanece por ID aunque
el dispositivo desaparezca temporalmente del inventario. Desbloquear no restaura
permisos. Desmarcar temperatura objetivo revoca el control. Los catálogos
anteriores se interpretan sin permisos de escritura ni bloqueos iniciales.

En el dispositivo crítico que alimenta el servidor, marcar Bloquear publicación
y control y guardar. No cambiar permisos en Tuya. Para el termostato seleccionado,
habilitar control futuro solo si se desea, con límites adecuados. No se envían
órdenes ni se publica en Alexa todavía. La función authorize_setpoint es una
validación local para la futura integración, no una barrera contra clientes
externos de Tuya ni contra la herramienta experimental de escritura. El futuro
handler deberá aplicarla a cada orden, verificar autorización, disponibilidad
actual y metadatos reales, y controlar concurrencia. Mantener acceso por SSH.
