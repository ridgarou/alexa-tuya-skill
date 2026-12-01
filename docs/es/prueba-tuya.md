# Primera prueba Tuya

La prueba CLI no necesita Home Assistant, Alexa ni AWS. No publica puertos ni cambia el termostato.

Seguir [las instrucciones Docker](../../deployment/docker/README.md). Antes del login, necesitamos un client_id y schema autorizados para este proyecto por Tuya. No está documentado públicamente cómo obtenerlos para este SDK específico; no usar claves de Home Assistant sin autorización. El acceso mediante Tuya Cloud API es una alternativa a evaluar.

El código de usuario se consulta en Smart Life (Yo > Ajustes > Cuenta y seguridad, según versión). No compartirlo ni publicar el QR. El volumen Docker guarda la sesión privada, sin cifrado en reposo. No usar docker compose down -v.

Ejecutar devices dos veces en contenedores distintos, verificar que Home Assistant sigue funcionando y repetir una vez caducado el access token. No compartir inventarios sin eliminar nombres, identificadores y datos personales. No se ha comprobado aún el acceso real, renovación, compatibilidad AWS ni los tiempos de ejecución.
