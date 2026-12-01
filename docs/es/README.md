# Alexa Tuya Skill

Puente independiente de Home Assistant para publicar en Alexa dispositivos Tuya/Smart Life seleccionados, empezando por termostatos y sensores de temperatura.

Estado: experimental. Todavía no dispone de integración funcional ni despliegue listo para producción.

Se prevén dos modalidades: Docker (compatible con OMV y Traefik) y AWS Lambda, compartiendo el núcleo Python. El objetivo económico en AWS es minimizar costes y aprovechar cuotas gratuitas elegibles, sin garantizar una factura de cero euros.

La primera prueba será de solo lectura y verificará el acceso autorizado a Tuya, la persistencia y renovación de sesión y la coexistencia con Home Assistant sin cambiar emparejamientos, dispositivos ni rutinas.

Consultar [arquitectura](../architecture.md) y [plan de validación](../validation.md).
