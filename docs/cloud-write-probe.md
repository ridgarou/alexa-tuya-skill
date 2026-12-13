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

## Offline unit tests

From the repository root, after building the image:

```sh
docker compose -f deployment/docker/compose.yml run --rm -T \
  --entrypoint sh probe \
  -c 'cat > /tmp/test_cloud_write.py && python -m unittest discover -s /tmp -p test_cloud_write.py -v' \
  < tests/test_cloud_write.py
```

The host shell reads the trusted repository test file and streams it to the
non-root container's /tmp tmpfs, avoiding bind-mount permission issues without
changing host file modes or container privileges. Tests use mock transports.
