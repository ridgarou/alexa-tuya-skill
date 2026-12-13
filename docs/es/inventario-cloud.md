# Inventario Tuya Cloud

En la rama feature/tuya-cloud-inventory, reconstruir la imagen y ejecutar:

    docker compose -f deployment/docker/compose.yml run --rm --entrypoint python probe -m alexa_tuya_skill.cloud_inventory_probe --region central-europe

Añadir --details para consultar códigos de funciones y estados de cada dispositivo.
Añadir --show-names únicamente para inspección local: revela nombres privados.
Por defecto el resultado no muestra IDs, nombres, local keys, IPs, ubicaciones ni
valores de estado. No guardar inventarios reales en Git.

La API utilizada es GET /v2.0/cloud/thing/device con páginas de hasta 20.
Cada ejecución obtiene un token y una o varias páginas. --details añade una
consulta por dispositivo; los errores individuales se indican y devuelven
código de salida 2. La disponibilidad de esta API en el proyecto debe validarse.
Una función declarada no demuestra permiso de escritura. El inventario no
publica ni autoriza dispositivos en Alexa y nunca envía comandos.

Referencia: https://developer.tuya.com/en/docs/cloud/734e8088a6?id=Kcspwthd1f5tb

Pruebas offline:

    docker compose -f deployment/docker/compose.yml run --rm -T --entrypoint sh probe -c 'cat > /tmp/test_cloud_inventory.py && python -m unittest discover -s /tmp -p test_cloud_inventory.py -v' < tests/test_cloud_inventory.py
