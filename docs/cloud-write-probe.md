# Experimental thermostat write

See [Spanish instructions](es/prueba-escritura.md). Confirm the previous API
Explorer command in the device and restore its original setpoint before testing.
This probe requires an explicitly allowlisted thermostat, user confirmation,
device-specific range/scale/step validation and a provisional 5–30 Celsius
application limit. The interactive experiment allows only one-degree changes
below ambient. It checks readback a bounded number of times, never retries a
write, and does not restore automatically. No other commands are exposed.
An acknowledged request is not proof of physical actuation. No AWS resources
or Home Assistant changes are required.
