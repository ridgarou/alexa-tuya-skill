# Read-only Docker probe

From the repository root, using the develop branch:

```sh
docker compose -f deployment/docker/compose.yml build
docker compose -f deployment/docker/compose.yml run --rm probe --help
```

Set TUYA_CLIENT_ID and TUYA_SCHEMA to a registration authorized by Tuya for this application, before running:

```sh
docker compose -f deployment/docker/compose.yml run --rm probe login
docker compose -f deployment/docker/compose.yml run --rm probe devices --details
docker compose -f deployment/docker/compose.yml run --rm probe devices
```

The login prompts for the user code and displays an interactive QR. In Smart Life, scan and authorize the application, then press Enter. Do not copy QR codes or user codes to logs, screenshots or issues. The named volume stores the session in a private file; it is not encrypted at rest. Do not remove the volume between commands, share it with another application, or run these commands on an untrusted host. The probe exposes no ports, runs as a non-root user and exits after each command.

The SDK's QR endpoints refer to Home Assistant. An independent authorized client ID and schema have not yet been obtained; do not assume normal Tuya Cloud access keys work or borrow another application's registration. See [upstream issue #4](https://github.com/tuya/tuya-device-sharing-sdk/issues/4). If authorization is unavailable, evaluate the official Tuya Cloud API as an alternative provider.

No device commands, MQTT subscriptions or terminal revocation are implemented. The SDK refresh listener persists rotated tokens; real refresh and coexistence must still be verified. A zero exit code is not proof of future Lambda viability.
