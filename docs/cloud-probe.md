# Tuya Cloud read-only probe

Use an independent, authorized Cloud project with an active IoT Core resource
pack. See [Spanish instructions](es/prueba-cloud.md) for the Docker invocation.
The interactive probe prompts for project credentials and device ID; it never
persists tokens or sends write requests. Choose the exact authorized European
data center. Each successful run obtains a token and reads device specification
and status. No AWS resources are provisioned.

Official references:
- https://developer.tuya.com/en/docs/iot/new-singnature?id=Kbw0q34cs2e5g
- https://developer.tuya.com/en/docs/cloud/68c2e82f73?id=Kag2ybtxwlb9w
- https://developer.tuya.com/en/docs/cloud/1ef1a3044b?id=Kconf2usgnfwo

Thermostat mapping must use per-device specification metadata. Schedule mode
and HVAC mode are distinct. Safety settings, calibration, and weekly schedules
are out of scope for the initial Alexa integration. Real cloud behavior and
Docker builds are not yet verified.
