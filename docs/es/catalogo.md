# Catálogo persistente experimental

Desde la rama feature/tuya-cloud-catalog, construir la imagen y ejecutar:

    docker compose -f deployment/docker/compose.yml run --rm --entrypoint python probe -m alexa_tuya_skill.catalog_cli sync --region central-europe

El catálogo guarda los IDs, nombres y códigos de capacidades dentro del volumen
privado existente, en /data/catalog.json (0600). No guarda credenciales ni tokens
Cloud; conserva una huella del identificador de proyecto y región para impedir
mezclar proyectos. No está cifrado en reposo. No copiar a Git ni compartir.

Consultar localmente los nombres para identificar inequívocamente el termostato:

    docker compose -f deployment/docker/compose.yml run --rm --entrypoint python probe -m alexa_tuya_skill.catalog_cli list --show-names

No compartir la salida con nombres. Los números corresponden a este catálogo
ordenado por ID, no a los del inventario anterior; pueden cambiar tras sync.

Seleccionar de forma explícita una capacidad del termostato, sustituyendo N
por su número en el catálogo local:

    docker compose -f deployment/docker/compose.yml run --rm --entrypoint python probe -m alexa_tuya_skill.catalog_cli select N target_temperature
    docker compose -f deployment/docker/compose.yml run --rm --entrypoint python probe -m alexa_tuya_skill.catalog_cli select N ambient_temperature

La selección exige confirmación y es solo una intención de publicación futura,
no una autorización de escritura, ni una publicación en Alexa. No se envían
comandos Tuya. El MVP limita la selección a esas dos capacidades de termostatos
con especificaciones completas; falta validar los tipos, rangos, permisos
efectivos y el contrato Alexa antes de publicar realmente. Los demás dispositivos
permanecen en el catálogo. Las selecciones se conservan por ID, no por posición.
Si desaparece un dispositivo o pierde una capacidad, se elimina su selección;
no se recupera automáticamente. Una sincronización parcial puede deseleccionar
dispositivos. No borrar el volumen con down -v.

Consultar sin credenciales ni llamadas Cloud:

    docker compose -f deployment/docker/compose.yml run --rm --entrypoint python probe -m alexa_tuya_skill.catalog_cli list

Pruebas offline:

    docker compose -f deployment/docker/compose.yml run --rm -T --entrypoint sh probe -c 'cat > /tmp/test_device_catalog.py && python -m unittest discover -s /tmp -p test_device_catalog.py -v' < tests/test_device_catalog.py

El almacenamiento local reutiliza el mecanismo atómico y el bloqueo POSIX de la
prueba de sesión. El modelo del catálogo no depende del almacenamiento; un
adaptador AWS futuro deberá preservar sus garantías de concurrencia y privacidad.
